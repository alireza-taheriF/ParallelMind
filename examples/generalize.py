"""Local-only acceptance run. No live data, credentials, or external sites."""

import asyncio
import json
import random
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from openpyxl import Workbook

from parallelmind import Engine, Mission, Task, run_mission
from parallelmind.browser import Browsers


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/":
            data = b"""<input><button onclick="document.querySelector('output').textContent=document.querySelector('input').value">Go</button><output></output><a download="ok" href="data:text/plain,ok">Save</a>"""
        elif self.path == "/index":
            data = b'["a","b"]'
        else:
            data = self.path[1:].encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(data)


def log(name, **fields):
    print(json.dumps(dict(test=name, **fields)), flush=True)


async def main(root, url):
    files = {}
    for i in range(1000):
        file = root / f"{i}.txt"
        file.write_text("parallel local data")
        files[str(i)] = file
    for i in range(100):
        key = f"sheet{i}"
        f = root / (key + ".xlsx")
        book = Workbook()
        book.active.append(["n"])
        book.active.append([i])
        book.save(f)
        files[key] = f
    async with Browsers(url, root, slots=2, timeout_ms=30000) as browser:
        e = Engine(
            root / "memory.db",
            files,
            {i: url + i for i in ["a", "b", "index", "c", "d"]},
            browser,
        )

        async def check(name, tasks):
            start = time.perf_counter()
            r = e.create(Mission(tasks=tasks, workers=2 if name == "form" else 16))
            data = await r.run()
            assert len(data) == len(tasks) and all(
                "data" in x for x in data.values()
            ), [x.get("error") for x in data.values() if "error" in x][:10]
            log(
                name,
                n=len(data),
                seconds=time.perf_counter() - start,
                first=r.metrics["first_s"],
                peak=r.metrics["peak"],
            )
            return data

        import os

        if os.getenv("PM_STRESS_LOCAL") == "1":
            for kind, n in [("form", 100), ("fetch", 1000)]:
                keys = [str(i) for i in range(n)]
                e.urls.update({k: url + k for k in keys})
                await check(
                    kind,
                    [
                        Task(
                            id=k,
                            type=kind,
                            timeout=120,
                            input={"source": k} if kind == "fetch" else {"value": k},
                            equals={"text" if kind == "fetch" else "value": k},
                        )
                        for k in keys
                    ],
                )
        await check(
            "documents",
            [
                Task(
                    id=str(i),
                    type="document",
                    input={"file": str(i)},
                    equals={"words": 3},
                )
                for i in range(1000)
            ],
        )
        await check(
            "sheets",
            [
                Task(id=k, type="xlsx", input={"file": k}, equals={"rows": 1})
                for k in files
                if k.startswith("sheet")
            ],
        )
        for n in (100, 1000):
            rows = json.loads(
                json.dumps(
                    [
                        dict(name=f" Product {i} ", score=i, active=i % 2 == 0)
                        for i in range(n)
                    ]
                )
            )
            result = await run_mission(
                e,
                dict(
                    sources=[dict(name="catalog", items=rows)],
                    constraints={"active": True},
                    operators=[
                        dict(op="map", field="name", as_field="name"),
                        dict(op="validate", fields=["score"]),
                    ],
                    ranking={"score": 1},
                    top_k=10,
                ),
            )
            assert [r["name"] for r in result["results"]] == [
                f"product {i}" for i in range(n - 2, n - 22, -2)
            ]
            log(
                "products" if n == 100 else "json",
                n=n,
                returned=10,
                seconds=result["profile"]["runtime_s"],
                ranking_agreement=1,
            )
        rng = random.Random(31)
        for repeat in range(3):
            kinds = ["fetch", "form"]
            rng.shuffle(kinds)
            results = []
            for kind in kinds:
                data = await check(
                    kind,
                    [
                        Task(
                            id=i,
                            type=kind,
                            input={"source": i} if kind == "fetch" else {"value": i},
                        )
                        for i in "abcd"
                    ],
                )
                results.append(
                    [
                        data[i]["data"]["value" if kind == "form" else "text"]
                        for i in "abcd"
                    ]
                )
            assert results[0] == results[1] == list("abcd")

        async def score(a, parents):
            return {"value": parents["doc"]["words"] + len(parents["net"]["text"])}

        e.registry["score"] = score
        mixed = [
            Task(id="doc", type="document", input={"file": "0"}),
            Task(id="net", type="fetch", input={"source": "a"}),
            Task(id="score", type="score", deps=["doc", "net"]),
            Task(id="low", input={"value": 1}),
            Task(
                id="rank", type="sort", deps=["score", "low"], equals={"items": [1, 4]}
            ),
            Task(id="aggregate", type="count", deps=["rank"], equals={"count": 1}),
        ]
        await check("mixed", mixed)
        job = e.create(
            Mission(
                tasks=[
                    Task(id="discover", type="fetch", input={"source": "index"}),
                    Task(id="pending", input={"seconds": 0.5}),
                ]
            )
        )
        task = asyncio.create_task(job.run())
        while "discover" not in job.results and not task.done():
            await asyncio.sleep(0.002)
        keys = json.loads(job.results["discover"]["data"]["text"])
        assert keys == ["a", "b"]
        job.extend(
            [
                Task(
                    id=k,
                    type="fetch",
                    input={"source": k},
                    deps=["discover"],
                    equals={"text": k},
                )
                for k in keys
            ]
        )
        assert all("data" in v for v in (await task).values()) and len(job.results) == 4
        log("expansion", n=len(job.results))
        m = Mission(
            tasks=mixed
            + [Task(id="slow", deps=["aggregate"], input={"seconds": 0.3, "value": 7})]
        )
        job = e.create(m)
        task = asyncio.create_task(job.run())
        while "aggregate" not in job.results and not task.done():
            await asyncio.sleep(0.005)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        fresh = Engine(root / "memory.db", files, e.urls)
        fresh.registry["score"] = score
        after = fresh.create(m, job.id)
        restored = len(after.results)
        assert restored == 1 and all("data" in v for v in (await after.run()).values())
        log("recovery", restored=restored, n=len(after.results))
        fresh.mem.db.close()
        e.mem.db.close()


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as tmp,
        ThreadingHTTPServer(("127.0.0.1", 0), Site) as server,
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        asyncio.run(main(Path(tmp), f"http://127.0.0.1:{server.server_port}/"))
