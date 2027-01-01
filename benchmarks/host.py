"""Deterministic MCP host, measuring actual stdio round trips, no inference."""

import asyncio
import json
import random
import sys
import tempfile
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    with tempfile.TemporaryDirectory() as d:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "parallelmind.cli", "mcp"],
            env={"PM_HOME": d},
        )
        start = time.perf_counter()
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()
            init = time.perf_counter() - start
            rng = random.Random(23)
            for rep in range(3):
                sizes = [1, 10, 100]
                rng.shuffle(sizes)
                for size in sizes:
                    start = time.perf_counter()
                    count = payload = 0
                    output = []
                    for i in range(0, 100, size):
                        rows = [
                            {"value": j, "active": j % 5 == 0}
                            for j in range(i, i + size)
                        ]
                        args = {
                            "mission": {
                                "sources": [{"name": "sample", "items": rows}],
                                "constraints": {"active": True},
                                "top_k": 20,
                                "ranking": {"value": 1},
                            }
                        }
                        response = await client.call_tool(
                            "parallelmind_run_mission", args
                        )
                        if response.isError:
                            raise RuntimeError("MCP failure")
                        body = response.content[0].text
                        payload += len(body.encode()) + len(json.dumps(args).encode())
                        count += 1
                        output.extend(
                            row["value"] for row in json.loads(body)["results"]
                        )
                    output.sort(reverse=True)
                    assert output == list(range(95, -1, -5))
                    print(
                        json.dumps(
                            dict(
                                trial=rep,
                                records=100,
                                batch=size,
                                seconds=time.perf_counter() - start,
                                init_s=init,
                                calls=count,
                                model_calls=0,
                                payload_bytes=payload,
                                correct=True,
                            )
                        )
                    )


if __name__ == "__main__":
    asyncio.run(main())
