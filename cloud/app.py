"""Single-owner HTTPS gateway for the bounded ParallelMind cloud workflows."""

import asyncio
import logging
import os
import secrets
from contextlib import asynccontextmanager, suppress
from typing import Literal
from uuid import UUID, uuid4

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict, Field, model_validator

from parallelmind.boards import discover

LOG = logging.getLogger("pm.cloud")


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    request_key: UUID
    kind: Literal["topk", "boards", "verify"]
    values: list[int] = Field(default_factory=list, max_length=10000)
    k: int = Field(default=10, ge=1, le=100)

    @model_validator(mode="after")
    def check_inputs(self):
        if bool(self.values) != (self.kind == "topk"):
            raise ValueError("Only topk requires values")
        return self


async def execute(spec):
    if spec["kind"] == "topk":
        numbers = set(spec["values"])
        return {
            "unique": len(numbers),
            "items": sorted(numbers, reverse=True)[: spec["k"]],
        }
    data = await discover(
        {
            "weights": {
                "machine learning": 3,
                "ML": 2,
                "inference": 2,
                "reinforcement learning": 3,
            },
            "mode_bonus": {"remote": 3, "regional_remote": 2, "conditional": 1},
        },
        check=spec["kind"] == "verify",
    )
    if data["summary"]["network_errors"]:
        raise RuntimeError("incomplete feeds")
    return {key: data[key] for key in ("summary", "results", "profile")}


class Queue:
    def __init__(self, dsn):
        self.pool = AsyncConnectionPool(
            dsn,
            min_size=1,
            max_size=3,
            open=False,
            timeout=8,
            kwargs={
                "row_factory": dict_row,
                "prepare_threshold": None,
                "connect_timeout": 6,
                "autocommit": True,
            },
        )

    async def submit(self, job):
        spec = job.model_dump(mode="json", exclude={"request_key"})
        async with self.pool.connection() as db, db.transaction():
            await db.execute("select pg_advisory_xact_lock(503405)")
            row = await (
                await db.execute(
                    "select id,state,spec from pm_cloud.jobs where request_key=%s",
                    (job.request_key,),
                )
            ).fetchone()
            if row:
                if row.pop("spec") != spec:
                    raise HTTPException(409, "request_key already in use")
                return row
            count = await (
                await db.execute(
                    "select count(*) as n from pm_cloud.jobs where state in ('queued','running')"
                )
            ).fetchone()
            if count["n"] >= 50:
                raise HTTPException(429, "queue full")
            return await (
                await db.execute(
                    "insert into pm_cloud.jobs(id,request_key,spec) values (%s,%s,%s) returning id,state",
                    (uuid4(), job.request_key, Jsonb(spec)),
                )
            ).fetchone()

    async def read(self, job_id, cancel=False):
        async with self.pool.connection() as db:
            if cancel:
                await db.execute(
                    """update pm_cloud.jobs set state='cancelled', updated=now(), lease=null
                       where id=%s and state in ('running','queued')""",
                    (job_id,),
                )
            row = await (
                await db.execute(
                    "select id,state,attempts,created,updated,result from pm_cloud.jobs where id=%s",
                    (job_id,),
                )
            ).fetchone()
            if not row:
                raise HTTPException(404, "unknown mission")
            return row

    async def claim(self):
        async with self.pool.connection() as db, db.transaction():
            await db.execute("select pg_advisory_xact_lock(503405)")
            await db.execute("""update pm_cloud.jobs set state='failed',updated=now(),lease=null
                where state='running' and deadline<now() and attempts>=3""")
            return await (
                await db.execute(
                    """
                update pm_cloud.jobs set state='running',updated=now(),lease=%s,
                attempts=attempts+1,deadline=now()+interval '150 seconds'
                where id=(select id from pm_cloud.jobs
                    where (state='queued' or (state='running' and deadline<now()))
                    and not exists(select 1 from pm_cloud.jobs where state='running' and deadline>=now())
                    order by created limit 1 for update skip locked)
                returning id,lease,spec""",
                    (uuid4(),),
                )
            ).fetchone()

    async def finish(self, item, state, result):
        async with self.pool.connection() as db:
            await db.execute(
                """update pm_cloud.jobs set state=%s, result=%s, updated=now(),
                lease=null where id=%s and lease=%s and state='running'""",
                (state, Jsonb(result), item["id"], item["lease"]),
            )

    async def worker(self, wake):
        next_cleanup = 0
        while True:
            try:
                now = asyncio.get_running_loop().time()
                if now >= next_cleanup:
                    async with self.pool.connection() as db:
                        await db.execute("""delete from pm_cloud.jobs where
                            state in ('done','cancelled','failed') and updated<now()-interval '24 hours'""")
                    next_cleanup = now + 3600
                wake.clear()
                item = await self.claim()
                if not item:
                    with suppress(TimeoutError):
                        await asyncio.wait_for(wake.wait(), 10)
                    continue
                try:
                    result = await asyncio.wait_for(execute(item["spec"]), 120)
                except Exception as exc:
                    await self.finish(item, "failed", {"error": type(exc).__name__})
                else:
                    await self.finish(item, "done", result)
            except Exception as exc:
                LOG.error("queue unavailable: %s", type(exc).__name__)
                await asyncio.sleep(5)


