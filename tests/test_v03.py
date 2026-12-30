import asyncio
import json
from contextlib import aclosing
from pathlib import Path

import httpx
import pytest

from parallelmind import Engine, Mission, Task, Workflow, run_mission
from parallelmind.network import Blocked, Network
from parallelmind.operators import Op, eligibility, process
from parallelmind.scheduling import Budgets, Controller
from parallelmind.service import tools
from parallelmind.stream import dag


@pytest.mark.asyncio
async def test_stream():
    gate = asyncio.Event()
    closed = asyncio.Event()

    async def a():
        try:
            yield 1
            await gate.wait()
        finally:
            closed.set()

    async def b():
        await gate.wait()
        yield 2

    async def inc(i):
        return i + 1

    async with aclosing(
        dag(
            {"a": a(), "b": b()},
            {"l": (["a", "b"], inc), "r": (["a"], inc), "merge": (["l", "r"], inc)},
            capacity=1,
            width=lambda _: 2,
        )
    ) as s:
        assert await asyncio.wait_for(anext(s), 1) == ("merge", 3)
        gate.set()
        assert sorted([v async for _, v in s]) == [3, 4]
    assert closed.is_set()


@pytest.mark.asyncio
async def test_cancel():
    ended = asyncio.Event()

    async def src():
        try:
            while True:
                yield 1
        finally:
            ended.set()

    async with aclosing(dag({"src": src()}, {}, capacity=1)) as s:
        await anext(s)
    await asyncio.wait_for(ended.wait(), 1)


@pytest.mark.asyncio
async def test_mission(tmp_path):
    e = Engine()
    log = []

    async def progress(event):
        log.append(event)

    result = await run_mission(
        e,
        json.loads(Path("examples/products.json").read_text()),
        progress,
        tmp_path / "trace",
    )
    assert [r["name"] for r in result["results"]] == ["C", "A"]
    assert len(log) == 2
    assert json.loads((tmp_path / "trace").read_text())["traceEvents"]
    assert "catalog" not in (tmp_path / "trace").read_text()
    with pytest.raises(ValueError):
        Workflow(sources=[dict(name="x")], operators=[{"op": "shell"}])
    with pytest.raises(PermissionError):
        await run_mission(e, {"sources": [{"name": "http://127.0.0.1/"}]})


def test_operators():
    rows = [{"x": 1}, {"x": 1}, {"x": 2}]
    stages = [
        Op(op="deduplicate", field="x"),
        Op(op="join", field="x", rows=[{"x": 1, "y": 5}, {"x": 2, "y": 10}]),
        Op(op="checkpoint"),
        Op(op="top_k", k=1, field="y"),
        Op(op="reduce", field="x", method="sum"),
    ]
    saved = {}
    assert (
        list(process(rows, stages, saved)) == [{"value": 2}]
        and len(saved["value"]) == 2
    )
    assert eligibility({}, dict(country="CA")) is None
    assert list(process(rows, [Op(op="group_by", field="x")]))[0]["items"] == rows[:2]
    assert len(list(process(rows, [Op(op="batch", k=2)]))) == 2
    for method, v, out in [
        ("html", "<b>Hi</b>", "Hi"),
        ("date", "2026-01-01", "2026-01-01T00:00:00"),
        ("normalize", " A ", "a"),
        ("exact", "a", True),
        ("fuzzy", "a", 1.0),
    ]:
        assert (
            list(process([{"value": v}], [Op(op="map", method=method, value="a")]))[0][
                "value"
            ]
            == out
        )


@pytest.mark.asyncio
async def test_budget():
    e = Engine(budgets=Budgets(operations=2))
    active = peak = 0

    async def f(a, p):
        nonlocal active, peak
        active += 1
        peak = max(active, peak)
        await asyncio.sleep(0.01)
        active -= 1
        return {}

    e.registry["probe"] = f
    for locks, limit in [([], 2), (["shared"], 1)]:
        peak = 0
        m = Mission(
            tasks=[Task(id=str(i), type="probe", locks=locks) for i in range(4)]
        )
        await asyncio.gather(e.create(m).run(), e.create(m).run())
        assert peak == limit


@pytest.mark.asyncio
async def test_network():
    net = Network()
    calls = []

    def respond(request):
        calls.append(request)
        if request.url.path == "/block":
            return httpx.Response(429, headers={"Retry-After": "20"})
        if request.url.path == "/other":
            return httpx.Response(302, headers={"Location": "https://denied.test/"})
        if "if-none-match" in request.headers:
            return httpx.Response(304)
        return httpx.Response(200, content=b'[{"x":2}]', headers={"ETag": '"x"'})

    net.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    async with net.session():
        url = "https://example.test/"
        assert (await net.get(url, True))[1] is False
        assert (await net.get(url, True))[1] is True
        for tail in ["other", "block", ""]:
            with pytest.raises(Blocked):
                await net.get(url + tail)
        assert len(calls) == 4


@pytest.mark.asyncio
async def test_reuse():
    e = Engine(urls={"a": "https://example.test/"})
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, text="ok")

    e.network.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    nodes = [Task(id=i, type="fetch", key="same", input={"source": "a"}) for i in "ab"]
    job = e.create(
        Mission(tasks=nodes + [Task(id="end", type="count", deps=["a", "b"])])
    )
    data = await job.run()
    assert len(requests) == 1 and job.hits == 1 and data["end"]["data"]["count"] == 2


