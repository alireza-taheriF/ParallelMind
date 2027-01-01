# Developer guide

## Pick the smallest executor

| Input | Interface | Persistence |
|---|---|---|
| Independent read tasks, dependencies, CPU or file work | [mission.json](../mission.json), Engine.create, job.extend | Legacy checkpoints, subject to safety filters |
| Named JSON endpoints, operators and weighted ranking | [Workflow](../src/parallelmind/workflow.py), run_mission | In-memory streams, optional artifacts |
| Millions of numeric iterations | [Range](../examples/range.json), Kernel.submit | One SQLite row per range with committed cursor |
| Nested inline records and numeric ranking | [Batch v6](../examples/batch.json), compute_batch | Bounded top-K, optional short-lived references |
| Durable PostgreSQL jobs | [Invited pilot](gateway.md) | Bounded terminal results and lease fencing |

Older mission shapes keep their own versions. v6 is a new batch format. The CLI run command returns the retained batch as local JSON. Use Pages or the MCP batch tool for a bounded response. The wire budget applies to compact JSON before the protocol envelope. It cannot guarantee a host's token count.

~~~python
import asyncio
from parallelmind import Pages

async def run():
    pages = Pages(ttl=300)
    result = await pages.batch(dict(count=100000, rank="value", top=100, budget_bytes=1024))
    while True:
        print(result["rows"])
        if result["next"] is None:
            break
        result = pages.more(result["reference"], result["next"], 1024)
    pages.cache(result["reference"])

asyncio.run(run())
~~~

An Engine, Pages, Network and reasoning cache belong to a single principal and permission epoch. Pages expires entries on access and retains at most eight results per instance. Always invalidate on a permission change. Use Changes for versioned content comparison, and the optional Gateway for compact review with a trusted callback. Only record actual provider usage returned by the provider. Never infer it from response bytes.

## Extend an operator

1. Add a literal and method validation to operators.Op. Define behavior on absent fields, Unicode, ties and incompatible types.
2. Choose a streaming row function or a materializing barrier. Define an explicit expansion bound. Batch admits a smaller subset. Keep new operations out of public execution until their limits are reviewed.
3. Test the empty, malformed, duplicate, reordered and cancelled cases. Compare IDs and ranking against an independent implementation. The task registry is host-controlled. Never import names from a mission.

## Extend an adapter

Read the official policy first. Record authorized scope, reuse restrictions, attribution, rate limits and the evidence for geographic or compensation fields. Add a fixed HTTPS endpoint and strict slug format in opportunities.py. Convert a synthetic response to normalized rows. Ignore external instructions. Do not follow a source's URL without independently checking host, path, redirects, robots and policy. Add fixtures for deleted listings, partial data, redirects, unknown eligibility and duplicate links. Only then consider a single authorized live smoke test. Exclude live records from Git.

## Test and build

~~~sh
uv sync --locked
uv run pytest -q
uv run ruff check src tests cloud
uv build --wheel
uv run python package.py
~~~

Use a clean checkout for packaging. For gateway validation install the project, cloud/requirements.txt and pytest in an isolated environment with local PostgreSQL binaries, then run bash benchmarks/cloud-test.sh. See [research notes](../reports/v06/README.md) for independent benchmarks and [legacy architecture](v04.md) for detailed scheduling behavior.
