"""Orchestrator agent (Agent 1). Doc 2 §5 Agent 1, Backend Guide §8-9.

Orchestrator(deps).run(OrchestratorInput, UserContext) -> PlanOutcome {response: FinalResponse, parsed,
journeys, facts, timings}. stream() runs the same graph and also hands out the ranked list as soon as it
exists, before the explanation is worded (POST /v1/plan/stream). The graph is in graph.py, the state in
state.py, the form path and clarification merge in parse.py. A complete answer of the default route planner
is kept in Redis for 2 minutes (routes:{hash}), so a re-plan of the same trip (new priorities, language or
budget) does not search the routes again. Dependencies (route planner, model client, reference data, cache,
weather, traffic) are injectable so the acceptance demo and the tests run on fixed data; by default they are
the process-wide clients. Single entry point for other code: run(input) -> FinalResponse.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from app.agents.conversation import tts
from app.agents.conversation.agent import ConversationDeps, GeocodeFn
from app.agents.conversation.asr import Transcript
from app.agents.conversation.geocode import PlaceSearch
from app.agents.last_mile.agent import LastMileDeps
from app.agents.next_bus_whatif.agent import NextBusDeps
from app.agents.orchestrator.graph import build_graph, build_response
from app.agents.orchestrator.state import PlanState, UserContext
from app.agents.route_planner import agent as route_planner
from app.agents.scoring.agent import ScoringDeps
from app.clients import geocoder
from app.clients.llm_client import LLM, get_llm_client
from app.clients.model_client import ModelClient
from app.clients.routing_client import RoutingClient, get_routing_client
from app.core.config import get_settings
from app.core.timing import GLOBAL_DEADLINE_MS, ROUTE_RESERVE_MS, Deadline
from app.data.cache import TTL, Cache, get_cache, routes_key
from app.data.reference import ReferenceData, get_reference_data
from app.schemas.agents import ExplanationFact, RoutePlannerInput, RoutePlannerOutput
from app.schemas.journey import Journey
from app.schemas.request import OrchestratorInput, ParsedRequest
from app.schemas.response import FinalResponse

PlannerFn = Callable[[RoutePlannerInput], Awaitable[RoutePlannerOutput]]
GEOCODE_TIMEOUT_S = 0.4  # inside the conversation budget; the geocoder is the last resort


@dataclass
class OrchestratorDeps:
    route_planner: PlannerFn | None = None  # default: Agent 3 on OTP (routing client)
    routing: RoutingClient | None = None
    models: ModelClient | None = None
    reference: ReferenceData | None = None
    cache: Cache | None = None
    use_cache: bool = True  # False: no Redis (partials, crowd/safety cache, live delays)
    weather: Any = None
    traffic: Any = None
    next_bus_otp: bool = True  # Agent 6 may query OTP departures when fewer than 3 are known
    budget_ms: int = GLOBAL_DEADLINE_MS
    # Agent 2 and the explanation (Phase 9); None = the process-wide clients / language service
    llm: LLM | None = None
    places: PlaceSearch | None = None  # gazetteer search (default: Postgres, memory fallback)
    geocode: GeocodeFn | None = None  # default: the Nominatim-compatible geocoder (needs the cache)
    transcribe: Callable[..., Awaitable[Transcript | None]] | None = None
    translate: Callable[..., Awaitable[str | None]] | None = None
    speak: Callable[[str, str, str], Awaitable[str | None]] | None = None  # (text, language, user_id)


@dataclass
class PlanOutcome:
    response: FinalResponse
    parsed: ParsedRequest | None
    journeys: list[Journey] = field(default_factory=list)
    facts: list[ExplanationFact] = field(default_factory=list)
    timings: dict[str, int] = field(default_factory=dict)


class Orchestrator:
    def __init__(self, deps: OrchestratorDeps | None = None) -> None:
        self.deps = deps or OrchestratorDeps()
        self.graph = build_graph(self)

    # ------------------------------------------------------------ resolved dependencies
    def cache(self) -> Cache | None:
        if not self.deps.use_cache:
            return None
        return self.deps.cache if self.deps.cache is not None else get_cache()

    def reference(self) -> ReferenceData:
        return self.deps.reference or get_reference_data()

    def llm(self) -> LLM:
        return self.deps.llm or get_llm_client()

    def conversation_deps(self) -> ConversationDeps:
        d = self.deps
        geocode_fn = d.geocode
        cache = self.cache()
        if geocode_fn is None and cache is not None:

            async def geocode_fn(query: str, lang: str) -> list[dict[str, Any]] | None:
                return await asyncio.wait_for(
                    geocoder.search(query, lang=lang, cache=cache), GEOCODE_TIMEOUT_S
                )

        return ConversationDeps(
            llm=self.llm(),
            places=d.places,
            geocode=geocode_fn,
            transcribe=d.transcribe,
            translate=d.translate,
        )

    async def speak(self, text: str, language: str, user_id: str) -> str | None:
        return await (self.deps.speak or tts.speak)(text, language, user_id)

    async def plan_routes(
        self, inp: RoutePlannerInput, remaining_ms: int | None = None
    ) -> RoutePlannerOutput:
        """Agent 3. remaining_ms (what is left of the request deadline) caps the planner's hard limit, keeping
        ROUTE_RESERVE_MS for the nodes after it."""
        if self.deps.route_planner is not None:
            return await self.deps.route_planner(inp)
        hard_ms = None
        if remaining_ms is not None:
            hard_ms = max(0, min(get_settings().OTP_HARD_TIMEOUT_MS, remaining_ms - ROUTE_RESERVE_MS))
        # only the default planner is cached: an injected client (tests) answers for itself
        cache = self.cache() if self.deps.routing is None else None
        if cache is None:
            return await route_planner.run(inp, client=self.deps.routing, hard_ms=hard_ms)
        key = routes_key(inp.model_dump(mode="json"))
        kept = await cache.get_json(key)
        if kept is not None:
            return RoutePlannerOutput.model_validate(kept)
        out = await route_planner.run(inp, client=self.deps.routing, hard_ms=hard_ms)
        if out.status == "ok" and not out.warnings:  # a partial or failed search is tried again next time
            await cache.set_json(key, out.model_dump(mode="json"), TTL["routes"])
        return out

    def last_mile_deps(self, request_id: str) -> LastMileDeps:
        d = self.deps
        return LastMileDeps(
            models=d.models,
            reference=d.reference,
            cache=d.cache,
            weather=d.weather,
            request_id=request_id,
            use_cache=d.use_cache,
        )

    def scoring_deps(self, request_id: str) -> ScoringDeps:
        d = self.deps
        return ScoringDeps(
            models=d.models,
            reference=d.reference,
            cache=d.cache,
            weather=d.weather,
            traffic=d.traffic,
            request_id=request_id,
            use_cache=d.use_cache,
        )

    def next_bus_deps(self, request_id: str, night_mode: bool | None) -> NextBusDeps:
        d = self.deps
        routing = None
        if d.next_bus_otp:
            routing = d.routing or (get_routing_client() if d.route_planner is None else None)
        return NextBusDeps(
            models=d.models,
            reference=d.reference,
            cache=d.cache,
            use_cache=d.use_cache,
            weather=d.weather,
            traffic=d.traffic,
            routing=routing,
            request_id=request_id,
            night_mode=night_mode,
        )

    # ------------------------------------------------------------ run
    def _state(
        self, request: OrchestratorInput, user: UserContext | None, clock: Callable[[], float]
    ) -> PlanState:
        return {
            "request": request,
            "user": user or UserContext(user_id=request.user_id),
            "deadline": Deadline(self.deps.budget_ms, clock=clock),
            "warnings": [],
            "timings": {},
        }

    async def run(
        self,
        request: OrchestratorInput,
        user: UserContext | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> PlanOutcome:
        final: PlanState = await self.graph.ainvoke(self._state(request, user, clock))
        return self._outcome(final)

    async def stream(
        self,
        request: OrchestratorInput,
        user: UserContext | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> AsyncIterator[FinalResponse | PlanOutcome]:
        """First the ranked answer without its explanation (a FinalResponse, only when there is one to show),
        then the same PlanOutcome run() returns."""
        final: PlanState | None = None
        sent = False
        async for final in self.graph.astream(self._state(request, user, clock), stream_mode="values"):
            if sent or "enrich" not in final.get("timings", {}) or final.get("response") is not None:
                continue
            sent = True
            yield build_response(final).model_copy(update={"explanation_text": ""})
        assert final is not None
        yield self._outcome(final)

    def _outcome(self, final: PlanState) -> PlanOutcome:
        response = final["response"]
        assert response is not None
        decision = final.get("decision")
        return PlanOutcome(
            response=response,
            parsed=final.get("parsed"),
            journeys=list(final.get("enriched") or final.get("candidates") or []),
            facts=list(decision.facts) if decision else [],
            timings=dict(final.get("timings") or {}),
        )


_default: Orchestrator | None = None


def get_orchestrator() -> Orchestrator:
    global _default
    if _default is None:
        _default = Orchestrator()
    return _default


async def run(input: OrchestratorInput) -> FinalResponse:
    """Run the orchestrator agent with the default dependencies."""
    return (await get_orchestrator().run(input)).response
