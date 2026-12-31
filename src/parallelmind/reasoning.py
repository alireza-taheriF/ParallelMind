"""Scoped, opt-in reasoning. A host callback accepts a batch and a hard token ceiling."""

import asyncio
import json
import math
from dataclasses import asdict, dataclass
from typing import Protocol


def pack(x):
    return json.dumps(
        x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


@dataclass
class Usage:
    measured_input: int | None = None
    measured_output: int | None = None
    estimated_input: int = 0
    estimated_output: int = 0
    model_calls: int = 0
    host_tool_calls: int = 0
    input_bytes: int = 0
    output_bytes: int = 0
    hits: int = 0
    avoided: int = 0


class Ledger:
    def __init__(self, total, stages=None, tokenizer=None):
        self.remaining = total
        self.stages = dict(stages or {})
        self.encode = tokenizer
        self.usage = Usage()

    def record(self, value, output=False):
        body = pack(value)
        size = len(body.encode())
        k = "output" if output else "input"
        u = self.usage
        setattr(u, k + "_bytes", getattr(u, k + "_bytes") + size)
        if self.encode:
            n = len(self.encode(body))
            setattr(u, "measured_" + k, (getattr(u, "measured_" + k) or 0) + n)
        else:
            n = math.ceil(size / 4)
            setattr(u, "estimated_" + k, getattr(u, "estimated_" + k) + n)
        return n

    def reserve(self, stage, n):
        if n < 0 or n > min(self.remaining, self.stages.get(stage, self.remaining)):
            raise PermissionError("token ceiling")
        self.remaining -= n
        if stage in self.stages:
            self.stages[stage] -= n

    def summary(self):
        return dict(asdict(self.usage), remaining=self.remaining)


class Model(Protocol):
    async def __call__(self, batch: list[dict], limit: int) -> list[bool | None]: ...


class Gateway:
    def __init__(
        self,
        ledger,
        local: Model | None = None,
        host: Model | None = None,
        timeout=15,
        max_calls=8,
    ):
        self.ledger = ledger
        self.adapters = [("local", local), ("host", host)]
        self.timeout = timeout
        self.max_calls = max_calls
        self.cache = {}

    async def review(self, rows, fields, batch=32):
        if not fields or not 1 <= batch <= 128:
            raise ValueError("select fields and a bounded batch")
        results = []
        pending = {}
        u = self.ledger.usage
        for i, r in enumerate(rows):
            results.append(r.get("decision"))
            if type(results[-1]) is bool:
                u.avoided += 1
                continue
            results[-1] = None
            k = pack({f: r[f] for f in fields if f in r})
            if k in self.cache:
                results[i] = self.cache[k]
                u.hits += 1
            else:
                if k in pending:
                    u.avoided += 1
                pending.setdefault(k, []).append(i)
        for stage, adapter in self.adapters:
            if not adapter:
                continue
            keys = list(pending)
            for start in range(0, len(keys), batch):
                if u.model_calls >= self.max_calls:
                    break
                selected = keys[start : start + batch]
                data = list(map(json.loads, selected))
                # Without a tokenizer use UTF-8 length as a conservative reservation for byte BPE.
                text = pack(data)
                limit = (
                    (
                        len(self.ledger.encode(text))
                        if self.ledger.encode
                        else len(text.encode())
                    )
                    + 8 * len(data)
                    + 2
                )
                if limit > min(
                    self.ledger.remaining, self.ledger.stages.get(stage, limit)
                ):
                    continue
                self.ledger.reserve(stage, limit)
                self.ledger.record(data)
                u.model_calls += 1
                try:
                    async with asyncio.timeout(self.timeout):
                        out = await adapter(data, limit)
                except (TimeoutError, OSError):
                    continue
                if (
                    not isinstance(out, list)
                    or len(out) != len(data)
                    or any(v is not None and type(v) is not bool for v in out)
                ):
                    raise ValueError("invalid classification")
                self.ledger.record(out, True)
                for k, v in zip(selected, out):
                    if v is not None:
                        self.cache[k] = v
                        for i in pending.pop(k):
                            results[i] = v
        return results


def delta(previous, current):
    return {k: v for k, v in current.items() if k not in previous or previous[k] != v}
