import asyncio
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from openpyxl import Workbook

from parallelmind import Engine, Mission, Task
from parallelmind.browser import Browsers
from parallelmind.service import resources, status


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(
            b"""<input><button onclick="document.querySelector('output').textContent=document.querySelector('input').value">Go</button><output></output><a download="ok" href="data:text/plain,ok">Save</a>"""
            if self.path == "/"
            else self.path.encode()
        )


async def demos(root, url):
    files = {}
    for i in range(1000):
        f = root / str(i)
        f.write_text("hello parallel world")
        files[str(i)] = f
    for i in range(3):
        for k in ["csv", "xlsx"]:
            key = k + str(i)
            f = root / (key + "." + k)
            files[key] = f
            if k == "csv":
                f.write_text("a,b\n1,2")
            else:
                w = Workbook()
                w.active.append(["a", "b"])
                w.active.append([1, 2])
                w.save(f)
    async with Browsers(url, root) as b:
        e = Engine(root / "state", files, {str(i): url + str(i) for i in range(4)}, b)

        async def check(tasks):
            r = e.create(Mission(tasks=tasks))
            data = await r.run()
            assert all("data" in v for v in data.values()), str(data)[:500]
            print(status(r), resources())

        await check(
            [
                Task(id=i, type="document", input={"file": i}, equals={"words": 3})
                for i in files
                if i.isdigit()
            ]
        )
        await check(
            [
                Task(id=i, type=i.rstrip("012"), input={"file": i}, equals={"rows": 1})
                for i in files
                if not i.isdigit()
            ]
        )
        web = [
            Task(
                id="web" + i,
                type="fetch",
                input={"source": i},
                equals={"text": "/" + i},
            )
            for i in e.urls
        ]
        forms = [
            Task(id="form" + i, type="form", input={"value": i}, equals={"value": i})
            for i in e.urls
        ]
        await check(web)
        await check(forms)
        mixed = (
            web
            + forms
            + [
                Task(id="cpu", type="cpu", input={"n": 2000000}),
                Task(id="doc", type="document", input={"file": "1"}),
            ]
        )
        await check(
            mixed
            + [
                Task(
                    id="end",
                    type="count",
                    deps=[t.id for t in mixed],
                    equals={"count": 10},
                )
            ]
        )
        m = Mission(
            workers=1,
            tasks=[
                Task(id=str(i), input={"value": i, "seconds": 0.02}) for i in range(10)
            ],
        )
        r = e.create(m)
        f = asyncio.create_task(r.run())
        await asyncio.sleep(0.08)
        f.cancel()
        await asyncio.gather(f, return_exceptions=True)
        resumed = Engine(root / "state").create(m, r.id)
        print("restored", len(resumed.results))
        assert 0 < len(resumed.results) < 10
        assert len(await resumed.run()) == 10
        print("resumed", status(resumed))


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as path,
        ThreadingHTTPServer(("127.0.0.1", 0), Site) as server,
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        asyncio.run(demos(Path(path), f"http://127.0.0.1:{server.server_port}/"))
