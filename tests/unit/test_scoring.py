"""Scoring agent (Agent 5).

One batch per model, inputs per §10.2, never drops a journey, cache, night mode.
"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import httpx
import pytest

from app.agents.last_mile.agent import LastMileDeps
from app.agents.last_mile.agent import run as last_mile_run
from app.agents.scoring.agent import RAIL_CROWD_VERSION, ScoringDeps, rail_crowd, run
from app.clients.model_client import ModelClient
from app.clients.traffic_client import RoadEta, TrafficBatch
from app.clients.weather_client import WeatherResult, hour_key
from app.core.config import Settings, get_settings
from app.data.headways import HeadwayRow
from app.data.holidays import HolidayEvent
from app.data.reference import StaticReferenceData
from app.schemas.agents import LastMileInput, ScoringInput, ScoringOutput
from app.schemas.common import DEFAULT_WEIGHTS, Weights
from app.schemas.journey import Journey
from app.schemas.request import Constraints
from app.stubs import STUBS
from tests.journey_builders import (
    T0,
    at,
    broken,
    bus_journey,
    cab_journey,
    journey,
    metro_journey,
    no_weather,
    offline_http,
    pt,
    spy,
    transit,
    walk,
    walk_journey,
)

MODELS = ("crowd", "delay", "eta", "fare", "safety")


class FakeCache:
    def __init__(self, store: dict[str, Any] | None = None) -> None:
        self.store: dict[str, Any] = dict(store or {})
        self.available = True

    async def get_many(self, keys: list[str]) -> list[Any]:
        return [self.store.get(k) for k in keys]

    async def set_many(self, values: dict[str, Any], ttl_s: int) -> bool:
        self.store.update(values)
        return True


async def enrich(journeys: list[Journey], max_walk_m: float | None = 500) -> list[Journey]:
    inp = LastMileInput(
        candidates=journeys, time=T0, preferences=Weights(**DEFAULT_WEIGHTS), max_walk_m=max_walk_m
    )
    deps = LastMileDeps(models=spy(), reference=StaticReferenceData(), weather=no_weather, use_cache=False)
    return (await last_mile_run(inp, deps)).journeys


async def score(
    journeys: list[Journey],
    *,
    models: Any = None,
    ref: StaticReferenceData | None = None,
    arrive_by: Any = None,
    night_mode: bool | None = None,
    cache: Any = None,
    weather: Any = no_weather,
    traffic: Any = None,
) -> tuple[ScoringOutput, Any]:
    models = models or spy()
    inp = ScoringInput(
        journeys=journeys, constraints=Constraints(arrive_by=arrive_by), now=T0, night_mode=night_mode
    )
    deps = ScoringDeps(
        models=models,
        reference=ref or StaticReferenceData(),
        cache=cache,
        use_cache=cache is not None,
        weather=weather,
        traffic=traffic,
    )
    return await run(inp, deps), models


def metrics(out: ScoringOutput) -> dict[str, Any]:
    return {s.journey_id: s.metrics for s in out.scored}


# ---------------------------------------------------------------- batching
async def test_exactly_one_call_per_model_for_the_whole_candidate_list() -> None:
    journeys = await enrich(
        [bus_journey("j_001", 300, 1100), metro_journey("j_002"), cab_journey("j_003"), walk_journey("j_004")]
    )
    out, models = await score(journeys, arrive_by=at(70))
    assert [m for m, _ in models.calls].count("rank") == 0
    for model in MODELS:
        assert models.count(model) == 1, model
    assert len(models.calls) == len(MODELS)
    # the bus leg is shared by j_001 and its auto variant j_001_a: identical crowd items are sent once
    assert dict(models.calls)["crowd"] == 1
    assert [s.journey_id for s in out.scored] == [j.journey_id for j in journeys]


async def test_no_call_for_a_model_without_items() -> None:
    _, models = await score([walk_journey()])
    assert sorted(m for m, _ in models.calls) == ["safety"]  # a walk has only a segment to score


# ---------------------------------------------------------------- failures never drop journeys
async def test_model_service_down_falls_back_to_stubs_with_warnings() -> None:
    settings = Settings(_env_file=None, **{f"USE_STUB_{m.upper()}": False for m in MODELS})  # type: ignore[call-arg]
    models = ModelClient(settings=settings, call_logger=None, http=offline_http(500))
    journeys = await enrich([bus_journey(), metro_journey(), cab_journey()])
    out, _ = await score(journeys, models=models, arrive_by=at(70))
    assert len(out.scored) == 3
    for code in ("crowd_is_estimate", "delay_is_estimate", "safety_is_estimate", "fare_is_estimate"):
        assert code in out.warnings
    assert "traffic_unavailable" in out.warnings


async def test_unusable_batches_get_defaults_and_warnings_never_dropped() -> None:
    journeys = await enrich([bus_journey(), metro_journey(), cab_journey(), walk_journey()])
    out, _ = await score(journeys, models=broken(*MODELS), arrive_by=at(70))
    assert [s.journey_id for s in out.scored] == [j.journey_id for j in journeys]
    for code in (
        "crowd_is_estimate",
        "delay_is_estimate",
        "safety_is_estimate",
        "fare_is_estimate",
        "traffic_unavailable",
    ):
        assert code in out.warnings
    m = metrics(out)
    assert (
        m["j_001"].crowd_level == "Medium" and m["j_001"].total_cost_inr > 0 and m["j_001"].cost_is_estimate
    )
    assert m["j_001"].safety_score == 0.5
    assert out.scored[0].model_versions["delay"] == "delay-v0-default"


async def test_one_broken_model_leaves_the_others_untouched() -> None:
    out, _ = await score(await enrich([bus_journey()]), models=broken("safety"), arrive_by=at(70))
    sj = out.scored[0]
    assert sj.model_versions["crowd"] == "crowd-v0.1.0-rules"
    assert sj.model_versions["safety"] == "safety-v0-default"
    assert "safety_is_estimate" in out.warnings


async def test_leg_the_contract_cannot_express_gets_a_default_not_dropped() -> None:
    j = journey(
        "j_007",
        [
            transit(
                "l1",
                "bus",
                "PUN:9",
                "PUN:9_1",
                pt((18.59, 73.74), "no stop id"),
                pt((18.53, 73.85), "x"),
                0,
                40,
                15000,
            )
        ],
    )
    out, _ = await score([j])
    assert out.scored[0].metrics.crowd_level == "Medium"  # default: no stop_id for the crowd model
    assert "crowd_is_estimate" in out.warnings


# ---------------------------------------------------------------- inputs (§10.2)
async def test_crowd_inputs_from_headways_bus_type_live_delay_calendar_and_weather() -> None:
    day = T0.date()
    ref = StaticReferenceData(
        headway_rows=[
            HeadwayRow("PUN:125", "PUN:S_1", 8, "weekday", 12.0),
            HeadwayRow("PUN:125", "PUN:S_1", 7, "weekday", 20.0),
        ],
        route_bus_types={"PUN:125": "ac"},
        events=[HolidayEvent(day, "exam", "University exams", "exam")],
    )
    cache = FakeCache({"live:PUN:125_0810_01": {"delay_min": 4}})

    async def rainy(pairs: Any, _: Any) -> dict[Any, WeatherResult]:
        return {hour_key(c, w): WeatherResult({"rain_mm": 6.0, "temp_c": 24.0}, "api") for c, w in pairs}

    _, models = await score([bus_journey()], ref=ref, cache=cache, weather=rainy)
    (item,) = models.seen["crowd"]
    assert (
        item["route_id"] == "PUN:125"
        and item["stop_id"] == "PUN:S_1"
        and item["trip_id"] == "PUN:125_0810_01"
    )
    assert (item["stop_sequence"], item["stops_total"]) == (3, 30)
    assert item["departure_time"] == "2026-11-12T08:10:00+05:30"
    assert item["next_bus_gap_min"] == 12.0  # 08:10 -> hour 8
    assert item["prev_bus_gap_min"] == 20.0  # previous bus about 12 min earlier -> hour 7
    assert item["live_delay_min"] == 4.0
    assert item["bus_type"] == "ac"
    assert item["weather"] == {"rain_mm": 6.0, "temp_c": 24.0}
    assert item["is_holiday"] is False and item["event_flag"] == "exam"


async def test_crowd_defaults_without_reference_data() -> None:
    _, models = await score([bus_journey()])
    item = models.seen["crowd"][0]
    assert item["prev_bus_gap_min"] == item["next_bus_gap_min"] == 15.0
    assert item["bus_type"] == "standard" and item["live_delay_min"] == 0.0
    assert item["weather"] == {"rain_mm": 0.0, "temp_c": 27.0}  # weather default: dry 27 °C


async def test_holiday_reaches_every_model() -> None:
    ref = StaticReferenceData(events=[HolidayEvent(T0.date(), "public_holiday", "Test holiday", "festival")])
    _, models = await score(await enrich([bus_journey(), cab_journey()]), ref=ref)
    for model in ("crowd", "delay", "eta"):
        assert all(i["is_holiday"] is True for i in models.seen[model]), model


@pytest.mark.parametrize(
    ("arrive_by_min", "slack"), [(60, 60 - 48 - 150 / 80), (None, 15.0), (45, 45 - 48 - 150 / 80)]
)
async def test_delay_gets_the_journey_slack(arrive_by_min: int | None, slack: float) -> None:
    arrive_by = at(arrive_by_min) if arrive_by_min is not None else None
    _, models = await score([bus_journey()], arrive_by=arrive_by)
    (item,) = models.seen["delay"]
    assert item["slack_min"] == pytest.approx(slack, abs=0.1)
    assert item["scheduled_travel_min"] == 38.0
    assert (item["from_stop_id"], item["to_stop_id"]) == ("PUN:S_1", "PUN:S_2")


async def test_slack_includes_the_last_mile_pickup_wait() -> None:
    journeys = await enrich([bus_journey(last_walk_m=1100)])
    variant = journeys[1]
    assert variant.last_mile is not None and variant.last_mile.wait_p50_min > 0
    _, models = await score([variant], arrive_by=at(70))
    expected = (at(70) - variant.legs[-1].arrive).total_seconds() / 60 - variant.last_mile.wait_p50_min
    assert models.seen["delay"][0]["slack_min"] == pytest.approx(expected, abs=0.1)


async def test_eta_uses_the_traffic_eta_and_fare_gets_the_pickup_wait() -> None:
    async def traffic(queries: Any, _: Any) -> TrafficBatch:
        return TrafficBatch([RoadEta(31.0, "api") for _ in queries])

    journeys = await enrich([cab_journey()])
    _, models = await score(journeys, traffic=traffic)
    (eta,) = models.seen["eta"]
    assert eta["api_eta_min"] == 31.0 and eta["vehicle"] == "cab" and eta["distance_km"] == 15.6
    (fare,) = models.seen["fare"]
    assert fare["wait_min"] == pytest.approx(journeys[0].first_mile.wait_p50_min, abs=0.05)  # type: ignore[union-attr]


async def test_traffic_fallback_adds_traffic_unavailable() -> None:
    out, models = await score(await enrich([cab_journey()]))
    assert models.seen["eta"][0]["api_eta_min"] > 0
    assert "traffic_unavailable" in out.warnings


async def test_safety_items_cover_stops_and_walk_road_segments() -> None:
    journeys = await enrich([metro_journey()])
    _, models = await score(journeys)
    items = models.seen["safety"]
    stops = sorted(i["entity_id"] for i in items if i["entity_type"] == "stop")
    routes = [i for i in items if i["entity_type"] == "route"]
    assert stops == ["PUN:M_1", "PUN:M_2"]
    assert len(routes) == 2  # the auto leg and the last walk
    assert all(len(r["polyline"]) >= 2 for r in routes)
    times = {i["entity_id"]: i["time"] for i in items if i["entity_type"] == "stop"}
    assert times == {"PUN:M_1": "2026-11-12T08:15:00+05:30", "PUN:M_2": "2026-11-12T08:43:00+05:30"}


# ---------------------------------------------------------------- metrics
async def test_metro_crowd_comes_from_the_mode_rule_table() -> None:
    out, models = await score(await enrich([metro_journey()]))
    level, score_, seat = rail_crowd("pune", "metro", at(15), False)
    m = out.scored[0].metrics
    assert (m.crowd_level, m.crowd_score, m.seat_chance) == (level, score_, seat)
    assert out.scored[0].model_versions["crowd"] == RAIL_CROWD_VERSION
    assert "crowd_is_estimate" in out.warnings
    assert "crowd" not in dict(models.calls)  # no bus leg: the crowd model is not called


@pytest.mark.parametrize(
    ("city", "mode", "hour", "level"),
    [
        ("pune", "metro", 9, "Medium"),
        ("pune", "metro", 14, "Low"),
        ("mumbai", "train", 9, "High"),
        ("pune", "train", 23, "Low"),
    ],
)
def test_rail_crowd_table(city: str, mode: str, hour: int, level: str) -> None:
    when = T0.replace(hour=hour, minute=0)
    assert rail_crowd(city, mode, when, False)[0] == level


async def test_cab_only_journey() -> None:
    out, _ = await score(await enrich([cab_journey()]), arrive_by=at(90))
    sj = out.scored[0]
    m = sj.metrics
    assert (m.crowd_level, m.crowd_score, m.seat_chance) == ("Low", 0.0, 1.0)
    assert m.cost_is_estimate is True and m.total_cost_inr > 0
    assert m.walk_m == 0
    assert set(sj.model_versions) == {"eta", "fare", "safety"}


async def test_bus_journey_metrics_follow_the_aggregate() -> None:
    journeys = await enrich([bus_journey()])
    out, _ = await score(journeys, arrive_by=at(70))
    m = out.scored[0].metrics
    assert m.walk_m == 500
    assert m.total_cost_inr > 0 and m.cost_is_estimate is False  # stage fare, not an estimate
    assert m.time_min_p50 >= 500 / 80 + 38  # walks + scheduled bus (+ delay and the boarding wait)
    assert m.time_min_p90 >= m.time_min_p50
    assert 0.02 <= m.p_on_time <= 0.98
    assert set(out.scored[0].model_versions) == {"crowd", "delay", "fare", "safety"}


async def test_scored_journeys_validate_against_the_contract() -> None:
    from jsonschema import Draft202012Validator

    from tests.conftest import ROOT

    schema = json.loads((ROOT / "contracts" / "agents" / "scored_journey.json").read_text(encoding="utf-8"))
    out, _ = await score(
        await enrich([bus_journey(), metro_journey(), cab_journey(), walk_journey()]), arrive_by=at(70)
    )
    validator = Draft202012Validator(schema)
    for sj in out.scored:
        assert not list(validator.iter_errors(sj.model_dump(mode="json")))


# ---------------------------------------------------------------- cache
async def test_real_model_crowd_and_safety_are_cached_and_reused(monkeypatch: pytest.MonkeyPatch) -> None:
    for m in ("crowd", "safety"):
        monkeypatch.setattr(get_settings(), f"USE_STUB_{m.upper()}", False)

    def serve(request: httpx.Request) -> httpx.Response:
        model = request.url.path.rsplit("/", 1)[-1]
        items = json.loads(request.content)["items"]
        out = STUBS[model](items)
        for o in out:
            o["model_version"] = o["model_version"].split("-")[0] + "-v1.0.0-trained"
        return httpx.Response(200, json={"items": out})

    settings = Settings(_env_file=None, USE_STUB_CROWD=False, USE_STUB_SAFETY=False)  # type: ignore[call-arg]
    http = httpx.AsyncClient(transport=httpx.MockTransport(serve), base_url="http://ml.test")
    cache = FakeCache()

    def models() -> Any:
        from tests.journey_builders import SpyModelClient

        return SpyModelClient(settings=settings, call_logger=None, http=http)

    first, m1 = await score([bus_journey()], models=models(), cache=cache)
    assert m1.count("crowd") == 1 and m1.count("safety") == 1
    assert any(k.startswith("crowd:PUN:125:PUN:S_1:8:weekday") for k in cache.store)
    assert any(k.startswith("safety:PUN:S_1:8") for k in cache.store)
    second, m2 = await score([bus_journey()], models=models(), cache=cache)
    assert m2.count("crowd") == 0 and m2.count("safety") == 0  # all from Redis
    assert second.scored[0].metrics == first.scored[0].metrics
    assert second.scored[0].model_versions["crowd"] == "crowd-v1.0.0-trained"


async def test_stub_answers_are_not_cached() -> None:
    cache = FakeCache()
    await score([bus_journey()], cache=cache)
    assert not any(k.startswith(("crowd:", "safety:")) for k in cache.store)


# ---------------------------------------------------------------- night mode
@pytest.mark.parametrize(
    ("hour", "override", "night"),
    [(8, None, False), (20, None, True), (5, None, True), (8, True, True), (20, False, False)],
)
async def test_night_mode(hour: int, override: bool | None, night: bool) -> None:
    j = cab_journey()
    shift = T0.replace(hour=hour) - T0
    legs = [
        leg.model_copy(update={"depart": leg.depart + shift, "arrive": leg.arrive + shift}) for leg in j.legs
    ]
    out, models = await score([j.model_copy(update={"legs": legs})], night_mode=override)
    assert out.night_mode is night
    # the safety model always gets the real time of day
    assert all(i["time"].startswith(f"2026-11-12T{hour:02d}") for i in models.seen["safety"])


async def test_empty_input() -> None:
    out, models = await score([], night_mode=True)
    assert out.scored == [] and out.night_mode is True and models.calls == []


def test_time_helper_sanity() -> None:
    assert at(15) - T0 == timedelta(minutes=15)
    assert walk("l1", pt((18.5, 73.8), "a"), pt((18.51, 73.8), "b"), 0, 5, 400)["distance_m"] == 400
