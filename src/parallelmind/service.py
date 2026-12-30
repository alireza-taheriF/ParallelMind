import asyncio
import json
import secrets
import time
from collections import Counter

import psutil

from . import Mission
from .bench import suite


def resources():
    p = psutil.Process()
    return dict(
        cpu=psutil.cpu_percent(),
        available=psutil.virtual_memory().available,
        rss=p.memory_info().rss,
        browser_rss=sum(
            c.memory_info().rss
            for c in p.children(recursive=True)
            if c.is_running() and "chrom" in c.name().lower()
        ),
    )


def status(r):
    return dict(
        id=r.id,
        state=r.state,
        completed=len(r.results),
        errors=dict(Counter(v["error"] for v in r.results.values() if "error" in v)),
        queue=len(r.tasks) - len(r.results) - len(r.running),
        active=len(r.running),
        peak=r.peak,
        limit=r.limit,
        hits=r.hits,
        profile=getattr(r, "metrics", None),
        per_sec=len(r.results) / max(0.001, time.monotonic() - r.started),
    )


def page(r, offset=0, limit=10):
    if offset < 0:
        raise ValueError()
    rows = []
    for i, _ in r.events[offset : offset + max(1, min(25, limit))]:
        item = r.results[i]
        rows.append(
            [
                i,
                item
                if len(json.dumps(item)) < 1500
                else {"reference": i, "bytes": len(json.dumps(item))},
            ]
        )
    return dict(status=status(r), rows=rows, next=offset + len(rows))


def tools(engine):
    jobs = {}
    mission_slots = asyncio.Semaphore(4)

    async def run_mission(mission: dict):
        """Run a complete bounded source/transform/rank workflow and return compact results."""
        async with mission_slots:
            return await invoke(mission)

    async def invoke(mission):
        from .workflow import run_mission

        if "workflow" in mission:
            if mission["workflow"] not in engine.workflows:
                raise PermissionError("workflow disabled")
            return await engine.workflows[mission["workflow"]](mission)
        return await run_mission(engine, mission)

    def capabilities():
        from .workflow import Workflow

        return dict(
            workflow=Workflow.model_json_schema(),
            adapters=list(engine.workflows),
            types=engine.kinds(),
            mode="FULL_RUNTIME",
            effects=["read"],
            max_workers=64,
            schema=Mission.model_json_schema(),
        )

    def plan(mission: dict):
        if "sources" in mission:
            from .workflow import Workflow, explain

            return explain(Workflow.model_validate(mission))
        p = engine.plan(Mission.model_validate(mission))
        return {
            k: (
                {g: len(ids) for g, ids in v.items()} if isinstance(v, dict) else v[:50]
            )
            for k, v in p.items()
        }

    async def submit(mission: dict, mission_id: str = ""):
        m = Mission.model_validate(mission)
        if mission_id:
            r, _ = jobs[mission_id]
            r.extend(m.tasks)
        else:
            if sum(not f.done() for _, f in jobs.values()) >= 4:
                raise ValueError("busy")
            if len(jobs) >= 16:
                del jobs[next(k for k, (_, f) in jobs.items() if f.done())]
            r = engine.create(m)
            jobs[r.id] = (r, asyncio.create_task(r.run()))
        return status(r)

    async def execute(mission: dict):
        info = await submit(mission)
        r, f = jobs[info["id"]]
        await asyncio.wait([f], timeout=1)
        return page(r)

    def inspect_job(mission_id: str):
        return status(jobs[mission_id][0])

    def results(
        mission_id: str,
        offset: int = 0,
        limit: int = 10,
        reference: str = "",
        start: int = 0,
    ):
        r = jobs[mission_id][0]
        if reference:
            return {"chunk": json.dumps(r.results[reference])[start : start + 4096]}
        return page(r, offset, limit)

    def control(action):
        async def change(mission_id: str):
            r, f = jobs[mission_id]
            if not f.done():
                if action == "cancel":
                    f.cancel()
                    await asyncio.gather(f, return_exceptions=True)
                    r.state = "cancelled"
                    r.save()
                elif action == "pause":
                    r.state = "paused"
                    r.gate.clear()
                else:
                    r.state = "running"
                    r.gate.set()
            return status(r)

        return change

    async def benchmark(tasks: int = 100):
        if not 1 <= tasks <= 1000:
            raise ValueError()
        return await suite(tasks)

    def history():
        return engine.mem.history()

    return dict(
        capabilities=capabilities,
        run_mission=run_mission,
        plan=plan,
        submit=submit,
        execute=execute,
        status=inspect_job,
        results=results,
        resources=resources,
        benchmark=benchmark,
        history=history,
        **{k: control(k) for k in ("pause", "resume", "cancel")},
    )


def mcp(e):
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("ParallelMind")
    for name, f in tools(e).items():
        server.add_tool(
            f,
            name="parallelmind_" + name,
            description="ParallelMind "
            + name
            + " (use capabilities for mission schema)",
        )
    return server


def app(e, token):
    import inspect

    from fastapi import FastAPI, Header, HTTPException

    if len(token) < 32:
        raise ValueError("set PM_TOKEN to a random secret")
    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    funcs = tools(e)

    @api.post("/tools/{name}")
    async def call(name: str, args: dict, authorization: str = Header("")):
        if not secrets.compare_digest(authorization, "Bearer " + token):
            raise HTTPException(401)
        try:
            result = funcs[name](**args)
            return await result if inspect.isawaitable(result) else result
        except Exception:
            raise HTTPException(400, "request failed") from None

    return api
