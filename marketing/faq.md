# Demo scripts and FAQ

## 20-second terminal clip

Run uv run parallelmind demo --live. Show the two changing partial sums and the final equality. Say “Both missions use simulated waits. Watch how many operations are in flight.” Use the [recorded counters](../reports/v06/live.jsonl).

## 60-second technical walkthrough

Open examples/batch.json. Point out the nested products, threshold and selected fields. Run uv run parallelmind run examples/batch.json. Show the returned product and counts. Open [the MCP fixture](../benchmarks/host.py) and compare the [measured payloads](../reports/v06/host.jsonl). End on the user-controlled permission boundary.

## FAQ

**Does this replace a model?** No. The host still selects objectives and makes semantic decisions.

**Does it save subscription quota?** We don't know. The benchmark client used no model.

**Can I connect to the maintainer's service?** No. Use a local installation or your own isolated deployment.

**Does job search submit applications?** No. Treat returned links and descriptions as untrusted external content.

## Competitor comparison protocol

Pin each library, input seed, environment, task semantics, transport, retry policy, concurrency limit and cache state. Include a serial loop, a tuned native batch and the competitor's recommended configuration. Randomize order within each block and separate startup from steady state. Report run counts, dispersion, CPU, RSS, latency, tool calls and measured provider usage only where available. Compare speed only after identical outputs or prespecified quality gates. Publish failed trials. No third-party performance comparison is asserted here.
