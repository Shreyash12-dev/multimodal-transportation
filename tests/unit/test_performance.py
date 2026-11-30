"""Phase 16 latency work: the planner's soft and hard limits and its static answers, the route cache of
re-plans, keep-alive clients, OTP warm-up retries and the streamed answer. No services."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

import httpx
import pytest

from app import main
from app.agents.conversation import translate, tts
from app.agents.orchestrator import agent as orchestrator_module
from app.agents.orchestrator.agent import Orchestrator, OrchestratorDeps, PlanOutcome
from app.agents.route_planner import agent as planner
from app.clients import http_pool, service_health
from app.clients.model_client import ModelClient
from app.clients.routing_client import RoutingClient
from app.core.config import get_settings
from app.core.timing import NODE_TIMEOUT_MS, ROUTE_RESERVE_MS
from app.schemas.agents import RoutePlannerInput, RoutePlannerOutput
from app.schemas.request import OrchestratorInput
from app.schemas.response import FinalResponse
from tests.conftest import load_fixture
from tests.demo_planner import demo_candidates, demo_form_request, demo_planner, demo_reference, no_weather
from tests.journey_builders import offline_http
from tests.otp_replay import load_fixtures, request_key

BASE = "http://otp.test"
DEMO = load_fixture("route_planner_input.json")
ORIGIN = (18.5913, 73.7389)
COEP = (18.5293, 73.8568)
WHEN = datetime.fromisoformat(DEMO["depart_after"])
TRANSIT_SET = ["BUS", "SUBWAY", "RAIL", "WALK"]


def modes_of(request: httpx.Request) -> list[str]:
    if request.method == "GET":
        return []
    return [m["mode"] for m in json.loads(request.content)["variables"].get("modes") or [] if "mode" in m]


def slow_client(delay_s: Callable[[list[str]], float]) -> tuple[RoutingClient, list[list[str]]]:
    """The recorded demo answers, each held back by delay_s(its modes); also the mode lists asked."""
    fixtures = load_fixtures()
    asked: list[list[str]] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        modes = modes_of(request)
        asked.append(modes)
        await asyncio.sleep(delay_s(modes))
        return httpx.Response(200, json=fixtures[request_key(request)])

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url=BASE)
    return RoutingClient(BASE, timeout_ms=5000, http=http), asked


async def run_planner(client: RoutingClient, soft_ms: int, hard_ms: int) -> tuple[RoutePlannerOutput, float]:
    start = time.perf_counter()
    out = await planner.run(
        RoutePlannerInput.model_validate(DEMO), client=client, budget_ms=soft_ms, hard_ms=hard_ms
    )
    return out, time.perf_counter() - start


# ---------------------------------------------------------------- soft and hard limits
def test_essential_searches() -> None:
    assert planner.essential(planner.mode_sets(["bus", "metro", "train", "auto", "cab"])) == {
        "transit",
        "car",
    }
    assert planner.essential(planner.mode_sets(["bus"])) == {"bus"}
    assert planner.essential(planner.mode_sets(["auto"])) == {"walk", "car"}


async def test_a_slow_side_search_is_dropped_at_the_soft_limit() -> None:
    client, _ = slow_client(lambda modes: 2.0 if modes == ["BUS", "WALK"] else 0.0)
    out, seconds = await run_planner(client, soft_ms=200, hard_ms=1500)
    assert out.status == "ok" and "routing_partial:bus" in out.warnings
    assert seconds < 1.0  # the side search was not waited for past the soft limit


async def test_the_essential_search_is_waited_for_past_the_soft_limit() -> None:
    client, _ = slow_client(lambda modes: 0.35 if modes == TRANSIT_SET else 0.0)
    out, seconds = await run_planner(client, soft_ms=150, hard_ms=2000)
    assert out.status == "ok" and "routing_partial:transit" not in out.warnings
    assert any(leg.mode == "bus" for j in out.candidates for leg in j.legs)
    assert 0.3 <= seconds < 1.5


async def test_a_query_may_take_longer_than_the_client_default() -> None:
    """The hard limit of one query must not be cut by the HTTP client's own timeout (OTP_TIMEOUT_MS)."""
    seen: list[dict[str, float]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.extensions["timeout"])
        return httpx.Response(200, json={"data": {"plan": {"routingErrors": [], "itineraries": []}}})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url=BASE, timeout=0.4)
    client = RoutingClient(BASE, timeout_ms=400, http=http)
    await client.plan(ORIGIN, COEP, WHEN, modes=["BUS", "WALK"], timeout_s=1.2)
    await client.plan(ORIGIN, COEP, WHEN, modes=["BUS", "WALK"])
    assert [t["read"] for t in seen] == [1.2, 0.4] and seen[0]["connect"] == 1.0


