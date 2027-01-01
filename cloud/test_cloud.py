import asyncio
import os
import secrets
import time
from pathlib import Path
from uuid import uuid4

import pytest

DSN = os.getenv("PM_TEST_DSN")
if not DSN:
    pytest.skip(
        "requires an empty disposable PostgreSQL server", allow_module_level=True
    )

import psycopg
from fastapi.testclient import TestClient

from cloud.app import Job, Queue, build


@pytest.fixture(scope="module")
def db():
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute(Path(__file__).with_name("schema.sql").read_text())
        conn.execute(Path(__file__).with_name("oauth.sql").read_text())
        conn.execute("create role pm_test login in role pm_cloud_worker")
    return psycopg.conninfo.make_conninfo(DSN, user="pm_test")


def test_http_and_mcp(db):
    token = secrets.token_hex(32)
    with TestClient(build(db, token, "testserver")) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/missions/" + str(uuid4())).status_code == 401
        assert client.post("/mcp", json={}).status_code == 401
        client.headers["Authorization"] = "Bearer " + token
        data = {
            "kind": "topk",
            "values": [2, 8, 8, 4],
            "k": 2,
            "request_key": str(uuid4()),
        }
        assert (
            client.post("/missions", json=dict(data, url="invalid")).status_code == 422
        )
        job_id = client.post("/missions", json=data).json()["id"]
        assert client.post("/missions", json=data).json()["id"] == job_id
        assert client.post("/missions", json=dict(data, k=1)).status_code == 409
        for _ in range(100):
            row = client.get("/missions/" + job_id).json()
            if row["state"] == "done":
                break
            time.sleep(0.02)
        assert row["result"] == {"items": [8, 4], "unique": 3}
        headers = {"Accept": "application/json, text/event-stream"}
        payload = {"jsonrpc": "2.0", "method": "tools/list", "id": 1}
        tools = client.post("/mcp", headers=headers, json=payload).json()["result"][
            "tools"
        ]
        assert len(tools) == 9
        assert "parallelmind_cache" not in {t["name"] for t in tools}
        payload.update(
            method="tools/call",
            params={"name": "parallelmind_status", "arguments": {"mission_id": job_id}},
        )
        res = client.post("/mcp", headers=headers, json=payload).json()["result"]
        assert not res["isError"] and job_id in str(res)


def test_claim_recovery(db):
    async def run():
        queue = Queue(db)
        async with queue.pool:
            job = await queue.submit(Job(kind="boards", request_key=uuid4()))
            claims = await asyncio.gather(queue.claim(), queue.claim())
            assert claims.count(None) == 1
            old = next(x for x in claims if x)
            async with queue.pool.connection() as conn:
                await conn.execute(
                    "update pm_cloud.jobs set deadline=now()-interval '1 second' where id=%s",
                    (job["id"],),
                )
        restarted = Queue(db)
        async with restarted.pool:
            new = await restarted.claim()
            assert old["lease"] != new["lease"]
            await restarted.finish(old, "done", {"stale": True})
            assert (await restarted.read(job["id"]))["state"] == "running"
            await restarted.read(job["id"], cancel=True)
            await restarted.finish(new, "done", {})
            assert (await restarted.read(job["id"]))["state"] == "cancelled"

    asyncio.run(run())


def test_boards_via_worker(db, monkeypatch):
    from parallelmind.network import Network

    async def fixture(self, url, *args, **kwargs):
        import json

        company = url.split("/")[-2]
        assert company in ("anthropic", "scaleai")
        job = {
            "id": 1 if company == "anthropic" else 2,
            "title": "ML Engineer",
            "location": {"name": "Remote worldwide"},
            "absolute_url": f"https://job-boards.greenhouse.io/{company}/jobs/1",
        }
        return json.dumps({"jobs": [job]}).encode(), False

    monkeypatch.setattr(Network, "get", fixture)
    token = secrets.token_hex(32)
    with TestClient(build(db, token, "testserver")) as client:
        client.headers["Authorization"] = "Bearer " + token
        response = client.post(
            "/missions", json={"kind": "boards", "request_key": str(uuid4())}
        )
        for _ in range(100):
            row = client.get("/missions/" + response.json()["id"]).json()
            if row["state"] in ("failed", "done"):
                break
            time.sleep(0.02)
        assert row["state"] == "done", row
        assert row["result"]["summary"]["retrieved"] == 2


