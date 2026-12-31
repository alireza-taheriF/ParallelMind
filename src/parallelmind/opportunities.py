"""Read-only public feed adapters. Source selection belongs to the host."""

import asyncio
import json
import re
import time
from datetime import date, datetime, timezone
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from pydantic import Field

from .compiler import Strict
from .network import Network
from .operators import keywords, normalize

FEEDS = {
    "wwr": ("https://weworkremotely.com/remote-jobs.rss", ""),
    "greenhouse": ("https://boards-api.greenhouse.io/v1/boards/{}/jobs", "jobs"),
    "lever": ("https://api.lever.co/v0/postings/{}?mode=json", ""),
    "ashby": (
        "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true",
        "jobs",
    ),
    "smart": (
        "https://api.smartrecruiters.com/v1/companies/{}/postings?limit=100",
        "content",
    ),
    "remoteok": ("https://remoteok.com/api", ""),
    "remotive": ("https://remotive.com/api/remote-jobs", "jobs"),
    "arbeitnow": ("https://www.arbeitnow.com/api/job-board-api", "data"),
    "himalayas": ("https://himalayas.app/jobs/api?limit=20", "jobs"),
    "jobicy": ("https://jobicy.com/api/jobs?count=100", "jobs"),
}
BOARDS = {
    "job-boards.greenhouse.io": "greenhouse",
    "boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
    "careers.smartrecruiters.com": "smart",
}
TERMS = [
    "AI",
    "ML",
    "machine learning",
    "deep learning",
    "NLP",
    "natural language processing",
    "computer vision",
    "OCR",
    "speech",
    "reinforcement learning",
    "LLM",
    "LLMs",
    "RAG",
    "AI agents",
    "agentic",
    "automation",
    "MLOps",
    "robotics",
    "generative AI",
    "inference",
    "data scientist",
    "artificial intelligence",
]


def board(link):
    """Infer a candidate alias from a supplied link, never fetch the link."""
    u = urlsplit(link)
    name = u.path.strip("/").split("/")[0]
    if (
        u.scheme != "https"
        or u.netloc not in BOARDS
        or not re.fullmatch("[A-Za-z0-9_-]{1,80}", name)
    ):
        raise ValueError("unsupported board")
    return BOARDS[u.netloc] + ":" + name


def endpoint(alias):
    name, sep, org = alias.partition(":")
    if name not in FEEDS:
        raise ValueError("unknown feed")
    template, key = FEEDS[name]
    if "{}" in template:
        if not re.fullmatch("[A-Za-z0-9_-]{1,80}", org):
            raise ValueError("invalid slug")
    elif sep:
        raise ValueError("unexpected slug")
    return template.format(org), key


class Criteria(Strict):
    worldwide: bool = True
    excluded: list[str] = ["US", "IN"]
    employer: str | None = None
    residence: str | None = None
    timezone: str | None = None
    visa: str | None = None
    authorization: str | None = None
    language: str | None = None
    employment: str | None = None
    experience: int | None = Field(None, ge=0)
    skills: list[str] = Field(default_factory=list, max_length=30)
    since: date | None = None
    deadline: date | None = None
    monthly: float = Field(500, ge=0)
    annual: float = Field(0, ge=0)
    hourly: float = Field(0, ge=0)
    fixed: float = Field(500, ge=0)
    terms: list[str] = Field(
        default_factory=lambda: TERMS.copy(), min_length=1, max_length=60
    )
    top: int = Field(20, ge=1, le=50)


def iso(v):
    if not v:
        return None
    try:
        if type(v) in (float, int):
            return datetime.fromtimestamp(v, timezone.utc).date().isoformat()
        return date.fromisoformat(str(v)[:10]).isoformat()
    except (OverflowError, ValueError, OSError):
        return None


