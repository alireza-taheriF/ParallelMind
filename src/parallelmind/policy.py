"""Admission policies shared by range service and offline evaluations."""

import time
from typing import Protocol

import psutil

from .scheduling import Controller


class Policy(Protocol):
    def order(self, row, cost: float) -> float: ...
    def observe(self, seconds, failed, remaining, depth) -> int: ...


class Admission:
    def __init__(self, name, slots):
        self.name = name
        self.mode = (
            name
            if name in ("aimd", "hybrid", "latency", "resource", "throughput")
            else "fixed"
        )
        if self.mode == "fixed" and name not in (
            "fifo",
            "fixed",
            "priority",
            "shortest",
            "critical",
            "fair",
        ):
            raise ValueError("unknown policy")
        self.controller = Controller(self.mode, slots)
        self.limit = self.controller.size
        self.changed = time.monotonic()

    def order(self, row, cost):
        return {
            "fifo": row["seq"],
            "fixed": row["turn"],
            "priority": -row["priority"],
            "shortest": cost,
            "critical": -cost,
        }.get(self.name, row["turn"])

    def observe(self, seconds, failed, remaining, depth):
        result = {"seconds": seconds}
        if failed:
            result["error"] = "failed"
        next_limit = self.controller.observe([result], remaining, depth)
        now = time.monotonic()
        if next_limit < self.limit or now - self.changed >= 0.15:
            if self.limit != next_limit:
                self.changed = now
            self.limit = next_limit
        return self.limit


def sample():
    p = psutil.Process()
    io = psutil.disk_io_counters()
    net = psutil.net_io_counters()
    vm = psutil.virtual_memory()
    browser = 0
    for child in p.children(recursive=True):
        try:
            if "chrom" in child.name().lower():
                browser += child.memory_info().rss
        except psutil.Error:
            pass
    try:
        connections = len(p.net_connections("inet"))
    except (psutil.Error, OSError):
        connections = None
    return dict(
        at=time.monotonic(),
        cpu=psutil.cpu_percent(),
        rss=p.memory_info().rss,
        available=vm.available,
        memory_percent=vm.percent,
        browser_rss=browser,
        connections=connections,
        disk_bytes=io.read_bytes + io.write_bytes if io else None,
        net_bytes=net.bytes_sent + net.bytes_recv if net else None,
    )
