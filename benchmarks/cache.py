"""Paired numeric cache trials with a fresh engine per pair."""

import asyncio
import json

from parallelmind import Engine
from parallelmind.bench import trial


async def main():
    for rep in range(3):
        e = Engine()
        for mode in ["cold", "warm"]:
            row = await trial(1000, mode, e)
            print(json.dumps(dict(row, trial=rep)))
        e.mem.db.close()


if __name__ == "__main__":
    asyncio.run(main())
