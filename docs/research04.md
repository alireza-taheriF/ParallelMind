# ParallelMind: Resource-Aware Parallel Execution and Token-Efficient Scheduling for Computer-Using AI Agents

## Research outline

1. Ask how much verified work can be completed at fixed hardware, inference budget and permissions. Distinguish host decision time from executor wall time.
2. Test whether deterministic projection preserves recall, whether adaptive admission improves completion latency under contention and whether overlap survives verification pacing.
3. Compare scheduling with [Amdahl, 1967](https://doi.org/10.1145/1465482.1465560), [Dean and Barroso, 2013](https://doi.org/10.1145/2408776.2408794), [Linux CFS virtual runtime](https://docs.kernel.org/scheduler/sched-design-CFS.html) and [RFC 5681](https://www.rfc-editor.org/rfc/rfc5681). The application controllers borrow ideas and do not implement TCP. [Li et al., 2010](https://doi.org/10.1145/1772690.1772758) motivates a future contextual-bandit baseline.
4. Minimize J = αT + βC + γR + δE over feasible observed actions. In lab.research.replay, divide elapsed seconds, token count, sampled RSS and errors by caller scales. Reject inadequate quality or recall, excess memory, slots or tokens and missing permission or rate approval. Compare Pareto dominance within equal states. Reward is −J. Recorded episodes contain initial workload size and capacity, policy choice and outcome. Replay scores observed actions only. No learned policy or counterfactual estimate.
5. Report exact output checks, recall, completion distributions, queue and memory growth. Repeat on isolated hardware with observed host usage before extrapolating. These tests cannot answer the equal-inference-budget question for a proprietary model.

## Reproduce from a full checkout

Run uv sync --locked. Use Python 3.11 or 3.12. The following print raw data in the order named. Redirect to a scratch directory to preserve historical measurements.

~~~sh
uv run python -m parallelmind.lab.scale
uv run python benchmarks/policies04.py
uv run python benchmarks/host.py
uv run python benchmarks/sharing04.py
uv run python benchmarks/recovery04.py
uv run python benchmarks/service04.py
uv run parallelmind benchmark --tasks 100 --compare-versions
uv run parallelmind demo --live
PM_STRESS_LOCAL=1 uv run python examples/generalize.py
uv run parallelmind benchmark --tokens
uv run python benchmarks/report04.py
~~~

The fixture requires installed Chromium or an explicitly installed Playwright browser. The service fixture needs free loopback port 8766. The report generator reads reports/v04 and emits Markdown on stdout, updating the SVGs. The default token experiment estimates UTF-8 bytes divided by four. To reproduce the recorded counts, make js-tiktoken 1.0.21 available to Node via NODE_PATH and use --tokens --tokenizer js. No installation is performed. The generator fixes its seed and includes 834 missing boolean fields with unambiguous descriptions. Exact rules compute labels locally. Individual, batched, projected, escalated and combined representations retain the same labels, top-20 order and no false exclusions. This is a deliberately simple classification task. The full-context string may exceed a model context window.

Only with permission for both public job boards and inherited network settings, run these once each. Both scripts use the repository's public demonstration profile. They keep bodies only in memory. The first verifies the permitted shortlist. The second requires pinned local Git history.

~~~sh
uv run python benchmarks/boards04.py
PYTHONPATH=. uv run python benchmarks/feeds04.py
~~~

The scale runner shuffles all 45 combinations per repeat, starts each with a fresh database and samples logical operation latency with a 2,048-element reservoir. Admission time covers queue and dispatch work. Overlap is wall time with more than one unfinished operation. The policy trial randomizes 11 policies per repeat over identical ten-mission sets. Tables give medians and min/max for three repeats. No population confidence interval is justified. Sharing and MCP experiments vary batching or coalescing independently. Timer trials exercise streaming. Early filtering, compilation and distributed workers still need matched standalone ablations. No comparative evidence justified adding Polars, Arrow, NumPy, DuckDB or Rust. External host timings supplied in the project history are observations only.
