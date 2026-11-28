"""Score contract outputs against labels, identically for a stub and a trained model (Doc 1 §3 metrics).

    m = score("crowd", outputs, labels)          # outputs = contract output items, labels = dicts per item

PRIMARY[model] = (metric, "higher" | "lower") decides "better" in compare.py.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from ml.training import metrics as M

PRIMARY: dict[str, tuple[str, str]] = {
    "crowd": ("macro_f1", "higher"),
    "delay": ("mean_pinball", "lower"),
    "eta": ("mae_p50_min", "lower"),
    "lastmile": ("mae_wait_p50_min", "lower"),
    "safety": ("spearman", "higher"),
    "rank": ("top1", "higher"),
}
Scorer = Callable[[list[dict[str, Any]], list[dict[str, Any]]], dict[str, Any]]


def _r(x: float) -> float:
    return round(float(x), 4)


def score_crowd(out: list[dict[str, Any]], lab: list[dict[str, Any]]) -> dict[str, Any]:
    yt, yp = [lb["crowd_level"] for lb in lab], [o["crowd_level"] for o in out]
    return {
        "n": len(out),
        "accuracy": _r(M.accuracy(yt, yp)),
        "macro_f1": _r(M.macro_f1(yt, yp)),
        "confusion_matrix": {"labels": list(M.CROWD_LEVELS), "rows_true_cols_pred": M.confusion(yt, yp)},
        "mae_load_pct": _r(M.mae([lb["load_pct"] for lb in lab], [o["load_pct"] for o in out])),
    }


def score_delay(
    out: list[dict[str, Any]], lab: list[dict[str, Any]], items: list[dict[str, Any]]
) -> dict[str, Any]:
    y = np.array([lb["delay_min"] for lb in lab], dtype=float)
    p50 = np.array([o["delay_p50_min"] for o in out], dtype=float)
    p90 = np.array([o["delay_p90_min"] for o in out], dtype=float)
    pot = np.array([o["p_on_time"] for o in out], dtype=float)
    on_time = np.array([d < float(i["slack_min"]) for d, i in zip(y, items, strict=True)], dtype=float)
    table = M.calibration_table(pot, on_time)
    pin50, pin90 = M.pinball(y, p50, 0.5), M.pinball(y, p90, 0.9)
    return {
        "n": len(out),
        "mae_p50_min": _r(M.mae(y, p50)),
        "pinball_p50": _r(pin50),
        "pinball_p90": _r(pin90),
        "mean_pinball": _r((pin50 + pin90) / 2),
        "coverage_p90": _r(M.coverage(y, p90)),
        "p_on_time_brier": _r(M.brier(pot, on_time)),
        "p_on_time_ece": _r(M.ece(table)),
        "calibration": table,
    }


def score_eta(out: list[dict[str, Any]], lab: list[dict[str, Any]]) -> dict[str, Any]:
    y = [lb["actual_min"] for lb in lab]
    p50, p90 = [o["eta_p50_min"] for o in out], [o["eta_p90_min"] for o in out]
    return {
        "n": len(out),
        "mae_p50_min": _r(M.mae(y, p50)),
        "mape_p50": _r(M.mape(y, p50)),
        "coverage_p90": _r(M.coverage(y, p90)),
        "pinball_p90": _r(M.pinball(y, p90, 0.9)),
    }


def score_lastmile(out: list[dict[str, Any]], lab: list[dict[str, Any]]) -> dict[str, Any]:
    y = [lb["wait_min"] for lb in lab]
    got = [1.0 if lb["got_ride"] else 0.0 for lb in lab]
    p50, p90 = [o["wait_p50_min"] for o in out], [o["wait_p90_min"] for o in out]
    av = [o["availability_prob"] for o in out]
    table = M.calibration_table(av, got)
    return {
        "n": len(out),
        "mae_wait_p50_min": _r(M.mae(y, p50)),
        "pinball_p50": _r(M.pinball(y, p50, 0.5)),
        "coverage_p90": _r(M.coverage(y, p90)),
        "availability_brier": _r(M.brier(av, got)),
        "availability_ece": _r(M.ece(table)),
        "calibration": table,
    }


def score_safety(out: list[dict[str, Any]], lab: list[dict[str, Any]]) -> dict[str, Any]:
    y = [lb["safety_label"] for lb in lab]
    p = [o["safety_score"] for o in out]
    return {"n": len(out), "mae": _r(M.mae(y, p)), **{k: _r(v) for k, v in M.correlations(y, p).items()}}


def score_rank(
    out: list[dict[str, Any]], lab: list[dict[str, Any]], items: list[dict[str, Any]]
) -> dict[str, Any]:
    groups = []
    for o, lb, item in zip(out, lab, items, strict=True):
        ids = [c["journey_id"] for c in item["candidates"]]
        order = [r["journey_id"] for r in o["ranked"]]
        # scores that reproduce the returned order: first = highest
        scores = [float(len(order) - order.index(j)) for j in ids]
        groups.append((scores, int(lb["chosen_index"])))
    return {"n": len(out), **{k: _r(v) for k, v in M.ranking(groups).items()}}


def score(
    model: str, outputs: list[dict[str, Any]], labels: list[dict[str, Any]], items: list[dict[str, Any]]
) -> dict[str, Any]:
    if model == "delay":
        return score_delay(outputs, labels, items)
    if model in ("rank", "ranker"):
        return score_rank(outputs, labels, items)
    fn: Scorer = {"crowd": score_crowd, "eta": score_eta, "lastmile": score_lastmile, "safety": score_safety}[
        model
    ]
    return fn(outputs, labels)


def is_better(model: str, trained: dict[str, Any], stub: dict[str, Any]) -> bool:
    name, direction = PRIMARY["rank" if model == "ranker" else model]
    a, b = float(trained[name]), float(stub[name])
    return a > b if direction == "higher" else a < b
