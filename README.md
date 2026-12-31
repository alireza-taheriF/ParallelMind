> **v0.4.0 development branch** · [Install and migrate](docs/v04.md) · [Evidence](reports/v04/README.md) · [Dot tests](docs/dot04.md) · [Native skill](skills/parallelmind-native/SKILL.md)
>
> **100 MCP calls → 1** on a local ranking task. **446,356 → 16,543 input tokens** in a synthetic representation test with no model inference. [Inspect the raw comparisons](reports/v04/tables.md). Published release links below still refer to v0.1.0.

<p align="center"><a href="README.md">English</a>　·　<a href="README.fa.md">فارسی</a>　·　<a href="README.zh-CN.md">简体中文</a></p>

![ParallelMind](docs/parallelmind.svg)

<p align="center">
<a href="https://github.com/alireza-taheriF/ParallelMind/actions/workflows/test.yml"><img src="https://github.com/alireza-taheriF/ParallelMind/actions/workflows/test.yml/badge.svg?branch=main" alt="CI"></a>
<a href="https://github.com/alireza-taheriF/ParallelMind/releases/latest"><img src="https://img.shields.io/github/v/release/alireza-taheriF/ParallelMind?color=755ce0" alt="Release"></a>
<a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.11%2B-3776ab" alt="Python 3.11+"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-1b907c" alt="MIT"></a>
</p>

# Why should one slow task hold up the other eleven?

Your agent decides what to do. **ParallelMind runs independent tasks together** and starts each dependent step when its inputs are ready. Try it locally with no API key or model account.

> **12 timers, one recorded run.** One slot took **1.78 s**. With up to eight slots, all twelve finished in **0.36 s**. [Inspect the terminal log](reports/live.txt) or try the same experiment below.

## Watch it run

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git, then run these commands.

```sh
git clone -b v0.4/universal-execution-engine https://github.com/alireza-taheriF/ParallelMind.git
cd ParallelMind
uv sync --locked
uv run parallelmind demo
uv run parallelmind demo --live
```

Watch the active IDs. At 0.20 seconds in the recorded parallel run, four tasks had already finished while eight were still in flight.

```text
8 slots 0.20s active ['2', '3', '4', '5', '6', '7', '8', '9'] completed 4
8 slots 0.36s active [] completed 12
```

## Connect your agent

| Start here | What you get |
|---|---|
| [MCP](docs/integration.md) | 13 tools over stdio. Submit a graph, track progress, page through results or cancel. Tested with the official Python client. |
| [Full skill](https://github.com/alireza-taheriF/ParallelMind/releases/download/v0.1.0/parallelmind.zip) · [Lite](https://github.com/alireza-taheriF/ParallelMind/releases/download/v0.1.0/parallelmind-lite.zip) | Bundled Python runtime or instructions only. See [host setup](docs/integration.md) for ChatGPT, Codex, Claude Code and Gemini CLI. |
| [CLI](skills/parallelmind/references/tasks.md) · [HTTP](docs/integration.md) | Run JSON missions locally or use the optional bearer-authenticated loopback service. |

For MCP clients that accept this configuration, replace the path with your clone's absolute path. Start with `parallelmind_capabilities`. Host-specific skill installation and ChatGPT Dot support remain unverified.

```json
{
  "mcpServers": {
    "parallelmind": {
      "command": "uv",
      "args": ["--directory", "/absolute/path/to/ParallelMind", "run", "parallelmind", "mcp"]
    }
  }
}
```

## Build your first task graph

Save this as `example.py` in the project root and run `uv run python example.py`. A file reader and a CPU worker can start together. The final task checks that both returned successfully.

```mermaid
flowchart LR
  A[README.md] --> B[document]
  C[500000] --> D[cpu]
  B --> E[count = 2]
  D --> E
```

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

## Try a real workflow

- [Local suite](examples/demos.py) — count words in 1,000 documents, inspect CSV and Excel files, fill four isolated browser forms on a local site, and resume an interrupted run. [Recorded results](reports/final-demos.txt)
- [Job discovery](examples/jobs/discover.py) — customize [keywords](examples/jobs/profile.json), check two public Greenhouse boards, deduplicate and export JSON, CSV and XLSX. Review site terms first. Remote eligibility and availability require confirmation. No applications are sent.

```sh
uv run playwright install chromium
uv run python examples/demos.py
uv run python examples/jobs/discover.py
```

## When does parallelism help?

Each task waited for a 1 ms timer and returned its index. The table shows median elapsed time over three trials on Linux x86-64 with Python 3.12.14. Fixed concurrency won on these uniform waits. Streaming delivered the first result to the consumer earlier.

| Mode | 1,000 tasks | 10,000 tasks |
|---|---:|---:|
| Sequential | 1.2767 s | 13.5031 s |
| Fixed (16 slots) | **0.1240 s** | **1.3175 s** |
| Adaptive | 0.1969 s | 1.5678 s |
| Adaptive + streaming | 0.1964 s | 1.7975 s |

At 1,000 tasks, streaming cut time to first consumed result from **196.48 ms to 7.01 ms**. These numbers measure local timers. Real sites impose their own latency and rate limits. [All 72 trials](reports/raw.jsonl) · [Charts and cache results](reports/results.md) · [Method](docs/evaluation.md)

## Under the hood

```mermaid
flowchart TD
  A[SDK · CLI · MCP · HTTP] --> B[Engine]
  B --> C[Graph validation]
  C --> D[Priority queue]
  D --> E[Async I/O · Playwright]
  D --> F[Threads · Processes]
  E --> G[Output validation]
  F --> G
  G --> H[(SQLite)]
  G --> I[Results]
  G -->|Ready dependencies| D
```

**Experimental, single-user runtime.** Configure trusted file and URL aliases in the launcher. Keep secrets out of missions. Only eligible numeric checkpoints survive restarts. Other reads may repeat. Cancellation may leave a worker finishing its current operation. Browser demos use a controlled site. Windows and Apple Silicon remain unverified. [Architecture and safety](docs/architecture.md)

<details>
<summary>Run the tests and reproduce the benchmark</summary>

```sh
uv run parallelmind doctor
uv run parallelmind plan mission.json
uv run parallelmind run mission.json
uv run parallelmind status
uv run pytest -q
uv run parallelmind benchmark --tasks 1000
uv run python -m parallelmind.bench > reports/raw.jsonl
uv run python benchmarks/report.py
```

</details>

---

**What would you run in parallel?** [Share a workload](https://github.com/alireza-taheriF/ParallelMind/issues/new) with the task count, bottleneck and reproducible steps. Remove private data first. [MIT](LICENSE) · [Release notes](CHANGELOG.md)
