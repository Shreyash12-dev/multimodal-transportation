"""Metrics named in Doc 1 §3 (numpy / scipy only; scikit-learn's compiled parts are blocked on this PC by
Smart App Control, and the formulas are short)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
from scipy import stats

CROWD_LEVELS = ("Low", "Medium", "High")


def _a(x: Any) -> np.ndarray:
    return np.asarray(x, dtype=float)


# ---------------------------------------------------------------- classification
def confusion(
    y_true: Sequence[str], y_pred: Sequence[str], labels: Sequence[str] = CROWD_LEVELS
) -> list[list[int]]:
    """rows = true label, columns = predicted label (labels order)."""
    idx = {lab: i for i, lab in enumerate(labels)}
    m = np.zeros((len(labels), len(labels)), dtype=int)
    for t, p in zip(y_true, y_pred, strict=True):
        m[idx[t], idx[p]] += 1
    return m.tolist()


def accuracy(y_true: Sequence[Any], y_pred: Sequence[Any]) -> float:
    return float(np.mean([t == p for t, p in zip(y_true, y_pred, strict=True)]))


def macro_f1(y_true: Sequence[str], y_pred: Sequence[str], labels: Sequence[str] = CROWD_LEVELS) -> float:
    m = np.array(confusion(y_true, y_pred, labels), dtype=float)
    f1s = []
    for i in range(len(labels)):
        tp, fp, fn = m[i, i], m[:, i].sum() - m[i, i], m[i, :].sum() - m[i, i]
        f1s.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return float(np.mean(f1s))


# ---------------------------------------------------------------- regression / quantiles
def mae(y: Any, p: Any) -> float:
    return float(np.mean(np.abs(_a(y) - _a(p))))


def mape(y: Any, p: Any) -> float:
    y_, p_ = _a(y), _a(p)
    ok = np.abs(y_) > 1e-9
    return float(np.mean(np.abs(y_[ok] - p_[ok]) / np.abs(y_[ok])))


def pinball(y: Any, q: Any, alpha: float) -> float:
    d = _a(y) - _a(q)
    return float(np.mean(np.maximum(alpha * d, (alpha - 1) * d)))


def coverage(y: Any, q: Any) -> float:
    """Share of observations at or below the predicted quantile (p90 should cover ~0.9)."""
    return float(np.mean(_a(y) <= _a(q)))


# ---------------------------------------------------------------- probabilities
def brier(p: Any, y: Any) -> float:
    return float(np.mean((_a(p) - _a(y)) ** 2))


def calibration_table(p: Any, y: Any, bins: int = 10) -> list[dict[str, float]]:
    """Reliability table: per predicted-probability bin, the mean prediction and the observed rate. Calibrated
    means observed ~= predicted in every well-filled bin ("does 80 % mean about 80 %?")."""
    p_, y_ = _a(p), _a(y)
    edges = np.linspace(0.0, 1.0, bins + 1)
    out = []
    for i in range(bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (p_ >= lo) & ((p_ < hi) if i < bins - 1 else (p_ <= hi))
        if mask.sum() == 0:
            continue
        out.append(
            {
                "bin_lo": round(float(lo), 2),
                "bin_hi": round(float(hi), 2),
                "n": int(mask.sum()),
                "mean_pred": round(float(p_[mask].mean()), 4),
                "observed": round(float(y_[mask].mean()), 4),
            }
        )
    return out


def ece(table: list[dict[str, float]]) -> float:
    """Expected calibration error: bin-size-weighted |observed - predicted|."""
    n = sum(r["n"] for r in table)
    return float(sum(r["n"] * abs(r["observed"] - r["mean_pred"]) for r in table) / n) if n else float("nan")


# ---------------------------------------------------------------- correlation / ranking
def correlations(y: Any, p: Any) -> dict[str, float]:
    y_, p_ = _a(y), _a(p)
    if np.std(p_) == 0 or np.std(y_) == 0:  # a constant prediction has no rank information
        return {"pearson": 0.0, "spearman": 0.0, "kendall_tau": 0.0}
    return {
        "pearson": float(stats.pearsonr(y_, p_)[0]),
        "spearman": float(stats.spearmanr(y_, p_)[0]),
        "kendall_tau": float(stats.kendalltau(y_, p_)[0]),
    }


def ranking(groups: list[tuple[list[float], int]]) -> dict[str, float]:
    """groups: (scores per candidate, index of the chosen one). top1 = chosen ranked first; MRR; NDCG@3."""
    top1, rr, ndcg = [], [], []
    for scores, chosen in groups:
        order = sorted(range(len(scores)), key=lambda i: -scores[i])  # stable: ties keep input order
        pos = order.index(chosen)
        top1.append(pos == 0)
        rr.append(1.0 / (pos + 1))
        ndcg.append(1.0 / np.log2(pos + 2) if pos < 3 else 0.0)
    return {"top1": float(np.mean(top1)), "mrr": float(np.mean(rr)), "ndcg_at_3": float(np.mean(ndcg))}
