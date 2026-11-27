"""Last-mile agent (Agent 4): walking, accessibility, auto variants, one lastmile + one fare batch."""

from __future__ import annotations

from typing import Any

import pytest

from app.agents.last_mile import accessibility, walking
from app.agents.last_mile.agent import LastMileDeps, run
from app.data.reference import StaticReferenceData, WalkFeature
from app.schemas.agents import LastMileInput, LastMileOutput
from app.schemas.common import DEFAULT_WEIGHTS, Weights
from app.schemas.journey import Journey, Leg
from tests.journey_builders import (
    STOP_A,
    STOP_B,
    T0,
    broken,
    bus_journey,
    cab_journey,
    journey,
    metro_journey,
    no_weather,
    pt,
    spy,
    walk,
    walk_journey,
)


async def last_mile(
    journeys: list[Journey],
    max_walk_m: float | None = 500,
    *,
    models: Any = None,
    ref: StaticReferenceData | None = None,
    modes: list[str] | None = None,
) -> tuple[LastMileOutput, Any]:
    models = models or spy()
    inp = LastMileInput(
        candidates=journeys,
        time=T0,
        preferences=Weights(**DEFAULT_WEIGHTS),
        max_walk_m=max_walk_m,
        modes_allowed=modes,
    )
    deps = LastMileDeps(
        models=models, reference=ref or StaticReferenceData(), weather=no_weather, use_cache=False
    )
    return await run(inp, deps), models


def by_id(out: LastMileOutput) -> dict[str, Journey]:
    return {j.journey_id: j for j in out.journeys}


# ---------------------------------------------------------------- walk segments
async def test_short_walks_keep_one_journey_with_walk_segments() -> None:
    out, models = await last_mile([bus_journey(first_walk_m=350, last_walk_m=150)])
    (j,) = out.journeys
    assert j.variants is None and j.variant_of is None
    assert j.first_mile is not None and j.last_mile is not None
    assert (j.first_mile.mode, j.first_mile.distance_m, j.first_mile.cost_inr) == ("walk", 350, 0)
    assert j.first_mile.duration_min == pytest.approx(350 / 80, abs=0.05)
    assert (j.last_mile.mode, j.last_mile.distance_m) == ("walk", 150)
    assert models.calls == []  # no auto/cab mile: no lastmile or fare call


# ---------------------------------------------------------------- variants
async def test_long_last_walk_adds_an_auto_last_mile_variant() -> None:
    out, _ = await last_mile([bus_journey(first_walk_m=300, last_walk_m=1100)], max_walk_m=500)
    js = by_id(out)
    assert list(js) == ["j_001", "j_001_a"]
    base, auto = js["j_001"], js["j_001_a"]
    assert base.variants == auto.variants == ["walk_last_mile", "auto_last_mile"]
    assert auto.variant_of == "j_001" and base.variant_of is None
    assert [leg.mode for leg in auto.legs] == ["walk", "bus", "auto"]
    assert auto.legs[2].depart == auto.legs[1].arrive  # leaves when the bus arrives
    assert auto.legs[2].arrive > auto.legs[2].depart
    lm = auto.last_mile
    assert lm is not None and lm.mode == "auto" and lm.distance_m == 1100
    assert lm.cost_inr > 0 and lm.wait_p50_min > 0
    assert lm.wait_p90_min is not None and lm.wait_p90_min >= lm.wait_p50_min
    assert lm.availability_prob is not None and lm.is_estimate is True
    assert base.last_mile is not None and base.last_mile.mode == "walk"


async def test_long_first_walk_adds_an_auto_first_mile_variant_that_catches_the_same_bus() -> None:
    out, _ = await last_mile([bus_journey(first_walk_m=900, last_walk_m=100)], max_walk_m=500)
    auto = by_id(out)["j_001_a"]
    assert auto.variants == ["walk_first_mile", "auto_first_mile"]
    original = bus_journey(first_walk_m=900, last_walk_m=100)
    assert auto.legs[0].mode == "auto"
    assert auto.legs[0].arrive == original.legs[0].arrive  # same bus
    assert auto.legs[0].depart < auto.legs[0].arrive
    assert auto.first_mile is not None and auto.first_mile.mode == "auto"


async def test_both_ends_too_long_make_one_variant_with_both_autos() -> None:
    out, _ = await last_mile([bus_journey(first_walk_m=800, last_walk_m=900)], max_walk_m=500)
    auto = by_id(out)["j_001_a"]
    assert [leg.mode for leg in auto.legs] == ["auto", "bus", "auto"]
    assert auto.variants == ["walk_first_mile", "auto_first_mile", "walk_last_mile", "auto_last_mile"]
    assert len(out.journeys) == 2


