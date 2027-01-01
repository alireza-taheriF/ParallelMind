"""Dedicated loopback integration exercise. Run with port 8766 free."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from parallelmind.local import call


def exercise(home):
    env = dict(os.environ, PM_HOME=str(home))
    p = subprocess.Popen(
        [sys.executable, "-m", "parallelmind.cli", "start", "--processes", "2"], env=env
    )
    try:
        for _ in range(600):
            if (home / "service.key").exists():
                break
            if p.poll() is not None:
                raise RuntimeError("failed startup")
            time.sleep(0.05)
        assert call(home, "health")["ok"]
        assert len(call(home, "workers")["processes"]) == 2
        t = time.monotonic()
        keys = [
            call(
                home,
                "submit",
                mission=dict(
                    version=4,
                    objective="test",
                    iterate=dict(count=800, wait_ms=2),
                    limits=dict(batch=80),
                ),
            )["id"]
            for _ in range(10)
        ]
        assert call(home, "pause", mission_id=keys[-1])["state"] == "paused"
        call(home, "resume", mission_id=keys[-1])
        peak = 0
        while time.monotonic() - t < 50:
            info = call(home, "workers")
            peak = max(peak, info["active"])
            if not info["missions"]:
                break
            time.sleep(0.05)
        assert all(
            call(home, "results", mission_id=k)["sum"] == sum(range(800)) for k in keys
        )
        print(
            json.dumps(
                dict(
                    missions=len(keys),
                    workers=2,
                    peak_admitted=peak,
                    slots_peak=info["peak"],
                    correct=True,
                    seconds=time.monotonic() - t,
                )
            )
        )
        call(home, "stop")
        assert p.wait(timeout=15) == 0
    finally:
        if p.poll() is None:
            p.terminate()
            p.wait()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        exercise(Path(d))
