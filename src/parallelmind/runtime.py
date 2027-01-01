import asyncio
import csv
import hashlib
import io
import json
import math
import multiprocessing
import sqlite3
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import AsyncExitStack
from functools import lru_cache
from pathlib import Path

import httpx
import psutil

from .core import Mission, Run, execute, graph, validate
from .network import Network
from .profile import Profile
from .scheduling import Budgets, distances


def digest(x):
    return hashlib.sha256(
        json.dumps(x, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def cpu(n):
    return sum(math.isqrt(i) for i in range(min(5000000, max(0, int(n)))))


@lru_cache
def pool():
    try:
        available = len(psutil.Process().cpu_affinity())
    except (AttributeError, psutil.Error):
        available = psutil.cpu_count() or 1
    return ProcessPoolExecutor(
        max(1, min(2, available)), mp_context=multiprocessing.get_context("spawn")
    )


class Memory:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript("""CREATE TABLE IF NOT EXISTS claims(k TEXT PRIMARY KEY);
  CREATE TABLE IF NOT EXISTS history(id TEXT PRIMARY KEY,plan TEXT,state TEXT,n INT,errors INT,elapsed REAL,peak INT,rss INT);
  CREATE TABLE IF NOT EXISTS cache(k TEXT PRIMARY KEY,v TEXT,expiry REAL);
  CREATE TABLE IF NOT EXISTS timings(kind TEXT PRIMARY KEY,avg REAL);
  CREATE TABLE IF NOT EXISTS checkpoints(run TEXT,k TEXT,v TEXT,PRIMARY KEY(run,k));""")

    def get(self, k):
        row = self.db.execute(
            "select v from cache where k=? and expiry>?", (k, time.time())
        ).fetchone()
        if row:
            return json.loads(row[0])

    def history(self):
        return self.db.execute(
            "select * from history order by rowid desc limit 25"
        ).fetchall()

    def invalidate(self):
        with self.db:
            self.db.execute("delete from cache")


def read(path, kind):
    with path.open("rb") as f:
        b = f.read(4000001)
    if len(b) > 4000000:
        raise ValueError()
    if kind == "document":
        return {"words": len(b.decode().split())}
    if kind == "json":
        return {"keys": list(json.loads(b))[:100]}
    if kind == "csv":
        rows = csv.reader(io.StringIO(b.decode()))
    else:
        import zipfile

        import openpyxl

        if (
            sum(i.file_size for i in zipfile.ZipFile(io.BytesIO(b)).infolist())
            > 16000000
        ):
            raise ValueError()
        book = openpyxl.load_workbook(
            io.BytesIO(b), read_only=True, data_only=True, keep_links=False
        )
        rows = book.active.values
    header = next(rows)
    return {"columns": len(header), "rows": sum(1 for _ in rows)}


class Engine:
    def __init__(
        self,
        path=":memory:",
        files=None,
        urls=None,
        browser=None,
        reason=None,
        tokens=0,
        *,
        budgets=None,
        network=None,
        trust_env=False,
        artifacts=None,
    ):
        start = time.perf_counter()
        self.mem = Memory(path)
        self.files = files or {}
        self.urls = urls or {}
        self.browser = browser
        self.reason = reason
        self.tokens = tokens
        self.calls = self.spent = self.cost = 0
        self.budgets = budgets or Budgets()
        self.network = network or Network(trust_env)
        self.artifacts = Path(artifacts) if artifacts else None
        self.locks = {}

        self.latency = 0
        self.registry = {}
        self.workflows = {}
        self.grants = {}
        self.semantic_match = None
        self.semantic_entries = []
        self.fallbacks = {}
        self.init_s = time.perf_counter() - start

    def approve(self, tasks, callback):
        """Trusted SDK only. Bind one host callback to exact, terminal requests."""
        for t in tasks:
            if (
                t.effect == "read"
                or not t.key
                or t.deps
                or t.retries
                or t.type != "approved"
            ):
                raise ValueError("unsafe grant")
            self.grants[digest(t.model_dump())] = callback

    def kinds(self):
        return (
            (["approved"] if self.grants else [])
            + [
                "delay",
                "count",
                "cpu",
                "sort",
                "filter",
                "dedup",
                "normalize",
                "batch",
                "lookup",
                *self.registry,
            ]
            + (["document", "csv", "xlsx", "json"] if self.files else [])
            + (["fetch"] if self.urls else [])
            + (["form"] if self.browser else [])
            + (["semantic"] if self.reason else [])
        )

    def plan(self, m):
        tasks = graph(m)
        groups = {}
        for t in m.tasks:
            if t.type not in self.kinds():
                raise ValueError("unsupported type")
            groups.setdefault(t.type, []).append(t.id)
        fingerprints = {}
        for t in m.tasks:
            if t.effect == "read":
                fingerprints.setdefault(
                    digest(t.model_dump(exclude={"id"})), []
                ).append(t.id)
        return {
            "critical_cost": distances(
                tasks, dict(self.mem.db.execute("select * from timings"))
            ),
            "strategy": m.strategy if m.adaptive else "fixed",
            "reuse": self.aliases(m),
            "duplicates": [v[:20] for v in fingerprints.values() if len(v) > 1],
            "groups": groups,
            "roots": [t.id for t in m.tasks if not t.deps],
            "shared": sorted({k for t in m.tasks for k in t.locks}),
            "semantic": groups.get("semantic", []),
        }

    def aliases(self, m):
        known = {}
        aliases = {}
        for t in m.tasks:
            if (
                t.type in self.registry
                or t.effect != "read"
                or t.permissions
                or t.deps
                or t.locks
                or t.deadline is not None
                or t.retries
                or m.stop_after < len(m.tasks)
            ):
                continue
            if t.type == "cpu" or (t.type == "fetch" and t.key):
                token = digest(t.model_dump(exclude={"id"}))
                if token in known:
                    aliases[t.id] = known[token]
                known.setdefault(token, t.id)
        return aliases

    async def dispatch(self, t, p):
        a = t.input
        k = t.type
        if k in self.registry:
            try:
                return await self.registry[k](a, p)
            except (OSError, httpx.TransportError):
                if k not in self.fallbacks:
                    raise
                return await self.fallbacks[k](a, p)
        if k == "cpu":
            return {
                "value": await asyncio.get_running_loop().run_in_executor(
                    pool(), cpu, a["n"]
                )
            }
        if k in ("document", "xlsx", "json", "csv"):
            return await asyncio.to_thread(read, Path(self.files[a["file"]]), k)
        if k == "lookup":
            return {
                "seconds": self.mem.db.execute(
                    "select avg from timings where kind=?", (a["kind"],)
                ).fetchone()
            }
        if k == "fetch":
            url = self.urls[a["source"]]
            start = time.monotonic()
            async with self.network.session():
                body, _ = await self.network.get(url, cap=500000)
            self.latency = time.monotonic() - start
            return {"text": body.decode()}
        if k == "form":
            return await self.browser.form(a["value"])
        if k == "semantic":
            if self.semantic_match:
                for items, previous in reversed(self.semantic_entries):
                    if self.semantic_match(items, a["items"], previous):
                        return {"items": json.loads(json.dumps(previous))}
            budget = int(a["budget"])
            if not 0 < budget <= self.tokens:
                raise PermissionError()
            self.tokens -= budget
            self.calls += 1
            result, used, cost = await self.reason(
                json.dumps(a["items"])[:8000], budget
            )
            if not 0 <= used <= budget:
                raise ValueError()
            if self.semantic_match:
                validate(t, {"items": result})
                self.semantic_entries = (
                    self.semantic_entries + [(a["items"], result)]
                )[-32:]
            self.spent += used
            self.cost += cost
            self.tokens += budget - used
            return {"items": result}
        if k in ("sort", "filter", "dedup", "normalize", "batch"):
            values = a.get("items", [v.get("value", v) for v in p.values()])
            if k == "sort":
                values = sorted(values)
            if k == "dedup":
                values = list(dict.fromkeys(values))
            if k == "filter":
                values = [x for x in values if x >= a["min"]]
            if k == "normalize":
                values = [str(x).strip().casefold() for x in values]
            return {"items": values}
        return await execute(t, p)

    def create(self, m, checkpoint=None):
        p = Profile()
        with p.span("planning"):
            self.plan(m)
            job = Job(self, m, checkpoint)
        job.profile = p
        job.queued = {}
        return job


class Job(Run):
    def __init__(self, engine, m, checkpoint):
        super().__init__(m, engine.dispatch)
        self.engine = engine
        self.mem = engine.mem
        self.started = time.monotonic()
        self.hits = 0
        self.safe = {}
        self.dead_letters = {}
        self.aliases = engine.aliases(m)
        self.followers = {}
        for a, b in self.aliases.items():
            self.followers.setdefault(b, []).append(a)
        self.plan_hash = digest(m.model_dump())
        self.estimates = dict(self.mem.db.execute("select * from timings"))
        if checkpoint and any(t.effect != "read" for t in m.tasks):
            raise PermissionError("reconcile writes before recovery")
        if checkpoint:
            if not self.mem.db.execute(
                "select 1 from history where id=? and plan=?",
                (checkpoint, self.plan_hash),
            ).fetchone():
                raise ValueError("resupply identical mission")
            self.id = checkpoint
            ids = {digest(i): i for i in self.tasks}
            for k, v in self.mem.db.execute(
                "select k,v from checkpoints where run=?", (checkpoint,)
            ):
                k = ids[k]
                self.results[k] = json.loads(v)
                self.events.append((k, time.monotonic()))

    def extend(self, tasks):
        self.engine.plan(
            Mission(tasks=self.m.tasks + tasks, memory_mb=self.m.memory_mb)
        )
        super().extend(tasks)
        self.plan_hash = digest(self.m.model_dump())

    def reusable(self, t):
        return (
            t.type in ("delay", "cpu")
            and not t.deps
            and (t.type == "cpu" or type(t.input.get("value")) == int)
            and t.type not in self.engine.registry
        )

    def rebuild(self):
        super().rebuild()
        for alias, leader in self.aliases.items():
            if alias in self.results or alias in self.running:
                continue
            self.left[alias] = 1
        if self.aliases:
            import heapq

            self.ready = [
                entry for entry in self.ready if entry[-1] not in self.aliases
            ]
            heapq.heapify(self.ready)
            for alias, leader in self.aliases.items():
                if alias not in self.results and leader in self.results:
                    self.copy_result(alias, self.results[leader])

    def copy_result(self, alias, r):
        from copy import deepcopy

        self.hits += 1
        self.finish(alias, dict(deepcopy(r), seconds=0, retries=0))

    def enqueue(self, i):
        self.queued[i] = time.perf_counter()
        super().enqueue(i)

    async def one(self, t):
        async with self.engine.budgets.reserve(t.type, t.locks):
            return await self.measured(t)

    async def measured(self, t):
        p = self.profile
        start = time.perf_counter()
        lane = id(asyncio.current_task()) % 1000000000
        p.emit("queue", self.queued[t.id], start, lane)
        stage = {
            "fetch": "network",
            "semantic": "model_callback",
            "form": "browser",
            "sort": "ranking",
            "filter": "filtering",
            "dedup": "deduplication",
            "csv": "parsing",
            "xlsx": "parsing",
            "json": "parsing",
            "document": "parsing",
        }.get(t.type, "operation")
        try:
            result = await self.perform(t)
            if "data" in result:
                p.useful()
                if t.type == "fetch":
                    p.bytes += len(result["data"].get("text", "").encode())
            return result
        finally:
            end = time.perf_counter()
            p.emit(stage, start, end, lane, "work")
            p.path[t.id] = (
                end - start + max((p.path.get(i, 0) for i in t.deps), default=0)
            )

    async def perform(self, t):
        if t.deadline and time.time() >= t.deadline:
            return {"error": "TimeoutError"}
        if t.type == "approved":
            callback = self.engine.grants.get(digest(t.model_dump()))
            if not callback:
                return {"error": "Denied"}
            try:
                with self.mem.db:
                    self.mem.db.execute(
                        "insert into claims values(?)", (digest(t.key),)
                    )
            except sqlite3.IntegrityError:
                return {"error": "AlreadyClaimed"}
            try:
                async with asyncio.timeout(t.timeout):
                    data = await callback(t.model_copy(deep=True))
                    validate(t, data)
                    return {"data": data, "seconds": 0, "retries": 0}
            except Exception:
                return {"error": "ReconcileWithHost"}
        if t.effect != "read" or t.permissions:
            return {"error": "Denied"}
        if not self.reusable(t) or not (self.m.cache or t.key):
            return await super().one(t)
        key = digest([1, t.model_dump(exclude={"id"})])
        async with self.engine.locks.setdefault(key[:2], asyncio.Lock()):
            hit = self.safe.get(key) or (self.mem.get(key) if self.m.cache else None)
            if hit:
                self.hits += 1
                return dict(data=hit, seconds=0, retries=0)
            r = await super().one(t)
            if "data" in r:
                self.safe[key] = r["data"]
                if self.m.cache:
                    self.mem.db.execute(
                        "replace into cache values(?,?,?)",
                        (key, json.dumps(r["data"]), time.time() + 3600),
                    )
            return r

    def finish(self, i, r):
        self.profile.count["failed" if "error" in r else "successful"] += 1
        self.profile.count["retries"] += r.get("retries", 0)
        super().finish(i, r)
        for alias in self.followers.get(i, []):
            if alias not in self.results:
                self.copy_result(alias, r)
        t = self.tasks[i]
        if "error" in r:
            self.dead_letters[i] = r["error"]
        if "data" in r:
            self.mem.db.execute(
                "insert into timings values(?,?) on conflict(kind) do update set avg=0.9*avg+0.1*excluded.avg",
                (t.type, r["seconds"]),
            )
            if self.reusable(t):
                self.mem.db.execute(
                    "replace into checkpoints values(?,?,?)",
                    (self.id, digest(i), json.dumps(r)),
                )
        if len(self.results) % 128 == 0:
            self.save()

    def save(self):
        with self.mem.db:
            self.mem.db.execute(
                "replace into history values(?,?,?,?,?,?,?,?)",
                (
                    self.id,
                    self.plan_hash,
                    self.state,
                    len(self.results),
                    sum("error" in v for v in self.results.values()),
                    time.monotonic() - self.started,
                    self.peak,
                    psutil.Process().memory_info().rss,
                ),
            )

    async def run(self):
        self.save()
        try:
            async with AsyncExitStack() as stack:
                if any(t.type == "fetch" for t in self.tasks.values()):
                    await stack.enter_async_context(self.engine.network.session())
                return await super().run()
        finally:
            self.save()
            self.profile.count["hits"] = self.hits
            self.metrics = self.profile.report(self.m.workers)
            self.metrics.update(
                runtime_init_s=self.engine.init_s,
                cache_hit_ratio=self.hits / max(1, len(self.results)),
            )
