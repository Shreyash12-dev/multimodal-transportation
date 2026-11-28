# safety: safety-v0.1.0-osm-weights vs safety-v0.2.0-sim (2026-11-28)

1000 held-out test cases, same inputs for both. **Simulated data: pipeline check only, not real-world accuracy.**

| metric | stub (rules) | trained | change |
|---|---|---|---|
| mae | 0.245 | 0.056 | -0.189 |
| pearson | 0.2274 | 0.9693 | +0.7419 |
| spearman | 0.224 | 0.9678 | +0.7438 |
| kendall_tau | 0.1831 | 0.844 | +0.6609 |

Latency, batch of 30 (p50 / p95 / max ms): stub 0.51 / 0.69 / 0.81; trained 2.59 / 2.92 / 3.2 (limit 200 ms).

Primary metric spearman (higher is better): stub 0.224 -> trained 0.9678.
**Better: yes**
