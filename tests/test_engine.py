import asyncio
import sys

import httpx
import pytest

from parallelmind import Engine, Mission, Task
from parallelmind.bench import suite
from parallelmind.service import app, tools
from parallelmind.stream import pipeline


def test_graph():
    for tasks in (
        [Task(id="x", deps=["x"])],
        [Task(id="x", deps=["y"])],
        [Task(id="x")] * 2,
        [Task(id="x", type="shell")],
    ):
        with pytest.raises(ValueError):
            Engine().create(Mission(tasks=tasks))


@pytest.mark.asyncio
async def test_errors():
    r = Engine().create(
        Mission(
            tasks=[
                Task(id="denied", effect="financial"),
                Task(id="bad", output={"value": "int"}),
                Task(id="child", deps=["bad"]),
                Task(id="late", timeout=0.0001, input={"seconds": 1}),
                Task(id="ok"),
            ]
        )
    )
    d = await r.run()
    assert [d[k]["error"] for k in ["denied", "bad", "child", "late"]] == [
        "Denied",
        "ValueError",
        "Dependency",
        "TimeoutError",
    ]
    assert "data" in d["ok"]


@pytest.mark.asyncio
async def test_locks_retry():
    e = Engine()
    calls = []

    async def local(a, p):
        calls.append(1)
        if len(calls) == 1:
            raise OSError()
        return {}

    e.registry["local"] = local
    r = e.create(
        Mission(tasks=[Task(id=i, type="local", locks=["x"], retries=1) for i in "abc"])
    )
    await r.run()
    assert len(calls) == 4 and r.peak == 1


@pytest.mark.asyncio
async def test_stream():
    async def items():
        for i in range(1000):
            yield i

    async def double(x):
        return x * 2

    assert sorted(
        [x async for x in pipeline(items(), double, double, capacity=1)]
    ) == list(range(0, 4000, 4))


@pytest.mark.asyncio
async def test_api():
    e = Engine()
    t = tools(e)
    m = dict(tasks=[dict(id="a", input={"seconds": 0.06})])
    i = (await t["submit"](m))["id"]
    await asyncio.sleep(0.005)
    await t["pause"](i)
    await t["submit"](dict(tasks=[dict(id="b")]), i)
    await t["resume"](i)
    await asyncio.sleep(0.1)
    assert t["results"](i)["next"] == 2
    i = (await t["submit"](m))["id"]
    assert (await t["cancel"](i))["state"] == "cancelled"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app(e, "x" * 32)), base_url="http://test"
    ) as c:
        assert (await c.post("/tools/history", json={})).status_code == 401
        assert (
            await c.post(
                "/tools/history",
                headers={"Authorization": "Bearer " + "x" * 32},
                json={},
            )
        ).status_code == 200


@pytest.mark.asyncio
async def test_mcp(tmp_path):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async with (
        stdio_client(
            StdioServerParameters(
                command=sys.executable,
                args=["-m", "parallelmind.cli", "mcp"],
                env={"PM_HOME": str(tmp_path)},
            )
        ) as streams,
        ClientSession(*streams) as client,
    ):
        await client.initialize()
        from parallelmind.diagnostics import detect

        assert (await detect(client=client))["mode"] == "CONNECTED_RUNTIME"
        assert len((await client.list_tools()).tools) == 19
        for name, args in [
            ("execute", dict(mission={"tasks": [{"id": "a"}]})),
            ("history", {}),
            (
                "run_mission",
                {
                    "mission": {
                        "sources": [{"name": "a", "items": [{"score": 1}]}],
                        "ranking": {"score": 1},
                    }
                },
            ),
        ]:
            result = await client.call_tool("parallelmind_" + name, args)
            assert not result.isError, result.content


@pytest.mark.asyncio
async def test_bench():
    assert (await suite(10))[-1]["hits"] == 10


@pytest.mark.asyncio
async def test_scoped(tmp_path):
    e = Engine(tmp_path / "db")
    task = Task(id="x", type="approved", effect="communication", key="unique")

    async def fake(t):
        return {"sent": False}

    e.approve([task], fake)

    async def run(t):
        return (await e.create(Mission(tasks=[t])).run())["x"]

    assert (await run(task.model_copy(update={"input": {"changed": True}})))[
        "error"
    ] == "Denied"
    assert "data" in await run(task)
    assert (await run(task))["error"] == "AlreadyClaimed"


@pytest.mark.asyncio
async def test_semantic():
    async def callback(text, budget):
        return [text], 2, 0.02

    e = Engine(reason=callback, tokens=4)
    e.semantic_match = lambda x, y, z: x == y
    m = Mission(
        tasks=[Task(id="a", type="semantic", input={"items": ["a"], "budget": 4})]
    )
    for _ in range(2):
        assert "data" in (await e.create(m).run())["a"]
    assert e.calls == 1 and e.tokens == 2


@pytest.mark.asyncio
async def test_jobs(tmp_path):
    from examples.jobs.discover import discover, export

    def fixture(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if req.url.host == "boards-api.greenhouse.io":
            return httpx.Response(200, json={"jobs": []})
        raise AssertionError()

    async with httpx.AsyncClient(transport=httpx.MockTransport(fixture)) as c:
        rows = await discover({"keywords": ["AI"], "limit": 10}, c)
        assert rows == []
        export(rows, tmp_path)
        assert (tmp_path / "jobs.xlsx").is_file()
