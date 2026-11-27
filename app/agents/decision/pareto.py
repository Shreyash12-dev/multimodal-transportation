"""Pareto filter (Doc 2 §5 Agent 7 step 2, Backend Guide §9 Agent 7 step 2). Deterministic.

A journey is dropped when another journey is at least as good on every criterion and strictly better on at
least one:
    time_min_p50 (lower), total_cost_inr (lower), crowd_score (lower), safety_score (higher), walk_m (lower),
    p_on_time (higher).
Exact duplicates on all six criteria do not dominate each other (both stay; the score breaks the tie).
Pareto removals are logged, not listed in `removed` (the user never asked to exclude them).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from app.core.logging import get_logger
from app.schemas.scoring import Metrics, ScoredJourney

log = get_logger(__name__)

# (attribute, +1 when higher is better / -1 when lower is better)
CRITERIA: Final[tuple[tuple[str, int], ...]] = (
    ("time_min_p50", -1),
    ("total_cost_inr", -1),
    ("crowd_score", -1),
    ("safety_score", +1),
    ("walk_m", -1),
    ("p_on_time", +1),
)


def _vector(m: Metrics) -> tuple[float, ...]:
    """All criteria oriented so that higher is better."""
    return tuple(sign * float(getattr(m, attr)) for attr, sign in CRITERIA)


def dominates(a: Metrics, b: Metrics) -> bool:
    """True when a is at least as good as b everywhere and strictly better somewhere."""
    va, vb = _vector(a), _vector(b)
    return all(x >= y for x, y in zip(va, vb, strict=True)) and any(
        x > y for x, y in zip(va, vb, strict=True)
    )


@dataclass(frozen=True)
class ParetoResult:
    front: list[ScoredJourney]
    dropped: list[tuple[ScoredJourney, str]]  # (journey, id of a journey that dominates it)


def pareto_front(journeys: Sequence[ScoredJourney], request_id: str | None = None) -> ParetoResult:
    """Non-dominated journeys in input order, plus the dropped ones with one dominator each (logged)."""
    front: list[ScoredJourney] = []
    dropped: list[tuple[ScoredJourney, str]] = []
    for j in journeys:
        by = next((o for o in journeys if o is not j and dominates(o.metrics, j.metrics)), None)
        if by is None:
            front.append(j)
        else:
            dropped.append((j, by.journey_id))
    for j, dominator in dropped:
        log.info(
            "pareto_removed",
            extra={"journey_id": j.journey_id, "dominated_by": dominator, "request_id": request_id},
        )
    return ParetoResult(front, dropped)
