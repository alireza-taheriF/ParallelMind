from pathlib import Path
import pytest
from parallelmind.diagnostics import Routes

@pytest.mark.asyncio
async def test_probe():
    calls=[]
    async def old():return {'protocol':3}
    async def good():
        calls.append(True)
        return dict(mode="LOCAL_RUNTIME",protocol=4,ok=True)
    routes=Routes()
    choices={"CONNECTED_RUNTIME":old,"LOCAL_RUNTIME":good}
    assert (await routes.negotiate(choices))["attempts"][0]["reason"]=="protocol"
    assert (await routes.negotiate(choices))["cached"] and len(calls)==1
    assert (await routes.negotiate({}))["mode"]=="INSTRUCTION_ONLY"
    assert list(Path("skills/parallelmind-native").iterdir())==[Path("skills/parallelmind-native/SKILL.md")]
