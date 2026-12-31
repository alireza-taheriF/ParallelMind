"""Pure record operations. Only explicit barriers materialize a full input."""

import heapq
import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime
from difflib import SequenceMatcher
from html.parser import HTMLParser
from itertools import islice
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC", str(value)).casefold().split())


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.data = []

    def handle_data(self, d):
        self.data.append(d)


def text(html):
    parser = Text()
    parser.feed(html)
    return " ".join(parser.data)


def keywords(value, terms):
    value = normalize(value)
    return [
        t
        for t in terms
        if re.search(r"(?<!\w)" + re.escape(normalize(t)) + r"(?!\w)", value)
    ]


def eligibility(row, rules):
    if not rules:
        return None
    unknown = False
    for k, v in rules.items():
        if row.get(k) in (None, ""):
            unknown = True
        elif normalize(row[k]) != normalize(v):
            return False
    return None if unknown else True


class Op(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    op: Literal[
        "flat_map",
        "merge",
        "normalize",
        "compare",
        "partition",
        "window",
        "sample",
        "cache",
        "rank",
        "map",
        "filter",
        "reduce",
        "batch",
        "join",
        "group_by",
        "deduplicate",
        "sort",
        "top_k",
        "validate",
        "transform",
        "fetch",
        "extract",
        "retry",
        "checkpoint",
        "aggregate",
    ]
    field: str = "value"
    as_field: str = "value"
    fields: list[str] = []
    method: Literal[
        "normalize",
        "html",
        "date",
        "fuzzy",
        "exact",
        "score",
        "eligibility",
        "sum",
        "count",
        "min",
        "max",
        "contains",
        "gte",
    ] = "normalize"
    value: object = None
    rules: dict = {}
    weights: dict[str, float] = {}
    rows: list[dict] = Field(default_factory=list, max_length=10000)
    k: int = Field(10, ge=1, le=10000)
    descending: bool = True
    retries: int = Field(0, ge=0, le=4)

    @model_validator(mode="after")
    def supported_method(self):
        if self.op in ("reduce", "aggregate") and self.method not in (
            "sum",
            "count",
            "min",
            "max",
        ):
            raise ValueError("select a reduction method")
        if self.op == "filter" and self.method not in (
            "normalize",
            "exact",
            "contains",
            "eligibility",
            "gte",
        ):
            raise ValueError("invalid filter")
        if self.op in ("map", "transform") and self.method not in (
            "normalize",
            "html",
            "date",
            "eligibility",
            "exact",
            "fuzzy",
            "score",
        ):
            raise ValueError("invalid transform")
        return self


def apply(row, o):
    v = row.get(o.field)
    if o.op == "validate":
        if not all(k in row and row[k] is not None for k in o.fields):
            raise ValueError("missing required field")
        return row
    if o.op == "extract":
        return {k: row[k] for k in o.fields if k in row}
    if o.op == "filter":
        if o.method == "gte":
            ok = v is not None and v >= o.value
        elif o.method == "contains":
            ok = normalize(o.value) in normalize(v or "")
        elif o.method == "eligibility":
            ok = eligibility(row, o.rules) is not False
        else:
            ok = v == o.value
        return row if ok else None
    match o.method:
        case "normalize":
            result = normalize(v)
        case "date":
            result = datetime.fromisoformat(v).isoformat()
        case "html":
            result = text(v)
        case "exact":
            result = v == o.value
        case "score":
            result = sum(o.weights[k] for k in keywords(v, o.weights))
        case "eligibility":
            result = eligibility(row, o.rules)
        case "fuzzy":
            result = SequenceMatcher(
                None, normalize(v)[:2048], normalize(o.value)[:2048]
            ).ratio()
        case _:
            raise ValueError("invalid transform")
    return {**row, o.as_field: result}


def fused(rows, steps):
    for row in rows:
        for o in steps:
            row = apply(row, o)
            if row is None:
                break
        if row is not None:
            yield row


def barrier(rows, o):
    key = lambda r: r[o.field]
    if o.op == "flat_map":
        for row in rows:
            for part in key(row):
                yield {**row, o.as_field: part}
    elif o.op == "merge":
        yield from rows
        yield from o.rows
    elif o.op == "normalize":
        for row in rows:
            yield {**row, o.as_field: normalize(key(row))}
    elif o.op == "compare":
        for row in rows:
            yield {**row, o.as_field: key(row) == o.value}
    elif o.op == "partition":
        for row in rows:
            yield {**row, o.as_field: "match" if key(row) == o.value else "other"}
    elif o.op == "window":
        from collections import deque

        window = deque(maxlen=o.k)
        for row in rows:
            window.append(row)
            if len(window) == o.k:
                yield {"items": list(window)}
    elif o.op == "sample":
        import random

        rng = random.Random(4)
        sample = []
        for i, row in enumerate(rows):
            if i < o.k:
                sample.append(row)
            else:
                j = rng.randrange(i + 1)
                if j < o.k:
                    sample[j] = row
        yield from sample
    elif o.op == "rank":
        for i, row in enumerate(sorted(rows, key=key, reverse=o.descending), 1):
            yield {**row, o.as_field: i}
    elif o.op == "cache":
        from functools import lru_cache

        cached = lru_cache(maxsize=o.k)(normalize)
        for row in rows:
            yield {**row, o.as_field: cached(str(key(row)))}
    elif o.op == "batch":
        it = iter(rows)
        while group := list(islice(it, o.k)):
            yield {"items": group}
    elif o.op == "deduplicate":
        seen = set()
        for row in rows:
            token = json.dumps(
                [row[k] for k in o.fields] if o.fields else key(row), sort_keys=True
            )
            if token not in seen:
                seen.add(token)
                yield row
    elif o.op == "join":
        index = defaultdict(list)
        for r in o.rows:
            index[key(r)].append(r)
        for row in rows:
            for r in index[key(row)]:
                yield {**row, **r}
    elif o.op == "group_by":
        groups = defaultdict(list)
        for row in rows:
            groups[key(row)].append(row)
        for k, v in groups.items():
            yield {o.field: k, "items": v}
    elif o.op == "sort":
        yield from sorted(rows, key=key, reverse=o.descending)
    elif o.op == "top_k":
        yield from (heapq.nlargest if o.descending else heapq.nsmallest)(
            o.k, rows, key=key
        )
    elif o.op in ("reduce", "aggregate"):
        if o.method == "count":
            result = sum(1 for _ in rows)
        else:
            result = {"sum": sum, "min": min, "max": max}[o.method](map(key, rows))
        yield {o.as_field: result}
    else:
        raise ValueError("expected a record operator")


def compile_steps(ops):
    groups = []
    for op in ops:
        if op.op in ("map", "transform", "extract", "filter", "validate"):
            if not groups or not isinstance(groups[-1], list):
                groups.append([])
            groups[-1].append(op)
        else:
            groups.append(op)
    return groups


def limited(rows):
    for i, row in enumerate(rows):
        if i >= 100000:
            raise ValueError("operator expansion limit exceeded")
        yield row


def process(rows, steps, checkpoints=None):
    for group in compile_steps(steps):
        if isinstance(group, list):
            rows = fused(rows, group)
        elif group.op == "checkpoint":
            rows = list(rows)
            if checkpoints is not None:
                checkpoints[group.as_field] = rows
        else:
            rows = limited(barrier(rows, group))
    return rows
