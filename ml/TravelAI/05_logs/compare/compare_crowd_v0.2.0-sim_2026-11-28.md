# crowd: crowd-v0.1.0-rules vs crowd-v0.2.0-sim (2026-11-28)

1000 held-out test cases, same inputs for both. **Simulated data: pipeline check only, not real-world accuracy.**

| metric | stub (rules) | trained | change |
|---|---|---|---|
| accuracy | 0.732 | 0.813 | +0.081 |
| macro_f1 | 0.7391 | 0.8158 | +0.0767 |
| mae_load_pct | 8.1056 | 5.5948 | -2.5108 |

Latency, batch of 30 (p50 / p95 / max ms): stub 0.28 / 0.43 / 0.56; trained 7.53 / 9.2 / 10.25 (limit 200 ms).

Primary metric macro_f1 (higher is better): stub 0.7391 -> trained 0.8158.
**Better: yes**
