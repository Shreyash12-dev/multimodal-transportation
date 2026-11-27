"""Normalisation, weighted score and ranking (Doc 2 §5 Agent 7 steps 3-5, Backend Guide §9 Agent 7
steps 3-5).

normalise   min-max to 0-1 across the remaining set: (v - min) / (max - min); all values equal -> 0 for all.
score       w_time*(1-time_norm) + w_cost*(1-cost_norm) + w_safety*safety + w_crowd*(1-crowd)
            + w_walk*(1-walk_norm) + w_on_time*p_on_time
            time = time_min_p50, cost = total_cost_inr, walk = walk_m (normalised); safety_score,
            crowd_score and p_on_time are already 0-1 and used as they are.
rank        by score, highest first; ties keep the input order. Then the personalisation ranker
            (POST /predict/rank through ModelClient, one item) may reorder. The stub returns the same order.
            The answer is used only when it names exactly the same journeys; otherwise the formula order
            stays. Scores shown are always the formula scores.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.clients.model_client import ModelClient
from app.core.logging import get_logger
from app.schemas.common import Weights
from app.schemas.models import RankInput
from app.schemas.scoring import ScoredJourney
from app.utils.time import to_ist

log = get_logger(__name__)


def normalise(values: Sequence[float]) -> list[float]:
    if not values:
        return []
    lo, hi = min(values), max(values)
    if hi == lo:
        return [0.0 for _ in values]
    return [(v - lo) / (hi - lo) for v in values]


def score_formula(
    w: Weights,
    time_norm: float,
    cost_norm: float,
    safety: float,
    crowd: float,
    walk_norm: float,
    p_on_time: float,
) -> float:
    return (
        w.time * (1 - time_norm)
        + w.cost * (1 - cost_norm)
        + w.safety * safety
        + w.crowd * (1 - crowd)
        + w.walk * (1 - walk_norm)
        + w.on_time * p_on_time
    )


def scores(journeys: Sequence[ScoredJourney], weights: Weights) -> list[float]:
    """Formula score of each journey, normalised across this set."""
    ms = [j.metrics for j in journeys]
    t = normalise([m.time_min_p50 for m in ms])
    c = normalise([m.total_cost_inr for m in ms])
    w = normalise([m.walk_m for m in ms])
    return [
        score_formula(weights, t[i], c[i], m.safety_score, m.crowd_score, w[i], m.p_on_time)
        for i, m in enumerate(ms)
    ]


@dataclass(frozen=True)
class Scored:
    journey: ScoredJourney
    score: float


def rank_by_formula(journeys: Sequence[ScoredJourney], weights: Weights) -> list[Scored]:
    s = scores(journeys, weights)
    order = sorted(range(len(journeys)), key=lambda i: -s[i])  # stable: ties keep input order
    return [Scored(journeys[i], s[i]) for i in order]


def rank_item(
    ranked: Sequence[Scored], weights: Weights, now: datetime, user_id: str | None
) -> dict[str, Any]:
    local = to_ist(now)
    item = RankInput(
        user_id=user_id,
        candidates=[
            {
                "journey_id": r.journey.journey_id,
                "time_min": r.journey.metrics.time_min_p50,
                "cost_inr": r.journey.metrics.total_cost_inr,
                "crowd_score": r.journey.metrics.crowd_score,
                "safety_score": r.journey.metrics.safety_score,
                "walk_m": r.journey.metrics.walk_m,
                "p_on_time": r.journey.metrics.p_on_time,
            }
            for r in ranked
        ],
        context={"hour": local.hour, "day": local.weekday()},
        weights=weights,
    )
    return item.model_dump(mode="json")


async def personalise(
    ranked: list[Scored],
    weights: Weights,
    now: datetime,
    models: ModelClient,
    user_id: str | None = None,
    request_id: str | None = None,
) -> tuple[list[Scored], str | None]:
    """Reorder with the rank model (one item). Returns (ranked, model_version or None when unused)."""
    if len(ranked) < 2:
        return ranked, None
    try:
        result = await models.predict("rank", [rank_item(ranked, weights, now, user_id)], request_id)
        order = [str(r["journey_id"]) for r in result.items[0]["ranked"]]
    except Exception as exc:  # the formula order is always a valid answer
        log.warning("rank_model_unusable", extra={"error": type(exc).__name__, "request_id": request_id})
        return ranked, None
    by_id = {r.journey.journey_id: r for r in ranked}
    if sorted(order) != sorted(by_id) or len(order) != len(ranked):
        log.warning("rank_model_mismatch", extra={"request_id": request_id})
        return ranked, None
    return [by_id[i] for i in order], result.model_version
