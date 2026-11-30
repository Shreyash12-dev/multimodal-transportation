"""Phase 15: choosing the OTP router per city, one-city trips, Mumbai's rail searches and auto ban, health."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import httpx
import pytest

from app.agents.last_mile import agent as last_mile
from app.agents.route_planner import agent
from app.api import routes_admin
from app.clients.routing_client import OTPUnavailable, RoutingClient
from app.core.config import Settings, get_settings
from app.core.timing import NODE_TIMEOUT_MS
from app.data.reference import StaticReferenceData
from app.schemas.agents import LastMileInput, RoutePlannerInput
from app.schemas.common import Weights
from app.schemas.journey import Journey
from app.utils import cities
from app.utils.i18n import t
from tests.demo_planner import no_weather
from tests.journey_builders import T0, at, pt, spy, walk

PUNE = (18.5913, 73.7389)
COEP = (18.5293, 73.8568)
ANDHERI = (19.1197, 72.8464)
BKC = (19.0671, 72.8657)
CBS = (20.0, 73.7808)
CSMT = (18.9405, 72.8355)
GATEWAY = (18.9220, 72.8346)
URLS = {"pune": "http://pune.test", "mumbai": "http://mumbai.test", "nashik": "http://nashik.test"}


def request_for(origin: tuple[float, float], dest: tuple[float, float], **extra: Any) -> RoutePlannerInput:
    return RoutePlannerInput.model_validate(
        {
            "origin": {"lat": origin[0], "lon": origin[1]},
            "destination": {"lat": dest[0], "lon": dest[1]},
            "depart_after": "2026-11-25T08:00:00+05:30",
            **extra,
        }
    )


class Seen:
    """An OTP double that answers every query empty and remembers (host, operation, modes)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, tuple[str, ...]]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"version": {"version": "2.6.0"}})
        body = json.loads(request.content)
        variables = body.get("variables") or {}
        modes = tuple(m["mode"] if isinstance(m, dict) else m for m in variables.get("modes") or [])
        self.calls.append((request.url.host, body["operationName"], modes))
        data = {"Plan": {"plan": {"itineraries": []}}, "Nearest": {"nearest": {"edges": []}}}
        return httpx.Response(200, json={"data": data.get(body["operationName"], {})})


def client(seen: Seen, city_urls: dict[str, str] | None = None) -> RoutingClient:
    return RoutingClient(
        "http://all.test",
        timeout_ms=2000,
        http=httpx.AsyncClient(transport=httpx.MockTransport(seen)),
        city_urls=city_urls,
    )


# ---------------------------------------------------------------- router per city
@pytest.mark.parametrize(
    ("city", "origin", "dest"),
    [("pune", PUNE, COEP), ("mumbai", ANDHERI, BKC), ("nashik", CBS, (19.9481, 73.8421))],
)
async def test_queries_go_to_the_router_of_the_origin_city(
    city: str, origin: tuple[float, float], dest: tuple[float, float]
) -> None:
    seen = Seen()
    await agent.run(request_for(origin, dest), client=client(seen, URLS), budget_ms=2000)
    assert seen.calls and {host for host, _, _ in seen.calls} == {f"{city}.test"}


async def test_one_router_serves_every_city_by_default() -> None:
    seen = Seen()
    otp = client(seen)
    assert {otp.url_for(c) for c in cities.CITIES} == {"http://all.test"}
    await agent.run(request_for(ANDHERI, BKC), client=otp, budget_ms=2000)
    assert {host for host, _, _ in seen.calls} == {"all.test"}


async def test_departures_use_the_router_of_the_feed() -> None:
    seen = Seen()
    otp = client(seen, URLS)
    await otp.departures("BEST:B_X", "BEST:M01", T0)
    await otp.departures("NASHIK:N_CBS", "NASHIK:201I", T0)
    assert [host for host, _, _ in seen.calls] == ["mumbai.test", "nashik.test"]


