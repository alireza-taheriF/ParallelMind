"""Private spawn-only numeric workers. Only bounded JSON frames cross the pipe."""

import asyncio
import json
import multiprocessing as mp
import secrets
import time
from multiprocessing.connection import answer_challenge, deliver_challenge

from .compiler import Range
from .kernel import chunk


def send(pipe, **fields):
    pipe.send_bytes(json.dumps(fields, allow_nan=False).encode())


def receive(pipe):
    return json.loads(pipe.recv_bytes(8192))


def worker(pipe, key):
    answer_challenge(pipe, key)
    deliver_challenge(pipe, key)
    send(pipe, protocol=4, capability="range")

    async def loop():
        while True:
            try:
                job = receive(pipe)
            except EOFError:
                return
            r = Range.model_validate(job["r"])
            i, n, w = job["i"], job["n"], job["w"]
            if not (0 <= i < i + n <= r.count and n <= 4096 and 1 <= w <= 256):
                return
            task = asyncio.create_task(chunk(r, i, n, w))
            while not task.done():
                await asyncio.wait([task], timeout=0.5)
                if not task.done():
                    send(pipe, lease=job["lease"], beat=True)
            send(pipe, lease=job["lease"], value=task.result())

    try:
        asyncio.run(loop())
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        pipe.close()


class Pool:
    def __init__(self, size, timeout=15):
        if not 1 <= size <= 8 or timeout <= 0:
            raise ValueError("invalid pool")
        self.ctx = mp.get_context("spawn")
        self.workers = {}
        self.idle = asyncio.Queue()
        self.retries = 0
        self.timeout = timeout
        try:
            for i in range(size):
                self.spawn(i)
                self.idle.put_nowait(i)
        except BaseException:
            self.close()
            raise

    def spawn(self, i):
        key = secrets.token_bytes(32)
        parent, child = self.ctx.Pipe()
        p = self.ctx.Process(target=worker, args=(child, key), daemon=True)
        p.start()
        child.close()
        self.workers[i] = [p, parent, time.monotonic(), None]
        deliver_challenge(parent, key)
        answer_challenge(parent, key)
        if receive(parent) != {"protocol": 4, "capability": "range"}:
            raise ValueError("registration failed")

    def drop(self, i):
        p, pipe, *_ = self.workers.pop(i)
        pipe.close()
        if p.is_alive():
            p.terminate()
        p.join(2)
        if p.is_alive():
            p.kill()
            p.join()
        p.close()

    def close(self):
        for i in list(self.workers):
            self.drop(i)

    def health(self):
        return [
            dict(
                slot=i,
                alive=p.is_alive(),
                busy=lease is not None,
                last_contact_s=time.monotonic() - ts,
                capability="range",
                pool_retries=self.retries,
            )
            for i, (p, _, ts, lease) in self.workers.items()
        ]

    async def run(self, r, i, n, width):
        for attempt in range(2):
            slot = await self.idle.get()
            try:
                info = self.workers[slot]
                pipe = info[1]
                lease = info[3] = secrets.token_hex(12)
                info[2] = time.monotonic()
                deadline = (
                    info[2] + self.timeout + (n + width - 1) // width * r.wait_ms / 1000
                )
                send(pipe, r=r.model_dump(), i=i, n=n, w=width, lease=lease)
                while True:
                    if time.monotonic() > min(deadline, info[2] + self.timeout):
                        raise TimeoutError()
                    if not pipe.poll():
                        await asyncio.sleep(0.004)
                        continue
                    report = receive(pipe)
                    if report["lease"] != lease:
                        raise ValueError("stale result")
                    info[2] = time.monotonic()
                    if type(report.get("value")) is int:
                        info[3] = None
                        return report["value"]
            except (EOFError, OSError, ValueError, asyncio.CancelledError) as exc:
                self.drop(slot)
                self.spawn(slot)
                if attempt or isinstance(exc, asyncio.CancelledError):
                    raise
                self.retries += 1
            finally:
                if slot in self.workers:
                    self.idle.put_nowait(slot)
