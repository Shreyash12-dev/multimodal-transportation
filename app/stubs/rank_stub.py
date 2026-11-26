"""(+) Ranker passthrough, same I/O as POST /predict/rank (Doc 1 §3 Model 6). Never delete: fallback.

Returns the weighted-formula order (Doc 2 §5 Agent 7 step 4) with personal_score = that score:
score = w_time(1-time_norm) + w_cost(1-cost_norm) + w_safety*safety + w_crowd(1-crowd) + w_walk(1-walk_norm)
        + w_on_time*p_on_time, min-max normalised across the candidates (all-equal values normalise to 0).
Weights come from the optional `weights` of the item; without them equal weights are used. Ties keep the input
order, so a list already sorted by the Decision agent comes back unchanged.
"""

from __future__ import annotations

from typing import Any, Final

MODEL_VERSION: Final = "rank-v0-passthrough"

WEIGHT_KEYS: Final = ("time", "cost", "safety", "crowd", "walk", "on_time")
EQUAL_WEIGHTS: Final = {k: 1.0 / len(WEIGHT_KEYS) for k in WEIGHT_KEYS}


def _norm(values: list[float]) -> list[float]:
    lo, hi = min(values), max(values)
    return [0.0 if hi == lo else (v - lo) / (hi - lo) for v in values]


def weighted_scores(candidates: list[dict[str, Any]], weights: dict[str, float]) -> list[float]:
    time_n = _norm([float(c["time_min"]) for c in candidates])
    cost_n = _norm([float(c["cost_inr"]) for c in candidates])
    walk_n = _norm([float(c["walk_m"]) for c in candidates])
    return [
        weights["time"] * (1 - time_n[i])
        + weights["cost"] * (1 - cost_n[i])
        + weights["safety"] * float(c["safety_score"])
        + weights["crowd"] * (1 - float(c["crowd_score"]))
        + weights["walk"] * (1 - walk_n[i])
        + weights["on_time"] * float(c["p_on_time"])
        for i, c in enumerate(candidates)
    ]


def _one(item: dict[str, Any]) -> dict[str, Any]:
    candidates = list(item.get("candidates") or [])
    weights = item.get("weights") or EQUAL_WEIGHTS
    scores = weighted_scores(candidates, weights) if candidates else []
    order = sorted(range(len(candidates)), key=lambda i: -scores[i])  # stable: ties keep input order
    return {
        "ranked": [
            {"journey_id": candidates[i]["journey_id"], "personal_score": round(scores[i], 4)} for i in order
        ],
        "model_version": MODEL_VERSION,
    }


def predict(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_one(item) for item in items]
