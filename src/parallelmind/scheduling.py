"""Windowed controllers and engine-wide admission control."""

import asyncio
import graphlib
import statistics
import time
from collections import deque
from contextlib import AsyncExitStack, asynccontextmanager

import psutil


def distances(tasks, estimates):
    order = list(
        graphlib.TopologicalSorter({k: t.deps for k, t in tasks.items()}).static_order()
    )
    length = {}
    for k in reversed(order):
        t = tasks[k]
        length[k] = length.get(k, 0) + estimates.get(t.type, t.cost)
        for parent in t.deps:
            length[parent] = max(length.get(parent, 0), length[k])
    return length


class Controller:
    def __init__(self, mode, limit):
        self.mode = mode
        self.ceiling = limit
        self.size = limit if mode in ("fixed", "hybrid") else min(4, limit)
        self.window = deque(maxlen=256)
        self.last = time.monotonic()
        self.rate = 0
        self.count = 0
        self.low = None
        self.samples = []

    def observe(self, results, remaining, depth):
        if self.mode == "fixed":
            return self.size
        now = time.monotonic()
        limited = False
        for r in results:
            self.count += 1
            self.window.append((r.get("seconds", 0), "error" in r))
            limited |= r.get("error") == "Blocked"
        dt = now - self.last
        if dt < 0.05 and not limited:
            return self.size
        times = sorted(x[0] for x in self.window)
        p50 = statistics.median(times)
        p95 = times[int(0.95 * len(times))]
        errors = sum(x[1] for x in self.window) / len(times)
        rate = self.count / max(dt, 1e-6)
        self.low = min(self.low or p95, p95)
        slow = p95 > max(0.005, 2 * self.low, 2 * p50)
        stalled = self.rate and rate < self.rate * 0.75
        self.rate = rate if not self.rate else 0.7 * self.rate + 0.3 * rate
        self.last = now
        self.count = 0
        cpu = psutil.cpu_percent()
        ram = psutil.virtual_memory().available
        pressure = cpu >= 95 or ram < 1024**3
        backoff = {
            "aimd": False,
            "latency": slow,
            "throughput": stalled,
            "resource": pressure,
            "hybrid": pressure or (slow and stalled),
        }[self.mode]
        if limited or errors > 0.05 or backoff:
            self.size = max(1, self.size // 2)
        elif depth and remaining > self.size:
            self.size = min(
                self.ceiling,
                self.size + (1 if self.mode == "aimd" else max(1, self.size // 4)),
            )
        self.samples.append(
            dict(
                p50=p50,
                p95=p95,
                errors=errors,
                rate=rate,
                depth=depth,
                workers=self.size,
                cpu=cpu,
                ram=ram,
            )
        )
        return self.size


class Budgets:
    def __init__(self, operations=64, cpu=2, browser=4, model=2):
        if min(operations, cpu, browser, model) < 1:
            raise ValueError("invalid budget")
        self.all = asyncio.Semaphore(operations)
        self.channels = {
            k: asyncio.Semaphore(n)
            for k, n in [("cpu", cpu), ("form", browser), ("semantic", model)]
        }
        self.locks = {}

    @asynccontextmanager
    async def reserve(self, kind, locks=()):
        async with AsyncExitStack() as stack:
            for name in sorted(set(locks)):
                await stack.enter_async_context(
                    self.locks.setdefault(name, asyncio.Lock())
                )
            if kind in self.channels:
                await stack.enter_async_context(self.channels[kind])
            await stack.enter_async_context(self.all)
            yield
