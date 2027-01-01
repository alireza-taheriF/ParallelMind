"""One public feed pair, then replay identical bodies at observed request durations."""

import asyncio
import importlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from parallelmind import boards
from parallelmind.evaluate import historical
from parallelmind.network import Network
from skills.parallelmind.scripts import boards as probe


def previous():
    tree = "4d57afb567f455a0f965aa3ad7c90891f442da2d"
    assert (
        subprocess.check_output(
            ["git", "rev-parse", "1a920ac1eb132b2711143d8f38c4875f568d8374:src"]
        )
        .decode()
        .strip()
        == tree
    )
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "_boards03"
        root.mkdir()
        for f in (
            subprocess.check_output(
                ["git", "ls-tree", "--name-only", tree + ":parallelmind"]
            )
            .decode()
            .splitlines()
        ):
            if f.endswith(".py") and Path(f).name == f:
                (root / f).write_bytes(
                    subprocess.check_output(
                        ["git", "show", tree + ":parallelmind/" + f]
                    )
                )
        sys.path.insert(0, d)
        try:
            return importlib.import_module("_boards03.boards")
        finally:
            sys.path.pop(0)


async def main():
    old = previous()
    v2 = historical()["v02"]
    probe.Engine, probe.Task, probe.Mission = v2.Engine, v2.Task, v2.Mission
    profile = json.loads(Path("examples/jobs/candidate.json").read_text())
    captured = {}
    original = Network.get

    async def capture(net, url, *args):
        t = time.perf_counter()
        data = await original(net, url, *args)
        captured[url] = time.perf_counter() - t, data
        return data

    async def replay(net, url, *args):
        async with gate:
            elapsed, data = captured[url]
            await asyncio.sleep(elapsed)
            return data

    async def reader(b):
        data, _ = await replay(
            None, f"https://boards-api.greenhouse.io/v1/boards/{b}/jobs"
        )
        return sorted(
            {
                (j["id"], j["title"], j["location"]["name"], j["absolute_url"])
                for j in json.loads(data)["jobs"]
            }
        )

    for label, module in [
        ("live04", boards),
        ("serial04_replay", boards),
        ("v03_replay", old),
        ("v04_replay", boards),
    ]:
        gate = asyncio.Semaphore(1 if label.startswith("serial") else 2)
        cls = module.Engine().network.__class__
        get = cls.get
        cls.get = capture if label == "live04" else replay
        try:
            out = await module.discover(profile, False, True)
        finally:
            cls.get = get
        if label == "live04":
            assert len(captured) == 2 and not out["failures"]
            baseline = out["results"]
        print(
            json.dumps(dict(mode=label, equal=out.pop("results") == baseline, **out)),
            flush=True,
        )
    for w in [1, 2]:
        meta, rows = await probe.trial(w, reader)
        if w == 1:
            reference = rows
        print(
            json.dumps(
                dict(
                    mode="v02_replay",
                    workers=w,
                    seconds=meta["seconds"],
                    records=sum(meta["counts"].values()),
                    equal_to_serial02=reference == rows,
                )
            )
        )


if __name__ == "__main__":
    asyncio.run(main())
