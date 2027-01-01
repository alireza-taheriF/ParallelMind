"""Greenhouse adapter. Print compact shortlist locally, persist metrics only on request."""

import asyncio
import json
import re
import time
from collections import Counter
from urllib.robotparser import RobotFileParser

from parallelmind import Engine
from parallelmind.network import Blocked
from parallelmind.operators import keywords, normalize
from parallelmind.profile import Profile
from parallelmind.workflow import Source, read_source, safe_error

HOST = "https://job-boards.greenhouse.io"
BOARDS = ("anthropic", "scaleai")
TERMS = [
    "AI",
    "ML",
    "machine learning",
    "deep learning",
    "LLM",
    "reinforcement learning",
    "inference",
    "alignment",
    "language model",
    "AI safety",
    "artificial intelligence",
]


def classify(row, profile):
    title = row.get("title") or ""
    location = (row.get("location") or {}).get("name", "") or ""
    raw = normalize(location)
    hits = keywords(title, profile.get("keywords", TERMS))
    remote = bool(re.search(r"\bremote\b", raw))
    if re.search(r"\b(no remote|not remote|non-remote)\b", raw):
        kind = "unknown"
    elif "hybrid" in raw or ("on-site" in raw and remote):
        kind = "hybrid"
    elif "remote-friendly" in raw or "remote friendly" in raw:
        kind = "conditional"
    elif raw in (
        "remote",
        "remote worldwide",
        "worldwide remote",
        "remote - worldwide",
    ):
        kind = "remote"
    elif remote:
        kind = "regional_remote"
    else:
        kind = "unknown"
    geo = row.get("allowed_countries")
    country = profile.get("country")
    eligibility = "unknown"
    if isinstance(geo, list) and geo and country:
        eligibility = (
            "geo_match"
            if normalize(country) in {normalize(c) for c in geo}
            else "restricted"
        )
    if (
        not hits
        or row.get("expired")
        or eligibility == "restricted"
        or kind
        not in profile.get(
            "modes", ["remote", "regional_remote", "conditional", "hybrid", "unknown"]
        )
    ):
        return None
    weights = profile.get("weights", {})
    return dict(
        title=title,
        location=location,
        mode=kind,
        eligibility=eligibility,
        evidence=hits,
        score=sum(weights.get(k, 1) for k in hits)
        + profile.get("mode_bonus", {}).get(kind, 0),
    )


async def verify(net, rows, p, stats):
    robot = RobotFileParser()
    try:
        with p.span("robots"):
            data, _ = await net.get(HOST + "/robots.txt")
        robot.parse(data.decode().splitlines())
    except Exception as exc:
        stats["robots_" + safe_error(exc)] += 1
        return
    interval = max(1, robot.crawl_delay("ParallelMind") or 0)
    rate = robot.request_rate("ParallelMind")
    if rate:
        interval = max(interval, rate.seconds / max(1, rate.requests))
    # A crawl-delay or request-rate policy gets the stricter serial path.
    width = (
        1
        if rate or robot.crawl_delay("ParallelMind") is not None
        else min(net.width, 2)
    )
    stop = asyncio.Event()

    async def one(row, lane):
        stats["page_attempts"] += 1
        started = time.perf_counter()
        try:
            body, _ = await net.get(row["url"])
            p.bytes += len(body)
            page = normalize(body.decode())
            if "no longer available" in page or "no longer accepting" in page:
                row["expired"] = True
            elif "apply" in page and normalize(row["title"]) in page:
                row["verified"] = True
                stats["verified"] += 1
        except Blocked as exc:
            stats[safe_error(exc)] += 1
            if str(exc) in ("rate_limited", "cooldown"):
                stop.set()
            if str(exc) in ("http_404", "http_410"):
                row["expired"] = True
        except Exception as exc:
            stats[safe_error(exc)] += 1
        finally:
            p.emit("application_http", started, lane=lane, kind="work")

    pending = set()
    async with asyncio.TaskGroup() as group:
        for i, row in enumerate(rows):
            if not row["url"] or not robot.can_fetch("ParallelMind", row["url"]):
                continue
            if len(pending) >= width:
                _, pending = await asyncio.wait(
                    pending, return_when=asyncio.FIRST_COMPLETED
                )
            if stop.is_set():
                break
            with p.span("pacing"):
                await asyncio.sleep(interval)
            if stop.is_set():
                break
            pending.add(group.create_task(one(row, i + 3)))