def test_oauth(db, monkeypatch):
    import base64
    import hashlib
    from urllib.parse import parse_qs, urlsplit

    redirect = "https://chatgpt.com/connector/oauth/test"
    monkeypatch.setenv("PM_CALLBACK", redirect)
    owner = secrets.token_hex(32)
    base = "https://testserver"
    with TestClient(
        build(db, owner, "testserver"), base_url=base, follow_redirects=False
    ) as c:
        verifier = secrets.token_urlsafe(40)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        args = dict(
            client_id="parallelmind-chatgpt",
            redirect_uri=redirect,
            resource=base + "/mcp",
        )
        query = dict(
            args,
            response_type="code",
            code_challenge=challenge,
            code_challenge_method="S256",
            state="hello",
            scope="missions",
        )
        assert c.get("/.well-known/oauth-authorization-server").status_code == 200
        assert (
            c.get(
                "/authorize", params=dict(query, redirect_uri="https://invalid.test")
            ).status_code
            == 400
        )
        url = c.get("/authorize", params=query).headers["location"]
        assert c.get(url).status_code == 200
        flow = parse_qs(urlsplit(url).query)["flow"][0]

        def approve(key):
            return c.post(
                "/approve",
                headers={"Origin": base},
                data=dict(flow=flow, owner_key=key),
            )

        assert approve("bad").status_code == 403
        info = parse_qs(urlsplit(approve(owner).headers["location"]).query)
        assert info["state"] == ["hello"]
        data = dict(
            args,
            grant_type="authorization_code",
            code=info["code"][0],
            code_verifier=verifier,
        )
        assert (
            c.post("/token", data=dict(data, code_verifier="x" * 50)).status_code == 400
        )
        token = c.post("/token", data=data).json()
        assert "access_token" in token, token
        assert c.post("/token", data=data).status_code == 400
        headers = {
            "Authorization": "Bearer " + token["access_token"],
            "Accept": "application/json, text/event-stream",
        }
        assert (
            len(
                c.post(
                    "/mcp",
                    headers=headers,
                    json={"jsonrpc": "2.0", "method": "tools/list", "id": 1},
                ).json()["result"]["tools"]
            )
            == 9
        )

        def tool(name, **args):
            response = c.post(
                "/mcp",
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "parallelmind_" + name, "arguments": args},
                },
            ).json()["result"]
            assert not response["isError"]
            import json
            return json.loads(response["content"][0]["text"])

        assert tool("capabilities")["version"] == "0.6.0"
        job = tool(
            "batch",
            request_key=str(uuid4()),
            spec=dict(count=2000, top=80, rank="value"),
        )
        for _ in range(80):
            state = tool("status", mission_id=job["id"])
            if state["state"] == "done":
                break
            time.sleep(0.03)
        assert "rows" not in state["result"]
        result = tool("results", mission_id=job["id"], budget=512)
        assert result["rows"][0]["value"] == 1999 and result["next"]
        assert tool("profile", mission_id=job["id"])["provider_tokens"] is None
        refresh = dict(
            client_id=args["client_id"],
            grant_type="refresh_token",
            refresh_token=token["refresh_token"],
        )
        assert c.post("/token", data=refresh).status_code == 200
        assert c.post("/token", data=refresh).status_code == 400


def test_isolation(db, monkeypatch):
    import json
    from concurrent.futures import ThreadPoolExecutor

    from cloud.isolated import isolated

    for key in ["PM_TOKEN", "PM_CALLBACK", "PM_DATABASE_URL"]:
        monkeypatch.delenv(key, raising=False)
    accounts = []
    for label in ("alpha", "beta"):
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(f"create database {label}")
            conn.execute(f"create role {label} login in role pm_cloud_worker")
            conn.execute(f"revoke connect on database {label} from public")
            conn.execute(f"grant connect on database {label} to {label}")
        cfg = psycopg.conninfo.make_conninfo(DSN, dbname=label)
        with psycopg.connect(cfg, autocommit=True) as conn:
            conn.execute(
                Path(__file__)
                .with_name("schema.sql")
                .read_text()
                .replace("create role pm_cloud_worker nologin;", "")
            )
        accounts.append(
            dict(
                key=secrets.token_hex(32),
                dsn=psycopg.conninfo.make_conninfo(cfg, user=label),
            )
        )
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(
            psycopg.conninfo.make_conninfo(accounts[0]["dsn"], dbname="beta")
        )
    with TestClient(isolated(accounts, "testserver")) as client:

        def headers(i):
            return {
                "authorization": "Bearer " + accounts[i]["key"],
                "accept": "application/json, text/event-stream",
            }

        key = str(uuid4())

        def submit(i):
            res = client.post(
                "/missions",
                headers=headers(i),
                json=dict(
                    request_key=key,
                    kind="batch",
                    batch=dict(count=1000 + i, rank="value"),
                ),
            )
            assert res.status_code == 202, res.text
            return res.json()["id"]

        with ThreadPoolExecutor(2) as executor:
            ids = list(executor.map(submit, [0, 1]))
        assert ids[0] != ids[1]

        def call(i, name, **args):
            return client.post(
                "/mcp",
                headers=headers(i),
                json=dict(
                    jsonrpc="2.0",
                    id=1,
                    method="tools/call",
                    params=dict(name="parallelmind_" + name, arguments=args),
                ),
            ).json()["result"]

        for i, job in enumerate(ids):
            assert (
                client.get("/missions/" + job, headers=headers(1 - i)).status_code
                == 404
            )
            assert (
                client.post(
                    "/missions/" + job + "/cancel", headers=headers(1 - i)
                ).status_code
                == 404
            )
            for _ in range(50):
                if (
                    client.get("/missions/" + job, headers=headers(i)).json()["state"]
                    == "done"
                ):
                    break
                time.sleep(0.025)
            assert call(1 - i, "results", mission_id=job)["isError"]
            res = call(i, "results", mission_id=job)
            assert json.loads(res["content"][0]["text"])["rows"][0]["value"] == 999 + i
            assert not json.loads(
                call(1 - i, "cache", mission_id=job, delete=True)["content"][0]["text"]
            )["deleted"]
            assert json.loads(
                call(i, "cache", mission_id=job, delete=True)["content"][0]["text"]
            )["deleted"]
            assert client.get("/missions/" + job, headers=headers(i)).status_code == 404
            assert (
                client.post(
                    "/missions",
                    headers=headers(i),
                    json=dict(request_key=key, kind="boards"),
                ).status_code
                == 403
            )
