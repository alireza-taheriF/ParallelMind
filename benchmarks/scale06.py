"""Identical square sums with bounded batches. No network or model."""

import asyncio
import importlib
import json
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil

import parallelmind.kernel as current


def previous(root):
    commit = "449715552b1ec9f6ebba771e3f415efc056924f6"
    pkg = root / "previous"
    pkg.mkdir()
    for name in (
        subprocess.check_output(
            ["git", "ls-tree", "--name-only", commit + ":src/parallelmind"]
        )
        .decode()
        .splitlines()
    ):
        if name.endswith(".py") and Path(name).name == name:
            (pkg / name).write_bytes(
                subprocess.check_output(
                    ["git", "show", commit + ":src/parallelmind/" + name]
                )
            )
    sys.path.insert(0, str(root))
    try:
        return importlib.import_module("previous.kernel")
    finally:
        sys.path.pop(0)


def square(i):
    return i * i


async def native(i):
    await asyncio.sleep(0)
    return square(i)


async def trial(name, n, old, rep):
    proc = psutil.Process()
    rss = proc.memory_info().rss
    start = time.perf_counter()
    cpu = time.process_time()
    first = None

    def observe():
        nonlocal first, rss
        if first is None:
            first = time.perf_counter() - start
        rss = max(rss, proc.memory_info().rss)

    total = 0
    if name.startswith("pm"):
        k = (old if name == "pm05" else current).Kernel(":memory:", slots=32)
        key = k.submit(
            dict(
                objective="squares",
                iterate=dict(count=n, operation="square"),
                limits=dict(workers=32, batch=1024, seconds=600),
            )
        )
        while k.status(key)["state"] == "queued":
            await k.tick()
            observe()
        total = k.status(key)["sum"]
        k.db.close()
    else:
        with ThreadPoolExecutor(8) as pool:
            for start_i in range(0, n, 1024):
                block = range(start_i, min(n, start_i + 1024))
                if name == "serial":
                    total += sum(map(square, block))
                elif name == "thread":
                    total += sum(pool.map(square, block))
                else:
                    for i in range(start_i, start_i + len(block), 32):
                        total += sum(
                            await asyncio.gather(
                                *(native(j) for j in range(i, min(n, i + 32)))
                            )
                        )
                observe()
    elapsed = time.perf_counter() - start
    assert total == (n - 1) * n * (2 * n - 1) // 6
    return dict(
        mode=name,
        n=n,
        trial=rep,
        seconds=elapsed,
        first_chunk_s=first,
        per_s=n / elapsed,
        cpu_pct=100 * (time.process_time() - cpu) / elapsed,
        sampled_rss=rss,
        correct=True,
        model_calls=0,
        cache="disabled",
    )


async def main():
    with tempfile.TemporaryDirectory() as d:
        old = previous(Path(d))
        rng = random.Random(601)
        for rep in range(3):
            configs = [
                (name, n)
                for name in ("serial", "asyncio", "thread", "pm05", "pm06")
                for n in (100, 1000, 10000, 100000, 1000000)
            ]
            rng.shuffle(configs)
            for name, n in configs:
                print(json.dumps(await trial(name, n, old, rep)), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
