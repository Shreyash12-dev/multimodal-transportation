# lastmile: lastmile-v0.1.0-rules vs lastmile-v0.2.0-sim (2026-11-28)

1000 held-out test cases, same inputs for both. **Simulated data: pipeline check only, not real-world accuracy.**

| metric | stub (rules) | trained | change |
|---|---|---|---|
| mae_wait_p50_min | 4.7901 | 4.2662 | -0.5239 |
| pinball_p50 | 2.3951 | 2.1331 | -0.262 |
| coverage_p90 | 0.957 | 0.898 | -0.059 |
| availability_brier | 0.2134 | 0.2106 | -0.0028 |
| availability_ece | 0.0265 | 0.0373 | +0.0108 |

Latency, batch of 30 (p50 / p95 / max ms): stub 0.2 / 0.21 / 0.22; trained 1.07 / 1.61 / 1.76 (limit 200 ms).

Primary metric mae_wait_p50_min (lower is better): stub 4.7901 -> trained 4.2662.
**Better: yes**
