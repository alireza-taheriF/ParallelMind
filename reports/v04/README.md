# Evidence for v0.4

[Tables, observed ranges and charts](tables.md) · [Reproduction guide](../../docs/research04.md)

These are development measurements on shared Linux infrastructure. Other processes were active during some runs. Durations cover runtime work unless stated otherwise. No Dot session or paid model was used.

| Target | Status | Observed boundary |
|---|---|---|
| Matched discovery under 30 s | NOT ACHIEVED | [Public run](boards.jsonl) took 33.274 s with all 20 page attempts. 18 title/apply matches, 20 unknown eligibility. Pacing accounted for 20.91 cumulative seconds. Page requests took 29.88 cumulative seconds and overlapped. Never add those spans. |
| Feeds under 10 s | ACHIEVED | [Separate public run](feeds.jsonl) took 2.989 s through ranking with 887 unique IDs and 886 title/location groups. No page verification in this run. |
| 90% less unnecessary token input | PARTIALLY ACHIEVED | [Representation study](tokens.json) reduced total serialized input from 446,356 to 16,543 o200k_base tokens (96.29%). No inference, message framing, subscription or real-world semantic quality measured. |
| 90% fewer host interactions | ACHIEVED | [Stdio MCP](host.jsonl) required 1 vs 100 calls for equal top-20 outputs across three trials. Median application payload was 5,537 vs 127,995 bytes. These counts exclude protocol initialization. |
| Bounded memory at 100k | ACHIEVED | [135 local trials](scale.jsonl) used one queue row per range. At 100k maximum sampled RSS increase was 462,848 bytes. [Linux constraint](recovery.jsonl) completed under 32 MiB additional virtual address space. Sampling can miss transient peaks. |
| Concurrent mission safety | PARTIALLY ACHIEVED | [Loopback](service.json) admitted eight of ten numeric missions at peak with 32 reserved slots and two processes. All sums correct. No multi-tenant isolation test. |
| Recovery | ACHIEVED | [Restart and failure](recovery.jsonl) restored committed ranges, retried one lost lease and recovered both sums. [Mixed graph](general.jsonl) restored one checkpoint. |
| Useful without scripts | PARTIALLY ACHIEVED | Native instructions have no file dependencies. A running service can accept a complete workflow. Host tool access and selection still require a host test. |
| No quality regression | PARTIALLY ACHIEVED | Replay rankings and synthetic labels agreed. No human-labeled open-world evaluation or proof of general equivalence. |
| Automatic host selection | NOT TESTABLE | Requires a new Dot session with observable skill provenance. |

## Comparisons

The public adapter is unchanged from v0.3. The v0.4 goal here was to measure the whole pipeline without reducing verification. One in-memory replay of observed waits and responses took 60.40 s serial and 32.86 s parallel for the same final rows. This was simulated network timing. The separate feed replay took 4.72 s serial, 2.56 s for the pinned v0.3 runtime and 2.54 s for v0.4 with equal outputs. This difference is too small to establish an improvement. The v0.2 probe took 4.59 s serial and 2.47 s parallel for extraction alone. Only v0.4 contacted the public boards. Counts and timings may reflect intermediary caches. No page bodies, identifiers, candidate data or application URLs are in these reports.

[Policy episodes](policies.json) show fixed at 160 ms median vs hybrid at 167 ms. Several feedback policies start with just four slots and the workload often ends before enough control intervals pass. Fair and fixed use the same weighted ordering here. FIFO and priority operate on the bounded admission window. Critical ranks remaining range cost, while graph scheduling uses actual dependency distances. No consistent adaptive advantage is established. At 100k, width 64 took 1.615 s median vs 5.654 s at one and 2.326 s at 256. More coroutine bookkeeping and contention can outweigh overlap. The broad ranges preclude a hardware-independent recommendation.

[Shared reads](sharing.jsonl) avoided nine duplicate loads per ten overlapping requests in the single-flight trials. Warm rows reuse HTTP validators. Cold means empty cache at wave start, so later calls in an unshared wave can already obtain a 304. Conditional counts are subscriber observations. [Controlled timer comparisons](versions.json) include pinned historical implementations. [Demo telemetry](demo.jsonl) reports reservations, not simultaneous CPU cores.

[General fixtures](general.jsonl) cover 100 isolated forms, 1,000 loopback reads, 1,000 documents, 100 spreadsheets, products, JSON, mixed execution, dynamic expansion and restart. The initial browser stress attempt failed a result assertion. The recorded successful retry used two contexts, a 30 s page timeout and a 120 s task timeout. The failing task cause was not isolated. Local worker recovery took longer than the in-process control. The failure injection differs between arms, so this is a reliability check only.
