"""Route planner (Agent 3) on recorded OpenTripPlanner responses (tests/fixtures/otp).

The fixtures come from scripts/record_otp_fixtures.py. Covers OTP -> Journey conversion, PUN: id prefixing,
display fields, dedupe, next departures, the auto + metro combination, mode sets, the 30 cap and the fatal
OTP-down case.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

import httpx
import pytest

from app.agents.route_planner import agent
from app.agents.route_planner import otp_client as conv
from app.agents.route_planner.dedupe import dedupe, signature
from app.clients.routing_client import OTPQueryError, RoutingClient
from app.core.config import get_settings
from app.schemas.agents import RoutePlannerInput, RoutePlannerOutput
from app.schemas.journey import Journey
from app.utils.geo import decode_polyline, haversine_m
from tests.conftest import load_fixture
from tests.otp_replay import ReplayTransport, load_fixtures

BASE = "http://otp.test"
DEMO = load_fixture("route_planner_input.json")
ORIGIN = (18.5913, 73.7389)


def client(override: Callable[[httpx.Request], httpx.Response | None] | None = None) -> RoutingClient:
    transport = ReplayTransport(override=override)
    return RoutingClient(BASE, timeout_ms=5000, http=httpx.AsyncClient(transport=transport, base_url=BASE))


async def plan(payload: dict[str, Any] | None = None, **kw: Any) -> RoutePlannerOutput:
    c = kw.pop("otp", None) or client()
    return await agent.run(RoutePlannerInput.model_validate(payload or DEMO), client=c, budget_ms=5000, **kw)


def by_modes(out: RoutePlannerOutput) -> dict[str, Journey]:
    return {"+".join(leg.mode for leg in j.legs if leg.mode != "walk") or "walk": j for j in out.candidates}


def variables(request: httpx.Request) -> dict[str, Any]:
    body: dict[str, Any] = json.loads(request.content or b"{}")
    return body.get("variables") or {}


# ---------------------------------------------------------------- demo pair
async def test_demo_candidates_cover_bus_auto_cab_and_auto_metro() -> None:
    out = await plan()
    assert out.status == "ok" and out.engine == "otp" and out.engine_version == "otp-2.6.0"
    assert out.warnings == []
    modes = by_modes(out)
    assert {"bus", "auto", "cab", "auto+metro"} <= set(modes)
    assert [j.journey_id for j in out.candidates] == [f"j_{i:03d}" for i in range(1, len(out.candidates) + 1)]
    arrivals = [j.legs[-1].arrive for j in out.candidates]
    assert arrivals == sorted(arrivals)


async def test_bus_125_leg_conversion_and_display_fields() -> None:
    bus = by_modes(await plan())["bus"]
    leg = next(leg for leg in bus.legs if leg.mode == "bus")
    assert (leg.route_id, leg.trip_id, leg.route_short_name) == ("PUN:125", "PUN:125_0750_01", "125")
    assert leg.from_.stop_id == "PUN:S_2231" and leg.from_.stop_name == "Hinjewadi Phase 1 (Shivaji Chowk)"
    assert haversine_m(*ORIGIN, leg.from_.lat or 0, leg.from_.lon or 0) <= 350
    assert leg.to.stop_id == "PUN:S_3302" and leg.to.stop_name == "COEP Hostel"
    assert (leg.stop_sequence, leg.stops_total) == (3, 17)
    assert leg.intermediate_stops and len(leg.intermediate_stops) == 11
    assert all(s.stop_id and s.stop_id.startswith("PUN:S_") for s in leg.intermediate_stops)
    assert leg.depart.isoformat() == "2026-11-12T07:50:00+05:30"
    assert (leg.arrive - leg.depart).total_seconds() / 60 == 38
    assert bus.legs[0].mode == "walk" and bus.legs[0].from_.name == "Origin"
    assert bus.legs[-1].to.name == "Destination" and bus.transfers == 0
    assert bus.polyline and len(bus.polyline) >= 2
    assert (bus.polyline[0].lat, bus.polyline[0].lon) == pytest.approx(ORIGIN, abs=0.01)


async def test_all_ids_are_prefixed_gtfs_ids() -> None:
    out = await plan()
    for j in out.candidates:
        assert j.city == "pune"
        for leg in j.legs:
            for id_ in leg.prefixed_ids():
                assert id_.startswith("PUN:") and "PMPML" not in id_ and "PUNEMETRO" not in id_
            for alt in leg.alternatives or []:
                assert alt.trip_id.startswith("PUN:")


async def test_next_departures_kept_for_best_transit_options() -> None:
    out = await plan()
    for key in ("bus", "auto+metro"):
        j = by_modes(out)[key]
        leg = next(leg for leg in j.legs if leg.mode in ("bus", "metro"))
        alts = leg.alternatives or []
        assert len(alts) >= 3, key
        assert alts[0].trip_id == leg.trip_id  # own trip first
        assert [a.depart for a in alts] == sorted(a.depart for a in alts)
        assert all(a.arrive is None or a.arrive > a.depart for a in alts)
    bus = by_modes(out)["bus"]
    assert [a.trip_id for a in next(lg for lg in bus.legs if lg.mode == "bus").alternatives or []][:3] == [
        "PUN:125_0750_01",
        "PUN:125_0805_01",
        "PUN:125_0820_01",
    ]


async def test_direct_auto_and_cab_from_the_car_result() -> None:
    modes = by_modes(await plan())
    for road in ("auto", "cab"):
        j = modes[road]
        assert len(j.legs) == 1 and j.legs[0].mode == road and j.legs[0].route_id is None
        assert j.legs[0].depart.isoformat() == DEMO["depart_after"]
        assert j.legs[0].distance_m > 10_000 and j.polyline and len(j.polyline) > 10
    assert modes["auto"].legs[0].arrive == modes["cab"].legs[0].arrive


async def test_auto_plus_metro_combination_is_feasible() -> None:
    j = by_modes(await plan())["auto+metro"]
    auto, metro = j.legs[0], j.legs[1]
    assert auto.mode == "auto" and auto.from_.name == "Origin"
    assert auto.to.stop_id == "PUN:M_P01" and auto.to.stop_name == "PCMC Metro"
    assert metro.mode == "metro" and metro.route_id == "PUN:PL" and metro.from_.stop_id == "PUN:M_P01"
    assert metro.to.stop_id == "PUN:M_CC"  # Civil Court, next to COEP
    assert (metro.depart - auto.arrive).total_seconds() >= agent.TRANSFER_BUFFER_MIN * 60
    assert j.legs[-1].mode == "walk" and j.legs[-1].distance_m < 300


# ---------------------------------------------------------------- departures query
async def test_next_departures_query_when_otp_returns_one_itinerary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "OTP_NUM_ITINERARIES", 1)
    transport = ReplayTransport()
    c = RoutingClient(BASE, timeout_ms=5000, http=httpx.AsyncClient(transport=transport, base_url=BASE))
    out = await plan({**DEMO, "modes_allowed": ["bus"], "max_results": 5}, otp=c)
    assert any(k.startswith("Departures_") for k in transport.seen)
    leg = next(leg for leg in out.candidates[0].legs if leg.mode == "bus")
    assert [a.trip_id for a in leg.alternatives or []] == [
        "PUN:125_0750_01",
        "PUN:125_0805_01",
        "PUN:125_0820_01",
        "PUN:125_0835_01",
    ]
    assert all(a.arrive and (a.arrive - a.depart).total_seconds() == 38 * 60 for a in leg.alternatives or [])


async def test_client_departures_ascending_same_direction() -> None:
    deps = await client().departures(
        "PMPML:S_2231",
        "PMPML:125",
        datetime.fromisoformat("2026-11-12T07:49:00+05:30"),
        n=4,
        towards_stop="PMPML:S_3302",
    )
    assert [d.trip_id for d in deps] == [
        "PMPML:125_0750_01",
        "PMPML:125_0805_01",
        "PMPML:125_0820_01",
        "PMPML:125_0835_01",
    ]
    assert all(d.arrivals["PMPML:S_3302"] > d.depart for d in deps)


# ---------------------------------------------------------------- dedupe
def bus_journeys() -> list[Journey]:
    fixtures = load_fixtures()
    plans = [v["data"]["plan"] for v in fixtures.values() if "plan" in (v.get("data") or {})]
    bus_plan = next(
        p
        for p in plans
        if len(p.get("itineraries") or []) >= 3
        and all(lg["mode"] in ("WALK", "BUS") for it in p["itineraries"] for lg in it["legs"])
    )
    return [conv.itinerary_to_journey(it, ORIGIN) for it in bus_plan["itineraries"]]


def test_dedupe_merges_runs_of_the_same_route_into_alternatives() -> None:
    runs = bus_journeys()
    assert len(runs) >= 3 and len({signature(j) for j in runs}) == 1
    merged = dedupe(list(reversed(runs)))
    assert len(merged) == 1
    leg = next(leg for leg in merged[0].legs if leg.mode == "bus")
    assert leg.trip_id == "PUN:125_0750_01"  # earliest arrival kept
    assert [a.trip_id for a in leg.alternatives or []][:3] == [
        "PUN:125_0750_01",
        "PUN:125_0805_01",
        "PUN:125_0820_01",
    ]


async def test_dedupe_keeps_different_options_apart() -> None:
    out = await plan()
    sigs = [signature(j) for j in out.candidates]
    assert len(sigs) == len(set(sigs))
    assert signature(by_modes(out)["auto"]) != signature(by_modes(out)["cab"])
    walk_only = by_modes(out)["bus"].model_copy(update={"legs": [by_modes(out)["bus"].legs[0]]})
    assert signature(walk_only) == ("walk",)


# ---------------------------------------------------------------- ids, polyline, mode sets
@pytest.mark.parametrize(
    ("otp_id", "expected"),
    [
        ("PMPML:S_2231", "PUN:S_2231"),
        ("PMPML:125_0750_01", "PUN:125_0750_01"),
        ("PUNEMETRO:M_CC", "PUN:M_CC"),
        ("BEST:44", "MUM:44"),
        ("NASHIK:R1", "NSK:R1"),
    ],
)
def test_to_prefixed(otp_id: str, expected: str) -> None:
    assert conv.to_prefixed(otp_id) == expected


def test_to_prefixed_unknown_feed_uses_journey_city() -> None:
    assert conv.to_prefixed("1:X9", default_city="pune") == "PUN:X9"
    with pytest.raises(ValueError):
        conv.to_prefixed("1:X9")
    assert conv.to_otp_id("PUN:S_2231", "PMPML") == "PMPML:S_2231"


def test_decode_polyline_reference_example() -> None:
    pts = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@")
    assert pts == [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]


@pytest.mark.parametrize(
    ("allowed", "sets"),
    [
        (["bus"], {"walk", "bus"}),
        (["metro", "cab"], {"walk", "rail", "car"}),
        (["bus", "metro", "train", "auto", "cab"], {"walk", "bus", "rail", "transit", "car"}),
        (["walk"], {"walk"}),
    ],
)
def test_mode_sets(allowed: list[str], sets: set[str]) -> None:
    got = agent.mode_sets(allowed)
    assert set(got) == sets
    if "rail" in got and "train" not in allowed:
        assert "RAIL" not in got["rail"]


async def test_max_results_cap() -> None:
    out = await plan({**DEMO, "max_results": 2})
    assert len(out.candidates) == 2


# ---------------------------------------------------------------- failures
async def test_otp_down_is_the_fatal_case() -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    c = RoutingClient(
        BASE, timeout_ms=200, http=httpx.AsyncClient(transport=httpx.MockTransport(down), base_url=BASE)
    )
    out = await agent.run(RoutePlannerInput.model_validate(DEMO), client=c)
    assert out.status == "error" and out.error_code == "routing_unavailable"
    assert out.candidates == [] and "try again" in (out.message or "")


async def test_one_mode_set_failing_is_not_fatal() -> None:
    def car_times_out(request: httpx.Request) -> httpx.Response | None:
        if request.method == "POST" and variables(request).get("modes") == [{"mode": "CAR"}]:
            raise httpx.ReadTimeout("slow", request=request)
        return None

    out = await plan(otp=client(car_times_out))
    assert out.status == "ok" and "routing_partial:car" in out.warnings
    modes = by_modes(out)
    assert "bus" in modes and "auto" not in modes and "cab" not in modes


async def test_no_journey_at_all_is_an_error() -> None:
    def empty_plans(request: httpx.Request) -> httpx.Response | None:
        if request.method == "POST" and json.loads(request.content).get("operationName") == "Plan":
            return httpx.Response(200, json={"data": {"plan": {"routingErrors": [], "itineraries": []}}})
        return None

    out = await plan(otp=client(empty_plans))
    assert out.status == "error" and out.error_code == "no_routes" and out.candidates == []


async def test_every_query_timing_out_asks_for_a_retry() -> None:
    def all_slow(request: httpx.Request) -> httpx.Response | None:
        if request.method == "POST":
            raise httpx.ReadTimeout("warming up", request=request)
        return None

    out = await plan(otp=client(all_slow))
    assert out.status == "error" and out.error_code == "routing_unavailable"
    assert "try again" in (out.message or "") and any(w.startswith("routing_partial:") for w in out.warnings)


async def test_graphql_errors_raise_query_error() -> None:
    def gql_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"errors": [{"message": "Validation error"}]})

    c = RoutingClient(BASE, http=httpx.AsyncClient(transport=httpx.MockTransport(gql_error), base_url=BASE))
    with pytest.raises(OTPQueryError):
        await c.plan(ORIGIN, (18.5293, 73.8568), datetime.fromisoformat(DEMO["depart_after"]), modes=["WALK"])
