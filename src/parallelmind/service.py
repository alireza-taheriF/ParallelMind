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
    from .batch import Pages
    from .compiler import describe, execute_program
    from .kernel import Kernel
    from .policy import sample

    pages = Pages()
    jobs = {}
    if not hasattr(engine, "kernel"):
        engine.kernel = Kernel(":memory:")
    k = engine.kernel

    def workers():
        return dict(
            **k.snapshot(),
            processes=engine.pool.health() if hasattr(engine, "pool") else [],
        )

    def health():
        active = getattr(engine, "coordinator", None)
        return dict(
            protocol=4,
            ok=k.db.execute("select 1").fetchone()[0] == 1
            and (active is None or not active.done()),
            mode="LOCAL_RUNTIME"
            if hasattr(engine, "stop_local")
            else "CONNECTED_RUNTIME",
            capabilities=["graph", "workflow", "iterate"],
        )

    def memory():
        return dict(
            costs=[dict(row) for row in k.db.execute("select * from costs")],
            states=dict(
                k.db.execute("select status,count(*) from queue group by status")
            ),
        )

    def compile_spec(mission: dict):
        return describe(mission, engine)

    def profile(mission_id: str):
        if mission_id in jobs:
            return status(jobs[mission_id][0])
        return dict(k.status(mission_id), service_admission_s=k.admission_s)

    def stop():
        engine.stop_local()
        return {"stopping": True}

    mission_slots = asyncio.Semaphore(4)

    async def run_mission(mission: dict):
        """Run a complete bounded source/transform/rank workflow and return compact results."""
        async with mission_slots:
            return await invoke(mission)

    async def invoke(mission):
        from .workflow import run_mission

        if mission.get("version") == 6:
            return await pages.batch(mission)
        if "version" in mission and "iterate" in mission:
            plan = describe(mission, engine)
            info = await submit(mission)
            result = await k.wait(info["id"])
            if result["state"] != "finished" and mission.get("failure") == "strict":
                raise ValueError("unfinished range")
            return dict(result, compiled=plan)
        if "version" in mission:
            out = await execute_program(engine, mission)
            if len(json.dumps(out)) > 32000:
                return dict(
                    compiled=out["compiled"],
                    error="output too large, narrow projection or submit graph for pagination",
                )
            return out
        if "workflow" in mission:
            if mission["workflow"] not in engine.workflows:
                raise PermissionError("workflow disabled")
            return await engine.workflows[mission["workflow"]](mission)
        return await run_mission(engine, mission)

    def capabilities():
        from .workflow import Workflow

        return dict(
            protocol=4,
            backends=["graph", "workflow", "iterate", "batch"],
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

    async def submit(mission: dict, mission_id: str = "", continuous: bool = False):
        if "iterate" in mission:
            if mission_id:
                raise ValueError("range extension unsupported")
            if continuous and not hasattr(engine, "stop_local"):
                raise PermissionError("requires local service")
            key = k.submit(mission, continuous=continuous)
            if not hasattr(engine, "coordinator") or engine.coordinator.done():
                engine.coordinator = asyncio.create_task(k.serve())
            return k.status(key)
        if "version" in mission:
            raise ValueError("use run_mission for v4 graph and workflow")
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
        if info["id"] not in jobs:
            return info
        r, f = jobs[info["id"]]
        await asyncio.wait([f], timeout=1)
        return page(r)

    def inspect_job(mission_id: str):
        if mission_id not in jobs:
            return k.status(mission_id)
        return status(jobs[mission_id][0])

    def results(
        mission_id: str,
        offset: int = 0,
        limit: int = 10,
        reference: str = "",
        start: int = 0,
    ):
        if mission_id not in jobs:
            return k.status(mission_id)
        r = jobs[mission_id][0]
        if reference:
            return {"chunk": json.dumps(r.results[reference])[start : start + 4096]}
        return page(r, offset, limit)

    def control(action):
        async def change(mission_id: str):
            if mission_id not in jobs:
                return k.control(mission_id, action)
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
        **(
            {"jobs": engine.opportunity_search}
            if hasattr(engine, "opportunity_search")
            else {}
        ),
        batch=pages.batch,
        more=pages.more,
        cache=pages.cache,
        research=run_mission,
        capabilities=capabilities,
        run_mission=run_mission,
        plan=plan,
        submit=submit,
        execute=execute,
        status=inspect_job,
        results=results,
        resources=sample,
        health=health,
        workers=workers,
        memory=memory,
        profile=profile,
        compile=compile_spec,
        explain=compile_spec,
        **({"stop": stop} if hasattr(engine, "stop_local") else {}),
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
