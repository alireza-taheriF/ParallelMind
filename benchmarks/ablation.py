"""Controlled tests with identical final IDs. Engine and transport setup included."""

import asyncio
import json
import random
import time

from parallelmind import Engine
from parallelmind.service import tools


async def trial(mode, n):
    e = Engine()
    rows = [{"id": i, "ok": i % 20 == 0, "name": " Item " + str(i)} for i in range(n)]
    transform = dict(op="transform", field="name", as_field="name")
    keep = dict(op="filter", field="ok", value=True)
    steps = [keep, transform] if mode == "early" else [transform, keep]
    api = tools(e)
    size = 1 if mode == "individual" else 10 if mode == "batch" else n
    t = time.perf_counter()
    out = []
    calls = 0
    for offset in range(0, n, size):
        res = await api["run_mission"](
            dict(
                sources=[dict(name="inline", items=rows[offset : offset + size])],
                operators=steps,
                top_k=100,
            )
        )
        out.extend(res["results"])
        calls += 1
    elapsed = time.perf_counter() - t
    assert out == [dict(id=i, ok=True, name="item " + str(i)) for i in range(0, n, 20)]
    print(
        json.dumps(
            dict(
                mode=mode,
                seconds=elapsed,
                rows=n,
                returned=len(out),
                in_process_invocations=calls,
                model_calls=e.calls,
                correct=True,
            )
        )
    )
    e.mem.db.close()


async def main():
    rng = random.Random(34)
    for _ in range(3):
        modes = ["early", "late", "batch", "individual"]
        rng.shuffle(modes)
        for m in modes:
            await trial(m, 1000)


if __name__ == "__main__":
    asyncio.run(main())
