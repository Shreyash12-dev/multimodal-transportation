# rank: rank-v0-passthrough vs rank-v0.2.0-sim (2026-11-28)

1000 held-out test cases, same inputs for both. **Simulated data: pipeline check only, not real-world accuracy.**

| metric | stub (rules) | trained | change |
|---|---|---|---|
| top1 | 0.648 | 0.622 | -0.026 |
| mrr | 0.7958 | 0.7839 | -0.0119 |
| ndcg_at_3 | 0.8294 | 0.8227 | -0.0067 |

Latency, batch of 30 (p50 / p95 / max ms): stub 0.36 / 0.39 / 0.52; trained 1.4 / 1.8 / 2.13 (limit 200 ms).

Primary metric top1 (higher is better): stub 0.648 -> trained 0.622.
**Better: no**