def shape(alias, j):
    source, _, slug = alias.partition(":")
    categories = j.get("categories") if isinstance(j.get("categories"), dict) else {}
    loc = j.get("location") or categories.get("location")
    if isinstance(loc, dict):
        loc = loc.get("name") or loc.get("city")
    geo = (
        j.get("candidate_required_location")
        or j.get("jobGeo")
        or j.get("locationRestrictions")
        or loc
    )
    company = j.get("companyName") or j.get("company_name") or j.get("company") or slug
    if isinstance(company, dict):
        company = company.get("name")
    url = (
        j.get("absolute_url")
        or j.get("hostedUrl")
        or j.get("jobUrl")
        or j.get("url")
        or j.get("guid")
    )
    if source == "himalayas":
        url = j.get("applicationLink")
    if source == "smart" and re.fullmatch("[A-Za-z0-9-]+", str(j.get("id") or "")):
        url = f"https://jobs.smartrecruiters.com/{slug}/{j['id']}"
    if not isinstance(url, str) or len(url) > 1024:
        return
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or "@" in u.netloc
        or "\\" in url
        or u.username
        or not u.hostname
        or any(c.isspace() for c in url)
    ):
        return
    pay = j.get("salaryRange") or {}
    if not isinstance(pay, dict):
        pay = {}
    if source in ("jobicy", "himalayas"):
        pay = {
            "currency": j.get("salaryCurrency") or j.get("currency"),
            "min": j.get("salaryMin") or j.get("minSalary"),
            "max": j.get("salaryMax") or j.get("maxSalary"),
            "interval": j.get("salaryPeriod"),
        }
    title = (
        j.get("title")
        or j.get("text")
        or j.get("name")
        or j.get("position")
        or j.get("jobTitle")
    )
    if not isinstance(title, str) or not title.strip():
        return
    mode = j.get("workplaceType") or j.get("workplaceTypeName")
    if isinstance(geo, list) and len(geo) == 1:
        geo = geo[0]
    worldwide = normalize(geo) in (
        "worldwide",
        "anywhere",
        "worldwide remote",
        "remote worldwide",
        "global",
        "anywhere in the world",
    )
    if (
        normalize(mode) in ("hybrid", "onsite", "on-site")
        or "hybrid" in normalize(title)
        or j.get("isRemote") is False
    ):
        return None
    return dict(
        source_link="https://himalayas.app/" if source == "himalayas" else url,
        source=alias,
        title=title[:300],
        company=str(company or "")[:180],
        url=url,
        location=geo,
        worldwide=worldwide or None,
        employment=j.get("employmentType")
        or j.get("job_type")
        or categories.get("commitment"),
        published=iso(
            j.get("publication_date")
            or j.get("publishedAt")
            or j.get("pubDate")
            or j.get("date")
            or j.get("created_at")
        ),
        deadline=iso(j.get("expiryDate")),
        salary=j.get("salary") or pay or None,
        currency=pay.get("currency"),
        minimum=pay.get("min"),
        period=pay.get("interval"),
        skills=j.get("tags") or [],
    )


def evaluate(row, c, today):
    hits = keywords(row["title"], c.terms)
    if not hits:
        return None
    missing = []
    country = normalize(row.get("employer_country") or "")
    country = {
        "united states": "us",
        "united states of america": "us",
        "usa": "us",
        "india": "in",
    }.get(country, country)
    if country in map(normalize, c.excluded):
        return None
    if c.excluded and not re.fullmatch("[a-z]{2}", country):
        missing.append("employer_country")
    if c.employer:
        if not country:
            missing.append("employer_country")
        elif country != normalize(c.employer):
            return None
    if row.get("worldwide") is False and c.worldwide:
        return None
    if c.worldwide and row.get("worldwide") is not True:
        missing.append("worldwide")
    for field in [
        "residence",
        "timezone",
        "visa",
        "authorization",
        "language",
        "employment",
    ]:
        needed = getattr(c, field)
        if not needed:
            continue
        actual = row.get(field)
        if not actual:
            missing.append(field)
        elif normalize(needed) != normalize(actual):
            return None
    if c.experience is not None:
        if row.get("experience") is None:
            missing.append("experience")
        elif row["experience"] > c.experience:
            return None
    if c.skills and not set(map(normalize, c.skills)) <= set(
        map(normalize, row.get("skills") or [])
    ):
        missing.append("skills")
    for key, bound in [("published", c.since), ("deadline", c.deadline)]:
        when = iso(row.get(key))
        if key == "deadline" and when and when < today.isoformat():
            return None
        if bound and not when:
            missing.append(key)
        elif bound and when < bound.isoformat():
            return None
    pay = row.get("minimum")
    unit = normalize(row.get("period"))
    unit = {
        "yearly": "year",
        "annual": "year",
        "monthly": "month",
        "hourly": "hour",
        "per-year": "year",
    }.get(unit, unit)
    thresholds = {
        "year": max(c.monthly * 12, c.annual),
        "month": max(c.monthly, c.annual / 12),
        "hour": c.hourly,
        "fixed": c.fixed,
    }
    if (
        row.get("currency") != "USD"
        or type(pay) not in (int, float)
        or unit not in thresholds
    ):
        missing.append("pay")
    elif pay < thresholds[unit]:
        return None
    elif unit == "hour" and (c.monthly or c.annual):
        missing.append("guaranteed_hours")
    if (
        normalize(row.get("employment")) in ("freelance", "project", "contract")
        and unit != "fixed"
    ):
        missing.append("project_budget")
    return dict(
        row,
        score=len(hits),
        evidence=hits,
        unknown=sorted(set(missing)),
        verified=False,
    )


