"""One-call workflows over host-named sources, with bounded and ordered output."""

import asyncio
import heapq
import json
import time
import uuid
from collections import Counter
from contextlib import aclosing
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .core import Task
from .network import Blocked
from .operators import Op, compile_steps, fused, process
from .profile import Profile, atomic
from .stream import dag


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Source(Strict):
    name: str = Field(min_length=1, max_length=80)
    items: list[dict] | None = Field(None, max_length=20000)
    path: list[str] = []
    metadata: dict = {}
    snapshot: bool = False


class Budget(Strict):
    workers: int = Field(8, ge=1, le=64)
    queue: int = Field(32, ge=1, le=256)
    seconds: float = Field(60, gt=0, le=600)
    review: int = Field(0, ge=0, le=50)
    tokens: int = Field(0, ge=0, le=16000)


class Workflow(Strict):
    objectives: list[str] = Field(default_factory=list, max_length=8)
    sources: list[Source] = Field(min_length=1, max_length=128)
    operators: list[Op] = Field(default_factory=list, max_length=40)
    constraints: dict = {}
    source_constraints: dict = {}
    budget: Budget = Budget()
    ranking: dict[str, float] = {}
    output_schema: dict[
        str, Literal["str", "int", "bool", "float", "list", "dict"]
    ] = {}
    top_k: int = Field(20, ge=1, le=100)
    stop_after: int | None = Field(None, ge=1, le=20000)

    @model_validator(mode="after")
    def validate_ops(self):
        if len(set(s.name for s in self.sources)) != len(self.sources):
            raise ValueError("duplicate source")
        if sum(len(s.items or []) for s in self.sources) > 100000:
            raise ValueError("inline row limit")
        if self.stop_after and (
            self.ranking
            or any(
                o.op
                not in (
                    "fetch",
                    "retry",
                    "filter",
                    "map",
                    "validate",
                    "transform",
                    "extract",
                )
                for o in self.operators
            )
        ):
            raise ValueError("early stop cannot guarantee global ranking")
        steps = [s.op for s in self.operators]
        if any(s in ("fetch", "retry") for s in steps):
            if (
                steps[:1] != ["fetch"]
                or any(s in ("fetch", "retry") for s in steps[2:])
                or steps[1:2] == ["fetch"]
            ):
                raise ValueError("use fetch and optional retry as source prefix")
        return self


def explain(w):
    steps = [s for s in w.operators if s.op not in ("fetch", "retry")]
    groups = compile_steps(steps)
    return dict(
        skipped_sources=[
            i
            for i, s in enumerate(w.sources)
            if any(
                k in s.metadata and s.metadata[k] != v
                for k, v in w.source_constraints.items()
            )
        ],
        source_concurrency=min(w.budget.workers, len(w.sources)),
        operators=[[s.op for s in g] if isinstance(g, list) else g.op for g in groups],
        early_constraints=list(w.constraints),
        ranking="bounded heap" if w.ranking else "source order",
        stop_after=w.stop_after,
        semantic_batch=w.budget.review,
        barriers=[
            s.op
            for s in steps
            if s.op
            in ("group_by", "reduce", "aggregate", "sort", "checkpoint", "top_k")
        ],
    )


async def read_source(e, s, p, lane, retries=0):
    if s.items is not None:
        return s.items
    if s.name not in e.urls:
        raise PermissionError("unknown source")
    for attempt in range(retries + 1):
        start = time.perf_counter()
        try:
            async with e.budgets.reserve("fetch"):
                body, hit = await e.network.get(e.urls[s.name], s.snapshot)
            p.bytes += 0 if hit else len(body)
            p.count["conditional_hits"] += int(hit)
            break
        except httpx.HTTPError:
            if attempt == retries:
                raise
            p.count["retries"] += 1
        finally:
            p.emit("network", start, lane=lane, kind="work")
        await asyncio.sleep(0.2 * 2**attempt)
    with p.span("parsing", lane):
        rows = json.loads(body)
        for key in s.path:
            rows = rows[key]
        if not isinstance(rows, list) or len(rows) > 50000:
            raise ValueError("invalid records")
        return rows


def safe_error(exc):
    if isinstance(exc, Blocked):
        return str(exc)
    if isinstance(exc, httpx.HTTPStatusError):
        return "http_" + str(exc.response.status_code)
    return type(exc).__name__