@pytest.mark.parametrize(
    ("first", "last", "limit", "expected_modes"),
    [
        (400, 350, 600, ["auto", "bus", "walk"]),  # total 750 > 600: the longer end walk goes
        (250, 250, 400, None),  # total over, but no end walk reaches MIN_AUTO_WALK_M (300)
        (450, 450, 500, ["auto", "bus", "walk"]),  # equal: the first end
        (300, 200, 600, None),  # within the limit
    ],
)
async def test_total_walk_over_limit(
    first: float, last: float, limit: float, expected_modes: list[str] | None
) -> None:
    out, _ = await last_mile([bus_journey(first_walk_m=first, last_walk_m=last)], max_walk_m=limit)
    js = by_id(out)
    if expected_modes is None:
        assert list(js) == ["j_001"]
    else:
        assert [leg.mode for leg in js["j_001_a"].legs] == expected_modes


async def test_default_limit_without_user_max_walk(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "AUTO_VARIANT_WALK_M", 1000.0)
    out, _ = await last_mile([bus_journey(first_walk_m=900, last_walk_m=100)], max_walk_m=None)
    assert len(out.journeys) == 1
    out, _ = await last_mile([bus_journey(first_walk_m=1200, last_walk_m=100)], max_walk_m=None)
    assert [j.journey_id for j in out.journeys] == ["j_001", "j_001_a"]


async def test_no_auto_variant_when_auto_not_allowed() -> None:
    out, _ = await last_mile([bus_journey(last_walk_m=1500)], max_walk_m=500, modes=["bus", "metro"])
    assert [j.journey_id for j in out.journeys] == ["j_001"]


async def test_walk_only_and_cab_journeys_never_get_variants() -> None:
    out, _ = await last_mile([walk_journey(dist=2500), cab_journey()], max_walk_m=500)
    assert [j.journey_id for j in out.journeys] == ["j_004", "j_003"]


# ---------------------------------------------------------------- road miles and batching
async def test_road_miles_use_one_lastmile_and_one_fare_batch() -> None:
    journeys = [
        bus_journey("j_001", 300, 1100),
        metro_journey("j_002"),
        cab_journey("j_003"),
        walk_journey("j_004"),
    ]
    out, models = await last_mile(journeys, max_walk_m=500)
    assert models.count("lastmile") == 1
    assert models.count("fare") == 1
    # road miles: j_001_a last mile (auto), j_002 first mile (auto), j_003 cab
    assert dict(models.calls) == {"lastmile": 3, "fare": 3}
    js = by_id(out)
    cab = js["j_003"]
    assert cab.first_mile is not None and cab.first_mile.mode == "cab" and cab.last_mile is None
    assert cab.first_mile.cost_inr > 0 and cab.first_mile.wait_p50_min > 0
    metro = js["j_002"]
    assert metro.first_mile is not None and metro.first_mile.mode == "auto"
    assert metro.last_mile is not None and metro.last_mile.mode == "walk"
    fare_waits = [i["wait_min"] for i in models.seen["fare"]]
    lastmile_waits = [o for o in fare_waits]
    assert all(w > 0 for w in lastmile_waits)  # the fare gets the pickup wait from the lastmile batch


async def test_nearest_auto_stand_distance_goes_to_the_lastmile_model() -> None:
    ref = StaticReferenceData(auto_stands=[(STOP_B[0] + 0.001, STOP_B[1])])  # ~111 m from the alighting stop
    _, models = await last_mile([bus_journey(last_walk_m=1100)], max_walk_m=500, ref=ref)
    (item,) = models.seen["lastmile"]
    assert item["nearest_auto_stand_m"] == pytest.approx(111, abs=2)
    assert item["point"] == {"lat": STOP_B[0], "lon": STOP_B[1]}
    assert item["mode"] == "auto" and item["weather"] == {"rain_mm": 0.0, "temp_c": 27.0}


async def test_no_stand_known_uses_the_default_distance() -> None:
    _, models = await last_mile([cab_journey()], max_walk_m=500)
    assert models.seen["lastmile"][0]["nearest_auto_stand_m"] == 400.0


async def test_model_errors_never_drop_a_journey() -> None:
    models = broken("lastmile", "fare")
    out, _ = await last_mile([bus_journey(last_walk_m=1100), cab_journey()], max_walk_m=500, models=models)
    js = by_id(out)
    assert list(js) == ["j_001", "j_001_a", "j_003"]
    lm = js["j_001_a"].last_mile
    assert lm is not None and lm.is_estimate is True and lm.cost_inr > 0  # conservative generic fare
    assert "fare_is_estimate" in out.warnings


# ---------------------------------------------------------------- accessibility
def feature(
    kind: str, tags: dict[str, str], p: tuple[float, float]
) -> tuple[str, dict[str, str], float, float]:
    return kind, tags, p[0], p[1]


