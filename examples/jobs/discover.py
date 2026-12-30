"""Greenhouse public job board plugin. No application actions."""

import asyncio
import csv
import json
import re
from contextlib import aclosing
from datetime import UTC, datetime
from pathlib import Path
from urllib.robotparser import RobotFileParser

import httpx
from openpyxl import Workbook

from parallelmind import Engine, Mission, Task
from parallelmind.stream import pipeline

boards = ["anthropic", "scaleai"]
origin = "https://job-boards.greenhouse.io"


async def discover(profile, client):
    errors = []
    robot = RobotFileParser()
    response = await client.get(origin + "/robots.txt")
    response.raise_for_status()
    robot.parse(response.text.splitlines())

    async def feed(a, p):
        b = a["board"]
        r = await client.get(
            "https://boards-api.greenhouse.io/v1/boards/" + b + "/jobs"
        )
        r.raise_for_status()
        return {"jobs": r.json()["jobs"]}

    async def source():
        engine = Engine()
        engine.registry["board"] = feed
        run = engine.create(
            Mission(
                tasks=[Task(id=b, type="board", input={"board": b}) for b in boards]
            )
        )
        task = asyncio.create_task(run.run())
        seen = set()
        try:
            while True:
                for b in set(run.results) - seen:
                    seen.add(b)
                    result = run.results[b]
                    if "error" in result:
                        errors.append([b, result["error"]])
                        continue
                    for job in result["data"]["jobs"]:
                        yield b, job
                if task.done():
                    await task
                    break
                await asyncio.wait([task], timeout=0.02)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def match(pair):
        b, j = pair
        title = j["title"]
        loc = j["location"]["name"]
        url = j["absolute_url"]
        hits = [
            k
            for k in profile["keywords"]
            if re.search(r"\b" + re.escape(k) + r"\b", title, re.IGNORECASE)
        ]
        if (
            hits
            and "remote" in loc.lower()
            and url == f"{origin}/{b}/jobs/{j['id']}"
            and robot.can_fetch("ParallelMind", url)
        ):
            return dict(
                title=title,
                company=j.get("company_name") or b,
                country=j.get("country"),
                remote=loc,
                salary=j.get("salary"),
                employment_type=j.get("employment_type"),
                required_skills=j.get("required_skills"),
                experience=j.get("experience"),
                published=j.get("first_published"),
                url=url,
                source="Greenhouse/" + b,
                retrieved=datetime.now(UTC).isoformat(),
                score=len(hits),
                explanation=", ".join(hits),
            )

    lock = asyncio.Lock()

    async def verify(row):
        async with lock:
            await asyncio.sleep(max(1, robot.crawl_delay("ParallelMind") or 0))
            try:
                r = await client.get(row["url"])
                if r.status_code == 429:
                    raise RuntimeError("rate limited")
                if (
                    r.status_code == 200
                    and "apply" in r.text.lower()
                    and "no longer available" not in r.text.lower()
                ):
                    return row
                errors.append([row["url"], r.status_code])
            except httpx.HTTPError:
                errors.append([row["url"], "network"])

    rows = []
    urls = set()
    keys = set()
    async with aclosing(pipeline(source(), match, verify, width=2)) as stream:
        async for row in stream:
            key = tuple(
                " ".join(row[k].casefold().split())
                for k in ("company", "title", "remote")
            )
            if key in keys or row["url"] in urls:
                continue
            urls.add(row["url"])
            keys.add(key)
            rows.append(row)
            print(len(rows), row["title"], flush=True)
            if len(rows) >= min(1000, profile["limit"]):
                break
    print("verified", len(rows), "errors", errors)
    return sorted(rows, key=lambda x: -x["score"])


def export(rows, path):
    path.mkdir(exist_ok=True)
    (path / "jobs.json").write_text(json.dumps(rows, indent=2))
    w = Workbook()
    with (path / "jobs.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        for line in [list(rows[0])] + [list(r.values()) for r in rows] if rows else []:
            cells = [str(v) if v != None else "" for v in line]
            cells = [
                "'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v
                for v in cells
            ]
            writer.writerow(cells)
            w.active.append(cells)
    w.save(path / "jobs.xlsx")


async def main():
    profile = json.loads(Path(__file__).with_name("profile.json").read_text())
    async with httpx.AsyncClient(
        timeout=15, headers={"User-Agent": "ParallelMind/0.1"}
    ) as c:
        export(await discover(profile, c), Path("reports/jobs"))


if __name__ == "__main__":
    asyncio.run(main())
