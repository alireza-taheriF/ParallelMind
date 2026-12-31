"""Host-side route verification. Caller supplies authorized, harmless probes only."""

import asyncio
import time


async def detect(*, local=None, client=None, native=None, parallel=False):
    reasons = []
    if local:
        try:
            evidence = await local()
            if evidence.get("mode") in (
                "BUNDLED_RUNTIME",
                "INSTALLED_RUNTIME",
            ) and evidence.get("reason"):
                return evidence
            reasons.append("Local self-test did not confirm a route")
        except Exception as err:
            reasons.append("Local probe failed with " + type(err).__name__)
    if client:
        try:
            import json

            info = await client.call_tool("parallelmind_capabilities", {})
            result = await client.call_tool(
                "parallelmind_execute",
                {
                    "mission": {
                        "tasks": [
                            {"id": "probe", "type": "sort", "input": {"items": [2, 1]}}
                        ]
                    }
                },
            )
            if (
                not info.isError
                and not result.isError
                and "sort" in json.loads(info.content[0].text)["types"]
                and json.loads(result.content[0].text)["rows"][0][1]["data"]["items"]
                == [1, 2]
            ):
                return dict(
                    mode="CONNECTED_RUNTIME",
                    reason="Authorized MCP session returned capabilities and sorted the probe",
                )
            reasons.append("MCP capability or sort check failed")
        except Exception as err:
            reasons.append("MCP probe failed with " + type(err).__name__)
    if native:

        async def read():
            start = time.perf_counter()
            success = await native()
            return start, time.perf_counter(), success is True

        try:
            if parallel:
                a, b = await asyncio.gather(read(), read(), return_exceptions=True)
                spans = [v for v in (a, b) if isinstance(v, tuple) and v[2]]
                if len(spans) == 2 and max(a[0], b[0]) < min(a[1], b[1]):
                    return dict(
                        mode="HOST_NATIVE",
                        reason="Two successful authorized calls overlapped at the host boundary",
                    )
                ok = bool(spans)
            else:
                ok = (await read())[2]
            if ok:
                return dict(
                    mode="SEQUENTIAL_FALLBACK",
                    reason="Read succeeded without confirmed overlap",
                )
            reasons.append("Native check did not succeed")
        except Exception as err:
            reasons.append("Native probe failed with " + type(err).__name__)
    return dict(
        mode="INSTRUCTION_ONLY", reason="; ".join(reasons) or "No routes supplied"
    )


PROTOCOL = 4


class Routes:
    """One host session. Probes are trusted callbacks, never mission inputs."""

    def __init__(self, ttl=30):
        self.ttl = ttl
        self.cache = {}

    async def negotiate(self, probes, refresh=False):
        attempts = []
        for mode, probe in probes.items():
            if mode not in {
                "HOST_NATIVE",
                "LOCAL_RUNTIME",
                "CONNECTED_RUNTIME",
                "BUNDLED_RUNTIME",
                "DISTRIBUTED_RUNTIME",
                "SEQUENTIAL_FALLBACK",
            }:
                raise ValueError("invalid route")
            start = time.monotonic()
            entry = self.cache.get(mode)
            if not refresh and entry and entry[0] is probe and entry[1] > start:
                return dict(entry[2], cached=True, attempts=attempts)
            self.cache.pop(mode, None)
            try:
                async with asyncio.timeout(5):
                    info = await probe()
                if info.get("protocol") != PROTOCOL:
                    raise ValueError("protocol")
                if info.get("ok") is not True or info.get("mode") != mode:
                    raise ValueError("health")
                if mode == "BUNDLED_RUNTIME" and info.get("origin") != "skill":
                    raise ValueError("provenance")
                if mode == "DISTRIBUTED_RUNTIME" and not info.get("workers"):
                    raise ValueError("workers")
                if mode == "HOST_NATIVE" and not info.get("overlap_s", 0) > 0:
                    raise ValueError("overlap")
                result = dict(
                    mode=mode,
                    protocol=PROTOCOL,
                    elapsed_s=time.monotonic() - start,
                    capabilities=info.get("capabilities", []),
                    cached=False,
                    attempts=attempts,
                )
                self.cache[mode] = (probe, start + self.ttl, result)
                return result
            except Exception as exc:
                code = (
                    str(exc)
                    if type(exc) is ValueError
                    and str(exc)
                    in ("protocol", "health", "workers", "overlap", "provenance")
                    else type(exc).__name__
                )
                attempts.append(
                    dict(mode=mode, reason=code, elapsed_s=time.monotonic() - start)
                )
        return dict(
            mode="INSTRUCTION_ONLY", attempts=attempts, reason="No verified route"
        )
