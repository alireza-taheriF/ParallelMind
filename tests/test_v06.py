import json

import pytest

from parallelmind.batch import Pages, compute_batch
from parallelmind.reasoning import pack


@pytest.mark.asyncio
async def test_batch():
    from pathlib import Path

    assert (await compute_batch(json.loads(Path("examples/batch.json").read_text())))[
        "rows"
    ] == [{"name": "B", "region": "west"}]
    a, b = Pages(), Pages()
    result = await a.batch(dict(count=1024, top=100, rank="value", budget_bytes=512))
    assert len(pack(result).encode()) <= 512 and result["next"]
    key = result["reference"]
    with pytest.raises(KeyError):
        b.more(key)
    assert a.more(key, result["next"])["rows"][0]["value"] == 1023 - result["next"]
    assert a.cache(key)["removed"]
    with pytest.raises(KeyError):
        a.more(key)
    with pytest.raises(ValueError):
        await compute_batch(dict(count=10, steps=[dict(op="fetch")]))


@pytest.mark.asyncio
async def test_stream():
    seen = []

    async def progress(x):
        seen.append(x["seen"])

    out = await compute_batch(dict(count=2048), progress)
    assert seen == [512, 1024, 1536, 2048] and out["matched"] == 2048


def test_jobs():
    from datetime import date

    from parallelmind.opportunities import Criteria, board, endpoint, evaluate, shape

    assert board("https://jobs.lever.co/firm/listing") == "lever:firm"
    with pytest.raises(ValueError):
        endpoint("ashby:../")
    with pytest.raises(ValueError):
        board("https://jobs.lever.co.example/firm")
    row = shape(
        "himalayas",
        dict(
            categories=["Software"],
            title="ML engineer",
            applicationLink="https://himalayas.app/jobs/example",
            locationRestrictions=["Worldwide"],
            minSalary=6000,
            salaryPeriod="annual",
            currency="USD",
        ),
    )
    c = Criteria()

    def check(**kwargs):
        return evaluate(dict(row, **kwargs), c, date(2026, 1, 1))

    assert check()["unknown"] == ["employer_country"]
    assert (
        check(employer_country="US") is None and check(employer_country="India") is None
    )
    assert check(employer_country="CA")["unknown"] == []
    assert check(minimum=5999) is None and check(period="fixed", minimum=499) is None
    assert check(deadline="2025-10-02") is None
    assert "guaranteed_hours" in check(period="hour")["unknown"]
    assert (
        shape(
            "lever:firm",
            dict(text="AI hybrid", hostedUrl="https://jobs.lever.co/firm/id"),
        )
        is None
    )


@pytest.mark.asyncio
async def test_destinations():
    from parallelmind.opportunities import verify

    class NoReads:
        async def get(self, *args, **kwargs):
            raise AssertionError()

    for url in [
        "https://other.example/firm/id",
        "https://jobs.lever.co/firm/id?redirect=abc",
        "https://jobs.lever.co/firm/../id",
    ]:
        await verify(NoReads(), dict(url=url, source="lever:firm"), {})


def test_rss():
    from parallelmind.opportunities import parse_feed

    assert (
        parse_feed(
            "wwr",
            b"<rss><channel><item><title>Co: AI</title></item></channel></rss>",
            "",
        )[0]["title"]
        == "AI"
    )


@pytest.mark.asyncio
async def test_source_policy():
    from parallelmind import Engine
    from parallelmind.opportunities import enable
    from parallelmind.service import tools

    e = Engine()
    assert "jobs" not in tools(e)
    with pytest.raises(ValueError):
        enable(e, ["https://example.net"])
    enable(e, ["wwr"])
    assert "jobs" in tools(e)
