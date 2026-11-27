"""Hard-constraint filter (Doc 2 §5 Agent 7 step 1, Backend Guide §9 Agent 7 step 1). Deterministic.

Checks, in this order (the first one violated is the journey's removal reason):
  over_budget        metrics.total_cost_inr > constraints.max_cost_inr (when a budget is set)
  too_late           p50 arrival = journey start + time_min_p50, later than constraints.arrive_by
  over_walk_limit    metrics.walk_m > constraints.max_walk_m. The limit is hard only when the user stated it
                     or saved it; the Conversation agent / form builder puts it in constraints only then
                     (Backend Guide §9 "walking limit reconciliation"). A soft "do not want to walk much"
                     only raises the walk weight and never reaches this filter.
  low_on_time_prob   metrics.p_on_time < constraints.min_p_on_time, only when arrive_by exists (the threshold
                     means nothing without a deadline).
Every violated check is also recorded with its relative size, so the no-result path can return the closest
options (smallest total violation) and name the failed constraint.

The journey start is its first leg's departure; without the Journey object it falls back to `now`
(DecisionInput.now), and the arrival check is skipped when neither is known.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final

from app.schemas.request import Constraints
from app.schemas.scoring import ScoredJourney
from app.utils.time import add_minutes, minutes_between

OVER_BUDGET: Final = "over_budget"
TOO_LATE: Final = "too_late"
OVER_WALK_LIMIT: Final = "over_walk_limit"
LOW_ON_TIME_PROB: Final = "low_on_time_prob"
CHECK_ORDER: Final = (OVER_BUDGET, TOO_LATE, OVER_WALK_LIMIT, LOW_ON_TIME_PROB)

LATE_SCALE_MIN: Final = 30.0  # minutes late that count as a violation of size 1 (when no window is known)
EPS: Final = 1e-9


@dataclass(frozen=True)
class Violation:
    code: str
    size: float  # relative: 0.2 = 20 % over the budget / walk limit, minutes late / window, p shortfall / min
    value: float  # the journey's number (cost, arrival minutes after start, walk m, p_on_time)
    limit: float  # the user's limit (budget, deadline minutes after start, walk m, min_p_on_time)


@dataclass(frozen=True)
class Checked:
    journey: ScoredJourney
    violations: tuple[Violation, ...] = ()
    arrival_p50: datetime | None = None

    @property
    def ok(self) -> bool:
        return not self.violations

    @property
    def reason(self) -> str | None:
        return self.violations[0].code if self.violations else None

    @property
    def total_violation(self) -> float:
        return sum(v.size for v in self.violations)


@dataclass
class FilterResult:
    kept: list[Checked] = field(default_factory=list)
    removed: list[Checked] = field(default_factory=list)


def arrival_p50(sj: ScoredJourney, start: datetime | None) -> datetime | None:
    return None if start is None else add_minutes(start, sj.metrics.time_min_p50)


def check(
    sj: ScoredJourney, constraints: Constraints, start: datetime | None, window_start: datetime | None = None
) -> Checked:
    """All violated constraints of one journey, in CHECK_ORDER. window_start (the request time) scales the
    lateness: minutes late / minutes available between window_start and arrive_by."""
    m = sj.metrics
    found: list[Violation] = []
    if constraints.max_cost_inr is not None and m.total_cost_inr > constraints.max_cost_inr + EPS:
        limit = float(constraints.max_cost_inr)
        found.append(
            Violation(OVER_BUDGET, (m.total_cost_inr - limit) / max(limit, 1.0), m.total_cost_inr, limit)
        )
    arrival = arrival_p50(sj, start)
    if constraints.arrive_by is not None and arrival is not None and arrival > constraints.arrive_by:
        late = minutes_between(constraints.arrive_by, arrival)
        base = window_start or start
        window = minutes_between(base, constraints.arrive_by) if base is not None else 0.0
        found.append(
            Violation(
                TOO_LATE,
                late / (window if window > 0 else LATE_SCALE_MIN),
                minutes_between(base, arrival) if base is not None else m.time_min_p50,
                window,
            )
        )
    if constraints.max_walk_m is not None and m.walk_m > constraints.max_walk_m + EPS:
        limit = float(constraints.max_walk_m)
        found.append(Violation(OVER_WALK_LIMIT, (m.walk_m - limit) / max(limit, 1.0), m.walk_m, limit))
    if (
        constraints.arrive_by is not None
        and constraints.min_p_on_time is not None
        and m.p_on_time < constraints.min_p_on_time - EPS
    ):
        limit = float(constraints.min_p_on_time)
        found.append(
            Violation(LOW_ON_TIME_PROB, (limit - m.p_on_time) / max(limit, 0.01), m.p_on_time, limit)
        )
    return Checked(sj, tuple(found), arrival)


def apply_filters(
    scored: Sequence[ScoredJourney],
    constraints: Constraints,
    starts: Mapping[str, datetime],
    now: datetime | None = None,
) -> FilterResult:
    """Split journeys into kept and removed (input order kept in both)."""
    out = FilterResult()
    for sj in scored:
        c = check(sj, constraints, starts.get(sj.journey_id, now), now)
        (out.kept if c.ok else out.removed).append(c)
    return out


def closest(removed: Sequence[Checked], n: int) -> list[Checked]:
    """No-result path: the n journeys with the smallest total violation (ties keep input order)."""
    return sorted(removed, key=lambda c: c.total_violation)[:n]
