import asyncio
import json
import platform
import statistics
import sys
import time

import psutil

from . import Engine, Mission, Task


async def trial(n, mode, e):
    m = Mission(
        tasks=[
            Task(
                id=str(i), input={"seconds": 0.001, "value": i}, output={"value": "int"}
            )
            for i in range(n)
        ],
        workers=1 if mode == "serial" else 16,
        adaptive=mode not in ("serial", "fixed"),
        cache=mode in ("cold", "warm"),
    )
    r = e.create(m)
    proc = psutil.Process()
    peak = proc.memory_info().rss
    proc.cpu_percent()
    s = time.monotonic()
    f = asyncio.create_task(r.run())
    seen = 0
    out = {}
    first = None
    while True:
        await asyncio.wait([f], timeout=0.003)
        peak = max(peak, proc.memory_info().rss)
        if mode == "stream" or f.done():
            for i, _ in r.events[seen:]:
                out[i] = r.results[i]["data"]["value"]
                if first is None:
                    first = time.monotonic() - s
            seen = len(out)
        if f.done():
            break
    await f
    elapsed = time.monotonic() - s
    cpu = proc.cpu_percent()
    assert out == {str(i): i for i in range(n)}
    lat = sorted(t - s for i, t in r.events)
    return dict(
        n=n,
        mode=mode,
        seconds=elapsed,
        per_sec=n / elapsed,
        first=lat[0],
        first_consumed=first,
        median=statistics.median(lat),
        p95=lat[int(0.95 * n)],
        p99=lat[int(0.99 * n)],
        rss=peak,
        cpu=cpu,
        success=len(out) / n,
        error=0,
        recovery=None,
        duplicates=len(r.events) - len(out),
        calls=e.calls,
        tokens=e.spent,
        cost=e.cost,
        peak=r.peak,
        hits=r.hits,
    )


async def suite(n):
    e = Engine()
    rows = []
    for mode in ("serial", "fixed", "adaptive", "stream", "cold", "warm"):
        row = await trial(n, mode, e)
        row["speedup"] = (rows[0]["seconds"] / row["seconds"]) if rows else 1
        row["efficiency"] = (
            row["speedup"] / row["peak"] if mode in ("serial", "fixed") else None
        )
        rows.append(row)
    return rows


async def matrix():
    print(platform.platform(), file=sys.stderr)
    for n in (10, 100, 1000, 10000):
        for rep in range(3):
            for row in await suite(n):
                print(json.dumps(dict(row, trial=rep)), flush=True)


if __name__ == "__main__":
    asyncio.run(matrix())
