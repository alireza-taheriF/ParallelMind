# Private launch kit

**Status** · Draft for review only. No public hosted signup. Share the development branch only after approval.

**Audience** · Agent developers paying a round trip for each small deterministic operation.

**Positioning** · ParallelMind turns one structured request into bounded work, then returns a small result the host can inspect. Keep reasoning with the host. Use the simplest local loop when scheduling is unnecessary.

| Claim available for use | Evidence and boundary |
|---|---|
| 100 calls became one with the same top 20 | [MCP logs](../reports/v06/host.jsonl), 100 synthetic records, three runs |
| Median 713 ms at one slot and 170 ms at eight | [HTTP logs](../reports/v06/http.jsonl), local 5 ms fixture only |
| One million square terms in 0.354 s median | [Scale](../reports/v06/medians.md), pure Python 0.106 s median, previous engine 6.667 s |
| Two invited identities exercised with isolated databases | [Local integration test](../cloud/test_cloud.py), no production assurance |

Do not promise general speedups, subscription savings, automatic host selection, global employment coverage or public service availability.

[Preview](social.png) · [Editable SVG](preview.svg) · [Recorded demo](../docs/assets/terminal.gif) · [Launch article](article.md) · [Social drafts](posts.md) · [Scripts and FAQ](faq.md)