@pytest.mark.asyncio
async def test_review():
    sent = []

    async def reason(body, budget):
        sent.append(json.loads(body))
        return [], 1, 0

    e = Engine(reason=reason, tokens=50)
    result = await tools(e)["run_mission"](
        {
            "sources": [
                dict(name="inline", items=[dict(uncertain=i < 4) for i in range(10)])
            ],
            "budget": dict(review=2, tokens=20),
        }
    )
    assert (
        len(sent) == 1
        and len(sent[0]) == 2
        and result["summary"]["records_not_sent"] == 8
    )


def test_pressure():
    c = Controller("hybrid", 16)
    assert c.observe([dict(error="Blocked")], 100, 50) == 8


@pytest.mark.asyncio
async def test_sparse_and_partial():
    e = Engine(
        urls={
            "a": "https://example.test/x",
            "b": "https://example.test/b",
            "c": "https://example.test/c",
        }
    )
    calls = []

    def respond(req):
        calls.append(req.url.path)
        if req.url.path == "/b":
            return httpx.Response(403)
        return httpx.Response(200, json=[{"x": 1}])

    e.network.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    result = await run_mission(
        e,
        dict(
            sources=[
                dict(name="a", metadata={"in_stock": False}),
                dict(name="b"),
                dict(name="c"),
            ],
            source_constraints={"in_stock": True},
        ),
    )
    assert sorted(calls) == ["/b", "/c"] and result["failures"] == [
        {"source": 1, "error": "http_403"}
    ]
    assert result["results"] == [{"x": 1}]


@pytest.mark.asyncio
async def test_boards_one_call():
    from parallelmind.boards import enable

    e = Engine()
    request = {"workflow": "boards"}
    with pytest.raises(PermissionError):
        await tools(e)["run_mission"](request)

    def respond(req):
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 1,
                        "title": "AI Engineer",
                        "location": {"name": "Hybrid remote"},
                    }
                ]
            },
        )

    e.network.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    enable(e)
    result = await tools(e)["run_mission"](request)
    assert (
        result["summary"]["duplicates"] == 1
        and result["results"][0]["mode"] == "hybrid"
    )
    assert result["summary"]["eligible"] == 0


@pytest.mark.asyncio
async def test_artifacts(tmp_path):
    e = Engine(artifacts=tmp_path)
    result = await run_mission(
        e, dict(sources=[dict(name="x", items=[{"blob": "x" * 20000}])])
    )
    assert result["results"] == []
    assert (
        len(json.loads((tmp_path / result["artifacts"][0]).read_text())[0]["blob"])
        == 20000
    )
    assert not list(tmp_path.glob("*.tmp"))


def test_labeled_examples():
    from benchmarks.quality import evaluate

    metrics = evaluate()
    assert metrics["false_eligibility_claims"] == 0 and metrics["location_errors"] == 0
    assert metrics["ranking_consistent"] and metrics["recall"] >= 0.85


@pytest.mark.asyncio
async def test_stdlib_aggregate():
    import runpy

    module = runpy.run_path("skills/parallelmind-minimal/scripts/minimal.py")

    def fake(board, proxy, start):
        return [{"title": " T ", "id": 1, "location": {"name": "Hybrid"}}], [0.1, 0.4]

    result = await module["probe_boards"](reader=fake)
    assert (
        result["unique_ids"] == 1
        and result["unique_groups"] == 1
        and result["overlap_s"] > 0
    )


def test_early_stop_guard():
    with pytest.raises(ValueError):
        Workflow(
            sources=[dict(name="input", items=[])], ranking={"price": 1}, stop_after=2
        )


@pytest.mark.asyncio
async def test_paced_shortlist(monkeypatch):
    from collections import Counter

    from parallelmind.boards import HOST, verify
    from parallelmind.profile import Profile

    sleep = asyncio.sleep
    intervals = []

    async def paced(seconds):
        intervals.append(seconds)
        await sleep(0)

    class Mock:
        width = 2
        active = peak = 0

        async def get(self, url):
            if url.endswith("robots.txt"):
                return b"User-agent: *\nDisallow: /skip", False
            self.active += 1
            self.peak = max(self.active, self.peak)
            await sleep(0.002)
            self.active -= 1
            return b"Engineer apply", False

    monkeypatch.setattr(asyncio, "sleep", paced)
    net = Mock()
    rows = [dict(url=HOST + "/" + i, title="Engineer") for i in ["a", "b", "c", "skip"]]
    stats = Counter()
    await verify(net, rows, Profile(), stats)
    assert intervals == [1, 1, 1] and stats["verified"] == 3 and net.peak == 2


@pytest.mark.asyncio
async def test_host_routes():
    from parallelmind.diagnostics import detect

    async def read():
        await asyncio.sleep(0.005)
        return True

    assert (await detect())["mode"] == "INSTRUCTION_ONLY"
    assert (await detect(native=read))["mode"] == "SEQUENTIAL_FALLBACK"
    assert (await detect(native=read, parallel=True))["mode"] == "HOST_NATIVE"
