"""How leg results combine into journey metrics (Backend Guide §10.3). Pure functions, fully table-tested.

time_min_p50      Sum of leg times plus waits. walk = distance_m / WALK_SPEED_M_PER_MIN; transit = scheduled
                  minutes + delay_p50; road (auto/cab) = eta_p50. Waits = the scheduled gaps between
                  consecutive legs (boarding / transfer waits at stops) + the first/last-mile pickup wait_p50.
time_min_p90      The same sum with delay_p90, eta_p90 and wait_p90 (wait_p50 when p90 is unknown). Walking
                  and scheduled gaps are the same in both (conservative: delays never shorten a transfer).
slack_min         arrive_by - scheduled arrival (last leg's arrive + last-mile pickup wait) in minutes, may be
                  negative; DEFAULT_SLACK_MIN without arrive_by. Sent to the delay model for every leg.
p_on_time         With transit legs: the minimum of the delay model's p_on_time over those legs.
                  Without transit (auto, cab, walk only): piecewise linear through (p50, 0.5) and (p90, 0.9),
                  extended linearly, at the time available (arrive_by - start, or p50 + DEFAULT_SLACK_MIN
                  without arrive_by), clipped to 0.02-0.98. If p90 == p50: 0.98 when the time available
                  exceeds p50, 0.5 when equal, 0.02 when shorter.
total_cost_inr    Sum of the fares of every paid leg (bus, metro, train, auto, cab; last mile included).
cost_is_estimate  True if any of those fares says is_estimate.
fare_per_person_inr / fare_per_vehicle_inr   (+) the same sum split: bus, metro and train fares are per
                  person, auto and cab fares per vehicle (booking multiplies only the first by passengers).
crowd             The worst transit leg (highest crowd_score) gives crowd_level, crowd_score, seat_chance.
                  No transit leg (cab, auto or walk only): Low, 0 and seat_chance 1.
safety_score      The lowest score among the stops and the walk / road segments. safety_factors (O4) are the
                  factors of that lowest entity. Nothing scored: 0.5 without factors (not expected).
walk_m            Sum of the walk legs' distance_m.
step_free         True only if every leg is known to be step-free; False if any leg is known not to be;
                  otherwise None (unknown: a bus, auto or untagged walk leg is never assumed step-free).
footpath_quality  The worst known leg (good < fair < poor); None when no leg is known.

Night mode is decided by the agent (sunset per city or ui_overrides.night_mode); it never changes the model
inputs (the safety model always gets the real time of day), only the weights the decision agent uses.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final

from app.schemas.common import TRANSIT_MODES
from app.schemas.scoring import Accessibility, FootpathQuality, Metrics

P_MIN: Final = 0.02
P_MAX: Final = 0.98
NO_SAFETY_SCORE: Final = 0.5
QUALITY_ORDER: Final[dict[str, int]] = {"good": 0, "fair": 1, "poor": 2}


@dataclass(frozen=True)
class LegScore:
    """Per-leg model results the aggregate needs."""

    mode: str
    minutes_p50: float  # walk: distance / speed; transit: scheduled + delay_p50; road: eta_p50
    minutes_p90: float
    distance_m: float = 0.0
    fare_inr: float = 0.0
    fare_is_estimate: bool = False
    p_on_time: float | None = None  # transit legs (delay model)
    crowd_level: str | None = None  # transit legs
    crowd_score: float | None = None
    seat_chance: float | None = None
    accessibility: Accessibility | None = None

    @property
    def is_transit(self) -> bool:
        return self.mode in TRANSIT_MODES

    @property
    def is_paid(self) -> bool:
        return self.mode != "walk"


@dataclass(frozen=True)
class SafetyScore:
    score: float
    factors: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class JourneyParts:
    legs: Sequence[LegScore]
    waits_p50: float = 0.0  # scheduled gaps + pickup waits
    waits_p90: float = 0.0
    safety: Sequence[SafetyScore] = ()
    available_min: float | None = None  # arrive_by - start; None without arrive_by
    default_slack_min: float = 15.0


# ---------------------------------------------------------------- building blocks
def walk_minutes(distance_m: float, walk_speed_m_per_min: float) -> float:
    return distance_m / walk_speed_m_per_min


def scheduled_gaps_min(times: Sequence[tuple[datetime, datetime]]) -> float:
    """Sum of the waits between consecutive legs: next.depart - prev.arrive when positive."""
    total = 0.0
    for (_, prev_arrive), (next_depart, _) in itertools.pairwise(times):
        total += max(0.0, (next_depart - prev_arrive).total_seconds() / 60.0)
    return total


def slack_min(arrive_by: datetime | None, scheduled_arrival: datetime, default_slack_min: float) -> float:
    if arrive_by is None:
        return float(default_slack_min)
    return (arrive_by - scheduled_arrival).total_seconds() / 60.0


def time_totals(parts: JourneyParts) -> tuple[float, float]:
    p50 = sum(leg.minutes_p50 for leg in parts.legs) + parts.waits_p50
    p90 = sum(leg.minutes_p90 for leg in parts.legs) + parts.waits_p90
    return p50, max(p50, p90)


def clip_p(p: float) -> float:
    return min(P_MAX, max(P_MIN, p))


def road_curve(available_min: float, p50: float, p90: float) -> float:
    """P(arrive within available_min): linear through (p50, 0.5) and (p90, 0.9), clipped 0.02-0.98."""
    if p90 <= p50:
        if available_min > p50:
            return P_MAX
        return 0.5 if available_min == p50 else P_MIN
    return clip_p(0.5 + 0.4 * (available_min - p50) / (p90 - p50))


def p_on_time(parts: JourneyParts, p50: float, p90: float) -> float:
    transit = [leg.p_on_time for leg in parts.legs if leg.is_transit and leg.p_on_time is not None]
    if transit:
        return clip_p(min(transit))
    available = parts.available_min if parts.available_min is not None else p50 + parts.default_slack_min
    return road_curve(available, p50, p90)


def crowd(legs: Iterable[LegScore]) -> tuple[str, float, float]:
    transit = [leg for leg in legs if leg.is_transit and leg.crowd_score is not None]
    if not transit:
        return "Low", 0.0, 1.0
    worst = max(transit, key=lambda leg: leg.crowd_score or 0.0)
    return (
        worst.crowd_level or "Medium",
        float(worst.crowd_score or 0.0),
        float(worst.seat_chance if worst.seat_chance is not None else 0.5),
    )


def safety(scores: Sequence[SafetyScore]) -> SafetyScore:
    if not scores:
        return SafetyScore(NO_SAFETY_SCORE)
    return min(scores, key=lambda s: s.score)


def walk_m(legs: Iterable[LegScore]) -> float:
    return sum(leg.distance_m for leg in legs if leg.mode == "walk")


def cost(legs: Iterable[LegScore]) -> tuple[float, bool]:
    paid = [leg for leg in legs if leg.is_paid]
    return sum(leg.fare_inr for leg in paid), any(leg.fare_is_estimate for leg in paid)


def cost_split(legs: Iterable[LegScore]) -> tuple[float, float]:
    """(per person: bus / metro / train, per vehicle: auto / cab)."""
    paid = [leg for leg in legs if leg.is_paid]
    per_person = sum(leg.fare_inr for leg in paid if leg.is_transit)
    return per_person, sum(leg.fare_inr for leg in paid if not leg.is_transit)


def accessibility(items: Iterable[Accessibility | None]) -> Accessibility:
    """One entry per leg (None = nothing known about that leg)."""
    all_items = list(items)
    known = [a for a in all_items if a is not None]
    flags = [None if a is None else a.step_free for a in all_items]
    step_free: bool | None = None
    if any(f is False for f in flags):
        step_free = False
    elif flags and all(f is True for f in flags):
        step_free = True
    quality: FootpathQuality | None = None
    for a in known:
        q = a.footpath_quality
        if q is not None and (quality is None or QUALITY_ORDER[q] > QUALITY_ORDER[quality]):
            quality = q
    return Accessibility(step_free=step_free, footpath_quality=quality)


# ---------------------------------------------------------------- journey
def aggregate(parts: JourneyParts) -> Metrics:
    p50, p90 = time_totals(parts)
    level, crowd_score, seat = crowd(parts.legs)
    worst_safety = safety(parts.safety)
    total_cost, estimate = cost(parts.legs)
    per_person, per_vehicle = cost_split(parts.legs)
    return Metrics(
        time_min_p50=round(p50, 1),
        time_min_p90=round(p90, 1),
        p_on_time=round(p_on_time(parts, p50, p90), 3),
        total_cost_inr=round(total_cost, 2),
        fare_per_person_inr=round(per_person, 2),
        fare_per_vehicle_inr=round(per_vehicle, 2),
        cost_is_estimate=estimate,
        crowd_level=level,
        crowd_score=round(min(1.0, max(0.0, crowd_score)), 3),
        seat_chance=round(min(1.0, max(0.0, seat)), 3),
        safety_score=round(min(1.0, max(0.0, worst_safety.score)), 3),
        walk_m=round(walk_m(parts.legs)),
        accessibility=accessibility(leg.accessibility for leg in parts.legs),
        safety_factors=dict(worst_safety.factors) or None,
    )
