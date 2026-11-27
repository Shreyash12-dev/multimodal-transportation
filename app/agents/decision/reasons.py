"""(+) Reason codes from the numbers (Backend Guide §9 Agent 7 step 6). Deterministic.

Compared against every scored candidate (removed ones too: "cheapest" means cheapest of all the options the
user had), and only when there are at least two candidates:
  cheapest        total_cost_inr within Rs 0.5 of the lowest
  fastest         time_min_p50 within 0.5 min of the lowest
  safest          safety_score within 0.005 of the highest
  least_crowded   crowd_score within 0.005 of the lowest
Absolute (any number of candidates):
  low_walk        walk_m <= LOW_WALK_M (400 m)
  step_free       metrics.accessibility.step_free is True (unknown never counts)
  NNpct_on_time   p_on_time >= ON_TIME_REASON_MIN (0.8), NN = round(p_on_time * 100), e.g. 88pct_on_time.
                  The app shows it only when show_p_on_time (CALIBRATED_P_ON_TIME) is on.
Order: cheapest, fastest, low_walk, safest, least_crowded, step_free, NNpct_on_time.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from app.schemas.scoring import Metrics

LOW_WALK_M: Final = 400.0
ON_TIME_REASON_MIN: Final = 0.8
COST_TOL: Final = 0.5
TIME_TOL: Final = 0.5
SCORE_TOL: Final = 0.005


def on_time_code(p: float) -> str:
    return f"{round(p * 100)}pct_on_time"


def reasons_for(m: Metrics, all_metrics: Sequence[Metrics]) -> list[str]:
    out: list[str] = []
    compare = len(all_metrics) >= 2
    if compare and m.total_cost_inr <= min(x.total_cost_inr for x in all_metrics) + COST_TOL:
        out.append("cheapest")
    if compare and m.time_min_p50 <= min(x.time_min_p50 for x in all_metrics) + TIME_TOL:
        out.append("fastest")
    if m.walk_m <= LOW_WALK_M:
        out.append("low_walk")
    if compare and m.safety_score >= max(x.safety_score for x in all_metrics) - SCORE_TOL:
        out.append("safest")
    if compare and m.crowd_score <= min(x.crowd_score for x in all_metrics) + SCORE_TOL:
        out.append("least_crowded")
    if m.accessibility.step_free is True:
        out.append("step_free")
    if m.p_on_time >= ON_TIME_REASON_MIN:
        out.append(on_time_code(m.p_on_time))
    return out
