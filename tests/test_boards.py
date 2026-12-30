import asyncio
import runpy
from pathlib import Path

trial = runpy.run_path(
    str(
        Path(__file__).resolve().parents[1]
        / "skills"
        / "parallelmind"
        / "scripts"
        / "boards.py"
    )
)["trial"]


def test_matching_boards():
    async def check():
        gate = asyncio.Event()
        active = set()

        async def reader(board):
            active.add(board)
            if len(active) == 2:
                gate.set()
            await asyncio.wait_for(gate.wait(), 2)
            active.remove(board)
            return [board]

        async def single(board):
            return [board]

        a, rows = await trial(1, single)
        b, other = await trial(2, reader)
        assert rows == other and a["digest"] == b["digest"]
        assert len(rows) == 2

    asyncio.run(check())


def test_partial_failure_rejected():
    async def broken(board):
        if board == "scaleai":
            raise ValueError()
        return [board]

    try:
        asyncio.run(trial(2, broken))
    except RuntimeError as exc:
        assert "incomplete run" in str(exc)
    else:
        raise AssertionError("accepted partial results")
