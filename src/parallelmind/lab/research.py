"""Offline policy evaluation on observed episodes, no inference or exploration."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Constraints:
    quality: float
    recall: float
    memory: int
    slots: int
    tokens: int

    def feasible(self, e):
        return (
            e["quality"] >= self.quality
            and e["recall"] >= self.recall
            and e["rss"] <= self.memory
            and e["peak"] <= self.slots
            and e["tokens"] <= self.tokens
            and e["authorized"] is True
            and e["rate_ok"] is True
        )


def replay(episodes, bounds, scales, weights=(1, 1, 1, 1)):
    if (
        len(weights) != 4
        or len(scales) != 4
        or not all(math.isfinite(x) for x in (*weights, *scales))
        or min(weights) < 0
        or min(scales) <= 0
    ):
        raise ValueError("invalid weights or scales")
    rows = []
    for e in episodes:
        if not bounds.feasible(e):
            continue
        vector = tuple(
            e[k] / scale
            for k, scale in zip(("seconds", "tokens", "rss", "errors"), scales)
        )
        if any(x < 0 or not math.isfinite(x) for x in vector):
            raise ValueError("invalid observation")
        cost = sum(x * w for x, w in zip(vector, weights))
        rows.append(
            dict(
                state=e["state"],
                action=e["policy"],
                metrics=vector,
                J=cost,
                reward=-cost,
            )
        )
    for row in rows:
        row["pareto"] = not any(
            x["metrics"] != row["metrics"]
            and all(a <= b for a, b in zip(x["metrics"], row["metrics"]))
            for x in rows
            if x["state"] == row["state"]
        )
    return sorted(rows, key=lambda x: x["J"])
