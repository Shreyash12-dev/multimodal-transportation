"""Orchestrator (Agent 1) running the agent chain 2-7 with stub models.

- Route planner on the recorded OTP responses of the demo pair (tests/fixtures/otp, real Pune graph and the
  real D4 fares: bus Rs 40, Metro + auto about Rs 236), so this needs no OTP, Postgres or Redis.
- Graph behaviour on the fixed demo candidates: the parallel fork, clarification + partial merge, OTP down,
  node fallbacks with warnings and timings, the global deadline.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from app.agents.orchestrator.agent import Orchestrator, OrchestratorDeps
from app.agents.orchestrator.state import UserContext
from app.agents.scoring import agent as scoring
from app.clients.routing_client import RoutingClient
from app.schemas.agents import RoutePlannerInput, RoutePlannerOutput
from app.schemas.common import Weights
from app.schemas.request import OrchestratorInput
from app.schemas.response import FinalResponse
from tests.demo_planner import demo_form_request, demo_planner, demo_reference, no_weather
from tests.journey_builders import spy
from tests.otp_replay import ReplayTransport

BASE = "http://otp.test"


def replay_client() -> RoutingClient:
    return RoutingClient(
        BASE, timeout_ms=5000, http=httpx.AsyncClient(transport=ReplayTransport(), base_url=BASE)
    )


def form(**kw: Any) -> OrchestratorInput:
    return OrchestratorInput.model_validate(demo_form_request(**kw))


class MemoryCache:
    """Cache double for partial:{request_id} (the orchestrator only needs get/set partial here)."""

    def __init__(self) -> None:
        self.partials: dict[str, Any] = {}

    async def get_partial(self, request_id: str) -> Any:
        return self.partials.get(request_id)

    async def set_partial(self, request_id: str, value: Any) -> bool:
        self.partials[request_id] = value
        return True

    async def get_many(self, keys: list[str]) -> list[Any]:
        return [None] * len(keys)

    async def set_many(self, values: dict[str, Any], ttl_s: int) -> bool:
        return True

    async def get_json(self, key: str) -> Any:
        return None

    async def set_json(self, key: str, value: Any, ttl_s: int) -> bool:
        return True


@pytest.fixture
def demo_deps(demo_fares: None) -> Iterator[OrchestratorDeps]:
    yield OrchestratorDeps(
        route_planner=demo_planner,
        models=spy(),
        reference=demo_reference(),
        use_cache=False,
        weather=no_weather,
        next_bus_otp=False,
    )


# ---------------------------------------------------------------- recorded OTP, real fares
async def test_chain_on_recorded_otp() -> None:
    models = spy()
    orch = Orchestrator(
        OrchestratorDeps(
            routing=replay_client(),
            models=models,
            reference=demo_reference(),
            use_cache=False,
            weather=no_weather,
        )
    )
    out = await orch.run(form(), UserContext(user_id="u_test"))
    r = out.response
    assert r.status == "ok", r
    assert r.recommendations, r.explanation_text
    ids = {j.journey_id for j in out.journeys}
    for rec in r.recommendations:
        assert rec.journey.journey_id in ids and rec.metrics.total_cost_inr <= 100
        assert rec.model_versions and "fare" in rec.model_versions
    removed = {x.journey_id: x.reason for x in r.removed}
    by_id = {j.journey_id: j for j in out.journeys}
    road_only = [jid for jid, j in by_id.items() if {leg.mode for leg in j.legs} <= {"auto", "cab"}]
    assert road_only and all(removed.get(jid) == "over_budget" for jid in road_only)
    top = by_id[r.recommendations[0].journey.journey_id]
    assert any(leg.route_id == "PUN:125" for leg in top.legs)
    assert r.explanation_text.startswith("Best: ")
    # every stage ran, the transit fork included, and one batch per model per stage
    assert {
        "route_planner",
        "last_mile",
        "transit_scoring",
        "finish_scoring",
        "next_bus_whatif",
        "decision",
    } <= set(out.timings)
    assert models.count("fare") >= 2 and models.count("rank") == (1 if len(r.recommendations) > 1 else 0)
    FinalResponse.model_validate(r.model_dump(mode="json"))  # contract round trip


async def test_otp_down_is_the_only_fatal_case() -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client = RoutingClient(
        BASE, timeout_ms=500, http=httpx.AsyncClient(transport=httpx.MockTransport(down), base_url=BASE)
    )
    orch = Orchestrator(OrchestratorDeps(routing=client, models=spy(), use_cache=False, weather=no_weather))
    r = (await orch.run(form())).response
    assert r.status == "error" and r.recommendations == []
    assert "try again" in r.explanation_text and "routing_unavailable" in r.warnings


# ---------------------------------------------------------------- fixed demo candidates
async def test_fork_prefetch_avoids_resending_transit_items(demo_deps: OrchestratorDeps) -> None:
    out = await Orchestrator(demo_deps).run(form())
    assert out.response.status == "ok"
    models = demo_deps.models
    assert isinstance(models, type(spy()))
    # transit_scoring sent the planner's crowd/delay items first; finish_scoring found them all prefetched
    # (the demo journeys do not change in the last mile) and sent only lastmile, fare, eta and safety.
    # Next-bus and what-if add one crowd and one delay batch each.
    calls = [m for m, _ in models.calls]
    assert calls[:2] == ["crowd", "delay"]
    assert set(calls[2:7]) == {"lastmile", "fare", "eta", "safety"}
    assert calls.count("crowd") == 3 and calls.count("delay") == 3
    assert calls.count("rank") == 0  # one journey left after the filter


async def test_text_input_clarifies_and_form_answer_merges(demo_deps: OrchestratorDeps) -> None:
    cache = MemoryCache()
    demo_deps.use_cache, demo_deps.cache = True, cache  # type: ignore[assignment]
    orch = Orchestrator(demo_deps)
    text = OrchestratorInput.model_validate(
        {
            "request_id": "r_clar1",
            "input_type": "text",
            "text": "मला जायचे आहे",  # no place: even the rule-based fallback has to ask
            "language_hint": "mr",
            "user_location": {"lat": 18.5913, "lon": 73.7389},
            "now": "2026-11-12T07:40:00+05:30",
        }
    )
    first = (await orch.run(text, UserContext(user_id="u_1", language="mr"))).response
    assert first.status == "clarify" and first.language == "mr"
    assert first.clarification_question and "llm_parse_failed" in first.warnings
    assert cache.partials["r_clar1"]["origin"]["lat"] == 18.5913  # partial parse kept for the answer

    # the answer reuses the request_id; the form leaves arrive_by open, the partial cannot add one
    req = demo_form_request("r_clar1", "mr")
    req["form"]["constraints"].pop("arrive_by")
    second = (await orch.run(OrchestratorInput.model_validate(req), UserContext(user_id="u_1"))).response
    assert second.status == "ok" and second.language == "mr"
    assert second.recommendations[0].journey.journey_id == "j_001"


async def test_partial_constraints_fill_the_answer(demo_deps: OrchestratorDeps) -> None:
    cache = MemoryCache()
    demo_deps.use_cache, demo_deps.cache = True, cache  # type: ignore[assignment]
    cache.partials["r_part1"] = {
        "request_id": "r_part1",
        "language": "en",
        "origin": None,
        "destination": {"name": "COEP", "lat": 18.5293, "lon": 73.8568},
        "depart_after": "2026-11-12T07:40:00+05:30",
        "constraints": {"max_cost_inr": 20},
        "weights": {"time": 0.2, "cost": 0.2, "safety": 0.2, "crowd": 0.2, "walk": 0.1, "on_time": 0.1},
        "needs_clarification": True,
        "clarification_question": "From where?",
        "confidence": 0.5,
    }
    req = demo_form_request("r_part1")
    req["form"]["constraints"] = {}
    out = await Orchestrator(demo_deps).run(OrchestratorInput.model_validate(req))
    assert out.parsed is not None and out.parsed.constraints.max_cost_inr == 20  # from the partial
    assert out.parsed.weights.walk == 0.2  # the sliders, never the partial's weights
    r = out.response
    assert r.status == "ok" and r.recommendations and {x.reason for x in r.removed} == {"over_budget"}
    assert r.explanation_text.startswith("No route fits all your limits. Cheapest route is Rs 35")


async def test_weights_defaults_saved_and_night(demo_deps: OrchestratorDeps) -> None:
    orch = Orchestrator(demo_deps)
    req = demo_form_request()
    req["ui_overrides"] = {"weights": None, "night_mode": None}
    saved = Weights(time=0.5, cost=0.1, safety=0.1, crowd=0.1, walk=0.1, on_time=0.1)
    out = await orch.run(OrchestratorInput.model_validate(req), UserContext(weights=saved))
    assert out.parsed is not None and out.parsed.weights == saved
    req["ui_overrides"] = {"weights": None, "night_mode": True}
    out = await orch.run(OrchestratorInput.model_validate(req), UserContext(weights=saved))
    assert out.parsed is not None and out.parsed.weights.safety == 0.4  # night profile
    assert out.parsed.constraints.min_p_on_time == 0.7  # app config, because arrive_by exists


async def test_scoring_failure_falls_back_to_local_stubs(
    demo_deps: OrchestratorDeps, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_run = scoring.run
    calls = {"n": 0}

    async def flaky(inp: Any, deps: Any = None) -> Any:
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("scoring exploded")
        return await real_run(inp, deps)

    monkeypatch.setattr(scoring, "run", flaky)
    out = await Orchestrator(demo_deps).run(form())
    r = out.response
    assert r.status == "ok" and r.recommendations[0].journey.journey_id == "j_001"
    assert "scoring_fallback" in r.warnings and "finish_scoring" in out.timings


async def test_slow_last_mile_times_out_and_journeys_continue(
    demo_deps: OrchestratorDeps, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.agents.last_mile import agent as last_mile

    async def slow(*a: Any, **k: Any) -> Any:
        await asyncio.sleep(5)

    monkeypatch.setattr(last_mile, "run", slow)
    out = await Orchestrator(demo_deps).run(form())
    assert out.response.status == "ok" and "lastmile_unavailable" in out.response.warnings
    assert out.timings["last_mile"] < 1000


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def slow_planner(clock: Clock, seconds: float) -> Any:
    async def plan(inp: RoutePlannerInput) -> RoutePlannerOutput:
        out = await demo_planner(inp)
        clock.t += seconds  # the planner used this much of the 1.8 s budget
        return out

    return plan


async def test_deadline_nearly_spent_skips_what_if(demo_deps: OrchestratorDeps) -> None:
    clock = Clock()
    demo_deps.route_planner = slow_planner(clock, 1.5)  # 300 ms left: below WHATIF_MIN_REMAINING_MS
    out = await Orchestrator(demo_deps).run(form(), clock=clock)
    r = out.response
    assert r.status == "ok" and r.recommendations[0].journey.journey_id == "j_001"
    assert r.what_if == [] and r.latest_safe_departure is None
    assert r.next_bus_advice is not None  # the next-bus part still ran


async def test_deadline_passed_uses_every_fallback_and_still_answers(demo_deps: OrchestratorDeps) -> None:
    clock = Clock()
    demo_deps.route_planner = slow_planner(clock, 2.0)
    out = await Orchestrator(demo_deps).run(form(), clock=clock)
    r = out.response
    assert r.status == "ok" and r.recommendations[0].journey.journey_id == "j_001"
    assert {"lastmile_unavailable", "scoring_fallback", "next_bus_unavailable", "decision_fallback"} <= set(
        r.warnings
    )
    assert r.removed and r.explanation_text.startswith("Best: Bus 125")


async def test_planner_exception_is_an_error_response(demo_deps: OrchestratorDeps) -> None:
    async def broken(inp: RoutePlannerInput) -> RoutePlannerOutput:
        raise RuntimeError("planner bug")

    demo_deps.route_planner = broken
    r = (await Orchestrator(demo_deps).run(form())).response
    assert r.status == "error" and "routing_unavailable" in r.warnings


async def test_no_routes_message(demo_deps: OrchestratorDeps) -> None:
    async def empty(inp: RoutePlannerInput) -> RoutePlannerOutput:
        return RoutePlannerOutput(
            candidates=[],
            engine="otp",
            engine_version="x",
            status="error",
            error_code="no_routes",
            message="none",
        )

    demo_deps.route_planner = empty
    r = (await Orchestrator(demo_deps).run(form(language="hi"))).response
    assert r.status == "error" and r.language == "hi" and "no_routes" in r.warnings
    assert r.explanation_text.startswith("इस यात्रा")
