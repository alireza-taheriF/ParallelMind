"""Process-local timings. Do not put payloads, URLs or user keys in traces."""

import json
import os
import tempfile
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import psutil


def atomic(path, data):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            os.unlink(f.name)
            raise
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


class Profile:
    def __init__(self):
        self.start = time.perf_counter()
        self.cpu = time.process_time()
        self.proc = psutil.Process()
        self.rss = self.proc.memory_info().rss
        self.trace = []
        self.bytes = 0
        self.first = None
        self.path = {}
        self.last = self.start
        self.count = Counter()

    def sample(self):
        self.rss = max(self.rss, self.proc.memory_info().rss)

    def emit(self, name, start, end=None, lane=0, kind="stage"):
        end = time.perf_counter() if end is None else end
        self.trace.append(
            dict(
                name=name,
                cat=kind,
                ph="X",
                pid=1,
                tid=lane,
                ts=(start - self.start) * 1e6,
                dur=(end - start) * 1e6,
            )
        )
        if end - self.last > 0.02:
            self.sample()
            self.last = end

    @contextmanager
    def span(self, name, lane=0):
        s = time.perf_counter()
        try:
            yield
        finally:
            self.emit(name, s, lane=lane)

    def useful(self):
        if self.first is None:
            self.first = time.perf_counter() - self.start

    def report(self, workers=1):
        self.sample()
        total = max(time.perf_counter() - self.start, 1e-9)
        stages = Counter()
        changes = []
        for e in self.trace:
            stages[e["name"]] += e["dur"] / 1e6
            if e["cat"] == "work":
                changes.extend([(e["ts"], 1), (e["ts"] + e["dur"], -1)])
        last = active = peak = overlap = busy = 0
        for ts, d in sorted(changes):
            if active > 1:
                overlap += ts - last
            busy += active * (ts - last)
            active += d
            last = ts
            peak = max(peak, active)
        network = stages["network"] + stages["application_http"]
        return dict(
            runtime_s=total,
            host_total_s=None,
            first_s=self.first,
            stage_seconds=dict(stages),
            largest_cumulative_stage=max(stages, key=stages.get, default=None),
            overlap_s=overlap / 1e6,
            peak=peak,
            slot_utilization=busy / 1e6 / (workers * total),
            cpu_percent=(time.process_time() - self.cpu) * 100 / total,
            peak_rss_sampled=self.rss,
            bytes_received=self.bytes,
            bytes_per_network_second=self.bytes / network if network else None,
            critical_dependency_s=max(self.path.values(), default=None),
            counts=dict(self.count),
        )

    def write(self, path):
        atomic(path, json.dumps({"traceEvents": self.trace}).encode())
