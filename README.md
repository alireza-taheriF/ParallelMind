# ParallelMind

**Parallel execution for tool-calling agents** · Python 3.11+ · MIT · v0.1.0

ParallelMind runs a graph of independent operations under a host agent's control. The host selects the work, grants access and interprets results. One runtime handles scheduling, retries, validation and progress reporting. Local operation requires no model account.

[Quick start](#watch-concurrent-work) · [Architecture](docs/architecture.md) · [Integrations](docs/integration.md) · [Benchmarks](reports/results.md) · [راهنمای فارسی](docs/fa.md)

## Architecture

```mermaid
flowchart TD
  H[Host agent] --> S[Skill instructions]
  S --> A[CLI · MCP · HTTP]
  H --> P[Python SDK]
  A --> E[Engine and permission checks]
  P --> E
  E --> G[Validated task graph]
  G --> Q[Priority queue and adaptive admission]
  Q --> I[Async I/O and browser contexts]
  Q --> T[File parsing threads]
  Q --> C[CPU process pool]
  I & T & C --> V[Validate outputs]
  V --> D[(SQLite timings and checkpoints)]
  V --> R[Incremental results]
  V -->|release dependencies| Q
```

In [mission.json](mission.json), both producers can run at once. The third task waits for both values and validates the sorted list.

```mermaid
flowchart LR
  A["a · value 2"] --> R[rank · sort]
  B["b · value 1"] --> R
  R --> V["Expected output [1, 2]"]
```

## Integration status

| Interface | Evidence |
|---|---|
| Python SDK and JSON CLI | Local execution and validation |
| MCP over stdio | Official Python client tested against the 12-tool server |
| Authenticated HTTP | In-process bearer authentication tests |
| ChatGPT, Codex, Claude Code, Gemini CLI | Skill packages and documented setup, host installation unverified |
| ChatGPT Dot | No verified dedicated installation mechanism |
| Other tool callers and local models | SDK or MCP integration path, model-specific behavior untested |

## Performance

Three trials per configuration on Linux x86-64 with Python 3.12.14. The workload uses independent one-millisecond timers. Speedups are medians of paired ratios relative to serial execution.

| Mode | 1,000 tasks | Speedup | 10,000 tasks | Speedup |
|---|---:|---:|---:|---:|
| Sequential | 1.2767 s | 1.00× | 13.5031 s | 1.00× |
| Fixed, 16 slots | 0.1240 s | 10.29× | 1.3175 s | 9.98× |
| Adaptive | 0.1969 s | 6.57× | 1.5678 s | 8.37× |
| Adaptive with streaming | 0.1964 s | 6.58× | 1.7975 s | 7.30× |
| Cold cache | 0.2266 s | 5.66× | 2.0166 s | 6.71× |
| Warm cache | 0.0564 s | 22.62× | 0.6996 s | 19.33× |

At 1,000 tasks, streaming reduced median time to first consumed result from 196.48 ms to 7.01 ms. Warm cache hits skip the wait. Real workloads depend on CPU pressure, network latency and provider limits.

![Measured throughput](reports/performance.svg)

[72 raw trials](reports/raw.jsonl) · [Experimental design](docs/evaluation.md)

## Watch concurrent work

Install uv and Python 3.11 or newer. In the extracted source directory run

```sh
uv sync
uv run parallelmind doctor
uv run parallelmind demo
uv run parallelmind plan mission.json
uv run parallelmind run mission.json
uv run parallelmind status
uv run parallelmind benchmark --tasks 1000
uv run pytest -q
```

The demo prints active IDs every 50 ms. The included [terminal capture](reports/live.txt) shows 12 timer operations first in one slot and then with up to eight slots. The sample mission sorts outputs from independent producers. Use run - for standard input. Resume with `uv run parallelmind resume MISSION_ID --mission mission.json` and the identical original input. Numeric checkpoint coverage is described in [architecture](docs/architecture.md).

For a minimal environment install the wheel with pip. Add the all extra for MCP, HTTP, spreadsheets and browser support. Run `uv run python package.py` to generate a wheel, source ZIP and both skill packages from this tree.

## SDK

```python
import asyncio
from parallelmind import Engine, Mission, Task

async def main():
    engine = Engine(files={"paper": "README.md"})
    tasks = [Task(id="words", type="document", input={"file": "paper"}),
             Task(id="calc", type="cpu", input={"n": 500000}),
             Task(id="done", type="count", deps=["words", "calc"], equals={"count": 2})]
    run = engine.create(Mission(tasks=tasks))
    print(await run.run())

if __name__ == "__main__":
    asyncio.run(main())
```

For CLI reads configure exact aliases with --file paper=README.md or --url feed=https://example.org/path in the trusted launcher. Never accept those flags from mission content. See [input reference](skills/parallelmind/references/tasks.md). Use `uv run parallelmind mcp` for stdio or see the [compatibility matrix and installation guide](docs/integration.md) for ChatGPT, Dot, other hosts and HTTP. [راهنمای فارسی](docs/fa.md)

## Reproduce the demonstrations

```sh
uv run playwright install chromium
uv run python examples/demos.py
uv run python examples/jobs/discover.py
uv run python -m parallelmind.bench > reports/raw.jsonl
uv run python benchmarks/report.py
```

Use an installed chromium on PATH or install Playwright's browser and its OS dependencies. The local suite creates temporary fixtures for 1000 documents, three CSV and three Excel files, four loopback endpoints, four independent browser contexts, mixed CPU and I/O work, and cancellation with recovery. See [recorded runs](reports/final-demos.txt). Browser screenshots and downloads have the same lifetime as the temporary folder.

The separate job plugin contacts the public Anthropic and Scale AI Greenhouse boards. Review their terms and access policy before running. Change examples/jobs/profile.json for title keywords and a positive limit up to 1000. Two reads feed a bounded pipeline with case-insensitive title matching and a remote location check. It checks canonical board links against robots rules, requests pages at most once a second, requires HTTP 200 and an apply marker, and rejects an explicit closure message. It deduplicates by URL or company/title/location and ranks the first qualifying set by keyword count. It skips custom domains, redirects and jobs missing location evidence. It cannot confirm actual hiring status, residency eligibility or fully remote work. Missing fields stay empty. The [snapshot](reports/jobs/jobs.json) is time-specific and may reflect upstream caches. No applications or messages are sent.

## Evaluation

[Measurements and chart](reports/results.md) · [Method, resources and research outline](docs/evaluation.md) · [Limitations and safety](docs/architecture.md)

Run only in a trusted environment. Read the limitations before connecting new handlers. The release does not include a hosted service, desktop control, or a verified Dot installer.

## Known limitations

- Single-user operation with per-mission locks and memory estimates. Deploy only within trusted boundaries.
- Recovery restores eligible numeric checkpoints. Other reads can repeat. Reconcile external writes with the host.
- Cancellation cannot forcibly stop running threads or process functions.
- Browser automation targets a controlled test site. General desktop automation is outside this release.
- Performance on Apple Silicon and Windows remains unverified.

See the [MIT license](LICENSE) and [release history](CHANGELOG.md).
