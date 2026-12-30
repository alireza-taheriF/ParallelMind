import asyncio
import graphlib
import heapq
import random
import time
import uuid
from typing import Literal

import psutil
from pydantic import BaseModel, ConfigDict, Field


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str = Field(min_length=1, max_length=80)
    type: str = "delay"
    input: dict = {}
    deps: list[str] = []
    priority: int = Field(0, ge=-10, le=10)
    cost: float = Field(1, ge=0)
    ram: int = Field(1, ge=1)
    locks: list[str] = []
    timeout: float = Field(30, gt=0, le=600)
    retries: int = Field(0, ge=0, le=5)
    permissions: list[str] = []
    effect: Literal[
        "read",
        "local",
        "external",
        "destructive",
        "financial",
        "communication",
        "authentication",
    ] = "read"
    key: str | None = None
    output: dict[str, Literal["str", "int", "list", "dict", "bool", "float"]] = {}
    equals: dict = {}
    deadline: float | None = None


class Mission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tasks: list[Task] = Field(min_length=1, max_length=20000)
    workers: int = Field(16, ge=1, le=64)
    adaptive: bool = True
    memory_mb: int = Field(2048, ge=1, le=4096)
    stop_after: int = Field(20000, ge=1)
    cache: bool = False


def graph(m):
    d = {t.id: t for t in m.tasks}
    if len(d) != len(m.tasks) or any(
        t.ram > m.memory_mb or set(t.deps) - d.keys() for t in d.values()
    ):
        raise ValueError("invalid graph or budget")
    list(graphlib.TopologicalSorter({i: t.deps for i, t in d.items()}).static_order())
    return d


async def execute(t, parents):
    if t.type == "delay":
        await asyncio.sleep(max(0, min(60, float(t.input.get("seconds", 0.002)))))
        return {"value": t.input.get("value", t.id)}
    if t.type == "count":
        return {"count": len(parents)}
    raise PermissionError()


def validate(t, data):
    if not isinstance(data, dict):
        raise ValueError()
    if any(type(data[k]).__name__ != v for k, v in t.output.items()) or any(
        data[k] != v for k, v in t.equals.items()
    ):
        raise ValueError()


class Run:
    def __init__(self, m, handler=execute):
        self.m = m
        self.tasks = graph(m)
        self.handler = handler
        self.id = uuid.uuid4().hex
        self.results = {}
        self.events = []
        self.running = {}
        self.limit = min(4, m.workers) if m.adaptive else m.workers
        self.state = "queued"
        self.gate = asyncio.Event()
        self.gate.set()
        self.changed = True
        self.peak = 0

    def extend(self, tasks):
        if self.state not in ("queued", "running", "paused"):
            raise ValueError()
        m = Mission.model_validate(
            dict(self.m.model_dump(), tasks=self.m.tasks + tasks)
        )
        self.tasks = graph(m)
        self.m = m
        self.changed = True

    async def one(self, t):
        start = time.monotonic()
        for n in range(t.retries + 1):
            try:
                if t.effect != "read" or t.permissions:
                    raise PermissionError()
                async with asyncio.timeout(
                    min(
                        t.timeout, t.deadline - time.time() if t.deadline else t.timeout
                    )
                ):
                    if t.deadline and time.time() >= t.deadline:
                        raise TimeoutError()
                    data = await self.handler(
                        t, {k: self.results[k]["data"] for k in t.deps}
                    )
                    validate(t, data)
                result = {"data": data}
                break
            except Exception as e:
                result = {"error": type(e).__name__}
                if n == t.retries or isinstance(e, PermissionError):
                    break
                await asyncio.sleep(random.uniform(0.05, 0.1) * 2**n)
        return dict(result, seconds=time.monotonic() - start, retries=n)

    def finish(self, i, r):
        self.results[i] = r
        self.events.append((i, time.monotonic()))
        for k in self.children.get(i, []):
            self.left[k] -= 1
            if not self.left[k]:
                self.enqueue(k)

    def enqueue(self, i):
        t = self.tasks[i]
        heapq.heappush(
            self.ready,
            (
                round(time.monotonic(), 2) - t.priority * 0.1,
                -getattr(self, "estimates", {}).get(t.type, t.cost),
                i,
            ),
        )

    def rebuild(self):
        self.ready = []
        self.children = {}
        self.left = {}
        for k, t in self.tasks.items():
            if k in self.results or k in self.running:
                continue
            deps = set(t.deps) - self.results.keys()
            self.left[k] = len(deps)
            if not deps:
                self.enqueue(k)
            for j in deps:
                self.children.setdefault(j, []).append(k)
        self.changed = False

    async def run(self):
        if self.gate.is_set():
            self.state = "running"
        used = 0
        locks = set()
        sample = 0
        baseline = None
        last_count = 0
        last_time = time.monotonic()
        ok = sum("data" in v for v in self.results.values())
        try:
            while len(self.results) < len(self.tasks) and ok < self.m.stop_after:
                await self.gate.wait()
                tick = time.perf_counter()
                if self.changed:
                    self.rebuild()
                blocked = []
                while self.ready and len(self.running) < self.limit:
                    item = heapq.heappop(self.ready)
                    i = item[-1]
                    t = self.tasks[i]
                    if any("error" in self.results[j] for j in t.deps):
                        self.finish(i, {"error": "Dependency"})
                        continue
                    if locks.intersection(t.locks) or used + t.ram > self.m.memory_mb:
                        blocked.append(item)
                        continue
                    locks.update(t.locks)
                    used += t.ram
                    self.running[i] = asyncio.create_task(self.one(t))
                for item in blocked:
                    heapq.heappush(self.ready, item)
                self.peak = max(self.peak, len(self.running))
                if hasattr(self, "profile"):
                    self.profile.emit("scheduler", tick)
                if not self.running:
                    break
                done, _ = await asyncio.wait(
                    self.running.values(), return_when=asyncio.FIRST_COMPLETED
                )
                errors = 0
                for i, f in list(self.running.items()):
                    if f in done:
                        del self.running[i]
                        locks.difference_update(self.tasks[i].locks)
                        used -= self.tasks[i].ram
                        self.finish(i, f.result())
                        errors += "error" in f.result()
                ok += len(done) - errors
                if ok >= self.m.stop_after:
                    break
                if self.m.adaptive and time.monotonic() > sample:
                    now = time.monotonic()
                    rate = (len(self.results) - last_count) / max(
                        0.001, now - last_time
                    )
                    slowing = (
                        baseline is not None
                        and rate < baseline * 0.65
                        and bool(self.ready)
                    )
                    if sample:
                        baseline = (
                            rate if baseline is None else 0.7 * baseline + 0.3 * rate
                        )
                    last_count, last_time = len(self.results), now
                    pressure = (
                        slowing
                        or errors
                        or psutil.virtual_memory().available < 1024**3
                        or psutil.cpu_percent() > 90
                    )
                    self.limit = (
                        max(1, self.limit // 2)
                        if pressure
                        else min(self.limit + 2, self.m.workers)
                    )
                    sample = time.monotonic() + 0.05
            self.state = "finished"
            return self.results
        finally:
            if self.state != "finished":
                self.state = "interrupted"
            for f in self.running.values():
                f.cancel()
            await asyncio.gather(*self.running.values(), return_exceptions=True)
            self.running.clear()
