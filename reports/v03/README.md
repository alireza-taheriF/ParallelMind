# ParallelMind v0.3 measurements

See [method and limitations](../../docs/v03.md) before comparing runs. All table times are medians in milliseconds.

![Timer results](timer.svg)

| Tasks | serial | v01 | v02 | fixed | aimd | latency | throughput | resource | hybrid | stream | optimized |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|10|14.04|3.88|4.12|2.70|5.31|5.24|5.43|5.59|3.49|1.69|1.44|
|25|35.23|9.47|9.95|6.77|12.40|12.89|13.83|12.90|6.39|3.09|2.92|
|50|71.99|15.48|15.75|11.05|23.86|22.45|22.32|22.40|13.77|5.60|5.36|
|100|137.64|27.44|27.76|18.77|40.52|40.72|40.61|42.57|19.29|9.77|9.31|
|500|662.69|129.37|141.37|84.77|178.75|201.73|189.49|176.37|105.36|48.96|41.66|
|1000|1437.51|275.70|274.08|223.09|349.86|354.64|311.72|312.28|235.09|92.18|82.77|
|10000|13775.18|3890.89|3870.30|2101.03|2194.99|2160.68|2243.96|2193.05|1898.52|861.02|832.35|

## Controlled HTTP

![Loopback sweep](loopback.svg)

| Slots | Total ms | First ms | Speedup | Max sampled MiB |
|---:|---:|---:|---:|---:|
|1|681.44|18.71|1.00×|43.1|
|2|426.58|20.59|1.56×|43.1|
|4|251.63|25.36|2.90×|42.8|
|8|176.85|33.03|3.90×|42.8|
|16|302.63|55.16|2.39×|43.1|
|32|372.76|116.71|1.86×|43.1|
|64|285.09|174.01|2.77×|43.1|

## Local ablations

| Fixture | Mode | Median ms | Trials |
|---|---|---:|---:|
|cache|cold|178.63|3|
|cache|warm|92.95|3|
|ablation|late|26.08|3|
|ablation|early|18.93|3|
|ablation|individual|462.11|3|
|ablation|batch|67.61|3|
|general|documents|527.88|1|
|general|sheets|508.48|1|
|general|products|2.86|1|
|general|json|18.80|1|
|general|form|3032.76|3|
|general|fetch|38.97|3|
|general|mixed|19.18|1|

[Timers](timers.jsonl) · [Loopback](http.jsonl) · [Cache](cache.jsonl) · [Batching](ablation.jsonl) · [Generalization](general.jsonl) · [Synthetic labels](quality.json) · [Live aggregate](live.json)
