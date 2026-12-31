"""Typed v4 envelope. Lower to the existing graph and streaming engines or a lazy range."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .core import Mission, graph
from .scheduling import distances
from .workflow import Workflow, explain


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Limits(Strict):
    workers: int = Field(16, ge=1, le=256)
    batch: int = Field(128, ge=1, le=4096)
    tokens: int = Field(0, ge=0)
    stage_tokens: dict[str, int] = Field(default_factory=dict)
    seconds: float = Field(60, gt=0, le=86400)


class Range(Strict):
    count: int = Field(ge=1, le=2**62)
    start: int = Field(0, ge=0, le=2**62)
    operation: Literal["identity", "square", "even"] = "identity"
    wait_ms: float = Field(0, ge=0, le=1000)
    priority: int = Field(0, ge=-10, le=10)
    refresh_seconds: int | None = Field(None, ge=60)
    expires: float | None = None


class Program(Strict):
    version: Literal[4] = 4
    objective: str = Field(min_length=1, max_length=500)
    graph: Mission | None = None
    workflow: Workflow | None = None
    iterate: Range | None = None
    limits: Limits = Limits()
    permissions: Literal["read"] = "read"
    input_schema: dict[str, Literal["str", "int", "float", "bool", "dict", "list"]] = {}
    outputs: list[str] = []
    min_results: int = Field(0, ge=0)
    failure: Literal["partial", "strict"] = "partial"
    deadline: float | None = None
    artifact: Literal["inline", "allow"] = "inline"

    @model_validator(mode="after")
    def validate_program(self):
        if sum(x is not None for x in (self.graph, self.workflow, self.iterate)) != 1:
            raise ValueError("select exactly one backend")
        if self.input_schema and not self.workflow:
            raise ValueError("input_schema requires workflow")
        if self.outputs and not self.graph:
            raise ValueError("outputs require graph")
        if self.iterate and self.iterate.refresh_seconds and not self.iterate.expires:
            raise ValueError("recurring ranges need expiration")
        if any(v < 0 for v in self.limits.stage_tokens.values()):
            raise ValueError("negative token budget")
        return self


def parse(spec):
    if isinstance(spec, Program):
        return spec.model_copy(deep=True)
    if "version" in spec:
        return Program.model_validate(spec).model_copy(deep=True)
    if "tasks" in spec:
        return Program(
            objective="legacy graph",
            graph=spec,
            limits=Limits(workers=spec.get("workers", 16)),
        )
    if "sources" in spec:
        return Program(objective="legacy workflow", workflow=spec)
    return Program.model_validate(spec).model_copy(deep=True)


def compile_program(spec):
    p = parse(spec)
    plan = {
        "version": 4,
        "workers": p.limits.workers,
        "batch": p.limits.batch,
        "optimizations": [],
    }
    if p.iterate:
        plan.update(
            backend="range",
            logical=p.iterate.count,
            resident_bound=min(p.iterate.count, p.limits.batch),
            batches=(p.iterate.count + p.limits.batch - 1) // p.limits.batch,
        )
        plan["optimizations"].append("Lazy range with a durable reduction cursor")
    elif p.graph:
        g = p.graph
        tasks = graph(g)
        if any(t.effect != "read" or t.permissions for t in g.tasks):
            raise PermissionError("v4 accepts authorized reads only")
        if p.outputs:
            keep = set()
            stack = list(p.outputs)
            while stack:
                i = stack.pop()
                if i not in tasks:
                    raise ValueError("unknown output")
                if i not in keep:
                    keep.add(i)
                    stack.extend(tasks[i].deps)
            if g.stop_after < len(tasks) and len(keep) != len(tasks):
                raise ValueError("cannot prune before count stop")
            plan["eliminated"] = len(tasks) - len(keep)
            g.tasks = [t for t in g.tasks if t.id in keep]
            tasks = graph(g)
        if sum(
            int(t.input["budget"]) * (t.retries + 1)
            for t in g.tasks
            if t.type == "semantic"
        ) > min(
            p.limits.tokens, p.limits.stage_tokens.get("semantic", p.limits.tokens)
        ):
            raise ValueError("insufficient semantic budget")
        g.workers = min(g.workers, p.limits.workers)
        plan.update(
            backend="graph",
            logical=len(tasks),
            workers=g.workers,
            critical_cost=max(distances(tasks, {}).values()),
            reserved_mb=g.memory_mb,
        )
        plan["optimizations"].append(
            "Only declared outputs and their dependencies are required"
        )
    else:
        w = p.workflow
        w.budget.workers = min(w.budget.workers, p.limits.workers)
        w.budget.tokens = min(
            w.budget.tokens,
            p.limits.tokens,
            p.limits.stage_tokens.get("review", p.limits.tokens),
        )
        # Drop fields early only for direct ranking without transformations.
        if w.output_schema and not w.operators:
            keys = (
                set(w.output_schema)
                | set(w.ranking)
                | set(w.constraints)
                | set(p.input_schema)
                | {"uncertain"}
            )
            for s in w.sources:
                if s.items is not None:
                    s.items = [
                        {k: v for k, v in row.items() if k in keys} for row in s.items
                    ]
            plan["optimizations"].append(
                "Project inline records before ranking, retaining constraints and uncertainty"
            )
        plan.update(backend="workflow", workers=w.budget.workers, **explain(w))
    return p, plan


def describe(spec, engine):
    p, plan = compile_program(spec)
    if p.graph:
        detail = engine.plan(p.graph)
        plan.update(
            reused=len(detail["reuse"]),
            roots=len(detail["roots"]),
            critical_cost=max(detail["critical_cost"].values()),
        )
    return plan


async def execute_program(engine, spec, trace=None):
    import asyncio
    import time

    from .kernel import Kernel
    from .workflow import run_mission

    start = time.perf_counter()
    p, plan = compile_program(spec)
    seconds = p.limits.seconds
    if p.deadline is not None:
        seconds = min(seconds, p.deadline - time.time())
    if seconds <= 0:
        raise TimeoutError("deadline elapsed")
    async with asyncio.timeout(seconds):
        if p.graph:
            r = engine.create(p.graph)
            items = await r.run()
            if trace:
                r.profile.write(trace)
            chosen = {k: v for k, v in items.items() if not p.outputs or k in p.outputs}
            count = sum("data" in v for v in chosen.values())
            failed = any("error" in v for v in items.values()) or bool(
                set(p.outputs) - items.keys()
            )
            out = dict(results=chosen, profile=r.metrics)
        elif p.workflow:
            out = await run_mission(
                engine,
                p.workflow,
                trace=trace,
                input_schema=p.input_schema,
                allow_artifacts=p.artifact == "allow",
            )
            count = out["summary"]["returned"]
            failed = out["failures"] or out["summary"].get("invalid")
        else:
            from .profile import Profile

            prof = Profile()
            k = Kernel(":memory:", min(32, p.limits.workers))
            try:
                key = k.submit(p)
                with prof.span("range"):
                    while k.status(key)["state"] == "queued":
                        await k.tick()
                out = k.status(key)
                count = out["completed"]
                failed = out["state"] != "finished"
                if trace:
                    prof.write(trace)
            finally:
                k.stop.set()
                await k.serve()
                k.db.close()
        if count < p.min_results or (failed and p.failure == "strict"):
            raise ValueError("quality requirement failed")
        return dict(out, compiled=plan, elapsed_s=time.perf_counter() - start)
