"""Synthetic decision-equivalent representations. No model calls."""

import json
import math
import random
import subprocess

from ..reasoning import pack


def dataset():
    rng = random.Random(401)
    for i in range(10000):
        y = rng.random() < 0.32
        note = (
            rng.choice(["runs offline", "works without connectivity"])
            if y
            else rng.choice(["requires the network", "online access required"])
        )
        yield (
            dict(
                id=i,
                offline=None if i % 12 == 0 else y,
                description=f"Test module {i} {note}.",
                metadata={
                    "revision": i % 100,
                    "archive": "Synthetic listing. Documentation supplied with example. No third-party data.",
                },
                rating=rng.randrange(1000),
            ),
            y,
        )


def classify(r):
    if r["offline"] is not None:
        return r["offline"]
    return "offline" in r["description"] or "without connectivity" in r["description"]


def sizes(messages, tokenizer):
    if tokenizer == "js":
        script = """const e=require("js-tiktoken").getEncoding("o200k_base");const rows=JSON.parse(require("fs").readFileSync(0,"utf8"));console.log(JSON.stringify(rows.map(group=>group.reduce((a,b)=>a+e.encode(b).length,0))))"""
        return json.loads(
            subprocess.check_output(
                ["node", "-e", script], input=json.dumps(messages).encode()
            )
        )
    return [sum(math.ceil(len(v.encode()) / 4) for v in group) for group in messages]


def experiment(tokenizer=None):
    pairs = list(dataset())
    truth = {r["id"] for r, y in pairs if y}
    expected = sorted(
        (r for r, y in pairs if y), key=lambda r: (-r["rating"], r["id"])
    )[:20]
    rows = []
    messages = []
    for mode in (
        "full",
        "individual",
        "batched",
        "projected",
        "escalated",
        "optimized",
    ):
        n = {"full": 10000, "individual": 1}.get(mode, 100)
        pending = []
        predicted = {}
        for r, _ in pairs:
            if mode in ("escalated", "optimized") and r["offline"] is not None:
                predicted[r["id"]] = r["offline"]
                continue
            if mode == "optimized":
                item = dict(id=r["id"], description=r["description"], offline=None)
            elif mode == "projected":
                item = {k: r[k] for k in ("id", "offline", "description")}
            else:
                item = r
            pending.append(item)
        inp = []
        out = []
        for j in range(0, len(pending), n):
            group = pending[j : j + n]
            inp.append(
                pack(["Classify offline operation. Return booleans in order.", group])
            )
            answers = [classify(item) for item in group]
            out.append(pack(answers))
            predicted.update(
                {item["id"]: answer for item, answer in zip(group, answers)}
            )
        found = {i for i, v in predicted.items() if v}
        ranking = sorted(
            (r for r, _ in pairs if r["id"] in found),
            key=lambda r: (-r["rating"], r["id"]),
        )[:20]
        p = len(found & truth) / len(found)
        r = len(found & truth) / len(truth)
        if found != truth or ranking != expected:
            raise ValueError("inconsistent output")
        messages.extend([inp, out])
        rows.append(
            dict(
                mode=mode,
                records=10000,
                represented=len(pending),
                input_bytes=sum(len(x.encode()) for x in inp),
                output_bytes=sum(len(x.encode()) for x in out),
                requests_represented=len(inp),
                model_calls=0,
                precision=p,
                recall=r,
                f1=2 * p * r / (p + r),
                precision_at_20=sum(x["id"] in truth for x in ranking) / 20,
                ranking_agreement=ranking == expected,
                false_exclusions=len(truth - found),
            )
        )
    counts = sizes(messages, tokenizer)
    for i, row in enumerate(rows):
        row.update(
            counter="js-tiktoken o200k_base"
            if tokenizer == "js"
            else "estimated bytes/4",
            input_tokens=counts[i * 2],
            output_tokens=counts[i * 2 + 1],
            input_reduction=1 - counts[i * 2] / counts[0],
        )
    return rows


if __name__ == "__main__":
    print(json.dumps(experiment("js"), indent=2))