def test_router_urls_come_from_the_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(OTP_URL="http://one", OTP_URL_MUMBAI="http://mumbai-only")
    assert settings.otp_city_urls == {"mumbai": "http://mumbai-only"}
    monkeypatch.setattr(get_settings(), "OTP_URL_MUMBAI", "http://mumbai-only/")
    otp = RoutingClient()
    assert otp.url_for("mumbai") == "http://mumbai-only" and otp.url_for("pune") == otp.base_url
    assert RoutingClient("http://explicit").url_for("mumbai") == "http://explicit"


# ---------------------------------------------------------------- one-city trips
@pytest.mark.parametrize(
    ("origin", "dest", "code"),
    [
        (ANDHERI, COEP, "cross_city"),
        (PUNE, CBS, "cross_city"),
        ((28.61, 77.2), COEP, "outside_service_area"),
        (PUNE, (18.9, 73.4), "outside_service_area"),
    ],
)
async def test_trips_stay_inside_one_city(
    origin: tuple[float, float], dest: tuple[float, float], code: str
) -> None:
    seen = Seen()
    out = await agent.run(request_for(origin, dest), client=client(seen), budget_ms=2000)
    assert out.status == "error" and out.error_code == code and out.candidates == []
    assert seen.calls == []  # OTP is not asked
    for lang in ("en", "hi", "mr"):
        assert t(f"error.{code}", lang) != f"error.{code}"


# ---------------------------------------------------------------- Mumbai: trains and metro apart
def test_mumbai_searches_trains_and_metro_separately() -> None:
    modes = ["walk", "bus", "metro", "train", "auto", "cab"]
    assert list(agent.mode_sets(modes)) == ["walk", "bus", "rail", "transit", "car"]
    split = agent.mode_sets(modes, separate_rail=True)
    assert list(split) == ["walk", "bus", "metro", "train", "transit", "car"]
    assert split["train"] == ("RAIL", "WALK") and split["metro"] == ("SUBWAY", "WALK")
    assert agent.rail_groups(["train", "auto"], separate=True) == {"rail": ("RAIL",)}
    assert agent.rail_groups(["bus"], separate=True) == {}


async def test_mumbai_asks_for_the_nearest_station_of_each_kind() -> None:
    seen = Seen()
    await agent.run(request_for(ANDHERI, BKC), client=client(seen), budget_ms=2000)
    nearest = sorted(m for _, op, m in seen.calls if op == "Nearest")
    assert nearest == [("RAIL",), ("RAIL",), ("SUBWAY",), ("SUBWAY",)]
    seen = Seen()
    await agent.run(request_for(PUNE, COEP), client=client(seen), budget_ms=2000)
    assert sorted(m for _, op, m in seen.calls if op == "Nearest") == [("SUBWAY", "RAIL")] * 2


async def test_planner_budget_is_per_city(monkeypatch: pytest.MonkeyPatch) -> None:
    budgets: list[float] = []
    original = agent._Run.__init__

    def spy_init(self: Any, inp: Any, c: Any, budget_ms: int, city: str, hard_ms: int) -> None:
        budgets.append(budget_ms)
        original(self, inp, c, budget_ms, city, hard_ms)

    monkeypatch.setattr(agent._Run, "__init__", spy_init)
    for origin, dest in ((PUNE, COEP), (ANDHERI, BKC), (CBS, (19.9481, 73.8421))):
        await agent.run(request_for(origin, dest), client=client(Seen()))
    assert budgets == [400, 800, 400]
    longest = max(c.planner_budget_ms for c in cities.CITIES.values())
    assert NODE_TIMEOUT_MS["route_planner"] > longest


