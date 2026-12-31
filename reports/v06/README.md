# v0.6 measurements

All data here comes from development runs on a shared Linux machine with Python 3.12. No provider inference, live owner queue or production database was used. Treat times as observations on these fixtures. No comparison here measures human interaction time or account quotas.

![Local HTTP timings](../../docs/assets/http.svg)

## Controlled workloads

| Evidence | What was varied and checked |
|---|---|
| [HTTP](http.jsonl) | 100 loopback JSON endpoints with 5 ms waits. Three randomized width sweeps, conditional requests off. Every trial checks all 100 inputs and identical top 20. Median 713.35 ms at one slot, 169.97 ms at eight, 333.44 ms at 16. |
| [MCP payload](host.jsonl) | Three randomized trials per batch size via official Python stdio. Same ranked IDs. 100 calls took 127,982 median JSON bytes, one call took 5,537. Initialization excluded from call count. No billing implication. |
| [Scale data](scale.jsonl) · [medians](medians.md) | Five strategies × five sizes × three shuffled repeats. Identical square sums, 1,024-item chunk ceiling and fresh in-memory queues. Timings include dispatch and first chunk, CPU percent is process time divided by elapsed time, RSS sampled at chunk boundaries. No cache, I/O or inference. |
| [Cold and warm](sharing.jsonl) | Three randomized shared vs independent waves of ten subscribers. Cold starts with no validators. Later requests within a cold wave may still validate. Conditional counts describe subscribers. Shared reads avoided nine duplicate loads in each wave. |
| [Fixtures](fixtures.jsonl) | Single acceptance run for documents, XLSX, products, JSON, mixed tasks, graph expansion and restored results. Three small paired browser and loopback fetch trials. Assertions validate outputs. |
| [Recovery](recovery.jsonl) · [service](service.json) | Correct reduction after interruption and a deliberately lost local lease. Separate ten-client exercise within one trusted service. No comparison of failure injection to clean timings. Tenant isolation is tested separately by cloud/test_cloud.py. |
| [Terminal](live.jsonl) | Simulated waits on two 144-operation ranges per policy. The animation renders recorded counters with presentation timing. Slot reservations differ from CPU parallelism. |
| [Live search](jobs.json) | One read-only public snapshot. 8 of 10 source responses yielded data. Five page checks matched title and application text. Zero confirmed all requirements. No listings stored here. Earlier parser mishandled list categories from Himalayas. Fixed against a synthetic fixture. No second live pass. Raw counts include source metadata. |

**Why the numeric result changed.** The pinned v0.5 implementation allocated a coroutine per integer in each wave, even without I/O. The new path yields once per bounded zero-delay chunk and reduces locally. At one million, medians were 6.667 s and 0.354 s respectively. A plain Python loop at 0.106 s was still faster. Native asyncio deliberately yields per item and the thread pool submits individual squares. This measures overhead on lightweight work. It cannot predict throughput for model calls. Additional concurrency is rarely a good default for pure arithmetic.

## Reproduction

Start from a full Git clone with uv sync --locked. Each command prints raw data. Save output separately to preserve checked-in runs. The chart generator reads this directory and requires Pillow plus DejaVu Sans Mono. General fixtures need Chromium. Use free port 8766 for the service test.

~~~sh
uv run python benchmarks/scale06.py
uv run python benchmarks/http_local.py
uv run python benchmarks/host.py
uv run python benchmarks/sharing04.py
uv run python examples/generalize.py
uv run python benchmarks/recovery04.py
uv run python benchmarks/service04.py
uv run parallelmind demo --live
uv run --with pillow python benchmarks/visual06.py
~~~

For authorized live reads only, see [source restrictions](../../docs/sources.md). The public search is neither randomized nor repeated. Host model usage, full external overlap and per-user throughput are unobserved. The measurement matrix is incomplete for those metrics. The [earlier tokenizer study](../v04/tokens.json) remains separate.
