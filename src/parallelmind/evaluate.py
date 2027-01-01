"""Controlled timer trials. Historical code is loaded only from verified local Git objects."""

import asyncio
import heapq
import importlib
import json
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil

from . import Engine, Mission, Task
from .stream import pipeline


def historical():
    tree = "5cb934d3670248f97232463fac7107f49e2069e3"

    def git(*args):
        return subprocess.check_output(["git", *args])

    result = {}
    for mode, rev in [
        ("v01", "4ec0d45d6a5ae9f69129390e98ab496c7be5a75c"),
        ("v02", "d70ee8ab2ecca3079f263ff18fb0dda6469d6310"),
    ]:
        if git("rev-parse", rev + ":src").decode().strip() != tree:
            raise ValueError("historical source unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            name = "_pm_" + mode
            root = Path(tmp) / name
            root.mkdir()
            for f in ("__init__", "runtime", "core"):
                (root / (f + ".py")).write_bytes(
                    git("show", tree + ":parallelmind/" + f + ".py")
                )
            sys.path.insert(0, tmp)
            try:
                result[mode] = importlib.import_module(name)
            finally:
                sys.path.pop(0)
    return result


async def trial(n, mode, width, old):
    proc = psutil.Process()
    rss = proc.memory_info().rss

    async def sample():
        nonlocal rss
        while True:
            rss = max(rss, proc.memory_info().rss)
            await asyncio.sleep(0.01)

    monitor = asyncio.create_task(sample())
    cpu = time.process_time()
    start = time.perf_counter()
    lat = []
    overhead = None
    hits = 0
    try:
        if mode in ("stream", "optimized"):

            async def source():
                for i in range(n):
                    yield i

            async def wait(i):
                await asyncio.sleep(0.001)
                lat.append(time.perf_counter() - start)
                return i

            async def validate(i):
                if type(i) != int:
                    raise ValueError()
                return i

            ops = [wait, validate] if mode == "stream" else [wait]
            out = []
            async for i in pipeline(source(), *ops, width=width, capacity=width * 2):
                if type(i) != int:
                    raise ValueError()
                out.append(i)
        else:
            api = old.get(mode)
            E, M, T = (
                (api.Engine, api.Mission, api.Task) if api else (Engine, Mission, Task)
            )
            engine = E()
            kw = {} if api else {"strategy": "fixed" if mode == "serial" else mode}
            tasks = [
                T(
                    id=str(i),
                    input={"seconds": 0.001, "value": i},
                    output={"value": "int"},
                )
                for i in range(n)
            ]
            m = M(tasks=tasks, workers=width, **kw)
            job = engine.create(m)
            before = time.perf_counter() - start
            epoch = time.monotonic()
            results = await job.run()
            lat = [t - epoch + before for _, t in job.events]
            out = [r["data"]["value"] for r in results.values()]
            if not api:
                overhead = job.metrics["stage_seconds"].get("scheduler")
            hits = job.hits
            engine.mem.db.close()
        ranking = heapq.nlargest(20, out)
        elapsed = time.perf_counter() - start
        cpu = (time.process_time() - cpu) / elapsed * 100
        rss = max(rss, proc.memory_info().rss)
        if sorted(out) != list(range(n)) or ranking != list(range(n))[::-1][:20]:
            raise ValueError("comparison rejected")
        return dict(
            mode=mode,
            n=n,
            width=width,
            seconds=elapsed,
            p95=sorted(lat)[int(0.95 * n)],
            first=min(lat),
            per_sec=n / elapsed,
            rss=rss,
            cpu=cpu,
            error_rate=0,
            correct=True,
            ranking_agreement=1,
            recall=1,
            cache_hits=hits,
            admission_s=overhead,
            tool_calls=0,
            model_calls=0,
        )
    finally:
        monitor.cancel()
        await asyncio.gather(monitor, return_exceptions=True)


async def compare(sizes, versions=True, repeats=3, emit=None):
    old = historical() if versions else {}
    rng = random.Random(303)
    trials = []
    for n in sizes:
        for repeat in range(repeats):
            modes = [
                "serial",
                *old,
                "fixed",
                "aimd",
                "latency",
                "throughput",
                "resource",
                "hybrid",
                "stream",
                "optimized",
            ]
            rng.shuffle(modes)
            rows = [
                await trial(n, mode, 1 if mode == "serial" else 16, old)
                for mode in modes
            ]
            baseline = next(r["seconds"] for r in rows if r["mode"] == "serial")
            for r in rows:
                r.update(
                    trial=repeat,
                    speedup=baseline / r["seconds"],
                    efficiency=baseline / r["seconds"] / r["width"],
                )
                trials.append(r)
                if emit:
                    emit(json.dumps(r), flush=True)
    return trials


if __name__ == "__main__":
    asyncio.run(compare([10, 25, 50, 100, 500, 1000, 10000], emit=print))
