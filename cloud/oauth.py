import hashlib
import re
import secrets
import time

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from mcp.server.auth.provider import (
    AuthorizationCode,
    AuthorizeError,
    RefreshToken,
    TokenError,
    construct_redirect_uri,
)
from mcp.server.auth.routes import create_auth_routes
from mcp.server.auth.settings import ClientRegistrationOptions
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from psycopg.types.json import Jsonb
from pydantic import AnyHttpUrl

CLIENT = "parallelmind-chatgpt"
SCOPE = "missions"


class Provider:
    def __init__(self, pool, base, callback):
        self.pool = pool
        self.base = base
        self.resource = base + "/mcp"
        if not re.fullmatch(
            r"https://chatgpt\.com/connector/oauth/[A-Za-z0-9_-]+", callback
        ):
            raise ValueError("Invalid ChatGPT callback")
        self.client = OAuthClientInformationFull(
            client_id=CLIENT,
            redirect_uris=[callback],
            token_endpoint_auth_method="none",
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            scope=SCOPE,
        )

    async def get_client(self, client_id):
        return self.client if client_id == CLIENT else None

    async def save(self, kind, data, ttl):
        value = secrets.token_urlsafe(40)
        async with self.pool.connection() as db, db.transaction():
            await db.execute("delete from pm_cloud.oauth_grants where expires<=now()")
            await db.execute(
                "insert into pm_cloud.oauth_grants values(%s,%s,%s,now()+%s * interval '1 second')",
                (hashlib.sha256(value.encode()).hexdigest(), kind, Jsonb(data), ttl),
            )
        return value

    async def lookup(self, value, kind, consume=False):
        if not value or len(value) != 54:
            return None
        sql = (
            "delete from" if consume else "select data from"
        ) + " pm_cloud.oauth_grants where digest=%s and kind=%s and expires>now()"
        if consume:
            sql += " returning data"
        async with self.pool.connection() as db:
            row = await (
                await db.execute(
                    sql, (hashlib.sha256(value.encode()).hexdigest(), kind)
                )
            ).fetchone()
        return row["data"] if row else None

    async def authorize(self, client, params):
        if params.resource not in (None, self.resource) or not re.fullmatch(
            "[A-Za-z0-9_-]{43}", params.code_challenge
        ):
            raise AuthorizeError("invalid_request")
        if set(params.scopes or []) - {SCOPE}:
            raise AuthorizeError("invalid_scope")
        handle = await self.save("pending", params.model_dump(mode="json"), 600)
        return self.base + "/approve?flow=" + handle

    async def load_authorization_code(self, client, authorization_code):
        data = await self.lookup(authorization_code, "code")
        return AuthorizationCode(code=authorization_code, **data) if data else None

    async def issue(self, key, kind):
        if not await self.lookup(key, kind, True):
            raise TokenError("invalid_grant")
        return OAuthToken(
            access_token=await self.save("access", {"resource": self.resource}, 1800),
            refresh_token=await self.save("refresh", {"client": CLIENT}, 2592000),
            expires_in=1800,
            scope=SCOPE,
        )

    async def exchange_authorization_code(self, client, authorization_code):
        return await self.issue(authorization_code.code, "code")

    async def load_refresh_token(self, client, refresh_token):
        if await self.lookup(refresh_token, "refresh"):
            return RefreshToken(token=refresh_token, client_id=CLIENT, scopes=[SCOPE])

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        return await self.issue(refresh_token.token, "refresh")


def install(app, pool, base, owner, callback):
    p = Provider(pool, base, callback)
    @app.get("/.well-known/oauth-authorization-server")
    async def authorization_metadata():
        return dict(
            issuer=base + "/",
            authorization_endpoint=base + "/authorize",
            token_endpoint=base + "/token",
            scopes_supported=[SCOPE],
            response_types_supported=["code"],
            grant_types_supported=["authorization_code", "refresh_token"],
            token_endpoint_auth_methods_supported=["none"],
            code_challenge_methods_supported=["S256"],
        )

    app.router.routes.extend(
        create_auth_routes(
            p,
            AnyHttpUrl(base),
            client_registration_options=ClientRegistrationOptions(
                enabled=False, valid_scopes=[SCOPE]
            ),
        )
    )

    @app.get("/.well-known/oauth-protected-resource")
    @app.get("/.well-known/oauth-protected-resource/mcp")
    async def metadata():
        return dict(
            resource=p.resource,
            authorization_servers=[base + "/"],
            scopes_supported=[SCOPE],
            bearer_methods_supported=["header"],
        )

    @app.get("/approve")
    async def consent(flow: str):
        if not re.fullmatch("[A-Za-z0-9_-]{54}", flow) or not await p.lookup(
            flow, "pending"
        ):
            raise HTTPException(400)
        response = HTMLResponse(
            f"""<meta name=viewport content="width=device-width,initial-scale=1">
        <title>ParallelMind</title><main><h1>ParallelMind</h1>
        <p>Allow ChatGPT to submit, read and cancel missions in your private queue.
        Only continue if you started this connection.</p>
        <form method=post action="/approve"><input type=hidden name=flow value="{flow}">
        <label>Render PM_TOKEN <input type=password name=owner_key autocomplete=off required></label>
        <button>Connect ChatGPT</button></form></main>""",
            headers={
                "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
                "Referrer-Policy": "same-origin",
            },
        )
        response.set_cookie(
            "__Host-pm",
            flow,
            secure=True,
            httponly=True,
            samesite="strict",
            max_age=600,
        )
        return response

    @app.post("/approve")
    async def approve(request: Request):
        form = await request.form()
        flow = form.get("flow")
        if (
            request.headers.get("origin") != base
            or not flow
            or request.cookies.get("__Host-pm") != flow
            or not secrets.compare_digest(
                str(form.get("owner_key", "")).encode(), owner.encode()
            )
        ):
            raise HTTPException(403)
        data = await p.lookup(flow, "pending", True)
        if not data:
            raise HTTPException(400)
        state = data.pop("state", None)
        data.update(
            client_id=CLIENT,
            expires_at=time.time() + 90,
            scopes=[SCOPE],
            resource=p.resource,
        )
        code = await p.save("code", data, 90)
        return RedirectResponse(
            construct_redirect_uri(data["redirect_uri"], code=code, state=state), 303
        )

    return p
