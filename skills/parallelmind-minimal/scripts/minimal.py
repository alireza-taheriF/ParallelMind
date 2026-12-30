"""Offline, bounded standard-library subset. Only consumes inline JSON."""

import argparse, json, asyncio, time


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


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("path", help="doctor or a trusted local mission file")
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
    else:
        with open(a.path) as f:
            print(json.dumps(asyncio.run(run(json.load(f)))))
