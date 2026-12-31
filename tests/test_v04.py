import asyncio
from pathlib import Path

import pytest

from parallelmind.diagnostics import Routes


@pytest.mark.asyncio
async def test_probe():
    calls = []

    async def old():
        return {"protocol": 3}

    async def good():
        calls.append(True)
        return dict(mode="LOCAL_RUNTIME", protocol=4, ok=True)

    routes = Routes()
    choices = {"CONNECTED_RUNTIME": old, "LOCAL_RUNTIME": good}
    assert (await routes.negotiate(choices))["attempts"][0]["reason"] == "protocol"
    assert (await routes.negotiate(choices))["cached"] and len(calls) == 1
    assert (await routes.negotiate({}))["mode"] == "INSTRUCTION_ONLY"
    assert list(Path("skills/parallelmind-native").iterdir()) == [
        Path("skills/parallelmind-native/SKILL.md")
    ]


from parallelmind.compiler import compile_program
from parallelmind.kernel import Kernel


@pytest.mark.asyncio
async def test_kernel(tmp_path):
    db = tmp_path / "state"
    k = Kernel(db, slots=8)
    ids = [
        k.submit(dict(objective="test", iterate=dict(count=150), limits=dict(batch=30)))
        for _ in range(10)
    ]
    await k.tick()
    while k.active:
        await asyncio.sleep(0)
    k.control(ids[0], "pause")
    k.db.close()
    k = Kernel(db, slots=8)
    k.control(ids[0], "resume")
    while k.snapshot()["missions"]:
        await k.tick()
    assert all(k.status(i)["sum"] == sum(range(150)) for i in ids)
    assert k.peak <= 8


def test_compilation():
    p, plan = compile_program(
        dict(
            objective="x", graph=dict(tasks=[dict(id=i) for i in "abc"]), outputs=["b"]
        )
    )
    assert plan["eliminated"] == 2 and p.graph.tasks[0].id == "b"