async def discover(profile, check=False, proxy=False, trace=None, engine=None):
    p = Profile()
    with p.span("runtime_init"):
        urls = {
            b: f"https://boards-api.greenhouse.io/v1/boards/{b}/jobs" for b in BOARDS
        }
        e = engine or Engine(urls=urls, trust_env=proxy)
    stats = Counter(
        {
            k: 0
            for k in [
                "retrieved",
                "parsed",
                "filtered",
                "ranked",
                "verified",
                "eligible",
                "uncertain",
                "geo_match",
                "invalid",
                "network_errors",
                "possible_duplicates",
                "duplicates",
                "page_attempts",
            ]
        }
    )
    ids = set()
    groups = set()
    shortlist = []
    errors = []

    async def source(b, i):
        try:
            jobs = await read_source(e, Source(name=b, path=["jobs"]), p, i)
            stats["retrieved"] += len(jobs)
            for j in jobs:
                with p.span("normalization", i):
                    if (
                        not isinstance(j, dict)
                        or type(j.get("id")) != int
                        or not isinstance(j.get("title"), str)
                        or not isinstance(j.get("location"), dict)
                    ):
                        stats["invalid"] += 1
                        continue
                    stats["parsed"] += 1
                    key = j["id"]
                    group = (
                        normalize(j["title"]),
                        normalize(j["location"].get("name", "")),
                    )
                with p.span("deduplication", i):
                    if key in ids:
                        stats["duplicates"] += 1
                        continue
                    ids.add(key)
                    stats["possible_duplicates"] += int(group in groups)
                    groups.add(group)
                with p.span("filtering", i):
                    row = classify(j, profile)
                if row:
                    p.useful()
                    canonical = f"{HOST}/{b}/jobs/{key}"
                    row.update(
                        board=b,
                        id=key,
                        verified=False,
                        url=canonical if canonical == j.get("absolute_url") else None,
                    )
                    shortlist.append(row)
                if stats["parsed"] % 32 == 0:
                    await asyncio.sleep(0)
        except Exception as exc:
            errors.append({"source": b, "error": safe_error(exc)})
            stats["network_errors"] += 1

    async with e.network.session():
        await asyncio.gather(*(source(b, i + 1) for i, b in enumerate(BOARDS)))
        with p.span("ranking"):
            shortlist.sort(key=lambda r: (-r["score"], r["id"]))
            stats.update(
                dict(
                    unique_ids=len(ids),
                    unique_groups=len(groups),
                    filtered=len(ids) - len(shortlist),
                    ranked=len(shortlist),
                )
            )
            rows = shortlist[:20]
        if check:
            await verify(e.network, rows, p, stats)
        rows = [r for r in rows if not r.get("expired")]
    stats.update(
        dict(
            returned=len(rows),
            uncertain=sum(r["eligibility"] == "unknown" for r in rows),
            geo_match=sum(r["eligibility"] == "geo_match" for r in rows),
        )
    )
    p.count.update(
        successful=len(BOARDS) - stats["network_errors"], failed=stats["network_errors"]
    )
    with p.span("serialization"):
        json.dumps(rows)
    if engine is None:
        e.mem.db.close()
    if trace:
        p.write(trace)
    return dict(summary=dict(stats), failures=errors, profile=p.report(2), results=rows)


def enable(engine, verify_pages=False):
    """Host-only opt-in. Requests cannot enable network or verification."""
    lock = asyncio.Lock()
    for b in BOARDS:
        if b in engine.urls:
            raise ValueError("board alias already configured")
    # Use a separate alias map. Reuse the host budgets and transport.
    adapter = Engine(
        urls={
            b: f"https://boards-api.greenhouse.io/v1/boards/{b}/jobs" for b in BOARDS
        },
        network=engine.network,
        budgets=engine.budgets,
    )

    async def mission(request):
        if set(request) - {"workflow", "profile"}:
            raise ValueError("unsupported board request")
        async with lock:
            return await discover(
                request.get("profile", {}), check=verify_pages, engine=adapter
            )

    engine.workflows["boards"] = mission
