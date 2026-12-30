import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

from . import Engine, Mission, Task
from .bench import suite
from .service import app, mcp, status, tools


async def demo():
    for w in (1, 8):
        r = Engine().create(
            Mission(
                tasks=[
                    Task(id=str(i), input={"seconds": 0.12 + 0.025 * (i % 3)})
                    for i in range(12)
                ],
                workers=w,
            )
        )
        f = asyncio.create_task(r.run())
        while not f.done():
            await asyncio.sleep(0.05)
            print(
                f"{w:2} slots {time.monotonic() - r.started:.2f}s active {list(r.running)} completed {len(r.results)}",
                flush=True,
            )
        await f


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "command",
        choices=[
            "doctor",
            "run",
            "plan",
            "demo",
            "benchmark",
            "mcp",
            "status",
            "resume",
            "http",
        ],
    )
    p.add_argument("arg", nargs="?")
    p.add_argument("--mission", default="mission.json")
    p.add_argument("--tasks", type=int, default=1000, choices=None)
    p.add_argument("--file", action="append", default=[], help="trusted alias=path")
    p.add_argument("--url", action="append", default=[], help="trusted alias=exact-url")
    a = p.parse_args()
    d = Path(os.getenv("PM_HOME", str(Path.home() / ".parallelmind")))
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    e = Engine(
        d / "history.db",
        dict(v.split("=", 1) for v in a.file),
        dict(v.split("=", 1) for v in a.url),
    )
    c = a.command
    if c == "demo":
        return asyncio.run(demo())
    if c == "mcp":
        return mcp(e).run()
    if c == "http":
        import uvicorn

        return uvicorn.run(app(e, os.environ["PM_TOKEN"]), host="127.0.0.1", port=8765)
    if c == "doctor":
        result = tools(e)["capabilities"]()
    elif c == "status":
        result = e.mem.history()
    elif c == "benchmark":
        if not 1 <= a.tasks <= 20000:
            p.error("invalid task count")
        result = asyncio.run(suite(a.tasks))
    else:
        path = a.mission if c == "resume" else a.arg
        m = Mission.model_validate_json(
            sys.stdin.read() if path == "-" else Path(path).read_text()
        )
        if c == "plan":
            result = e.plan(m)
        else:
            r = e.create(m, a.arg if c == "resume" else None)
            print(r.id, file=sys.stderr)
            result = {"results": asyncio.run(r.run()), "summary": status(r)}
    print(json.dumps(result))


if __name__ == "__main__":
    main()
