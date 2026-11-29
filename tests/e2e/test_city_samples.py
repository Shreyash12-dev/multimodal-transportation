"""Phase 15: sample trips in Mumbai and Nashik give candidates with full metrics.

The route planner replays the responses recorded on the real three-city graph (tests/fixtures/otp_<city>,
trips in tests/fixtures/city_samples.json); fares come from the committed D4 table; every model is its
stub; no DB, Redis, weather or traffic. So this checks the chain on real network data, with estimates
where data is thin.
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.agents.last_mile import agent as last_mile
from app.agents.orchestrator.agent import Orchestrator, OrchestratorDeps
from app.agents.orchestrator.state import UserContext
from app.agents.route_planner import agent as route_planner
from app.agents.scoring import agent as scoring
from app.clients.routing_client import RoutingClient
from app.data.reference import StaticReferenceData
from app.schemas.agents import LastMileInput, RoutePlannerInput, ScoringInput
from app.schemas.common import Weights
from app.schemas.journey import Journey
from app.schemas.request import Constraints, OrchestratorInput
from app.schemas.response import FinalResponse
from app.schemas.scoring import ScoredJourney
from app.utils import cities
from app.utils.geo import city_containing
from tests.conftest import FIXTURES, load_fixture
from tests.demo_planner import no_weather
from tests.journey_builders import spy
from tests.otp_replay import ReplayTransport

SAMPLES: dict[str, Any] = load_fixture("city_samples.json")
BASE = "http://otp.test"
WEIGHTS = Weights(time=0.25, cost=0.2, safety=0.2, crowd=0.15, walk=0.1, on_time=0.1)
TRANSIT = {"bus", "metro", "train"}


def replay(city: str) -> RoutingClient:
    transport = ReplayTransport(FIXTURES / f"otp_{city}")
    return RoutingClient(BASE, timeout_ms=5000, http=httpx.AsyncClient(transport=transport, base_url=BASE))


def planner_input(city: str, name: str = "sample") -> RoutePlannerInput:
    trip = SAMPLES[city][name]
    return RoutePlannerInput.model_validate(
        {
            "origin": {k: trip["origin"][k] for k in ("lat", "lon")},
            "destination": {k: trip["destination"][k] for k in ("lat", "lon")},
            "depart_after": trip["depart_after"],
            "arrive_by": trip["arrive_by"],
        }
    )


async def scored(city: str) -> tuple[list[Journey], list[ScoredJourney], set[str]]:
    """Agents 3, 4 and 5 on the sample trip: (candidates, their scores, warnings)."""
    inp = planner_input(city)
    planned = await route_planner.run(inp, client=replay(city), budget_ms=5000)
    assert planned.status == "ok" and planned.warnings == [], planned
    reference, models = StaticReferenceData(), spy()
    miles = await last_mile.run(
        LastMileInput(candidates=planned.candidates, time=inp.depart_after, preferences=WEIGHTS),
        last_mile.LastMileDeps(models=models, reference=reference, weather=no_weather, use_cache=False),
    )
    out = await scoring.run(
        ScoringInput(
            journeys=miles.journeys,
            constraints=Constraints(arrive_by=inp.arrive_by),
            now=inp.depart_after,
        ),
        scoring.ScoringDeps(models=models, reference=reference, weather=no_weather, use_cache=False),
    )
    return miles.journeys, out.scored, set(miles.warnings) | set(out.warnings)


@pytest.mark.parametrize(
    ("city", "expected_modes"),
    [("mumbai", {"train", "metro", "bus", "auto", "cab"}), ("nashik", {"bus", "auto", "cab"})],
)
async def test_every_candidate_has_full_metrics(city: str, expected_modes: set[str]) -> None:
    journeys, results, warnings = await scored(city)
    assert expected_modes <= {leg.mode for j in journeys for leg in j.legs}
    assert len(results) == len(journeys) >= 3
    by_id = {s.journey_id: s for s in results}
    prefix = cities.CITIES[city].prefix + ":"
    for journey in journeys:
        assert journey.city == city
        assert all(i.startswith(prefix) for leg in journey.legs for i in leg.prefixed_ids())
        assert all(city_containing(p.lat, p.lon) == city for p in journey.polyline or [])
        result = by_id[journey.journey_id]
        m = result.metrics
        assert 0 < m.time_min_p50 <= m.time_min_p90
        assert 0 <= m.p_on_time <= 1 and 0 <= m.safety_score <= 1 and 0 <= m.crowd_score <= 1
        assert m.crowd_level in ("Low", "Medium", "High") and 0 <= m.seat_chance <= 1
        paid = [leg for leg in journey.legs if leg.mode != "walk"]
        assert (m.total_cost_inr > 0) is bool(paid), journey.journey_id
        needed = {"safety"} | ({"fare"} if paid else set())
        needed |= {"delay", "crowd"} if {leg.mode for leg in paid} & TRANSIT else set()
        assert needed <= set(result.model_versions), (journey.journey_id, result.model_versions)
    assert {"crowd_is_estimate", "delay_is_estimate", "safety_is_estimate", "fare_is_estimate"} <= warnings


async def test_mumbai_shows_train_metro_and_bus_options_with_crowding() -> None:
    journeys, results, _ = await scored("mumbai")
    options = {frozenset(leg.mode for leg in j.legs) & TRANSIT for j in journeys}
    for mode in TRANSIT:
        assert any(mode in o for o in options), mode
    by_id = {s.journey_id: s for s in results}
    trains = [j for j in journeys if any(leg.mode == "train" for leg in j.legs)]
    # peak-hour locals: crowded, and their provisional fares are labelled
    assert all(by_id[j.journey_id].metrics.crowd_level == "High" for j in trains)
    assert all(by_id[j.journey_id].metrics.cost_is_estimate for j in trains)


async def test_nashik_bus_fares_are_labelled_estimates() -> None:
    journeys, results, _ = await scored("nashik")
    by_id = {s.journey_id: s for s in results}
    buses = [j for j in journeys if any(leg.mode == "bus" for leg in j.legs)]
    assert buses and all(by_id[j.journey_id].metrics.cost_is_estimate for j in buses)
    routes = {leg.route_id for j in buses for leg in j.legs if leg.mode == "bus"}
    assert routes & {"NSK:201I", "NSK:203I"}


async def test_no_auto_in_south_mumbai() -> None:
    out = await route_planner.run(
        planner_input("mumbai", "island_city"), client=replay("mumbai"), budget_ms=5000
    )
    modes = {leg.mode for j in out.candidates for leg in j.legs}
    assert out.status == "ok" and "cab" in modes and "auto" not in modes


def form_request(city: str, language: str) -> OrchestratorInput:
    trip = SAMPLES[city]["sample"]
    return OrchestratorInput.model_validate(
        {
            "request_id": f"r_{city}{language}",
            "input_type": "form",
            "language_hint": language,
            "user_location": {k: trip["origin"][k] for k in ("lat", "lon")},
            "now": trip["depart_after"],
            "form": {
                "origin": trip["origin"],
                "destination": trip["destination"],
                "depart_after": trip["depart_after"],
                "constraints": {"arrive_by": trip["arrive_by"]},
            },
        }
    )


@pytest.mark.parametrize("language", ["en", "hi", "mr"])
@pytest.mark.parametrize("city", ["mumbai", "nashik"])
async def test_sample_plan_end_to_end(city: str, language: str) -> None:
    orchestrator = Orchestrator(
        OrchestratorDeps(
            routing=replay(city),
            models=spy(),
            reference=StaticReferenceData(),
            use_cache=False,
            weather=no_weather,
            next_bus_otp=False,
        )
    )
    out = await orchestrator.run(
        form_request(city, language), UserContext(user_id="u_test", language=language)
    )
    r = out.response
    assert r.status == "ok" and r.language == language and r.recommendations, r
    assert r.explanation_text and "crowd_is_estimate" in r.warnings
    for rec in r.recommendations:
        assert rec.journey.city == city and rec.metrics.total_cost_inr >= 0 and rec.model_versions
    FinalResponse.model_validate(r.model_dump(mode="json"))
