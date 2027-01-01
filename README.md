<p align="center"><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.es.md">Español</a> · <a href="README.fa.md">فارسی</a> · <a href="README.ja.md">日本語</a></p>

![ParallelMind](docs/assets/banner.svg)

# ParallelMind

**Give your AI agent the power to execute thousands of tasks through a single mission.**

[![Tests](https://github.com/alireza-taheriF/ParallelMind/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/alireza-taheriF/ParallelMind/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-397ba9)](pyproject.toml)
[![Install](https://img.shields.io/badge/install-uv%20sync-16a890)](#60-second-quick-start)
[![MCP](https://img.shields.io/badge/MCP-stdio-855ad1)](docs/clients.md)
[![MIT](https://img.shields.io/badge/license-MIT-367a6d)](LICENSE)

Your agent decides what matters. ParallelMind schedules independent reads, applies deterministic rules and returns the evidence your agent needs. Run locally with Python or attach through MCP. No model key required.

[**v0.6.0 release**](https://github.com/alireza-taheriF/ParallelMind/releases/tag/v0.6.0) · [Quick start](#60-second-quick-start) · [Measurements](reports/v06/README.md) · [Connect a client](docs/clients.md) · [Self-host](docs/gateway.md)

## Watch two missions run

![Recorded CLI counters for two local missions](docs/assets/terminal.gif)

The [recorded demo](reports/v06/live.jsonl) uses simulated waits. Both runs finish with the same two sums. The animation displays sampled terminal counters at presentation speed.

## Where the time goes

When an agent processes a hundred records one at a time, every tool call repeats setup and returns more context to inspect. Instead, give it the sources, constraints, ranking rule and output budget once.

| On the same 100-record [MCP fixture](reports/v06/host.jsonl) | Individual calls | One mission |
|---|---:|---:|
| Tool calls | 100 | 1 |
| Median exchanged application bytes | 127,982 | 5,537 |
| Final ranked IDs | Same 20 | Same 20 |

## How it works

1. The host grants access to specific sources and sends a structured mission.
2. The runtime validates dependencies, schedules ready work and limits active operations.
3. Local operators filter, deduplicate and rank records. The host can request more detail by reference.

## Measured performance

![Median elapsed time for 100 local HTTP requests](docs/assets/http.svg)

Eight slots gave the lowest median on this loopback fixture. At one million integer squares, batching reduced the previous runtime's median from 6.667 s to 0.354 s. A plain Python loop finished in 0.106 s. Use it for simple arithmetic when you don't need scheduling or recovery.

[Inspect all five baselines](reports/v06/medians.md) · [Reproduce the experiment](reports/v06/README.md)

## 60-second quick start

With [uv](https://docs.astral.sh/uv/) and Git installed, try a local mission. Initial dependency downloads may take longer.

~~~sh
git clone -b v0.6.0 https://github.com/alireza-taheriF/ParallelMind.git
cd ParallelMind
uv sync --locked
uv run parallelmind demo --live
uv run parallelmind run examples/batch.json
~~~

The batch example should return one row with region `west` and name `B`. For a wheel-only install, download the [release wheel and checksums](https://github.com/alireza-taheriF/ParallelMind/releases/tag/v0.6.0), verify the hash and run `python -m pip install ./parallelmind-0.6.0-py3-none-any.whl`. For MCP use `python -m pip install './parallelmind-0.6.0-py3-none-any.whl[all]'`.

## MCP installation and supported clients

Run `uv run parallelmind mcp` under a stdio client. Use the [configuration and smoke test](docs/clients.md) to verify the route. The official Python MCP client is tested. ChatGPT, personal agents, Codex, Claude Code, Cursor and Gemini CLI still need individual v0.6 acceptance checks.

## Example missions

| Goal | Try |
|---|---|
| Overlap reads and join dependencies | [Task graph](mission.json) |
| Filter products nested inside teams | [Record batch](examples/batch.json) |
| Sum 100,000 squares with a cursor | [Lazy range](examples/range.json) |
| Retrieve a bounded page from Python | [SDK example](docs/development.md) |

## Job discovery

[Example mission](examples/opportunities.json) searches for remote AI roles with minimum compensation and employer-country exclusions. The [public sample](reports/v06/jobs.json) found **zero fully confirmed matches**. Five pages passed a title and apply-text check. Employer location and pay remained uncertain. See [source permissions](docs/sources.md) before making live requests. ParallelMind never applies for you.

## Token optimization

Project fields and filter locally, then send only unresolved decisions for review. The [tokenizer experiment](reports/v04/tokens.json) measures representation size on synthetic data. Actual provider usage and account savings are unknown.

## Architecture

![Host, three execution routes and compact results](docs/assets/architecture.svg)

[Compiler and kernel](docs/v04.md) · [Python extensions](docs/development.md) · [Native skill](skills/parallelmind-native/SKILL.md)

## Self-hosting and security

Local execution is the default. The [owner gateway and isolated pilot](docs/gateway.md) have distinct credentials, databases and trust boundaries. Keep owner access private. The pilot serves at most four invited identities and disables network missions by default. [Report security concerns privately](SECURITY.md).

## Limits and roadmap

Only numeric ranges have lazy durable cursors. Some operators materialize inputs. The multi-user gateway requires administrator provisioning. Public signup, full marketplace coverage and production hardening remain [roadmap items](ROADMAP.md).

## Contribute

[Development guide](CONTRIBUTING.md) · [Starter tasks](docs/first-issues.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [MIT license](LICENSE)

If this helped you remove a round trip from your agent, star ParallelMind and share a reproducible example.
