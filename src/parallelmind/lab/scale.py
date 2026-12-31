"""Random-order range trials. Latency reservoir is capped independently of N."""

import asyncio
import json
import random
import tempfile
import time
from pathlib import Path

import psutil

from ..kernel import Kernel, compute


async def trial(n, w, path):
    proc = psutil.Process()
    baseline = peak = proc.memory_info().rss
    samples = []
    rng = random.Random(1)
    active = high = count = 0
    overlap = 0
    last = time.perf_counter()

    def mark(change, now):
        nonlocal active, last, overlap, high
        if active > 1:
            overlap += now - last
        last = now
        active += change
        high = max(high, active)

    async def one(r, i):
        nonlocal count
        t = time.perf_counter()
        mark(1, t)
        value = await compute(r, i)
        end = time.perf_counter()
        mark(-1, end)
        count += 1
        if count <= 2048:
            samples.append(end - t)
        else:
            index = rng.randrange(count)
            if index < 2048:
                samples[index] = end - t
        return value

    async def runner(r, start, size, width):
        total = 0
        for i in range(start, start + size, width):
            total += sum(
                await asyncio.gather(
                    *(one(r, j) for j in range(i, min(start + size, i + width)))
                )
            )
        return total

    k = Kernel(path, w, runner=runner)
    t = time.perf_counter()
    cpu = time.process_time()
    key = k.submit(
        dict(objective="sum", iterate=dict(count=n), limits=dict(workers=w, batch=512))
    )
    while k.completed < n:
        await k.tick()
        peak = max(peak, proc.memory_info().rss)
        if k.status(key)["state"] in ("expired", "failed"):
            raise RuntimeError()
    dt = time.perf_counter() - t
    cpu = (time.process_time() - cpu) * 100 / dt
    assert k.status(key)["sum"] == n * (n - 1) // 2 and count == n
    k.db.close()
    samples.sort()
    return dict(
        n=n,
        width=w,
        seconds=dt,
        p50=samples[len(samples) // 2],
        p95=samples[int(0.95 * len(samples))],
        p99=samples[int(0.99 * len(samples))],
        rss=peak,
        growth=peak - baseline,
        cpu=cpu,
        success=count,
        errors=0,
        per_sec=n / dt,
        overlap_s=overlap,
        active_peak=high,
        queue_rows=1,
        backlog_peak=n,
        admission_s=k.admission_s,
    )


async def sweep(sizes, repeats=3, emit=None):
    rng = random.Random(403)
    results = []
    with tempfile.TemporaryDirectory() as d:
        for rep in range(repeats):
            configs = [
                (n, w) for n in sizes for w in [1, 2, 4, 8, 16, 32, 64, 128, 256]
            ]
            rng.shuffle(configs)
            rows = [await trial(n, w, Path(d) / f"{rep}-{n}-{w}") for n, w in configs]
            for row in rows:
                serial = next(
                    x["seconds"] for x in rows if x["n"] == row["n"] and x["width"] == 1
                )
                row.update(
                    trial=rep,
                    speedup=serial / row["seconds"],
                    efficiency=serial / row["seconds"] / row["width"],
                )
                if emit:
                    emit(json.dumps(row), flush=True)
                results.append(row)
    return results


if __name__ == "__main__":
    asyncio.run(sweep([10, 100, 1000, 10000, 100000], emit=print))
