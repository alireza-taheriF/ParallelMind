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


@pytest.mark.asyncio
async def test_budget():
    from parallelmind.reasoning import Gateway, Ledger

    async def local(batch, limit):
        return [None] * len(batch)

    async def host(batch, limit):
        assert batch == [dict(x=1)]
        return [True]

    ledger = Ledger(200)
    gateway = Gateway(ledger, local, host)
    assert await gateway.review(
        [dict(x=1, ignored=3), dict(x=1), dict(decision=False)], ["x"]
    ) == [True, True, False]
    assert await gateway.review([dict(x=1)], ["x"]) == [True]
    assert (
        ledger.usage.hits == 1
        and ledger.usage.model_calls == 2
        and ledger.usage.measured_input is None
    )
    assert await Gateway(Ledger(0), local, host).review([dict(x=1)], ["x"]) == [None]


def test_window():
    from parallelmind.operators import Op, process

    assert len(list(process([{}, {}, {}], [Op(op="window", k=2)]))) == 2


@pytest.mark.asyncio
async def test_sharing_and_changes(tmp_path):
    import sqlite3

    from parallelmind import Changes
    from parallelmind.network import Network

    net = Network(share=True)
    event = asyncio.Event()

    async def fake(*args):
        await event.wait()
        return b"safe", False

    net._get = fake
    a, b = [asyncio.create_task(net.get("https://example.org/")) for _ in range(2)]
    await asyncio.sleep(0)
    a.cancel()
    event.set()
    await asyncio.gather(a, return_exceptions=True)
    assert (
        (await b)[0] == b"safe" and net.flights.avoided == 1 and not net.flights.pending
    )
    db = sqlite3.connect(tmp_path / "changes")
    c = Changes(db, "a", "v1", quota=1)
    c.commit("k", 1)
    assert not c.changed("k", 1) and c.changed("k", 2)
    assert Changes(db, "b", "v1").changed("k", 1)
    c.commit("next", 3)
    assert c.changed("k", 1)
    c.clear()
    assert c.changed("next", 3)
    db.close()


@pytest.mark.asyncio
async def test_worker_loss():
    from parallelmind.compiler import Range
    from parallelmind.workers import Pool

    pool = Pool(2)
    try:
        request = asyncio.create_task(pool.run(Range(count=10, wait_ms=10), 0, 10, 1))
        await asyncio.sleep(0.01)
        assert pool.health()[0]["busy"]
        pool.workers[0][0].terminate()
        assert await request == 45 and pool.retries == 1
    finally:
        pool.close()


@pytest.mark.asyncio
async def test_api_v4():
    from parallelmind import Engine
    from parallelmind.service import tools

    e = Engine()
    t = tools(e)
    spec = dict(version=4, objective="test", iterate=dict(count=9))
    assert t["health"]()["ok"] and t["compile"](spec)["logical"] == 9
    assert (await t["run_mission"](spec))["sum"] == 36
    key = (await t["submit"](spec))["id"]
    try:
        for _ in range(100):
            if t["status"](key)["state"] == "finished":
                break
            await asyncio.sleep(0.01)
        assert t["results"](key)["sum"] == 36
    finally:
        e.kernel.stop.set()
        await e.coordinator


@pytest.mark.asyncio
async def test_envelope_contracts():
    from parallelmind import Engine, Program, execute_program
    from parallelmind.compiler import describe

    e = Engine()
    spec = dict(
        version=4,
        objective="rank",
        workflow=dict(
            sources=[
                dict(name="x", items=[dict(n=2, hidden="drop"), dict(n="invalid")])
            ],
            output_schema=dict(n="int"),
        ),
        input_schema=dict(n="int"),
    )
    result = await execute_program(e, spec)
    assert result["results"] == [dict(n=2)] and result["summary"]["invalid"] == 1
    with pytest.raises(ValueError):
        await execute_program(e, dict(spec, failure="strict"))
    with pytest.raises(ValueError):
        Program.model_validate(dict(spec, shell="x"))
    with pytest.raises(PermissionError):
        describe(
            dict(objective="x", graph=dict(tasks=[dict(id="x", effect="local")])), e
        )
    with pytest.raises(TimeoutError):
        await execute_program(e, dict(spec, deadline=0))
    graph = dict(
        version=4,
        objective="x",
        graph=dict(tasks=[dict(id="a"), dict(id="b", deps=["a"])]),
        outputs=["b"],
    )
    assert list((await execute_program(e, graph))["results"]) == ["b"]


@pytest.mark.asyncio
async def test_schedule_limits():
    import time

    from parallelmind import Kernel

    k = Kernel(":memory:")
    spec = dict(
        objective="test",
        iterate=dict(count=1, refresh_seconds=60, expires=time.time() + 100),
    )
    with pytest.raises(PermissionError):
        k.submit(spec)
    key = k.submit(spec, continuous=True)
    await k.tick()
    assert k.status(key)["state"] == "sleeping"
    assert k.control(key, "cancel")["state"] == "cancelled"
    other = k.submit(dict(objective="test", iterate=dict(count=100), deadline=0))
    await k.tick()
    assert k.status(other)["state"] == "expired"
    k.db.close()


def test_replay():
    from parallelmind.lab.research import Constraints, replay

    row = dict(
        quality=1,
        recall=1,
        rss=10,
        peak=2,
        tokens=0,
        errors=0,
        state={},
        policy="a",
        seconds=1,
        authorized=True,
        rate_ok=True,
    )
    out = replay(
        [row, dict(row, seconds=2), dict(row, authorized=False)],
        Constraints(1, 1, 10, 2, 0),
        (1, 1, 10, 1),
    )
    assert [r["pareto"] for r in out] == [True, False] and out[0]["reward"] == -2
