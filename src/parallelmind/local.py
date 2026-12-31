"""Explicit single-user loopback service. No discovery outside PM_HOME."""

import asyncio
import os
import secrets
import socket
import tempfile
from contextlib import asynccontextmanager

import httpx

from .kernel import Kernel
from .service import app


def call(home, name, **params):
    import stat

    path = home / "service.key"
    if not path.is_file():
        raise ValueError("start the local service first")
    if os.name != "nt" and stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise PermissionError("unsafe key permissions")
    with httpx.Client(trust_env=False, timeout=15) as client:
        try:
            resp = client.post(
                "http://127.0.0.1:8766/tools/" + name,
                json=params,
                headers={"Authorization": "Bearer " + path.read_text()},
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            raise ValueError("check service health, mission schema and id") from exc


def start(home, e, processes=0, policy="fair"):
    import uvicorn

    token = secrets.token_urlsafe(36)
    key = home / "service.key"
    with socket.socket() as bound:
        bound.bind(("127.0.0.1", 8766))
        e.kernel = Kernel(home / "queue.db", policy=policy)
        e.stop_local = lambda: setattr(server, "should_exit", True)
        api = app(e, token)

        @asynccontextmanager
        async def lifespan(api):
            if processes:
                from .workers import Pool

                e.pool = Pool(processes)
                e.kernel.runner = e.pool.run
            coordinator = asyncio.create_task(e.kernel.serve())
            e.coordinator = coordinator
            try:
                with tempfile.NamedTemporaryFile(dir=home, delete=False) as f:
                    f.write(token.encode())
                os.replace(f.name, key)
                yield
            finally:
                key.unlink(missing_ok=True)
                e.kernel.stop.set()
                await coordinator
                if processes:
                    e.pool.close()
                e.kernel.db.close()

        api.router.lifespan_context = lifespan
        server = uvicorn.Server(
            uvicorn.Config(api, host="127.0.0.1", port=8766, access_log=False)
        )
        server.run(sockets=[bound])
