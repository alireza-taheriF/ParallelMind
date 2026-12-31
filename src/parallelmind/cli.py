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
    try:
        entry()
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        ImportError,
        TypeError,
        ExceptionGroup,
    ) as exc:
        print(
            json.dumps(
                {
                    "error": type(exc).__name__,
                    "hint": "Check mission schema, paths and optional dependencies. Use --help.",
                }
            ),
            file=sys.stderr,
        )
        raise SystemExit(2) from None


def entry():
    p = argparse.ArgumentParser(
        description="Run and profile authorized JSON task graphs. Use doctor to verify the runtime, explain to inspect a plan or mcp for stdio."
    )
    p.add_argument(
        "command",
        choices=[
            "start",
            "stop",
            "workers",
            "resources",
            "submit",
            "compile",
            "tokens",
            "pause",
            "cancel",
            "results",
            "health",
            "doctor",
            "capabilities",
            "explain",
            "profile",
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
    p.add_argument(
        "--job-feed",
        action="append",
        default=[],
        help="Enable a trusted public source alias for parallelmind_jobs",
    )
    p.add_argument("--mission", default="mission.json")
    p.add_argument("--tasks", type=int, default=1000, choices=None)
    p.add_argument("--file", action="append", default=[], help="trusted alias=path")
    p.add_argument("--url", action="append", default=[], help="trusted alias=exact-url")
    p.add_argument(
        "--trace", default="trace.json", help="Chrome trace destination for profile"
    )
    p.add_argument(
        "--trust-env",
        action="store_true",
        help="Honor authorized proxy and CA environment settings",
    )
    p.add_argument(
        "--artifacts", type=Path, help="Trusted existing private output directory"
    )
    p.add_argument(
        "--compare-versions",
        action="store_true",
        help="Benchmark pinned Git snapshots and current runtime (full local Git history required)",
    )
    p.add_argument(
        "--end-to-end",
        action="store_true",
        help="Include planning, execution and result ranking in local trials",
    )
    p.add_argument(
        "--boards",
        choices=["feeds", "verify"],
        help="Allow the public board adapter with optional paced page checks",
    )
    p.epilog = "start runs the authenticated foreground loopback coordinator. stop requests shutdown. submit FILE queues a legacy graph or v4 range. status/results/pause/resume/cancel ID use that coordinator. compile/explain FILE inspect a plan. tokens FILE estimates input size only. demo --live compares two missions."
    p.add_argument(
        "--live", action="store_true", help="show concurrent range telemetry"
    )
    p.add_argument(
        "--continuous",
        action="store_true",
        help="authorize expiring recurring range submission",
    )
    p.add_argument(
        "--processes",
        type=int,
        choices=range(9),
        default=0,
        help="local numeric worker processes for start",
    )
    p.add_argument(
        "--policy",
        default="fair",
        help="service policy e.g. fair, fifo, shortest, hybrid or aimd",
    )
    p.add_argument(
        "--scalability",
        action="store_true",
        help="run 3 randomized trials per width at --tasks size",
    )
    p.add_argument(
        "--tokens", action="store_true", help="compare six synthetic representations"
    )
    p.add_argument(
        "--tokenizer", choices=["js"], help="use installed js-tiktoken o200k_base"
    )
    p.add_argument(
        "--share-reads",
        action="store_true",
        help="Coalesce identical public reads inside this single-user process",
    )
    a = p.parse_args()
    d = Path(os.getenv("PM_HOME", str(Path.home() / ".parallelmind")))
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    e = Engine(
        d / "history.db",
        dict(v.split("=", 1) for v in a.file),
        dict(v.split("=", 1) for v in a.url),
        trust_env=a.trust_env,
        artifacts=a.artifacts,
    )
    if a.share_reads:
        from .reuse import Flights

        e.network.flights = Flights()
    if a.job_feed:
        from .opportunities import enable

        enable(e, a.job_feed, a.boards == "verify")
    if a.boards:
        from .boards import enable

        enable(e, a.boards == "verify")
    c = a.command
    from .compiler import describe, execute_program
    from .local import call, start

    if c == "start":
        return start(d, e, a.processes, a.policy)
    if (
        c in ("stop", "workers", "health", "pause", "cancel", "results")
        or (c == "status" and a.arg)
        or (
            c == "resume"
            and (d / "service.key").exists()
            and a.mission == "mission.json"
        )
        or (c == "resources" and (d / "service.key").exists())
    ):
        if c in ("pause", "cancel", "resume", "results") and not a.arg:
            p.error("supply a mission id")
        print(json.dumps(call(d, c, **({"mission_id": a.arg} if a.arg else {}))))
        return
    if c == "status" and (d / "service.key").exists():
        print(json.dumps(call(d, "memory")))
        return
    if c == "resources":
        from .policy import sample

        print(json.dumps(sample()))
        return
    if c == "demo" and a.live:
        from .live import compare as live

        return asyncio.run(live())
    if c == "demo":
        return asyncio.run(demo())
    if c == "mcp":
        return mcp(e).run()
    if c == "http":
        import uvicorn

        return uvicorn.run(app(e, os.environ["PM_TOKEN"]), host="127.0.0.1", port=8765)
    if c in ("doctor", "capabilities"):
        from . import DEPENDENCIES_S, __version__

        test = Engine().create(
            Mission(
                tasks=[
                    Task(
                        id="check",
                        type="sort",
                        input={"items": [2, 1]},
                        equals={"items": [1, 2]},
                    )
                ]
            )
        )
        if "data" not in asyncio.run(test.run())["check"]:
            raise ValueError("self-test")
        root = Path(__file__).resolve().parents[1]
        bundled = root.name == "scripts" and (root / "pm.py").is_file()
        result = tools(e)["capabilities"]()
        result.update(
            version=__version__,
            mode="BUNDLED_RUNTIME" if bundled else "INSTALLED_RUNTIME",
            reason="engine imported and offline sort passed",
            module=str(Path(__file__).resolve()),
            dependency_init_s=DEPENDENCIES_S,
        )
    elif c == "status":
        result = e.mem.history()
    elif c == "benchmark" and a.scalability:
        from .lab.scale import sweep

        if not 1 <= a.tasks <= 100000:
            p.error("use 1 to 100000 operations")
        result = asyncio.run(sweep([a.tasks]))
    elif c == "benchmark" and a.tokens:
        from .lab.tokens import experiment

        result = experiment(a.tokenizer)
    elif c == "benchmark":
        if not 1 <= a.tasks <= 20000:
            p.error("invalid task count")
        if a.compare_versions or a.end_to_end:
            from .evaluate import compare

            result = asyncio.run(compare([a.tasks], versions=a.compare_versions))
        else:
            result = asyncio.run(suite(a.tasks))
    else:
        path = a.mission if c == "resume" else a.arg
        if not path:
            p.error("provide a mission JSON path or -")
        spec = json.loads(sys.stdin.read() if path == "-" else Path(path).read_text())
        if spec.get("version") == 6 and c == "run":
            from .batch import compute_batch

            print(json.dumps(asyncio.run(compute_batch(spec)), separators=(",", ":")))
            return
        if c == "submit":
            print(json.dumps(call(d, "submit", mission=spec, continuous=a.continuous)))
            return
        if c == "tokens":
            from .reasoning import Ledger

            ledger = Ledger(0)
            ledger.record(spec)
            print(
                json.dumps(dict(method="estimated UTF-8 bytes / 4", **ledger.summary()))
            )
            return
        if c == "compile" or "version" in spec:
            if c in ("compile", "explain", "plan"):
                result = describe(spec, e)
            elif c in ("profile", "run"):
                result = asyncio.run(
                    execute_program(e, spec, a.trace if c == "profile" else None)
                )
            else:
                p.error("unsupported command for v4 envelope")
            print(json.dumps(result))
            return
        if "workflow" in spec:
            if c not in ("run", "profile") or spec["workflow"] not in e.workflows:
                p.error(
                    "configure --boards feeds or --boards verify for the boards adapter"
                )
            if c == "profile":
                from .boards import discover

                print(
                    json.dumps(
                        asyncio.run(
                            discover(
                                spec.get("profile", {}),
                                a.boards == "verify",
                                a.trust_env,
                                a.trace,
                            )
                        )
                    )
                )
            else:
                print(json.dumps(asyncio.run(tools(e)["run_mission"](spec))))
            return
        if "sources" in spec:
            from .workflow import Workflow, explain, run_mission

            if c == "resume":
                p.error("only task graphs support resume")
            print(
                json.dumps(
                    explain(Workflow.model_validate(spec))
                    if c in ("plan", "explain")
                    else asyncio.run(
                        run_mission(e, spec, trace=a.trace if c == "profile" else None)
                    )
                )
            )
            return
        m = Mission.model_validate(spec)
        if c in ("plan", "explain"):
            result = e.plan(m)
        else:
            r = e.create(m, a.arg if c == "resume" else None)
            print(r.id, file=sys.stderr)
            result = {"results": asyncio.run(r.run()), "summary": status(r)}
            if c == "profile":
                from . import DEPENDENCIES_S

                with r.profile.span("serialization"):
                    json.dumps(result)
                r.profile.write(a.trace)
                result = {
                    "summary": status(r),
                    "metrics": dict(
                        r.profile.report(m.workers),
                        runtime_init_s=e.init_s,
                        dependency_init_s=DEPENDENCIES_S,
                    ),
                    "trace": a.trace,
                }
    print(json.dumps(result))


if __name__ == "__main__":
    main()
