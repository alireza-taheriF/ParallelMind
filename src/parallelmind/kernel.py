"""Durable lazy read-only ranges. A single coordinator commits completed chunks."""

import asyncio
import sqlite3
import time
import uuid

from .compiler import Program, compile_program
from .policy import Admission


async def compute(r, i):
    if r.wait_ms:
        await asyncio.sleep(r.wait_ms / 1000)
    else:
        await asyncio.sleep(0)
    n = i + r.start
    return (
        n * n
        if r.operation == "square"
        else int(n % 2 == 0)
        if r.operation == "even"
        else n
    )


async def chunk(r, start, size, width):
    if not r.wait_ms:
        # No I/O to overlap. Yield once per bounded chunk, not per integer.
        await asyncio.sleep(0)
        values = range(start + r.start, start + r.start + size)
        if r.operation == "identity":
            return sum(values)
        if r.operation == "square":
            return sum(v * v for v in values)
        return sum(v % 2 == 0 for v in values)
    total = 0
    for i in range(start, start + size, width):
        total += sum(
            await asyncio.gather(
                *(compute(r, n) for n in range(i, min(i + width, start + size)))
            )
        )
    return total


class Kernel:
    def __init__(self, path, slots=32, missions=8, policy="fair", runner=None):
        if min(slots, missions) < 1:
            raise ValueError("positive limits required")
        self.slots, self.missions = slots, missions
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""PRAGMA journal_mode=WAL;
  CREATE TABLE IF NOT EXISTS queue(id TEXT PRIMARY KEY,spec TEXT,status TEXT,priority INT,cursor INT,total TEXT,due REAL,deadline REAL,turn REAL DEFAULT 0,epoch INT DEFAULT 0);
  CREATE INDEX IF NOT EXISTS schedule ON queue(status,turn,due);
  """)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS costs(kind TEXT PRIMARY KEY,ema REAL,attempts INT,errors INT)"
        )
        self.policy = Admission(policy, slots) if isinstance(policy, str) else policy
        self.limit = getattr(self.policy, "limit", slots)
        self.runner = runner or chunk
        self.admission_s = 0
        self.active = {}
        self.running = 0
        self.peak = 0
        self.stop = asyncio.Event()
        self.completed = 0
        self.waiters = {}
        self.started = time.monotonic()

    def submit(self, spec, *, continuous=False):
        p, _ = compile_program(spec)
        r = p.iterate
        if not r:
            raise ValueError("durable submission requires iterate")
        if r.refresh_seconds and not continuous:
            raise PermissionError("explicit continuous opt-in required")
        if p.min_results > r.count:
            raise ValueError("minimum exceeds count")
        p.limits.stage_tokens = {}
        p.objective = "numeric range"
        now = time.time()
        key = uuid.uuid4().hex
        end = min(
            now + p.limits.seconds,
            p.deadline if p.deadline is not None else float("inf"),
            r.expires if r.expires is not None else float("inf"),
        )
        with self.db:
            self.db.execute(
                "insert into queue(id,spec,status,priority,cursor,total,due,deadline) values(?,?,'queued',?,0,'0',?,?)",
                (key, p.model_dump_json(), r.priority, now, end),
            )
        return key

    def notify(self):
        for key, event in list(self.waiters.items()):
            if self.status(key)["state"] not in ("queued", "paused"):
                event.set()

    async def wait(self, key):
        if key in self.waiters:
            raise ValueError("already waiting")
        event = self.waiters[key] = asyncio.Event()
        try:
            self.notify()
            await event.wait()
            return self.status(key)
        except asyncio.CancelledError:
            self.control(key, "cancel")
            raise
        finally:
            self.waiters.pop(key, None)

    def purge(self, older_than):
        """Explicit retention for terminal states, measured from scheduling timestamp."""
        with self.db:
            return self.db.execute(
                "delete from queue where status in ('finished','cancelled','expired','failed') and due<?",
                (older_than,),
            ).rowcount

    def status(self, key):
        row = self.db.execute("select * from queue where id=?", (key,)).fetchone()
        if row is None:
            raise KeyError("unknown mission")
        p = Program.model_validate_json(row["spec"])
        return dict(
            id=key,
            state=row["status"],
            completed=row["cursor"],
            remaining=p.iterate.count - row["cursor"],
            sum=int(row["total"]),
            epoch=row["epoch"],
            running=self.active.get(key, (0,))[0],
        )

    def control(self, key, action):
        target = {"pause": "paused", "resume": "queued", "cancel": "cancelled"}[action]
        allowed = {
            "pause": ("queued",),
            "resume": ("paused", "paused"),
            "cancel": ("queued", "paused", "sleeping"),
        }[action]
        with self.db:
            self.db.execute(
                "update queue set status=? where id=? and status in ("
                + ",".join("?" for _ in allowed)
                + ")",
                (target, key, *allowed),
            )
        if key in self.active and action != "resume":
            self.active[key][1].cancel()
        self.notify()
        return self.status(key)

    def snapshot(self):
        return dict(
            missions=self.db.execute(
                "select count(*) from queue where status='queued'"
            ).fetchone()[0],
            active=len(self.active),
            running=self.running,
            limit=self.limit,
            peak=self.peak,
            completed=self.completed,
            throughput=self.completed / max(0.001, time.monotonic() - self.started),
        )

    async def execute(self, row, p, width):
        key = row["id"]
        i = row["cursor"]
        r = p.iterate
        n = min(r.count - i, p.limits.batch)
        begin = time.monotonic()
        failed = False
        try:
            async with asyncio.timeout(max(0.00001, row["deadline"] - time.time())):
                value = await self.runner(r, i, n, width)
            now = time.time()
            state = (
                "queued"
                if i + n < r.count
                else "sleeping"
                if r.refresh_seconds
                else "finished"
                if r.count >= p.min_results
                else "failed"
            )
            due = now + (r.refresh_seconds if state == "sleeping" else 0)
            with self.db:
                changed = self.db.execute(
                    """update queue set cursor=?,total=?,status=?,turn=turn+?,due=? where id=? and status='queued' and cursor=?""",
                    (
                        i + n,
                        str(int(row["total"]) + value),
                        state,
                        n / (11 + r.priority),
                        due,
                        key,
                        i,
                    ),
                ).rowcount
            self.completed += n * changed
        except Exception as exc:
            failed = True
            with self.db:
                self.db.execute(
                    "update queue set status=? where id=? and status='queued'",
                    ("expired" if isinstance(exc, TimeoutError) else "failed", key),
                )

        finally:
            elapsed = time.monotonic() - begin
            self.limit = min(
                self.slots,
                max(
                    1,
                    self.policy.observe(elapsed, failed, r.count - i, len(self.active)),
                ),
            )
            with self.db:
                self.db.execute(
                    "insert into costs values(?,?,1,?) on conflict(kind) do update set ema=.8*ema+.2*excluded.ema,attempts=attempts+1,errors=errors+excluded.errors",
                    (r.operation, elapsed / n, int(failed)),
                )

    def release(self, key, task):
        self.running -= self.active.pop(key)[0]
        self.notify()
        if not task.cancelled():
            task.result()

    async def tick(self):
        tick = time.monotonic()
        now = time.time()
        with self.db:
            self.db.execute(
                "update queue set status='expired' where status='queued' and deadline<=?",
                (now,),
            )
            for row in self.db.execute(
                "select * from queue where status='sleeping' and due<=? limit 32",
                (now,),
            ).fetchall():
                p = Program.model_validate_json(row["spec"])
                end = min(
                    now + p.limits.seconds,
                    p.iterate.expires,
                    p.deadline if p.deadline is not None else float("inf"),
                )
                self.db.execute(
                    "update queue set status=?,cursor=0,total='0',epoch=epoch+1,deadline=? where id=?",
                    ("queued" if end > now else "expired", end, row["id"]),
                )
        rows = self.db.execute(
            "select rowid as seq,* from queue where status='queued' order by turn,priority desc,rowid limit ?",
            (2 * self.missions,),
        ).fetchall()
        costs = dict(self.db.execute("select kind,ema from costs"))

        def rank(row):
            r = Program.model_validate_json(row["spec"]).iterate
            return self.policy.order(
                row,
                (r.count - row["cursor"])
                * (r.wait_ms / 1000 + costs.get(r.operation, 1e-5)),
            )

        if len(rows) > 1:
            rows.sort(key=rank)
        for row in rows:
            key = row["id"]
            if key in self.active:
                continue
            if self.running >= self.limit or len(self.active) >= self.missions:
                break
            p = Program.model_validate_json(row["spec"])
            width = min(
                p.limits.workers,
                p.limits.batch,
                p.iterate.count - row["cursor"],
                self.limit - self.running,
                max(1, self.limit // min(len(rows), self.missions)),
            )
            f = asyncio.create_task(self.execute(row, p, width))
            self.active[key] = (width, f)
            self.running += width
            self.peak = max(self.peak, self.running)
            f.add_done_callback(lambda t, k=key: self.release(k, t))
        self.notify()
        self.admission_s += time.monotonic() - tick
        if self.active:
            await asyncio.wait(
                [v[1] for v in self.active.values()],
                timeout=0.05,
                return_when=asyncio.FIRST_COMPLETED,
            )
        else:
            await asyncio.sleep(0.02)

    async def serve(self):
        try:
            while not self.stop.is_set():
                await self.tick()
        finally:
            pending = [f for _, f in self.active.values()]
            for f in pending:
                f.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
