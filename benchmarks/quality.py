"""Reviewable synthetic labels, CA geography and technical roles only."""

import json
from pathlib import Path

from parallelmind.boards import classify


def evaluate():
    data = json.loads(Path("examples/jobs/labels.json").read_text())
    profile = {"country": "CA"}
    unique = {r["id"]: r for r in data}
    known = {i for i, r in unique.items() if r["relevant"] is not None}
    truth = {i for i in known if unique[i]["relevant"]}

    def predict(order):
        results = {i: classify(unique[i], profile) for i in order}
        return sorted(
            [(i, v) for i, v in results.items() if v and i in known],
            key=lambda x: (-x[1]["score"], x[0]),
        )

    ranked = predict(unique)
    found = {i for i, _ in ranked}
    p = len(truth & found) / len(found)
    r = len(truth & found) / len(truth)
    return dict(
        labeled=len(known),
        ambiguous=len(unique) - len(known),
        duplicate=len(data) - len(unique),
        precision=p,
        recall=r,
        f1=2 * p * r / (p + r),
        precision_at_5=sum(i in truth for i, _ in ranked[:5]) / 5,
        ranking_consistent=ranked == predict(reversed(unique)),
        false_exclusions=sorted(truth - found),
        false_positives=sorted(found - truth),
        false_eligibility_claims=sum(
            v["eligibility"] == "geo_match"
            and "CA" not in unique[i].get("allowed_countries", [])
            for i, v in ranked
        ),
        location_errors=sum(
            v["mode"] != unique[i].get("mode", v["mode"]) for i, v in ranked
        ),
    )


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
