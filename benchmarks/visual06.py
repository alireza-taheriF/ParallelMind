"""Render captured CLI JSON lines and local chart. Requires Pillow and DejaVu Sans Mono."""

import json
from pathlib import Path
from statistics import median

from PIL import Image, ImageDraw, ImageFont

root = Path("reports/v06")
out = Path("docs/assets")


def read(name):
    return list(map(json.loads, (root / (name + ".jsonl")).read_text().splitlines()))


def terminal():
    rows = read("live")
    frames = []
    delays = []
    previous = {}
    for i, r in enumerate(rows):
        im = Image.new("RGB", (1060, 396), "#0c1424")
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 1060, 47), fill="#192740")
        for j, col in enumerate(["#fc8887", "#ffd477", "#72e2ba"]):
            d.ellipse((22 + 23 * j, 18, 34 + 23 * j, 30), fill=col)

        def say(x, y, t, c="#ecf2ff", size=22):
            d.text(
                (x, y), t, font=ImageFont.truetype("DejaVuSansMono.ttf", size), fill=c
            )

        say(380, 11, "parallelmind   /   live demo", "#b1c3e3", 18)
        say(27, 69, "$ uv run parallelmind demo --live", "#77e2d0")
        for j, key in enumerate(("fifo", "aimd")):
            if r["policy"] == key:
                previous[key] = r
            snap = previous.get(key)
            y = 133 + j * 73
            say(28, y, "Sequential" if j == 0 else "Adaptive")
            d.rounded_rectangle((227, y, 781, y + 26), radius=6, fill="#202f4b")
            if snap:
                d.rounded_rectangle(
                    (227, y, 227 + 554 * snap["completed"] / 288, y + 26),
                    radius=6,
                    fill="#a491fd" if j == 0 else "#48dbbc",
                )
                say(
                    805,
                    y,
                    f"{snap['completed']:3}/288 {snap['seconds']:5.2f}s",
                    size=20,
                )
        say(
            28,
            282,
            f"queued {r['queued']:3}    running {r['running']:2}    peak {r['peak']:2}    errors {r['failed']}    {r['throughput']:6.1f} ops/s",
            "#c2d0ee",
            20,
        )
        say(
            28,
            337,
            f"partial sums {r['partial']}   |   two local missions, simulated waits",
            "#83a7cd",
            19,
        )
        frames.append(im)
        delays.append(
            2100 if i == len(rows) - 1 else 550 if r["completed"] == 288 else 185
        )
    frames[0].save(
        out / "terminal.gif",
        save_all=True,
        append_images=frames[1:],
        duration=delays,
        loop=0,
        optimize=True,
    )


def charts():
    rows = read("scale")
    modes = ["serial", "asyncio", "thread", "pm05", "pm06"]
    timings = {
        n: [
            median(x["seconds"] for x in rows if x["mode"] == m and x["n"] == n)
            for m in modes
        ]
        for n in sorted({x["n"] for x in rows})
    }
    table = [
        "| Operations | Serial | asyncio | Threads | v0.5 | v0.6 |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for n, values in timings.items():
        table.append(
            "| " + f"{n:,}" + " | " + " | ".join(f"{v:.6f}" for v in values) + " |"
        )
    (root / "medians.md").write_text(
        "# Median elapsed seconds · square sums\n\n" + "\n".join(table) + "\n"
    )
    rows = read("http")
    times = [
        (w, median(x["seconds"] for x in rows if x["width"] == w))
        for w in sorted({r["width"] for r in rows})
    ]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 408" font-family="DejaVu Sans,sans-serif" fill="#edf6ff"><rect width="1040" height="408" rx="22" fill="#101a30"/><text x="38" y="51" font-size="26" font-weight="bold">100 local HTTP reads · same top 20</text><text x="38" y="85" font-size="17" fill="#bfcee9">Median wall time in milliseconds    /    three randomized trials per width</text>'
    ]
    for i, (w, s) in enumerate(times):
        y = 113 + i * 40
        v = 690 * s / max(t for _, t in times)
        svg.append(
            f'<text x="39" y="{y + 17}" font-size="17">{w} slots</text><rect x="159" y="{y}" width="{v:.1f}" height="22" rx="6" fill="{"#a491fd" if i == 0 else "#47ddbb"}"/><text x="{173 + v}" y="{y + 17}" font-size="17">{s * 1000:.1f} ms</text>'
        )
    (out / "http.svg").write_text("".join(svg) + "</svg>")
    print(times)


if __name__ == "__main__":
    terminal()
    charts()
