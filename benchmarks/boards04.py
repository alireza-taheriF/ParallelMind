"""One paced public run. Compare scheduling on an in-memory replay only."""

import asyncio
import json
import time
from pathlib import Path

from parallelmind.boards import discover
from parallelmind.network import Network


async def main():
    profile = json.loads(Path("examples/jobs/candidate.json").read_text())
    original = Network.get
    samples = {}

    async def capture(net, url, *args, **kwargs):
        start = time.monotonic()
        try:
            data = await original(net, url, *args, **kwargs)
        except Exception as exc:
            data = exc
        samples[url] = time.monotonic() - start, data
        if isinstance(data, Exception):
            raise data
        return data

    async def replay(net, url, *args, **kwargs):
        if serial:
            net.width = 1
        async with gate:
            delay, data = samples[url]
            await asyncio.sleep(delay)
            if isinstance(data, Exception):
                raise data
            return data

    try:
        for mode in ["live", "serial_replay", "parallel_replay"]:
            serial = mode == "serial_replay"
            gate = asyncio.Semaphore(1 if serial else 2)
            Network.get = capture if mode == "live" else replay
            result = await discover(profile, True, True)
            rows = result.pop("results")
            if mode == "live":
                baseline = rows
            print(
                json.dumps(
                    dict(mode=mode, equal=rows == baseline, model_calls=0, **result)
                ),
                flush=True,
            )
    finally:
        Network.get = original


if __name__ == "__main__":
    asyncio.run(main())