# ---------------------------------------------------------------- Mumbai: no autos in the island city
def mumbai_journey(a: tuple[float, float], b: tuple[float, float]) -> Journey:
    """Walk to a stop, a bus, then a long walk to the destination."""
    board, alight = pt(a, stop_id="MUM:A"), pt(b, stop_id="MUM:B")
    end = (b[0] - 0.012, b[1])
    legs = [
        walk("l1", pt(a, "Origin"), board, 0, 2, 150),
        {
            "leg_id": "l2",
            "mode": "bus",
            "route_id": "MUM:M07",
            "trip_id": "MUM:M07_0800_01",
            "from": board,
            "to": alight,
            "depart": at(5),
            "arrive": at(20),
            "distance_m": 2500,
            "stop_sequence": 1,
            "stops_total": 5,
        },
        walk("l3", alight, pt(end, "Destination"), 20, 38, 1400),
    ]
    return Journey.model_validate(
        {"journey_id": "j_001", "city": "mumbai", "legs": legs, "transfers": 0, "scheduled_total_min": 38}
    )


@pytest.mark.parametrize(
    ("origin", "alight", "variants"),
    [(CSMT, GATEWAY, 0), (ANDHERI, BKC, 1)],
    ids=["island city: no auto", "suburbs: auto variant"],
)
async def test_no_auto_variant_in_the_island_city(
    origin: tuple[float, float], alight: tuple[float, float], variants: int
) -> None:
    out = await last_mile.run(
        LastMileInput(
            candidates=[mumbai_journey(origin, alight)],
            time=T0,
            preferences=Weights(time=0.2, cost=0.2, safety=0.2, crowd=0.1, walk=0.2, on_time=0.1),
            max_walk_m=500,
        ),
        last_mile.LastMileDeps(
            models=spy(), reference=StaticReferenceData(), weather=no_weather, use_cache=False
        ),
    )
    autos = [j for j in out.journeys if any(leg.mode == "auto" for leg in j.legs)]
    assert len(autos) == variants and len(out.journeys) == 1 + variants


def test_planner_drops_auto_journeys_in_the_island_city() -> None:
    def road(mode: str, a: tuple[float, float], b: tuple[float, float]) -> Journey:
        leg = {
            "leg_id": "l1",
            "mode": mode,
            "from": pt(a, "Origin"),
            "to": pt(b, "Destination"),
            "depart": T0,
            "arrive": T0 + timedelta(minutes=10),
            "distance_m": 2300,
        }
        return Journey.model_validate(
            {
                "journey_id": "j_001",
                "city": "mumbai",
                "legs": [leg],
                "transfers": 0,
                "scheduled_total_min": 10,
            }
        )

    assert not agent.autos_permitted(road("auto", CSMT, GATEWAY))
    assert not agent.autos_permitted(road("auto", BKC, CSMT))  # an auto may not enter either
    assert agent.autos_permitted(road("cab", CSMT, GATEWAY))
    assert agent.autos_permitted(road("auto", ANDHERI, BKC))


# ---------------------------------------------------------------- health per city
@pytest.fixture
def loaded_feeds(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[str]]:
    feeds = {c: ["PMPML", "BEST", "NASHIK"] for c in cities.CITIES}

    async def fake(self: RoutingClient, city: str = "pune", timeout_s: float | None = None) -> list[str]:
        if city not in feeds:
            raise OTPUnavailable("down")
        return feeds[city]

    monkeypatch.setattr(RoutingClient, "feeds", fake)
    return feeds


async def test_otp_health_checks_every_city(loaded_feeds: dict[str, list[str]]) -> None:
    ok = await routes_admin._otp_check(1000)
    assert ok["ok"] is True and set(ok["cities"]) == set(cities.CITIES) and "error" not in ok
    loaded_feeds["mumbai"] = ["PMPML"]  # a graph without Mumbai
    del loaded_feeds["nashik"]  # its router is down
    bad = await routes_admin._otp_check(1000)
    assert bad["ok"] is False and bad["cities"]["pune"]["ok"] is True
    assert "mumbai" in bad["error"] and "BEST not loaded" in bad["error"] and "nashik" in bad["error"]
