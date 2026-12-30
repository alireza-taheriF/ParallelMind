"""Controlled localhost experiment, one persistent HTTP/1.1 listener."""

import asyncio
import json
import random

from parallelmind import Engine, run_mission
from parallelmind.network import Network


async def handler(reader, writer):
    try:
        while True:
            req = await reader.readuntil(b"\r\n\r\n")
            path = req.split()[1][1:]
            await asyncio.sleep(0.005)
            cached = b"if-none-match:" in req.lower()
            body = (
                b""
                if cached
                else json.dumps([{"id": int(path), "value": int(path)}]).encode()
            )
            status = b"304 Not Modified" if cached else b"200 OK"
            writer.write(
                b"HTTP/1.1 "
                + status
                + b'\r\nContent-Type: application/json\r\nETag: "stable"\r\nContent-Length: '
                + str(len(body)).encode()
                + b"\r\n\r\n"
                + body
            )
            await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        writer.close()


async def measure(origin):
    urls = {str(i): origin + str(i) for i in range(100)}
    rng = random.Random(314)
    for repeat in range(3):
        rows = []
        widths = [1, 2, 4, 8, 16, 32, 64]
        rng.shuffle(widths)
        for w in widths:
            e = Engine(urls=urls, network=Network(slots=w, per_domain=w))
            spec = dict(
                sources=[dict(name=i, snapshot=False) for i in urls],
                budget=dict(workers=w),
                ranking={"value": 1},
                top_k=20,
            )
            result = await run_mission(e, spec)
            assert result["summary"]["retrieved"] == 100 and [
                r["value"] for r in result["results"]
            ] == list(range(99, 79, -1))
            metric = result["profile"]
            rows.append(
                dict(
                    trial=repeat,
                    width=w,
                    seconds=metric["runtime_s"],
                    first=metric["first_s"],
                    cpu=metric["cpu_percent"],
                    rss=metric["peak_rss_sampled"],
                    bytes=metric["bytes_received"],
                    errors=len(result["failures"]),
                    peak=metric["peak"],
                    ranking_agreement=1,
                )
            )
        base = next(r["seconds"] for r in rows if r["width"] == 1)
        for r in rows:
            print(
                json.dumps(
                    dict(
                        r,
                        speedup=base / r["seconds"],
                        efficiency=base / r["seconds"] / r["width"],
                    )
                ),
                flush=True,
            )


async def main():
    async with await asyncio.start_server(handler, "127.0.0.1", 0) as server:
        await measure(
            "http://127.0.0.1:" + str(server.sockets[0].getsockname()[1]) + "/"
        )


if __name__ == "__main__":
    asyncio.run(main())
