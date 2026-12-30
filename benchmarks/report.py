import json
import statistics
from pathlib import Path

root = Path("reports")
rows = [json.loads(line) for line in (root / "raw.jsonl").read_text().splitlines()]
assert len(rows) == 72
svg = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="690"><rect width="100%" height="100%" fill="#102334"/><g font-family="sans-serif" font-size="14" fill="white"><text x="24" y="30" font-size="21">ParallelMind   /   Median tasks per second · 3 trials · 1 ms timers</text>'
]
table = [
    "| N | Mode | Seconds | Tasks/s | Speedup | First consumed ms | Max RSS MiB |",
    "|---:|---|---:|---:|---:|---:|---:|",
]
for j, n in enumerate((10, 100, 1000, 10000)):
    for i, mode in enumerate(("serial", "fixed", "adaptive", "stream", "cold", "warm")):
        group = [r for r in rows if r["mode"] == mode and r["n"] == n]

        def med(k):
            return statistics.median(r[k] for r in group)

        speed = med("per_sec")
        x, y = 24 + 440 * (j % 2), 80 + 310 * (j // 2) + 38 * i
        if not i:
            svg.append(
                f'<text x="{x}" y="{y - 14}" font-weight="bold">{n:,} tasks</text>'
            )
        color = ["#fba875", "#7dd3fc", "#65d7bf", "#d4bcff", "#cdd7e0", "#fce892"][i]
        svg.append(
            f'<text x="{x}" y="{y + 16}">{mode}</text><rect x="{x + 80}" y="{y}" width="{speed / 90}" height="20" fill="{color}"/><text x="{x + 88 + speed / 90}" y="{y + 16}">{speed:.0f}</text>'
        )
        table.append(
            f"|{n}|{mode}|{med('seconds'):.4f}|{speed:.0f}|{med('speedup'):.2f}|{1000 * med('first_consumed'):.2f}|{max(r['rss'] for r in group) / 1048576:.1f}|"
        )
(root / "performance.svg").write_text("".join(svg) + "</g></svg>")
(root / "results.md").write_text(
    "# Local measurements\n\n![Throughput](performance.svg)\n\n"
    + "\n".join(table)
    + "\n"
)