def build(dsn, token, hostname):
    if len(token) < 32 or not token.isascii():
        raise ValueError("Set a long random PM_TOKEN")
    queue = Queue(dsn)
    wake = asyncio.Event()
    mcp = FastMCP(
        "ParallelMind Cloud",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[hostname],
            allowed_origins=["https://" + hostname],
        ),
    )

    async def submit(mission: Job) -> dict:
        """Queue topk over integers or public boards/verify. Reuse the UUID on retries."""
        response = await queue.submit(mission)
        wake.set()
        return response

    async def status(mission_id: UUID) -> dict:
        """Read mission state and any completed results."""
        return await queue.read(mission_id)

    async def cancel(mission_id: UUID) -> dict:
        """Cancel queued work or discard any in-flight result."""
        return await queue.read(mission_id, True)

    for fn in (submit, status, cancel):
        mcp.tool(name="parallelmind_" + fn.__name__)(fn)
    transport = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(app):
        await queue.pool.open(wait=True, timeout=15)
        try:
            async with queue.pool.connection() as db:
                await db.execute("select id from pm_cloud.jobs limit 0")
            async with mcp.session_manager.run():
                task = asyncio.create_task(queue.worker(wake))
                try:
                    yield
                finally:
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
        finally:
            await queue.pool.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    from cloud.oauth import install

    base = "https://" + hostname
    callback = os.getenv("PM_CALLBACK")
    provider = install(app, queue.pool, base, token, callback) if callback else None

    @app.middleware("http")
    async def auth(request: Request, call_next):
        path = request.url.path
        if request.method == "POST":
            length = request.headers.get("content-length", "")
            if not length.isdigit() or len(length) > 7 or int(length) > 256000:
                return JSONResponse(
                    {"detail": "bounded body required"}, status_code=413
                )
        if provider and path == "/token":
            await request.body()
            form = await request.form()
            if any(v != provider.resource for v in form.getlist("resource")):
                return JSONResponse({"error": "invalid_target"}, status_code=400)
        if path != "/healthz" and not (
            provider
            and path
            in {
                "/.well-known/oauth-authorization-server",
                "/.well-known/oauth-protected-resource",
                "/.well-known/oauth-protected-resource/mcp",
                "/approve",
                "/authorize",
                "/token",
            }
        ):
            hdr = request.headers.get("authorization", "")
            if not secrets.compare_digest(hdr.encode(), ("Bearer " + token).encode()):
                access = None
                if provider and path == "/mcp" and hdr.startswith("Bearer "):
                    access = await provider.lookup(hdr[7:], "access")
                if not access or access.get("resource") != base + "/mcp":
                    return JSONResponse(
                        {"detail": "unauthorized"},
                        status_code=401,
                        headers={
                            "WWW-Authenticate": f'Bearer resource_metadata="{base}/.well-known/oauth-protected-resource/mcp", scope="missions"'
                        },
                    )
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/healthz")
    async def health():
        return {"status": "up"}

    app.post("/missions", status_code=202)(submit)
    app.get("/missions/{mission_id}")(status)
    app.post("/missions/{mission_id}/cancel")(cancel)
    app.mount("/", transport)
    return app


def create_app():
    dsn = os.environ["PM_DATABASE_URL"]
    config = psycopg.conninfo.conninfo_to_dict(dsn)
    if config.get("sslmode") not in ("require", "verify-ca", "verify-full"):
        raise ValueError("Use TLS for the cloud database")
    return build(dsn, os.environ["PM_TOKEN"], os.environ["RENDER_EXTERNAL_HOSTNAME"])
