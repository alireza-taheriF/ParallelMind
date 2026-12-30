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