async def test_nothing_is_waited_for_past_the_hard_limit() -> None:
    client, _ = slow_client(lambda _modes: 3.0)
    out, seconds = await run_planner(client, soft_ms=100, hard_ms=300)
    assert out.status == "error" and out.error_code == "routing_unavailable"
    assert seconds < 1.5 and "routing_partial:transit" in out.warnings


def test_the_orchestrator_leaves_room_for_the_planner_hard_limit() -> None:
    hard = get_settings().OTP_HARD_TIMEOUT_MS
    assert NODE_TIMEOUT_MS["route_planner"] > hard and hard + ROUTE_RESERVE_MS < 1800


async def test_walking_is_not_searched_beyond_the_walking_cap() -> None:
    client, asked = slow_client(lambda _modes: 0.0)
    await run_planner(client, soft_ms=5000, hard_ms=5000)  # the demo pair is about 14 km apart
    assert ["WALK"] not in asked and TRANSIT_SET in asked
    assert "walk" in planner.mode_sets(["bus"])  # the set exists; the run drops it for a long trip


# ---------------------------------------------------------------- answers that do not depend on the time
def counting_client() -> tuple[RoutingClient, list[str]]:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body["operationName"])
        data: dict[str, Any] = (
            {"plan": {"routingErrors": [], "itineraries": [{"legs": []}]}}
            if body["operationName"] == "Plan"
            else {"nearest": {"edges": [{"node": {"distance": 10, "place": {"gtfsId": "X:1"}}}]}}
        )
        return httpx.Response(200, json={"data": data})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url=BASE)
    return RoutingClient(BASE, http=http), calls


async def test_car_paths_and_nearest_stations_are_asked_once() -> None:
    client, calls = counting_client()
    for when in (WHEN, WHEN.replace(hour=18)):
        await client.plan(ORIGIN, COEP, when, modes=["CAR"])
        await client.nearest_stations(*ORIGIN)
    assert calls == ["Plan", "Nearest"]
    await client.plan(COEP, ORIGIN, WHEN, modes=["CAR"])  # the other way is another path
    await client.plan(ORIGIN, COEP, WHEN, modes=["CAR"], arrive_by=True)
    await client.plan(ORIGIN, COEP, WHEN, modes=["BUS", "WALK"])  # timetables: never kept
    await client.plan(ORIGIN, COEP, WHEN, modes=["BUS", "WALK"])
    assert calls == ["Plan", "Nearest", "Plan", "Plan", "Plan", "Plan"]


# ---------------------------------------------------------------- re-plans
class DictCache:
    def __init__(self) -> None:
        self.store: dict[str, Any] = {}

    async def get_json(self, key: str) -> Any:
        return self.store.get(key)

    async def set_json(self, key: str, value: Any, ttl_s: int) -> bool:
        self.store[key] = json.loads(json.dumps(value))
        return True


def planned(warnings: list[str] | None = None) -> RoutePlannerOutput:
    return RoutePlannerOutput(
        candidates=demo_candidates(), engine="otp", engine_version="otp-2.6.0", warnings=warnings or []
    )


async def test_a_replan_reuses_a_complete_route_search(monkeypatch: pytest.MonkeyPatch) -> None:
    runs: list[int | None] = []
    answers = [planned(["routing_partial:bus"]), planned()]

    async def fake_run(inp: RoutePlannerInput, **kw: Any) -> RoutePlannerOutput:
        runs.append(kw.get("hard_ms"))
        return answers[min(len(runs), 2) - 1]

    monkeypatch.setattr(orchestrator_module.route_planner, "run", fake_run)
    orch = Orchestrator(OrchestratorDeps(cache=DictCache()))  # type: ignore[arg-type]
    inp = RoutePlannerInput.model_validate(DEMO)
    first = await orch.plan_routes(inp, remaining_ms=1790)  # partial: not kept
    second = await orch.plan_routes(inp, remaining_ms=1000)
    third = await orch.plan_routes(inp, remaining_ms=1790)
    assert first.warnings and len(runs) == 2 and third == second
    assert runs == [get_settings().OTP_HARD_TIMEOUT_MS, 1000 - ROUTE_RESERVE_MS]
    other = inp.model_copy(update={"modes_allowed": ["bus"]})
    await orch.plan_routes(other, remaining_ms=1790)  # other modes: a new search
    assert len(runs) == 3


async def test_an_injected_routing_client_is_never_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    runs = 0

    async def fake_run(inp: RoutePlannerInput, **kw: Any) -> RoutePlannerOutput:
        nonlocal runs
        runs += 1
        return planned()

    monkeypatch.setattr(orchestrator_module.route_planner, "run", fake_run)
    client, _ = counting_client()
    orch = Orchestrator(OrchestratorDeps(cache=DictCache(), routing=client))  # type: ignore[arg-type]
    for _ in range(2):
        await orch.plan_routes(RoutePlannerInput.model_validate(DEMO), remaining_ms=1790)
    assert runs == 2


