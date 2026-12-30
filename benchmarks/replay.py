"""Counterfactual scheduling calculation, NOT an observed runtime."""

import json
from pathlib import Path

root = Path("reports/v03")
events = json.loads((root / "live-trace.json").read_text())["traceEvents"]
durations = [e["dur"] / 1e6 for e in events if e["name"] == "browser_page_http"]


def schedule(width):
    pending = []
    start = 0
    for duration in durations:
        if len(pending) >= width:
            start = max(start, min(pending))
            pending.remove(min(pending))
        start += 1
        pending.append(start + duration)
    return max(pending)


print(
    json.dumps(
        dict(
            kind="counterfactual_only",
            checks=len(durations),
            serial_phase_s=schedule(1),
            two_slot_phase_s=schedule(2),
            assumed_gap_s=1,
        )
    )
)
