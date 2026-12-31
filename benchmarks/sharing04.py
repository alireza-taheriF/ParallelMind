"""Compare equal concurrent reads and validator-backed reuse on loopback."""

import asyncio
import json
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from parallelmind import Engine
from parallelmind.network import Network
from parallelmind.workflow import run_mission


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        time.sleep(0.025)
        hit = self.headers.get("if-none-match") == '"1"'
        self.send_response(304 if hit else 200)
        self.send_header("ETag", '"1"')
        self.end_headers()
        if not hit:
            self.wfile.write(b'[{"n":1}]')


async def main(url):
    rng = random.Random(11)
    for rep in range(3):
        order = [False, True]
        rng.shuffle(order)
        for share in order:
            net = Network(share=share)
            e = Engine(network=net, urls={"local": url})
            for warm in (False, True):
                before = net.flights.avoided if share else 0
                t = time.perf_counter()
                results = await asyncio.gather(
                    *(
                        run_mission(
                            e, dict(sources=[dict(name="local", snapshot=True)])
                        )
                        for _ in range(10)
                    )
                )
                assert all(r["results"] == [{"n": 1}] for r in results)
                print(
                    json.dumps(
                        dict(
                            trial=rep,
                            share=share,
                            warm=warm,
                            avoided=net.flights.avoided - before if share else 0,
                            seconds=time.perf_counter() - t,
                            conditional=sum(
                                r["profile"]["counts"].get("conditional_hits", 0)
                                for r in results
                            ),
                        )
                    )
                )
            e.mem.db.close()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Site) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        asyncio.run(main(f"http://127.0.0.1:{server.server_port}/"))
        server.shutdown()
