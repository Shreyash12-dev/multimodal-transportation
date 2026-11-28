# eta: eta-v0.1.0-passthrough vs eta-v0.2.0-sim (2026-11-28)

1000 held-out test cases, same inputs for both. **Simulated data: pipeline check only, not real-world accuracy.**

| metric | stub (rules) | trained | change |
|---|---|---|---|
| mae_p50_min | 5.1765 | 4.062 | -1.1145 |
| mape_p50 | 0.1284 | 0.1041 | -0.0243 |
| coverage_p90 | 0.883 | 0.885 | +0.002 |
| pinball_p90 | 1.0853 | 1.0242 | -0.0611 |

Latency, batch of 30 (p50 / p95 / max ms): stub 0.19 / 0.44 / 0.61; trained 0.87 / 1.15 / 1.29 (limit 200 ms).

Primary metric mae_p50_min (lower is better): stub 5.1765 -> trained 4.062.
**Better: yes**
