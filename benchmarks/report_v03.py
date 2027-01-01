"""Derive the v0.3 comparison tables and charts solely from recorded runs."""

import json
import statistics
from collections import defaultdict
from pathlib import Path

root = Path("reports/v03")


def records(name):
    return [json.loads(x) for x in (root / (name + ".jsonl")).read_text().splitlines()]


def groups(name, key):
    out = defaultdict(list)
    for row in records(name):
        out[row[key]].append(row)
    return out


def median(rows, k="seconds"):
    return statistics.median(x[k] for x in rows)


def chart(name, header, labels):
    height = 84 + len(labels) * 37
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 {height}" width="860" height="{height}"><rect width="100%" height="100%" fill="#131a32"/><g font-family="sans-serif" font-size="16" fill="#fff"><text x="25" y="35" font-size="20">{header}</text>'
    ]
    for j, (label, v) in enumerate(labels):
        y = 56 + j * 37
        width = 555 * v / max(t[1] for t in labels)
        color = "#7ee7cf" if v == min(t[1] for t in labels) else "#9faff7"
        svg.append(
            f'<text x="25" y="{y + 17}">{label}</text><rect x="165" y="{y}" width="{width}" height="21" rx="3" fill="{color}"/><text x="{177 + width}" y="{y + 17}">{v:.1f}</text>'
        )
    (root / (name + ".svg")).write_text("".join(svg) + "</g></svg>")


timers = records("timers")
assert len(timers) == 231 and all(
    x["correct"] and x["ranking_agreement"] == 1 for x in timers
)
modes = [
    "serial",
    "v01",
    "v02",
    "fixed",
    "aimd",
    "latency",
    "throughput",
    "resource",
    "hybrid",
    "stream",
    "optimized",
]
lines = [
    "# ParallelMind v0.3 measurements",
    "",
    "See [method and limitations](../../docs/v03.md) before comparing runs. All table times are medians in milliseconds.",
    "",
    "![Timer results](timer.svg)",
    "",
    "| Tasks | " + " | ".join(modes) + " |",
    "|---:|" + "---:|" * len(modes),
]
for n in sorted({r["n"] for r in timers}):
    values = []
    for m in modes:
        rows = [r for r in timers if r["mode"] == m and r["n"] == n]
        assert len(rows) == 3
        values.append((m, 1000 * median(rows)))
    if n == 1000:
        chart(
            "timer",
            "1,000 independent 1 ms timers · median elapsed ms · lower is better",
            values,
        )
    lines.append(f"|{n}|" + "|".join(f"{v:.2f}" for l, v in values) + "|")
lines += [
    "",
    "## Controlled HTTP",
    "",
    "![Loopback sweep](loopback.svg)",
    "",
    "| Slots | Total ms | First ms | Speedup | Max sampled MiB |",
    "|---:|---:|---:|---:|---:|",
]
values = []
for w, rows in sorted(groups("http", "width").items()):
    assert len(rows) == 3 and not any(r["errors"] for r in rows)
    values.append((f"{w} slots", 1000 * median(rows)))
    lines.append(
        f"|{w}|{1000 * median(rows):.2f}|{1000 * median(rows, 'first'):.2f}|{median(rows, 'speedup'):.2f}×|{max(x['rss'] for x in rows) / 2**20:.1f}|"
    )
chart("loopback", "100 loopback requests · median elapsed ms · lower is better", values)
lines += [
    "",
    "## Local ablations",
    "",
    "| Fixture | Mode | Median ms | Trials |",
    "|---|---|---:|---:|",
]
for name, key in [("cache", "mode"), ("ablation", "mode"), ("general", "test")]:
    for mode, rows in groups(name, key).items():
        if "seconds" in rows[0]:
            lines.append(f"|{name}|{mode}|{median(rows) * 1000:.2f}|{len(rows)}|")
lines += [
    "",
    "[Timers](timers.jsonl) · [Loopback](http.jsonl) · [Cache](cache.jsonl) · [Batching](ablation.jsonl) · [Generalization](general.jsonl) · [Synthetic labels](quality.json) · [Live aggregate](live.json)",
]
(root / "README.md").write_text("\n".join(lines) + "\n")
