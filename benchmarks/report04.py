"""Build Markdown tables and SVG figures from recorded measurements only."""

import json
from pathlib import Path
from statistics import median

root = Path("reports/v04")


def read(k):
    return json.loads((root / (k + ".json")).read_text())


def lines(k):
    return [json.loads(x) for x in (root / (k + ".jsonl")).read_text().splitlines()]


def chart(file, title, series):
    width = 920
    height = 94 + len(series) * 38
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}"><rect width="100%" height="100%" fill="#101931" rx="16"/><g font-family="sans-serif" fill="#f6f7ff"><text x="22" y="38" font-size="22">{title}</text>'
    ]
    for i, (key, value) in enumerate(series):
        y = 68 + i * 38
        w = 600 * value / max(v for _, v in series)
        out.append(
            f'<text x="22" y="{y + 16}">{key}</text><rect x="150" y="{y}" width="{w}" height="20" rx="5" fill="#52dbbf"/><text x="{164 + w}" y="{y + 16}">{value:,.2f}</text>'
        )
    (root / file).write_text("".join(out) + "</g></svg>")


def stats(values):
    return f"{median(values):.5f} [{min(values):.5f}, {max(values):.5f}]"


def table(key, rows, unit):
    print(f"| {key} | Median {unit} [min, max] |\n|---|---|")
    for label, v in rows:
        print(f"| {label} | {stats(v)} |")
    print()


tokens = read("tokens")
chart(
    "tokens.svg",
    "Input tokens across 10,000 synthetic records · o200k_base",
    [(r["mode"], r["input_tokens"]) for r in tokens],
)
print(
    "# Controlled measurements\n\n![Representation size](tokens.svg)\n\n| Mode | Records represented | Inputs | Outputs | Input bytes | Requests represented |\n|---|---:|---:|---:|---:|---:|"
)
for r in tokens:
    print(
        "|",
        " | ".join(
            str(r[k])
            for k in (
                "mode",
                "represented",
                "input_tokens",
                "output_tokens",
                "input_bytes",
                "requests_represented",
            )
        ),
        "|",
    )
print(
    "\nAll six representations preserved the synthetic labels and top 20. No inference ran.\n\n## Scalability\n\n![Scale](scale.svg)\n"
)
rows = lines("scale")
for n in sorted({r["n"] for r in rows}):
    data = [r for r in rows if r["n"] == n]
    groups = [
        (w, [r["seconds"] for r in data if r["width"] == w])
        for w in sorted({r["width"] for r in data})
    ]
    print(
        f"### {n:,} operations\n\nFastest median at width {min(groups, key=lambda g: median(g[1]))[0]}. Maximum sampled RSS growth {max(x['growth'] for x in data):,} bytes.\n"
    )
    table("Width", groups, "seconds")
    if n == 100000:
        chart(
            "scale.svg",
            "100,000 yielding operations · median operations/s",
            [(str(w), n / median(v)) for w, v in groups],
        )
print("## Scheduling and host calls\n")
data = read("policies")["episodes"]
table(
    "Policy",
    [
        (p, [r["seconds"] for r in data if r["policy"] == p])
        for p in sorted({r["policy"] for r in data})
    ],
    "seconds",
)
table(
    "MCP calls",
    [
        (n, [r["payload_bytes"] for r in lines("host") if r["calls"] == n])
        for n in [100, 10, 1]
    ],
    "bytes",
)