async def verify(net, row, robots):
    u = urlsplit(row["url"])
    source, _, org = row["source"].partition(":")
    # Only canonical ATS paths. Never fetch a feed-provided arbitrary host.
    if (
        BOARDS.get(u.netloc) != source
        or u.query
        or u.fragment
        or not re.fullmatch("/" + re.escape(org) + r"/(?:jobs/)?[a-zA-Z0-9_-]+", u.path)
    ):
        return
    if u.netloc not in robots:
        policy = RobotFileParser()
        data, _ = await net.get("https://" + u.netloc + "/robots.txt", cap=300000)
        policy.parse(data.decode().splitlines())
        robots[u.netloc] = policy
    policy = robots[u.netloc]
    if (
        not policy.can_fetch("ParallelMind", row["url"])
        or policy.crawl_delay("ParallelMind")
        or policy.request_rate("ParallelMind")
    ):
        return
    body, _ = await net.get(row["url"], cap=3000000)
    from .operators import text

    page = normalize(text(body.decode()))
    row["verified"] = (
        normalize(row["title"]) in page
        and "apply" in page
        and not any(
            term in page for term in ("no longer", "position closed", "job expired")
        )
    )


def parse_feed(alias, body, key):
    if alias == "wwr":
        from email.utils import parsedate_to_datetime

        from defusedxml.ElementTree import fromstring

        records = []
        for node in fromstring(body, forbid_dtd=True).findall("./channel/item"):
            title = node.findtext("title", "")
            org, sep, role = title.partition(": ")
            stamp = node.findtext("pubDate")
            records.append(
                dict(
                    title=role if sep else title,
                    company=org if sep else None,
                    url=node.findtext("link"),
                    date=parsedate_to_datetime(stamp).isoformat() if stamp else None,
                )
            )
        return records
    data = json.loads(body)
    return data[key] if key else data


async def search(sources, criteria=None, *, check=False, net=None, employers=None):
    c = Criteria.model_validate(criteria or {})
    if not 1 <= len(sources) <= 16:
        raise ValueError("1–16 sources")
    aliases = list(dict.fromkeys(sources))
    for a in aliases:
        endpoint(a)
    net = net or Network(slots=4, per_domain=1, interval=1, share=True)
    start = time.monotonic()
    now = datetime.now(timezone.utc)
    rows = {}
    errors = {}
    counts = {}

    async def read(a):
        url, key = endpoint(a)
        try:
            body, _ = await net.get(url)
            items = parse_feed(a, body, key)
            if not isinstance(items, list) or len(items) > 20000:
                raise ValueError()
            counts[a] = len(items)
            for i, j in enumerate(items):
                if i % 128 == 0:
                    await asyncio.sleep(0)
                if not isinstance(j, dict):
                    continue
                try:
                    row = shape(a, j)
                    if not row:
                        continue
                    if employers and a in employers and ":" in a:
                        row.update(employer_country=employers[a])
                    candidate = evaluate(row, c, now.date())
                    if candidate:
                        rows[(a, i)] = candidate
                except (TypeError, ValueError, AttributeError):
                    errors[a] = "invalid_record"
        except Exception as exc:
            errors[a] = type(exc).__name__

    async with net.session():
        await asyncio.gather(*(read(a) for a in aliases))
        ranked = sorted(
            rows.values(),
            key=lambda r: (len(r["unknown"]), -r["score"], r["source"], r["url"]),
        )
        unique = {}
        for r in ranked:
            unique.setdefault(r["url"], r)
        shortlist = list(unique.values())[: c.top]
        if check:
            robots = {}
            for row in shortlist:
                try:
                    await verify(net, row, robots)
                except Exception as exc:
                    errors[row["source"] + "/verify"] = type(exc).__name__
    for row in shortlist:
        row["status"] = (
            "confirmed" if row["verified"] and not row["unknown"] else "uncertain"
        )
    return dict(
        results=shortlist,
        summary=dict(
            retrieved=counts,
            candidates=len(unique),
            verified=sum(r["verified"] for r in shortlist),
            confirmed=sum(r["status"] == "confirmed" for r in shortlist),
            failures=errors,
            at=now.isoformat(),
            seconds=time.monotonic() - start,
        ),
    )


def enable(engine, aliases, check=False):
    """Configure from trusted host settings only. One search per hour per session."""
    for alias in aliases:
        endpoint(alias)
    net = Network(
        trust_env=engine.network.env, slots=4, per_domain=1, interval=1, share=True
    )
    next_run = 0

    async def jobs(criteria: dict):
        nonlocal next_run
        Criteria.model_validate(criteria)
        if time.monotonic() < next_run:
            raise PermissionError("hourly source cooldown")
        next_run = time.monotonic() + 3600
        response = await search(aliases, criteria, check=check, net=net)
        from .reasoning import pack

        while response["results"] and len(pack(response).encode()) > 24000:
            response["results"].pop()
            response["summary"]["truncated"] = True
        return response

    engine.opportunity_search = jobs
