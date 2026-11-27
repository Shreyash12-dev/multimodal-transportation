"""Aggregate rules, Backend Guide §10.3 (app/agents/scoring/aggregate.py).

Table-driven, one block per rule.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.agents.scoring import aggregate as agg
from app.agents.scoring.aggregate import JourneyParts, LegScore, SafetyScore
from app.schemas.scoring import Accessibility
from app.utils.time import IST

T0 = datetime(2026, 11, 12, 8, 0, tzinfo=IST)


def walk(distance_m: float, access: Accessibility | None = None) -> LegScore:
    minutes = agg.walk_minutes(distance_m, 80.0)
    return LegScore("walk", minutes, minutes, distance_m=distance_m, accessibility=access)


def bus(
    p50: float = 40,
    p90: float = 50,
    *,
    fare: float = 30,
    est: bool = False,
    p_on: float = 0.9,
    crowd: tuple[str, float, float] = ("Medium", 0.55, 0.4),
    mode: str = "bus",
    access: Accessibility | None = None,
) -> LegScore:
    level, score, seat = crowd
    return LegScore(
        mode,
        p50,
        p90,
        distance_m=15000,
        fare_inr=fare,
        fare_is_estimate=est,
        p_on_time=p_on,
        crowd_level=level,
        crowd_score=score,
        seat_chance=seat,
        accessibility=access,
    )


def road(p50: float = 20, p90: float = 30, *, fare: float = 120, mode: str = "auto") -> LegScore:
    return LegScore(mode, p50, p90, distance_m=8000, fare_inr=fare, fare_is_estimate=True)


# ---------------------------------------------------------------- walk time
@pytest.mark.parametrize(
    ("distance", "speed", "minutes"), [(0, 80, 0), (400, 80, 5), (680, 80, 8.5), (100, 50, 2)]
)
def test_walk_time_is_distance_over_speed(distance: float, speed: float, minutes: float) -> None:
    assert agg.walk_minutes(distance, speed) == pytest.approx(minutes)


# ---------------------------------------------------------------- waits between legs
@pytest.mark.parametrize(
    ("offsets", "gap"),
    [
        ([(0, 5)], 0),  # one leg: no wait
        ([(0, 5), (10, 40)], 5),  # walk arrives 08:05, bus at 08:10
        ([(0, 5), (5, 40)], 0),  # no gap
        ([(0, 5), (4, 40)], 0),  # overlap never counts negative
        ([(0, 5), (10, 40), (43, 50)], 8),  # boarding 5 + transfer 3
    ],
)
def test_scheduled_gaps(offsets: list[tuple[int, int]], gap: float) -> None:
    times = [(T0 + timedelta(minutes=a), T0 + timedelta(minutes=b)) for a, b in offsets]
    assert agg.scheduled_gaps_min(times) == pytest.approx(gap)


# ---------------------------------------------------------------- time p50 / p90
@pytest.mark.parametrize(
    ("legs", "w50", "w90", "p50", "p90"),
    [
        ([walk(400), bus(40, 55), walk(160)], 5, 5, 5 + 40 + 2 + 5, 5 + 55 + 2 + 5),
        ([road(20, 30)], 6, 13.8, 26, 43.8),  # cab: eta + pickup wait (p50 / p90)
        ([walk(800)], 0, 0, 10, 10),  # walk only: same in both
        (
            [road(12, 15), bus(28, 31, mode="metro"), walk(120)],
            8 + 6,
            8 + 14,
            12 + 28 + 1.5 + 14,
            15 + 31 + 1.5 + 22,
        ),
    ],
)
def test_time_totals_sum_legs_and_waits(
    legs: list[LegScore], w50: float, w90: float, p50: float, p90: float
) -> None:
    assert agg.time_totals(JourneyParts(legs, w50, w90)) == pytest.approx((p50, p90))


def test_p90_never_below_p50() -> None:
    p50, p90 = agg.time_totals(JourneyParts([bus(40, 35)], 0, 0))
    assert p90 >= p50


# ---------------------------------------------------------------- slack
@pytest.mark.parametrize(
    ("arrive_by_min", "arrival_min", "default", "slack"),
    [
        (60, 45, 15, 15),
        (60, 60, 15, 0),
        (60, 70, 15, -10),  # already late: negative slack goes to the delay model
        (None, 45, 15, 15),  # no deadline: DEFAULT_SLACK_MIN
        (None, 45, 20, 20),
    ],
)
def test_slack(arrive_by_min: int | None, arrival_min: int, default: float, slack: float) -> None:
    arrive_by = None if arrive_by_min is None else T0 + timedelta(minutes=arrive_by_min)
    assert agg.slack_min(arrive_by, T0 + timedelta(minutes=arrival_min), default) == pytest.approx(slack)


# ---------------------------------------------------------------- p_on_time
@pytest.mark.parametrize(
    ("available", "p50", "p90", "p"),
    [
        (30, 30, 40, 0.5),  # at p50
        (40, 30, 40, 0.9),  # at p90
        (35, 30, 40, 0.7),  # linear between
        (45, 30, 40, 0.98),  # extended beyond p90 -> clipped
        (20, 30, 40, 0.1),  # extended below p50
        (15, 30, 40, 0.02),  # far below p50 -> clipped
        (27.5, 30, 40, 0.4),  # extended below p50
        (31, 30, 30, 0.98),  # p90 == p50: enough time
        (30, 30, 30, 0.5),  # p90 == p50: exactly p50
        (29, 30, 30, 0.02),  # p90 == p50: too little
    ],
)
def test_road_curve(available: float, p50: float, p90: float, p: float) -> None:
    assert agg.road_curve(available, p50, p90) == pytest.approx(p)


@pytest.mark.parametrize(
    ("legs", "available", "p"),
    [
        ([walk(300), bus(p_on=0.9), bus(p_on=0.7, mode="metro")], 120, 0.7),  # min over transit legs
        ([bus(p_on=0.99)], 120, 0.98),  # clipped
        ([bus(p_on=0.0)], 120, 0.02),
        ([road(20, 30)], 25, 0.7),  # road only: curve at the time available
        ([road(20, 30)], None, 0.98),  # no deadline: p50 + 15 min available
        ([walk(800)], 9, 0.02),  # walk only behaves like road only (p50 == p90)
        ([road(10, 14), bus(p_on=0.85, mode="metro")], 5, 0.85),  # mixed: transit legs decide (§10.3)
    ],
)
def test_p_on_time(legs: list[LegScore], available: float | None, p: float) -> None:
    parts = JourneyParts(legs, 0, 0, available_min=available, default_slack_min=15)
    p50, p90 = agg.time_totals(parts)
    assert agg.p_on_time(parts, p50, p90) == pytest.approx(p)


# ---------------------------------------------------------------- cost
@pytest.mark.parametrize(
    ("legs", "total", "estimate"),
    [
        ([walk(300), bus(fare=35), walk(100)], 35, False),
        ([road(fare=120), bus(fare=30, mode="metro"), walk(100)], 150, True),  # last mile included
        ([bus(fare=30), bus(fare=20, est=True)], 50, True),  # any estimate -> estimate
        ([walk(900)], 0, False),  # walking is free and never an estimate
    ],
)
def test_cost(legs: list[LegScore], total: float, estimate: bool) -> None:
    assert agg.cost(legs) == (pytest.approx(total), estimate)


# ---------------------------------------------------------------- crowd
@pytest.mark.parametrize(
    ("legs", "expected"),
    [
        ([bus(crowd=("Medium", 0.55, 0.4))], ("Medium", 0.55, 0.4)),
        ([bus(crowd=("Low", 0.3, 0.8)), bus(crowd=("High", 0.9, 0.05), mode="metro")], ("High", 0.9, 0.05)),
        ([walk(200), bus(crowd=("High", 0.81, 0.1)), bus(crowd=("High", 0.8, 0.2))], ("High", 0.81, 0.1)),
        ([road(mode="cab")], ("Low", 0.0, 1.0)),  # cab only
        ([road()], ("Low", 0.0, 1.0)),  # auto only
        ([walk(700)], ("Low", 0.0, 1.0)),  # walk only
    ],
)
def test_crowd_is_worst_transit_leg(legs: list[LegScore], expected: tuple[str, float, float]) -> None:
    assert agg.crowd(legs) == expected


# ---------------------------------------------------------------- safety
@pytest.mark.parametrize(
    ("scores", "expected"),
    [
        ([SafetyScore(0.8, {"lighting": 0.8}), SafetyScore(0.55, {"lighting": 0.3}), SafetyScore(0.7)], 0.55),
        ([SafetyScore(0.9)], 0.9),
        ([], 0.5),
    ],
)
def test_safety_is_lowest(scores: list[SafetyScore], expected: float) -> None:
    assert agg.safety(scores).score == expected


def test_safety_factors_come_from_the_lowest_entity() -> None:
    parts = JourneyParts(
        [bus()], safety=[SafetyScore(0.8, {"lighting": 0.9}), SafetyScore(0.4, {"lighting": 0.2})]
    )
    assert agg.aggregate(parts).safety_factors == {"lighting": 0.2}


# ---------------------------------------------------------------- walk and accessibility
def test_walk_m_sums_walk_legs_only() -> None:
    assert agg.walk_m([walk(350), bus(), walk(120), road()]) == 470


SF = Accessibility(step_free=True, footpath_quality="good")
FAIR = Accessibility(step_free=True, footpath_quality="fair")
STAIRS = Accessibility(step_free=False, footpath_quality="poor")
UNKNOWN = Accessibility(step_free=None, footpath_quality=None)


@pytest.mark.parametrize(
    ("items", "step_free", "quality"),
    [
        ([SF, SF], True, "good"),  # every leg step-free
        ([SF, FAIR, SF], True, "fair"),  # worst footpath
        ([SF, STAIRS], False, "poor"),  # one leg with steps
        ([SF, None], None, "good"),  # a leg of unknown accessibility (bus) -> unknown, never assumed
        ([STAIRS, None], False, "poor"),  # known blocker wins over unknown
        ([UNKNOWN, SF], None, "good"),
        ([None, None], None, None),
        ([], None, None),
    ],
)
def test_accessibility(
    items: list[Accessibility | None], step_free: bool | None, quality: str | None
) -> None:
    a = agg.accessibility(items)
    assert (a.step_free, a.footpath_quality) == (step_free, quality)


# ---------------------------------------------------------------- whole journey
def test_aggregate_bus_journey() -> None:
    parts = JourneyParts(
        [walk(400, SF), bus(38, 50, fare=35, p_on=0.88, crowd=("Medium", 0.55, 0.4)), walk(160, FAIR)],
        waits_p50=5,
        waits_p90=5,
        safety=[SafetyScore(0.72, {"lighting": 0.7}), SafetyScore(0.8)],
        available_min=80,
    )
    m = agg.aggregate(parts)
    assert (m.time_min_p50, m.time_min_p90) == (50.0, 62.0)
    assert m.p_on_time == 0.88
    assert (m.total_cost_inr, m.cost_is_estimate) == (35, False)
    assert (m.crowd_level, m.crowd_score, m.seat_chance) == ("Medium", 0.55, 0.4)
    assert m.safety_score == 0.72
    assert m.walk_m == 560
    assert m.accessibility.step_free is None  # the bus leg is not known to be step-free
    assert m.accessibility.footpath_quality == "fair"


def test_aggregate_cab_only() -> None:
    m = agg.aggregate(JourneyParts([road(20, 30, fare=300, mode="cab")], 6, 14, [SafetyScore(0.6)], 40))
    assert (m.crowd_level, m.crowd_score, m.seat_chance) == ("Low", 0.0, 1.0)
    assert m.cost_is_estimate is True
    assert m.walk_m == 0
    assert m.p_on_time == pytest.approx(0.5 + 0.4 * (40 - 26) / (44 - 26), abs=1e-3)