# ---------------------------------------------------------------- keep-alive and warm-up
async def test_shared_clients_are_reused_and_closed() -> None:
    a = http_pool.shared_client("weather")
    assert http_pool.shared_client("weather") is a and http_pool.shared_client("traffic") is not a
    await http_pool.close_shared_clients()
    assert a.is_closed and http_pool.shared_client("weather") is not a
    await http_pool.close_shared_clients()


async def test_otp_warm_up_is_retried_until_it_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    results = [False, False, True]

    class Warm:
        calls = 0

        async def warm_up(self) -> bool:
            self.calls += 1
            return results.pop(0)

    warm = Warm()
    monkeypatch.setattr(main, "get_routing_client", lambda: warm)
    monkeypatch.setattr(main, "OTP_WARMUP_PAUSE_S", 0)
    assert await main.warm_up_otp() is True and warm.calls == 3
    monkeypatch.setattr(main, "OTP_WARMUP_ATTEMPTS", 2)
    results[:] = [False, False]
    assert await main.warm_up_otp() is False and warm.calls == 5


# ---------------------------------------------------------------- the language service probe
async def test_voice_probes_do_not_pile_up(monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing service takes seconds to look up: one probe at a time, whoever asks."""
    calls = 0

    async def slow_ok(url: str, timeout_ms: int | None = None) -> bool:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.1)
        return False

    service_health.reset_cache()
    monkeypatch.setattr(service_health, "http_ok", slow_ok)
    impatient = [
        service_health.timed(lambda: service_health.lang_service_up(use_cache=False), 10) for _ in range(20)
    ]
    answers = await asyncio.gather(*impatient)
    assert calls == 1 and not any(a["ok"] for a in answers)
    assert await service_health.lang_service_up(use_cache=False) is False and calls == 1  # still in flight
    assert await service_health.lang_service_up() is False and calls == 1  # then cached
    service_health.reset_cache()


async def test_voice_not_deployed_is_never_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    async def never(url: str, timeout_ms: int | None = None) -> bool:
        raise AssertionError(url)

    service_health.reset_cache()
    monkeypatch.setattr(service_health, "http_ok", never)
    monkeypatch.setattr(get_settings(), "ASR_URL", "")
    assert await service_health.lang_service_up() is False
    assert await service_health.lang_service_up(use_cache=False) is False
    assert await tts.speak("hello", "en", "u_novoice") is None
    assert await translate.to_english("नमस्ते", "hi") is None


# ---------------------------------------------------------------- the streamed answer
def demo_orchestrator() -> Orchestrator:
    return Orchestrator(
        OrchestratorDeps(
            route_planner=demo_planner,
            models=ModelClient(call_logger=None, http=offline_http()),
            reference=demo_reference(),
            use_cache=False,
            weather=no_weather,
            next_bus_otp=False,
        )
    )


@pytest.mark.usefixtures("demo_fares")
async def test_stream_gives_the_ranked_list_first_then_the_same_answer_as_run() -> None:
    request = OrchestratorInput.model_validate(demo_form_request())
    items = [item async for item in demo_orchestrator().stream(request)]
    assert len(items) == 2
    ranked, outcome = items
    assert isinstance(ranked, FinalResponse) and isinstance(outcome, PlanOutcome)
    plain = (await demo_orchestrator().run(request)).response
    assert ranked.status == "ok" and ranked.explanation_text == "" and ranked.audio_url is None
    final = outcome.response
    assert final.explanation_text == plain.explanation_text != ""
    drop = {"latency_ms", "explanation_text", "audio_url", "warnings"}
    assert ranked.model_dump(exclude=drop) == final.model_dump(exclude=drop)
    assert final.model_dump(exclude={"latency_ms"}) == plain.model_dump(exclude={"latency_ms"})
    leg = ranked.recommendations[0].journey.legs[1]
    assert leg.route_short_name == "125" and leg.from_.lat is not None  # display fields are already there


async def test_stream_of_a_clarification_is_one_answer() -> None:
    request = OrchestratorInput.model_validate(
        {
            "request_id": "r_streamq",
            "input_type": "text",
            "text": "take me somewhere",
            "language_hint": "en",
            "now": "2026-11-10T07:40:00+05:30",
        }
    )
    items = [item async for item in demo_orchestrator().stream(request)]
    assert len(items) == 1 and isinstance(items[0], PlanOutcome) and items[0].response.status == "clarify"


async def test_planner_input_default_is_the_demo_planner() -> None:
    out = await demo_orchestrator().plan_routes(RoutePlannerInput.model_validate(DEMO), remaining_ms=100)
    assert out.engine == "demo-fixture"  # an injected planner ignores the time limits
