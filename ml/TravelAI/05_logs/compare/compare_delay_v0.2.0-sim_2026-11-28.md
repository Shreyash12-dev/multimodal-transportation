# delay: delay-v0.1.0-buffer vs delay-v0.2.0-sim (2026-11-28)

1000 held-out test cases, same inputs for both. **Simulated data: pipeline check only, not real-world accuracy.**

| metric | stub (rules) | trained | change |
|---|---|---|---|
| mae_p50_min | 1.9945 | 1.962 | -0.0325 |
| pinball_p50 | 0.9972 | 0.981 | -0.0162 |
| pinball_p90 | 0.7103 | 0.7061 | -0.0042 |
| mean_pinball | 0.8538 | 0.8435 | -0.0103 |
| coverage_p90 | 0.925 | 0.923 | -0.002 |
| p_on_time_brier | 0.0482 | 0.0454 | -0.0028 |
| p_on_time_ece | 0.0352 | 0.0281 | -0.0071 |

Latency, batch of 30 (p50 / p95 / max ms): stub 0.19 / 0.25 / 0.27; trained 2.07 / 3.41 / 5.11 (limit 200 ms).

Primary metric mean_pinball (lower is better): stub 0.8538 -> trained 0.8435.
**Better: yes**
