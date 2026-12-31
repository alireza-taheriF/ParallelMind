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
