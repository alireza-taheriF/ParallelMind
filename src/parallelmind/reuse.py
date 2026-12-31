"""Read-only sharing inside one trusted principal and policy epoch."""

import asyncio
import hashlib
import json
import time


class Flights:
    def __init__(self):
        self.pending = {}
        self.avoided = 0

    async def read(self, key, load):
        entry = self.pending.get(key)
        if entry is None or entry[0].done():
            entry = self.pending[key] = [asyncio.create_task(load()), 0]
        else:
            self.avoided += 1
        entry[1] += 1
        try:
            return await asyncio.shield(entry[0])
        finally:
            entry[1] -= 1
            if not entry[1]:
                if self.pending.get(key) is entry:
                    self.pending.pop(key)
                if not entry[0].done():
                    entry[0].cancel()
                await asyncio.gather(entry[0], return_exceptions=True)


def digest(v):
    return hashlib.sha256(
        json.dumps(v, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


class Changes:
    """Commit fingerprints after successful processing. Inputs never stored."""

    def __init__(self, db, scope, version, ttl=86400, quota=10000):
        if not scope or not version or min(ttl, quota) <= 0:
            raise ValueError("require scope, version, TTL and quota")
        self.ns = digest([scope, version])
        self.db, self.ttl, self.quota = db, ttl, quota
        db.execute(
            "create table if not exists changes(ns text,k text,fp text,expires real,primary key(ns,k))"
        )

    def changed(self, key, value):
        return not self.db.execute(
            "select 1 from changes where ns=? and k=? and fp=? and expires>?",
            (self.ns, digest(key), digest(value), time.time()),
        ).fetchone()

    def commit(self, key, value):
        now = time.time()
        with self.db:
            self.db.execute(
                "delete from changes where ns=? and expires<=?", (self.ns, now)
            )
            self.db.execute(
                "insert or replace into changes values(?,?,?,?)",
                (self.ns, digest(key), digest(value), now + self.ttl),
            )
            self.db.execute(
                "delete from changes where rowid in (select rowid from changes where ns=? order by expires desc limit -1 offset ?)",
                (self.ns, self.quota),
            )

    def clear(self):
        with self.db:
            self.db.execute("delete from changes where ns=?", (self.ns,))
