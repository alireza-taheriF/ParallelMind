"""Randomized trials of the same ten missions, no network."""

import asyncio
import json
import random
import time

import psutil

from parallelmind.kernel import Kernel
from parallelmind.lab.research import Constraints, replay


async def episode(policy, rep):
    proc = psutil.Process()
    k = Kernel(":memory:", slots=12, missions=4, policy=policy)
    start = time.monotonic()
    rss = proc.memory_info().rss
    keys = [
        k.submit(
            dict(
                objective="trial",
                iterate=dict(count=24 + 8 * i, wait_ms=i % 3 + 1, priority=i % 4),
                limits=dict(batch=12),
            )
        )
        for i in range(10)
    ]
    finish = {}
    while len(finish) < len(keys):
        await k.tick()
        rss = max(rss, proc.memory_info().rss)
        for i, key in enumerate(keys):
            status = k.status(key)
            if status["state"] != "queued":
                assert status["state"] == "finished" and status["sum"] == sum(
                    range(24 + i * 8)
                )
                finish.setdefault(i, time.monotonic() - start)
    k.db.close()
    return dict(
        state=dict(missions=10, slots=12, operations=600),
        policy=policy,
        trial=rep,
        seconds=max(finish.values()),
        mean_completion=sum(finish.values()) / 10,
        rss=rss,
        peak=k.peak,
        quality=1,
        recall=1,
        tokens=0,
        errors=0,
        authorized=True,
        rate_ok=True,
    )


async def main():
    names = "fifo fixed priority shortest critical fair aimd latency throughput resource hybrid".split()
    rng = random.Random(43)
    rows = []
    for rep in range(3):
        rng.shuffle(names)
        for policy in names:
            rows.append(await episode(policy, rep))
    print(
        json.dumps(
            dict(
                episodes=rows,
                replay=replay(
                    rows, Constraints(1, 1, 256 << 20, 12, 0), (1, 1, 256 << 20, 600)
                ),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
