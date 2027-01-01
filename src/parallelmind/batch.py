"""Bounded, deterministic nested record traversal and per-session result references."""

import asyncio
import heapq
import math
import secrets
import time
from collections import OrderedDict
from typing import Literal

from pydantic import Field, model_validator

from .compiler import Strict
from .operators import Op, fused
from .reasoning import pack


class Batch(Strict):
    version: Literal[6] = 6
    records: list[dict] = Field(default_factory=list, max_length=20000)
    count: int = Field(0, ge=0, le=1000000)
    expand: list[str] = Field(default_factory=list, max_length=6)
    steps: list[Op] = Field(default_factory=list, max_length=16)
    rank: str | None = None
    fields: list[str] = Field(default_factory=list, max_length=32)
    top: int = Field(20, ge=1, le=500)
    budget_bytes: int = Field(4096, ge=512, le=32000)

    @model_validator(mode="after")
    def validate_ops(self):
        if bool(self.records) == bool(self.count) or self.expand and self.count:
            raise ValueError("choose records or count")
        if len(pack(self.records).encode()) > 4000000:
            raise ValueError("use smaller input batches")
        if len(pack([s.model_dump() for s in self.steps]).encode()) > 32000:
            raise ValueError("step configuration too large")
        if any(
            s.op not in ("map", "transform", "validate", "extract", "filter")
            or s.method in ("html", "fuzzy")
            for s in self.steps
        ):
            raise ValueError("use bounded row operators")
        return self


def flatten(rows, path):
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("object required")
        if not path:
            yield row
        else:
            kids = row[path[0]]
            if not isinstance(kids, list):
                raise ValueError("nested array required")
            parent = {k: v for k, v in row.items() if k != path[0]}
            for child in flatten(kids, path[1:]):
                yield {**parent, **child}


async def compute_batch(spec, progress=None):
    batch = Batch.model_validate(spec)
    start = time.perf_counter()
    data = (
        flatten(batch.records, batch.expand)
        if batch.records
        else (dict(value=i) for i in range(batch.count))
    )
    heap = []
    matched = seen = 0
    first = None
    for seen, record in enumerate(data, 1):
        if seen > 1000000:
            raise ValueError("expansion limit")
        if seen % 512 == 0:
            await asyncio.sleep(0)
            if progress:
                await progress(dict(seen=seen, matched=matched))
        row = next(fused([record], batch.steps), None)
        if row is None:
            continue
        matched += 1
        if first is None:
            first = time.perf_counter() - start
        rank = row[batch.rank] if batch.rank else 0
        if type(rank) not in (float, int) or not math.isfinite(rank):
            raise ValueError("numeric rank required")
        if len(heap) == batch.top and rank <= heap[0][0]:
            continue
        if batch.fields:
            row = {k: row[k] for k in batch.fields}
        if len(pack(row).encode()) > 4096:
            raise ValueError("project fewer fields")
        item = (rank, -seen, row)
        if len(heap) < batch.top:
            heapq.heappush(heap, item)
        else:
            heapq.heapreplace(heap, item)
    return dict(
        rows=[r for _, _, r in sorted(heap, reverse=True)],
        seen=seen,
        matched=matched,
        first_s=first,
        seconds=time.perf_counter() - start,
    )


def page(result, reference, offset=0, budget=4096):
    if not 512 <= budget <= 32000 or not 0 <= offset <= len(result["rows"]):
        raise ValueError("invalid budget or offset")
    out = dict(
        reference=reference,
        seen=result["seen"],
        matched=result["matched"],
        retained=len(result["rows"]),
        rows=[],
        next=None,
        provider_tokens=None,
    )
    for i, row in enumerate(result["rows"][offset:], offset):
        if (
            len(out["rows"]) >= 50
            or len(pack(dict(out, rows=out["rows"] + [row], next=i + 1)).encode())
            > budget
        ):
            if not out["rows"]:
                raise ValueError("increase page budget or narrow fields")
            out["next"] = i
            break
        out["rows"].append(row)
    return out


class Pages:
    def __init__(self, ttl=300):
        self.saved = OrderedDict()
        self.ttl = ttl
        self.slots = asyncio.Semaphore(2)

    def expire(self):
        while self.saved and next(iter(self.saved.values()))[0] <= time.monotonic():
            self.saved.popitem(last=False)

    async def batch(self, mission: dict):
        async with self.slots:
            b = Batch.model_validate(mission)
            async with asyncio.timeout(30):
                data = await compute_batch(b)
            ref = secrets.token_urlsafe(18)
            out = page(data, ref, budget=b.budget_bytes)
            self.expire()
            if len(self.saved) >= 8:
                self.saved.popitem(last=False)
            self.saved[ref] = time.monotonic() + self.ttl, data
            return out

    def more(self, reference: str, offset: int = 0, budget: int = 4096):
        self.expire()
        return page(self.saved[reference][1], reference, offset, budget)

    def cache(self, delete: str = ""):
        self.expire()
        removed = bool(self.saved.pop(delete, None))
        return dict(entries=len(self.saved), removed=removed, ttl=self.ttl)
