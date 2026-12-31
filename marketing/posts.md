# Unpublished drafts

Replace relative links with commit-pinned links during editorial review. Keep the measurement boundaries.

## X thread

1. Can an agent rank 100 records with a single MCP call? In our local fixture it returned the same top 20 as 100 individual calls. [Logs](../reports/v06/host.jsonl)
2. The host defined the task once. Python filtered and ranked the records. Median exchanged application data went from 127,982 to 5,537 bytes. Model usage was unobserved. [Data](../reports/v06/host.jsonl)
3. More workers didn't always help. Eight slots beat sixteen on our local HTTP fixture. [Chart](../docs/assets/http.svg)
4. Try ParallelMind locally and show us a workload where this breaks down. Python, MCP and MIT license. [Quick start](../README.md)

## Reddit · r/Python

**Title — I measured the cost of making every integer an async task**

I'm maintaining ParallelMind, an execution library for agent tools. We used to yield once per integer in a zero-delay sum. The new path yields per bounded chunk. On a million squares the median fell from 6.667 s to 0.354 s. A plain loop took 0.106 s. [Raw trials and methodology](../reports/v06/README.md)

I'd like feedback on a better baseline for work that mixes I/O and short CPU bursts. The scripts and [source](../benchmarks/scale06.py) are public. No signup required.

## Reddit · r/mcp

**Title — One tool call or 100? A small MCP ranking experiment**

I work on ParallelMind. We measured three batch sizes with a local Python MCP client. One mission and 100 individual calls produced identical top-20 IDs. We counted application bytes separately from tokens. [Harness](../benchmarks/host.py) · [Results](../reports/v06/host.jsonl)

Which tool boundaries have made your own clients easier to debug? This is a local development build. The invited gateway still needs review.

## LinkedIn

A useful engineering question for AI agents is which steps need another model decision. We tested a deterministic ranking task through MCP and got the same ordered results in one call as in 100. [Experiment](../reports/v06/host.jsonl)

ParallelMind keeps planning with the host and moves repeatable work into a bounded Python runtime. Our [development preview](../README.md) includes the fixtures, the cases where plain Python wins and a guide to the security limitations. Feedback on reproducibility is especially welcome.
