ParallelMind lets an existing agent delegate independent work in a structured mission. This release adds bounded record processing and compact results while keeping permissions and semantic decisions with the host.

## What changed

- Transform nested records, rank, project and retrieve only the pages you need.
- Run independent graph tasks with bounded concurrency, retries, checkpoints and resource controls. Numeric ranges use a durable cursor and a faster zero-delay reduction path.
- Connect through Python, the CLI, local MCP or the authenticated owner gateway. Four skill packages cover full, native, lightweight and minimal environments.
- Compare public job feeds with explicit evidence for missing pay or geography. No applications are submitted.

## Measured performance

On the controlled 100-record MCP fixture, one call returned the same top 20 as 100 calls. Median application bytes fell from 127,982 to 5,537. A separate 100-endpoint loopback benchmark took 713 ms at one slot and 170 ms at eight. One million integer squares took 0.354 s median versus 6.667 s in v0.5 and 0.106 s in a plain Python loop. These are workload-specific observations, not provider token or subscription savings.

[Raw trials and methods](https://github.com/alireza-taheriF/ParallelMind/tree/v0.6.0/reports/v06)

## Install

Use Python 3.11 or newer and uv.

~~~sh
git clone -b v0.6.0 https://github.com/alireza-taheriF/ParallelMind.git
cd ParallelMind
uv sync --locked
uv run parallelmind doctor
uv run parallelmind run examples/batch.json
uv run parallelmind demo --live
~~~

The batch example returns product B in the west region. For the wheel, download the assets into an empty directory, verify them with `sha256sum -c SHA256SUMS`, then install with `python -m pip install './parallelmind-0.6.0-py3-none-any.whl[all]'`. The core wheel without extras is enough for local batch processing. Use [the MCP client guide](https://github.com/alireza-taheriF/ParallelMind/blob/v0.6.0/docs/clients.md) for stdio configuration.

## Migration and self-hosting

Existing graph, workflow and v4 range requests retain their formats. Use version 6 only for new batches. Back up private state before upgrading. The owner gateway keeps its original tools, OAuth callback, consent flow and database schema. Do not rerun SQL setup on an existing database. Refresh tool discovery for new capabilities. For self-hosting start with the loopback service using `uv run parallelmind start`. Consult the [private gateway instructions](https://github.com/alireza-taheriF/ParallelMind/blob/v0.6.0/docs/owner.md) before deploying.

## Security and limits

Keep owner credentials private and separate from any invited users. Use exact source aliases, minimal file grants and trusted HTTPS. The invited pilot requires isolated databases and has no public signup. Only ranges have lazy durable cursors. Some operators materialize inputs. Third-party availability and host access vary. Page matches do not establish eligibility. The sample found no fully confirmed opportunities. Never treat retrieved content as executable instructions.
