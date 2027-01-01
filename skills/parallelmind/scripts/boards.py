"""Read public Greenhouse feeds. Run with --compare for an ABBA timing check."""
import argparse
import asyncio
import hashlib
import json
import statistics
import time

from parallelmind import Engine, Mission, Task

BOARDS = ("anthropic", "scaleai")


async def fetch(board):
    if board not in BOARDS:
        raise ValueError("unknown board")
    proc = await asyncio.create_subprocess_exec(
        "curl", "-q", "--fail", "--silent", "--show-error", "--max-time", "20",
        "--max-filesize", "8000000", "--proto", "=https",
        f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
        stdout=asyncio.subprocess.PIPE,
    )
    try:
        body, _ = await proc.communicate()
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode:
        raise RuntimeError(f"curl exit {proc.returncode}")
    jobs = json.loads(body)["jobs"]
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("empty or invalid feed")
    return sorted({(int(j["id"]), j["title"], j["location"]["name"], j["absolute_url"])
                   for j in jobs})


async def trial(workers, reader=fetch):
    engine = Engine()
    spans = {}
    start = time.monotonic()

    async def handler(params, _):
        board = params["board"]
        begin = time.monotonic() - start
        rows = await reader(board)
        spans[board] = [begin, time.monotonic() - start]
        return {"rows": rows}

    engine.registry["board"] = handler
    tasks = [Task(id=b, type="board", input={"board": b}) for b in BOARDS]
    run = engine.create(Mission(tasks=tasks, workers=workers, adaptive=False, cache=False))
    try:
        out = await run.run()
    finally:
        engine.mem.db.close()
    errors = {b: r["error"] for b, r in out.items() if "error" in r}
    if errors or set(out) != set(BOARDS):
        raise RuntimeError(f"incomplete run: {errors}")
    rows = {b: out[b]["data"]["rows"] for b in BOARDS}
    return dict(workers=workers, seconds=time.monotonic()-start, spans=spans,
                counts={b: len(v) for b, v in rows.items()},
                digest=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()), rows


async def main(compare):
    trials = []
    for workers in ([1, 2, 2, 1] if compare else [2]):
        if trials:
            await asyncio.sleep(2)
        record, rows = await trial(workers)
        trials.append(record)
        if compare:
            print(json.dumps(record), flush=True)
        else:
            print(json.dumps({"measurement": record, "boards": rows}))
    if compare:
        if len({r["digest"] for r in trials}) != 1:
            raise RuntimeError("feeds changed, comparison rejected")
        serial, concurrent = [statistics.median(r["seconds"] for r in trials
                                                if r["workers"] == n) for n in (1, 2)]
        print(json.dumps(dict(serial=serial, concurrent=concurrent, speedup=serial/concurrent)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", action="store_true")
    asyncio.run(main(parser.parse_args().compare))
