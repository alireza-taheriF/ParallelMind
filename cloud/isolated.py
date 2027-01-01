"""Opt-in, small invited cohorts only. Never mount in the owner service."""

import asyncio
import json
import logging
import os
import secrets
import time
from collections import deque
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from psycopg.conninfo import conninfo_to_dict

from cloud.app import build


def isolated(accounts, hostname, *, retention=24, network=False):
    if not 1 <= len(accounts) <= 4 or not 1 <= retention <= 168:
        raise ValueError("invalid capacity")
    if any(os.getenv(k) for k in ("PM_TOKEN", "PM_DATABASE_URL", "PM_CALLBACK")):
        raise ValueError("separate deployment required")
    children = []
    users = set()
    databases = set()
    tokens = set()
    for account in accounts:
        token = account["key"]
        dsn = account["dsn"]
        config = conninfo_to_dict(dsn)
        if config.get("sslmode") != "verify-full" and not config.get(
            "host", ""
        ).startswith("/"):
            raise ValueError("verify-full required")
        if (
            not config.get("user")
            or not config.get("dbname")
            or config["dbname"] in databases
            or config["user"] in users
            or token in tokens
        ):
            raise ValueError("distinct databases, roles and keys required")
        databases.add(config["dbname"])
        users.add(config["user"])
        tokens.add(token)
        children.append(
            (
                token,
                build(
                    dsn,
                    token,
                    hostname,
                    invited=True,
                    retention=retention,
                    network=network,
                ),
                deque(),
                asyncio.Semaphore(3),
            )
        )

    @asynccontextmanager
    async def lifespan(app):
        async with AsyncExitStack() as stack:
            for _, child, _, _ in children:
                await stack.enter_async_context(child.router.lifespan_context(child))
            yield

    api = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @api.middleware("http")
    async def dispatch(request: Request, call_next):
        from starlette.responses import Response

        if request.url.path == "/healthz":
            return JSONResponse({"status": "up"})
        auth = request.headers.getlist("authorization")
        route = None
        for i, (token, child, history, gate) in enumerate(children):
            if len(auth) == 1 and secrets.compare_digest(
                auth[0].encode(), ("Bearer " + token).encode()
            ):
                route = (i, child, history, gate)
        if route is None:
            return JSONResponse({"detail": "unauthorized"}, 401)
        i, child, history, gate = route
        now = time.monotonic()
        while history and history[0] < now - 60:
            history.popleft()
        if len(history) >= 60 or gate.locked():
            return JSONResponse({"detail": "quota"}, 429)
        history.append(now)

        class Forward(Response):
            async def __call__(self, scope, receive, send):
                async with gate:

                    async def audit(msg):
                        if msg["type"] == "http.response.start":
                            logging.getLogger("pm.audit").info(
                                "slot=%d method=%s status=%d",
                                i,
                                scope["method"],
                                msg["status"],
                            )
                        await send(msg)

                    await child(scope, receive, audit)

        return Forward()

    return api


def create_app():
    return isolated(
        json.loads(os.environ["PM_INVITES"]),
        os.environ["RENDER_EXTERNAL_HOSTNAME"],
        retention=int(os.getenv("PM_RETENTION_HOURS", "24")),
        network=os.getenv("PM_PUBLIC_BOARDS") == "1",
    )