@pytest.mark.parametrize(
    ("features", "step_free", "quality"),
    [
        ([], None, None),
        ([WalkFeature("kerb", {"barrier": "kerb", "kerb": "lowered"}, 5)], True, None),
        ([WalkFeature("kerb", {"barrier": "kerb", "kerb": "raised"}, 5)], False, None),
        ([WalkFeature("steps", {"highway": "steps"}, 3)], False, None),
        ([WalkFeature("footway", {"highway": "steps", "surface": "concrete"}, 3)], False, "good"),
        (
            [
                WalkFeature("footway", {"surface": "asphalt"}, 2),
                WalkFeature("wheelchair", {"wheelchair": "yes"}, 8),
            ],
            True,
            "good",
        ),
        ([WalkFeature("footway", {"surface": "gravel"}, 2)], None, "fair"),
        ([WalkFeature("footway", {"surface": "asphalt", "smoothness": "bad"}, 2)], None, "poor"),
        (
            [WalkFeature("footway", {"surface": "dirt"}, 2), WalkFeature("footway", {"surface": "paved"}, 9)],
            None,
            "poor",
        ),
        ([WalkFeature("wheelchair", {"wheelchair": "limited"}, 4)], True, "fair"),
        (
            [WalkFeature("wheelchair", {"wheelchair": "no"}, 4), WalkFeature("kerb", {"kerb": "flush"}, 2)],
            False,
            "poor",
        ),
    ],
)
def test_assess_walk(features: list[WalkFeature], step_free: bool | None, quality: str | None) -> None:
    a = accessibility.assess_walk(features)
    assert (a.step_free, a.footpath_quality) == (step_free, quality)


def test_leg_accessibility_by_mode() -> None:
    metro = metro_journey()
    assert accessibility.leg_accessibility(metro.legs[1]).step_free is True  # type: ignore[union-attr]
    assert accessibility.leg_accessibility(metro.legs[0]) is None  # auto: unknown
    assert accessibility.leg_accessibility(bus_journey().legs[1]) is None  # bus: unknown


async def test_walk_legs_get_accessibility_from_osm_features_near_the_path() -> None:
    ref = StaticReferenceData(
        features=[
            feature(
                "kerb", {"kerb": "raised"}, (STOP_A[0], STOP_A[1] + 0.0001)
            ),  # ~10 m from the first walk end
            feature("footway", {"surface": "asphalt"}, (STOP_B[0], STOP_B[1] + 0.0001)),
        ]
    )
    out, _ = await last_mile([bus_journey()], max_walk_m=5000, ref=ref)
    (j,) = out.journeys
    assert j.legs[0].accessibility is not None and j.legs[0].accessibility.step_free is False
    assert j.legs[2].accessibility is not None and j.legs[2].accessibility.footpath_quality == "good"
    assert j.first_mile is not None and j.first_mile.accessibility == j.legs[0].accessibility


# ---------------------------------------------------------------- walking
def test_walk_distance_uses_otp_distance_else_straight_line_times_detour() -> None:
    leg = Leg.model_validate(walk("l1", pt(STOP_A, "a"), pt(STOP_B, "b"), 0, 10, 0))
    straight = walking.haversine_m(*STOP_A, *STOP_B)
    assert walking.walk_distance_m(leg) == pytest.approx(round(straight * walking.DETOUR_FACTOR))
    assert walking.walk_distance_m(leg.model_copy(update={"distance_m": 640})) == 640


def test_walk_distance_locates_stop_only_ends() -> None:
    leg = Leg.model_validate(walk("l1", {"stop_id": "PUN:S_1"}, {"stop_id": "PUN:S_2"}, 0, 10, 0))
    assert walking.walk_distance_m(leg) == 0.0
    d = walking.walk_distance_m(leg, {"PUN:S_1": STOP_A, "PUN:S_2": STOP_B})
    assert d == pytest.approx(round(walking.haversine_m(*STOP_A, *STOP_B) * walking.DETOUR_FACTOR))


async def test_stop_only_ends_are_looked_up_once() -> None:
    j = journey(
        "j_009",
        [
            walk("l1", pt(STOP_A, "Origin"), {"stop_id": "PUN:S_2"}, 0, 5, 0),
        ],
    )
    ref = StaticReferenceData(stops={"PUN:S_2": STOP_B})
    out, _ = await last_mile([j], max_walk_m=None, ref=ref)
    assert out.journeys[0].first_mile is not None
    assert out.journeys[0].first_mile.distance_m > 1000


def test_walk_minutes_uses_walk_speed() -> None:
    assert walking.walk_minutes(800) == 10.0
