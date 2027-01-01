"""Isolated helper for Linux address-space constraints, worker failure and recovery."""

import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path

import psutil

from parallelmind import Engine, Kernel, execute_program
from parallelmind.workers import Pool


async def main():
    data = [dict(id=i, score=i, keep=i % 2 == 0) for i in range(10000)]
    result = await execute_program(
        Engine(),
        dict(
            objective="rank",
            workflow=dict(
                sources=[dict(name="local", items=data)],
                ranking=dict(score=1),
                constraints=dict(keep=True),
                output_schema=dict(id="int"),
            ),
        ),
    )
    assert [r["id"] for r in result["results"]] == list(range(9998, 9958, -2))
    print(
        json.dumps(dict(records=len(data), correct=True, seconds=result["elapsed_s"]))
    )
    del data
    for size in (0, 2):
        pool = Pool(size) if size else None
        try:
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "q.db"
                k = Kernel(path, slots=8, runner=pool.run if pool else None)
                keys = [
                    k.submit(
                        dict(
                            objective="test",
                            iterate=dict(count=800, wait_ms=1),
                            limits=dict(batch=80),
                        )
                    )
                    for _ in range(2)
                ]
                t = time.monotonic()
                if pool:
                    pending = asyncio.create_task(k.tick())
                    while not pool.health()[0]["busy"]:
                        await asyncio.sleep(0)
                    pool.workers[0][0].terminate()
                    await pending
                while k.completed < 160:
                    await k.tick()
                k.stop.set()
                await k.serve()
                watermark = sum(k.status(key)["completed"] for key in keys)
                k.db.close()
                k = Kernel(path, slots=8, runner=pool.run if pool else None)
                while k.snapshot()["missions"]:
                    await k.tick()
                assert all(k.status(key)["sum"] == sum(range(800)) for key in keys)
                print(
                    json.dumps(
                        dict(
                            processes=size,
                            committed_before_restart=watermark,
                            correct=True,
                            retries=pool.retries if pool else 0,
                            seconds=time.monotonic() - t,
                        )
                    )
                )
                k.db.close()
        finally:
            if pool:
                pool.close()
    if sys.platform == "linux":
        import resource

        proc = psutil.Process()
        current = proc.memory_info().vms
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        limit = current + 32 * 1024**2
        if soft != -1:
            limit = min(soft, limit)
        resource.setrlimit(resource.RLIMIT_AS, (limit, hard))
        k = Kernel(":memory:", slots=8)
        key = k.submit(
            dict(objective="test", iterate=dict(count=100000), limits=dict(batch=256))
        )
        peak = initial = proc.memory_info().rss
        while k.status(key)["state"] == "queued":
            await k.tick()
            peak = max(peak, proc.memory_info().rss)
        assert k.status(key)["sum"] == sum(range(100000))
        print(
            json.dumps(
                dict(
                    operations=100000,
                    address_headroom=limit - current,
                    sampled_rss=peak,
                    growth=peak - initial,
                    correct=True,
                )
            )
        )
        k.db.close()


if __name__ == "__main__":
    asyncio.run(main())
