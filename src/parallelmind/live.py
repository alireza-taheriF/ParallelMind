import json
import time

import psutil

from .kernel import Kernel


async def compare():
    for name, slots in [("fifo", 1), ("aimd", 16)]:
        k = Kernel(":memory:", slots, policy=name)
        keys = [
            k.submit(
                dict(
                    objective="demo",
                    iterate=dict(count=144, wait_ms=6),
                    limits=dict(batch=8),
                )
            )
            for _ in range(2)
        ]
        start = last = time.monotonic()
        while True:
            await k.tick()
            rows = [k.status(i) for i in keys]
            now = time.monotonic()
            done = all(x["state"] != "queued" for x in rows)
            if done or now - last > 0.12:
                print(
                    json.dumps(
                        dict(
                            policy=name,
                            seconds=now - start,
                            **k.snapshot(),
                            queued=sum(r["remaining"] - r["running"] for r in rows),
                            allocation=[r["running"] for r in rows],
                            partial=[r["sum"] for r in rows],
                            failed=sum(r["state"] == "failed" for r in rows),
                            cpu=psutil.cpu_percent(),
                            rss=psutil.Process().memory_info().rss,
                            estimated_tokens=0,
                            measured_tokens=None,
                            avoided=0,
                        )
                    ),
                    flush=True,
                )
                last = now
            if done:
                break
        assert all(r["sum"] == sum(range(144)) for r in rows)
        k.db.close()
