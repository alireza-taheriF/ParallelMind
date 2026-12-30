"""Standard-library inline tasks and an explicit two-board aggregate probe."""

import argparse
import asyncio
import json
import time


async def run(m):
    if set(m) - {"tasks", "workers"} or not 1 <= len(m["tasks"]) <= 1000:
        raise ValueError("unsupported mission")
    workers = m.get("workers", 8)
    if not 1 <= workers <= 32:
        raise ValueError("workers")
    slots = asyncio.Semaphore(workers)

    async def one(t):
        if set(t) - {"id", "type", "input"}:
            raise ValueError("unsupported task fields")
        async with slots:
            a = t["input"]
            if t["type"] == "delay":
                await asyncio.sleep(min(5, max(0, a["seconds"])))
                return a["value"]
            if t["type"] == "normalize":
                return [x.strip().casefold() for x in a["items"]]
            if t["type"] == "dedup":
                return list(dict.fromkeys(a["items"]))
            if t["type"] == "sort":
                return sorted(a["items"])
            raise ValueError("unsupported type")

    ids = [t["id"] for t in m["tasks"]]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate")
    return dict(zip(ids, await asyncio.gather(*(one(t) for t in m["tasks"]))))


def feed(board, proxy, start):
    from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

    if board not in ("anthropic", "scaleai"):
        raise ValueError("unapproved board")

    class Deny(HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    client = build_opener(Deny(), ProxyHandler() if proxy else ProxyHandler({}))
    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs"
    begin = time.perf_counter() - start
    with client.open(
        Request(url, headers={"User-Agent": "ParallelMind/0.3"}), timeout=15
    ) as response:
        data = response.read(8000001)
        if len(data) > 8000000:
            raise ValueError("oversize")
    end = time.perf_counter() - start
    return json.loads(data)["jobs"], [begin, end]


async def probe_boards(proxy=False, reader=feed):
    start = time.perf_counter()
    boards = ("anthropic", "scaleai")
    results = await asyncio.gather(
        *(asyncio.to_thread(reader, b, proxy, start) for b in boards),
        return_exceptions=True,
    )
    spans = {}
    counts = {}
    failures = {}
    ids = set()
    groups = set()
    for name, result in zip(boards, results):
        if isinstance(result, Exception):
            failures[name] = type(result).__name__
            continue
        rows, spans[name] = result
        counts[name] = len(rows)
        for row in rows:
            ids.add(row["id"])
            groups.add(
                (
                    row["title"].strip().casefold(),
                    row["location"]["name"].strip().casefold(),
                )
            )
    overlap = (
        max(0, min(v[1] for v in spans.values()) - max(v[0] for v in spans.values()))
        if len(spans) == 2
        else 0
    )
    return dict(
        counts=counts,
        unique_ids=len(ids),
        unique_groups=len(groups),
        failures=failures,
        spans=spans,
        overlap_s=overlap,
        seconds=time.perf_counter() - start,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("path", help="doctor or a trusted local mission file")
    p.add_argument(
        "--allow-boards",
        action="store_true",
        help="Permit two fixed public reads for the boards command",
    )
    p.add_argument("--trust-env", action="store_true", help="Allow environment proxies")
    a = p.parse_args()
    if a.path == "doctor":
        s = time.perf_counter()
        if asyncio.run(
            run({"tasks": [{"id": "a", "type": "sort", "input": {"items": [2, 1]}}]})
        ) != {"a": [1, 2]}:
            raise RuntimeError()
        print(
            json.dumps(
                dict(
                    mode="BUNDLED_RUNTIME",
                    subset="minimal",
                    reason="offline sort passed",
                    seconds=time.perf_counter() - s,
                )
            )
        )
    elif a.path == "boards":
        if not a.allow_boards:
            p.error("requires host permission and --allow-boards")
        print(json.dumps(asyncio.run(probe_boards(a.trust_env))))
    else:
        with open(a.path) as f:
            print(json.dumps(asyncio.run(run(json.load(f)))))
