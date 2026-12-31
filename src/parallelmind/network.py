"""Trusted exact endpoints only. No URL can be supplied by a record."""

import asyncio
import email.utils
import time
from collections import OrderedDict
from contextlib import asynccontextmanager

import httpx

from .reuse import Flights


class Blocked(PermissionError):
    pass


async def public_request(request):
    # Responses must never make a later public request authenticated.
    request.headers.pop("cookie", None)
    request.headers.pop("authorization", None)


class Network:
    def __init__(
        self,
        trust_env=False,
        slots=8,
        per_domain=2,
        limit=8000000,
        *,
        share=False,
        interval=0,
    ):
        self.flights = Flights() if share else None
        if min(slots, per_domain, limit) < 1:
            raise ValueError()
        if interval < 0:
            raise ValueError("invalid pacing")
        self.interval = interval
        self.next_start = {}
        self.gates = {}
        self.env = trust_env
        self.sem = asyncio.Semaphore(slots)
        self.width = per_domain
        self.domains = {}
        self.until = {}
        self.errors = {}
        self.cache = OrderedDict()
        self.client = None
        self.limit = limit
        self.refs = 0

    @asynccontextmanager
    async def session(self):
        if self.client is None:
            self.client = httpx.AsyncClient(
                timeout=httpx.Timeout(15, connect=6),
                trust_env=self.env,
                follow_redirects=False,
                event_hooks={"request": [public_request]},
                headers={"User-Agent": "ParallelMind/0.3"},
            )
        self.refs += 1
        try:
            yield self
        finally:
            self.refs -= 1
            if not self.refs:
                c, self.client = self.client, None
                await c.aclose()

    async def get(self, url, conditional=False, cap=None):
        if self.flights:
            return await self.flights.read(
                (url, conditional, cap), lambda: self._get(url, conditional, cap)
            )
        return await self._get(url, conditional, cap)

    async def _get(self, url, conditional, cap):
        u = httpx.URL(url)
        if u.scheme not in ("https", "http") or not u.host or u.userinfo or u.fragment:
            raise Blocked("invalid_destination")
        host = u.host
        async with (
            self.domains.setdefault(host, asyncio.Semaphore(self.width)),
            self.sem,
        ):
            if self.interval:
                async with self.gates.setdefault(host, asyncio.Lock()):
                    await asyncio.sleep(
                        max(0, self.next_start.get(host, 0) - time.monotonic())
                    )
                    self.next_start[host] = time.monotonic() + self.interval
            if self.until.get(host, 0) > time.monotonic():
                raise Blocked("cooldown")
            headers = {}
            cached = self.cache.get(url) if conditional else None
            if cached:
                headers = cached[0]
            try:
                async with self.client.stream("GET", u, headers=headers) as r:
                    if r.status_code == 429:
                        value = r.headers.get("Retry-After", "60")
                        try:
                            delay = (
                                int(value)
                                if value.isdigit()
                                else email.utils.parsedate_to_datetime(
                                    value
                                ).timestamp()
                                - time.time()
                            )
                        except (ValueError, TypeError, OverflowError):
                            delay = 60
                        self.until[host] = max(
                            self.until.get(host, 0), time.monotonic() + max(1, delay)
                        )
                        raise Blocked("rate_limited")
                    if r.status_code == 304 and cached:
                        if len(cached[1]) > min(cap or self.limit, self.limit):
                            raise Blocked("body_limit")
                        return cached[1], True
                    if r.is_redirect:
                        raise Blocked("redirect_denied")
                    if 400 <= r.status_code < 500:
                        raise Blocked("http_" + str(r.status_code))
                    r.raise_for_status()
                    b = bytearray()
                    async for chunk in r.aiter_bytes(chunk_size=65536):
                        b.extend(chunk)
                        if len(b) > min(cap or self.limit, self.limit):
                            raise Blocked("body_limit")
                    data = bytes(b)
                    self.errors[host] = 0
                    if conditional:
                        policy = r.headers.get("cache-control", "").lower()
                        self.cache.pop(url, None)
                        validators = {
                            k: r.headers[v]
                            for k, v in [
                                ("If-None-Match", "etag"),
                                ("If-Modified-Since", "last-modified"),
                            ]
                            if v in r.headers
                        }
                        if (
                            validators
                            and not any(x in policy for x in ["no-store", "private"])
                            and "vary" not in r.headers
                            and "set-cookie" not in r.headers
                        ):
                            self.cache[url] = validators, data
                            if len(self.cache) > 8:
                                self.cache.popitem(last=False)
                    return data, False
            except httpx.HTTPError:
                self.errors[host] = self.errors.get(host, 0) + 1
                if self.errors[host] >= 3:
                    self.until[host] = time.monotonic() + 30
                raise