async def run_mission(
    e, mission, progress=None, trace=None, *, input_schema=None, allow_artifacts=True
):
    p = Profile()
    with p.span("planning"):
        w = Workflow.model_validate(mission)
        plan = explain(w)
        if any(s.items is None and s.name not in e.urls for s in w.sources):
            raise PermissionError("unknown source")
        ops = [o for o in w.operators if o.op not in ("fetch", "retry")]
        retries = next((o.retries for o in w.operators if o.op == "retry"), 0)
        prefix = []
        while ops and ops[0].op in (
            "filter",
            "map",
            "extract",
            "transform",
            "validate",
        ):
            prefix.append(ops.pop(0))
    errors = []
    counts = Counter()
    sem = asyncio.Semaphore(w.budget.workers)
    staged = {}

    async def produce(i, s):
        if i in plan["skipped_sources"]:
            counts["sources_skipped"] += 1
            return
        try:
            async with sem:
                rows = await read_source(e, s, p, i + 1, retries)
            counts["sources_ok"] += 1
            for j, row in enumerate(rows):
                counts["retrieved"] += 1
                if not isinstance(row, dict) or any(
                    k not in row or type(row[k]).__name__ != v
                    for k, v in (input_schema or {}).items()
                ):
                    counts["invalid"] += 1
                    continue
                yield (i, j, row)
        except (
            httpx.HTTPError,
            KeyError,
            TypeError,
            ValueError,
            PermissionError,
        ) as exc:
            errors.append(dict(source=i, error=safe_error(exc)))

    async def prepare(entry):
        i, j, row = entry
        with p.span("filtering", i + 1):
            if any(k not in row or row[k] != v for k, v in w.constraints.items()):
                return None
            try:
                v = next(fused([row], prefix), None)
            except (KeyError, ValueError, TypeError):
                counts["invalid"] += 1
                return None
            if v is not None:
                return i, j, v

    async def body():
        sources = {str(i): produce(i, s) for i, s in enumerate(w.sources)}
        kept = []
        heap = []

        def score(r):
            return sum(float(r.get(k, 0)) * v for k, v in w.ranking.items())

        iterator = dag(
            sources,
            {"prepared": (list(sources), prepare)},
            capacity=w.budget.queue,
            width=w.budget.workers,
        )
        async with aclosing(iterator):
            async for _, (i, j, row) in iterator:
                counts["qualified"] += 1
                if progress:
                    await progress(
                        {"source": i, "index": j, "qualified": counts["qualified"]}
                    )
                p.useful()
                if w.ranking and not ops:
                    with p.span("ranking"):
                        item = (score(row), -i, -j, row)
                        if len(heap) < w.top_k:
                            heapq.heappush(heap, item)
                        else:
                            heapq.heappushpop(heap, item)
                else:
                    if len(kept) >= 100000:
                        raise ValueError("materialization limit")
                    kept.append((i, j, row))
                if w.stop_after and counts["qualified"] >= w.stop_after:
                    break
        if w.ranking and not ops:
            return [x[-1] for x in sorted(heap, reverse=True)]
        with p.span("operators"):
            rows = process((x[-1] for x in sorted(kept)), ops, staged)
            if w.ranking:
                return heapq.nlargest(w.top_k, rows, key=score)
            from itertools import islice

            return list(islice(rows, w.top_k))

    async with asyncio.timeout(w.budget.seconds):
        if any(s.items is None for s in w.sources):
            async with e.network.session():
                rows = await body()
        else:
            rows = await body()
        uncertain = [i for i, r in enumerate(rows) if r.get("uncertain") is True]
        with p.span("validation"):
            if w.output_schema:
                for row in rows:
                    if any(
                        k not in row or type(row[k]).__name__ != v
                        for k, v in w.output_schema.items()
                    ):
                        raise ValueError("output schema mismatch")
                rows = [{k: r[k] for k in w.output_schema} for r in rows]
        review = None
        if e.reason and uncertain and w.budget.review and w.budget.tokens:
            batch = [
                {"index": i, "record": rows[i]} for i in uncertain[: w.budget.review]
            ]
            if len(json.dumps(batch)) <= 8000:
                async with e.budgets.reserve("semantic"):
                    with p.span("model_callback"):
                        review = await e.dispatch(
                            Task(
                                id="review",
                                type="semantic",
                                input={"budget": w.budget.tokens, "items": batch},
                            ),
                            {},
                        )
                counts["sent_for_review"] = len(batch)
        counts["records_not_sent"] = max(
            0, counts["retrieved"] - counts["sent_for_review"]
        )
        p.count.update(successful=counts["sources_ok"], failed=len(errors))
        counts["returned"] = len(rows)
        with p.span("serialization"):
            payload = json.dumps(rows, allow_nan=False).encode()
            refs = []
            if len(payload) > 16000:
                if e.artifacts and allow_artifacts:
                    key = uuid.uuid4().hex + ".json"
                    atomic(e.artifacts / key, payload)
                    refs.append(key)
                else:
                    raise ValueError("tighten projection or enable artifact directory")
                rows = []
    if trace:
        p.write(trace)
    return dict(
        results=rows,
        artifacts=refs,
        unresolved=uncertain,
        review=review,
        failures=errors,
        summary=dict(counts),
        plan=plan,
        profile=p.report(w.budget.workers),
    )
