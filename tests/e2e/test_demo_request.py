"""Acceptance demo (CLAUDE.md), must always pass.

"I have Rs 100, need to reach college by 9 AM, and don't want to walk much"
origin Hinjewadi Phase 1 (18.5913, 73.7389) -> COEP (18.5293, 73.8568), now 2026-11-10T07:40:00+05:30.
Sent as input_type form (O1): budget Rs 100 and arrive_by 09:00 as constraints; "don't want to walk much" is a
soft wish, so it is a high walk weight and not a hard limit (Backend Guide §9 walking limit reconciliation).
Expect: status ok; Metro + auto (~Rs 120) removed as over_budget; Bus PUN:125 + walk (~Rs 35) rank 1; every
number in explanation_text is in the facts list (en, hi, mr); latency < 2 s.

Fixed stub data: the candidate journeys come from tests/fixtures/demo_gtfs (tests/demo_planner.py, a stand-in
for OTP), fares from the fixture-only demo fare table, every model is its stub, no DB / Redis / weather.
The data side is checked separately by tests/e2e/test_demo_data.py.
"""

from __future__ import annotations

import time
from collections.abc import Iterator

import pytest

from app.agents.decision.explain import check_numbers, numbers_in
from app.agents.orchestrator.agent import Orchestrator, OrchestratorDeps, PlanOutcome
from app.agents.orchestrator.state import UserContext
from app.schemas.request import OrchestratorInput
from app.schemas.response import FinalResponse
from tests.demo_planner import EXPECTED, demo_form_request, demo_planner, demo_reference, no_weather
from tests.journey_builders import spy

pytestmark = pytest.mark.usefixtures("demo_fares")


@pytest.fixture
def orchestrator() -> Iterator[Orchestrator]:
    yield Orchestrator(
        OrchestratorDeps(
            route_planner=demo_planner,
            models=spy(),
            reference=demo_reference(),
            use_cache=False,
            weather=no_weather,
            next_bus_otp=False,
        )
    )


async def plan(orch: Orchestrator, language: str = "en", **constraints: object) -> tuple[PlanOutcome, float]:
    req = OrchestratorInput.model_validate(demo_form_request(f"r_demo{language}", language, **constraints))
    t0 = time.perf_counter()
    out = await orch.run(req, UserContext(user_id="u_demo", language=language))
    return out, (time.perf_counter() - t0) * 1000


def modes(outcome: PlanOutcome, journey_id: str) -> set[str]:
    j = next(j for j in outcome.journeys if j.journey_id == journey_id)
    return {leg.mode for leg in j.legs}


async def test_demo_request(orchestrator: Orchestrator) -> None:
    out, wall_ms = await plan(orchestrator)
    r = out.response
    assert r.status == "ok"

    # Bus PUN:125 + walk, about Rs 35, is rank 1
    best = r.recommendations[0]
    assert best.rank == 1
    assert [leg.mode for leg in best.journey.legs] == ["walk", "bus", "walk"]
    assert best.journey.legs[1].route_id == EXPECTED["bus"]["route_id"]
    assert best.journey.legs[1].trip_id == EXPECTED["bus"]["first_trip_id"]
    assert best.metrics.total_cost_inr == EXPECTED["bus"]["fare_inr"]
    assert best.metrics.p_on_time >= 0.7 and not best.metrics.cost_is_estimate

    # Metro + auto, about Rs 120, is removed as over_budget
    removed = {x.journey_id: x.reason for x in r.removed}
    metro_auto = next(j.journey_id for j in out.journeys if modes(out, j.journey_id) >= {"metro", "auto"})
    assert removed[metro_auto] == "over_budget"
    metro_cost = next(f.value for f in out.facts if f.key == "removed.over_budget.cost")
    exp = EXPECTED["metro_auto"]
    assert abs(float(numbers_in(metro_cost)[0]) - exp["total_inr"]) <= exp["total_tolerance_inr"]
    assert "Rs 100" in r.explanation_text and "Bus 125" in r.explanation_text

    # every number in explanation_text is in the facts list
    assert out.facts and check_numbers(r.explanation_text, out.facts) == []

    # next-bus advice and what-if on the bus
    assert r.next_bus_advice is not None
    assert r.next_bus_advice.buses[0].trip_id == EXPECTED["bus"]["first_trip_id"]
    assert r.next_bus_advice.reason_code == "estimate_from_schedule" and "live_bus_missing" in r.warnings
    assert [w.label for w in r.what_if] == ["Leave now", "Leave +20 min", "Peak", "After peak"]
    assert r.latest_safe_departure is not None

    # estimates are labelled; latency under 2 s
    assert {"crowd_is_estimate", "delay_is_estimate", "safety_is_estimate", "fare_is_estimate"} <= set(
        r.warnings
    )
    assert r.latency_ms < 2000 and wall_ms < 2000
    FinalResponse.model_validate(r.model_dump(mode="json"))


@pytest.mark.parametrize("language", ["en", "hi", "mr"])
async def test_demo_explanation_numbers_in_every_language(orchestrator: Orchestrator, language: str) -> None:
    out, _ = await plan(orchestrator, language)
    r = out.response
    assert r.status == "ok" and r.language == language
    assert r.recommendations[0].journey.legs[1].route_id == "PUN:125"
    assert check_numbers(r.explanation_text, out.facts) == []
    for n in ("125", "35", "100"):
        assert n in numbers_in(r.explanation_text)
    if language != "en":
        assert "₹35" in r.explanation_text and "Rs" not in r.explanation_text


async def test_demo_no_result_names_the_failed_constraint(orchestrator: Orchestrator) -> None:
    out, _ = await plan(orchestrator, max_cost_inr=20)
    r = out.response
    assert r.status == "ok"  # still ok: recommendations hold the closest options
    assert r.recommendations and r.recommendations[0].journey.legs[1].route_id == "PUN:125"
    assert {x.reason for x in r.removed} == {"over_budget"} and len(r.removed) == len(out.journeys)
    assert r.explanation_text.startswith(
        "No route fits all your limits. Cheapest route is Rs 35, over your Rs 20"
    )
    assert check_numbers(r.explanation_text, out.facts) == []
