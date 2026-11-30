"""LangGraph state graph running agents 2-7 (Backend Guide §8, Doc 2 §5 Agent 1).

    START -> start --form--------------------------------------------> route_planner
                   --text/voice--> conversation --clarify--> clarify -> response -> END
                                                --parsed---> route_planner
    route_planner --error--> response
                  --ok-----> last_mile  ||  transit_scoring      (parallel fork, joined)
                             -> finish_scoring -> next_bus_whatif -> decision -> enrich -> explain -> response

start            form: ParsedRequest built in code (parse.py; sliders win for weights). text / voice: to the
                 Conversation agent. The partial parse saved for this request_id (a clarification answer) is
                 loaded and merged.
conversation     Agent 2 (ASR for voice, LLM parse, places, never-invent check). The ASR time is added to the
                 deadline (voice is not penalised). LLM failure with a form in the request: the form is used;
                 otherwise one simple question (llm_parse_failed).
clarify          saves the partial parse in Redis partial:{request_id} (10 min); status clarify.
route_planner    Agent 3. status error with a retry message when OTP is down or nothing is found (the only
                 fatal case).
last_mile        Agent 4 (walking, accessibility, auto variants, one lastmile + one fare batch).
transit_scoring  crowd + delay batches for the planner's transit legs, beside last_mile.
finish_scoring   Agent 5 on the enriched journeys, reusing the transit answers (fare, eta, safety and any
                 crowd / delay item that changed after the last mile).
next_bus_whatif  Agent 6 on the top journeys (decision.select: filter, Pareto, formula). What-if only when
                 WHATIF_MIN_REMAINING_MS of the global deadline is left.
decision         Agent 7 (rank model reorder, reasons, facts, template explanation).
enrich           O3 display fields: stop coordinates, route_short_name, bus stop fields, one journey polyline.
                 The ranked list is complete after this node (/v1/plan/stream sends it here).
explain          LLM wording of the facts in the user's language (number-checked), only with the deadline's
                 remaining time; the template text otherwise. Starts TTS when the user wants voice replies.
response         FinalResponse (+ transcript for voice, + audio_url when TTS finished within the deadline).

Node wrapper: each node runs under its own timeout (core/timing.NODE_TIMEOUT_MS, capped by the global 1.8 s
deadline), catches any exception or timeout, applies the node's fallback, adds the node's warning code and
records its time in timings. Past the deadline, optional work is skipped and the fallbacks answer.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any, Final

import httpx
from langgraph.graph import END, START, StateGraph

from app.agents.conversation import agent as conversation
from app.agents.conversation.geocode import saved_places_from
from app.agents.decision import agent as decision
from app.agents.decision import explain
from app.agents.last_mile import agent as last_mile
from app.agents.next_bus_whatif import agent as next_bus
from app.agents.orchestrator.parse import from_form, night_override
from app.agents.orchestrator.state import PlanState
from app.agents.scoring import agent as scoring
from app.clients.model_client import ModelClient
from app.clients.traffic_client import RoadEta, TrafficBatch, fallback_eta_min
from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.timing import WHATIF_MIN_REMAINING_MS
from app.data.reference import StaticReferenceData
from app.schemas.agents import (
    DecisionInput,
    LastMileInput,
    NextBusWhatIfInput,
    RoutePlannerInput,
    ScoringInput,
)
from app.schemas.common import LatLon
from app.schemas.journey import Journey, Leg, LegEndpoint
from app.schemas.request import ConversationInput, UserDefaults
from app.schemas.response import Bus, FinalResponse, NextBusAdvice, Recommendation
from app.utils.geo import city_for_point
from app.utils.i18n import lang_or_default, t
from app.utils.sunset import night_mode_active

if TYPE_CHECKING:
    from app.agents.orchestrator.agent import Orchestrator

log = get_logger(__name__)

TOP_JOURNEYS: Final = 3
EXPLAIN_RESERVE_MS: Final = 100  # left for the response after the LLM wording
ROUTING_PARTIAL: Final = "routing_partial"
NodeFn = Callable[[PlanState], Awaitable[dict[str, Any]]]


# ---------------------------------------------------------------- node wrapper
def wrap(
    name: str,
    fn: NodeFn,
    fallback: NodeFn | None = None,
    warning: str | None = None,
    extra_ms: Callable[[PlanState], int] | None = None,
) -> NodeFn:
    """Per-node timeout, exception -> fallback + warning, time recorded in timings. extra_ms adds time that is
    outside the planning deadline (voice: ASR)."""

    async def node(state: PlanState) -> dict[str, Any]:
        t0 = time.perf_counter()
        timeout_ms = state["deadline"].graph_timeout_ms(name) + (extra_ms(state) if extra_ms else 0)
        try:
            if timeout_ms <= 0:
                raise TimeoutError("global deadline passed")
            update = await asyncio.wait_for(fn(state), timeout=timeout_ms / 1000)
        except Exception as exc:
            log.warning(
                "node_fallback",
                extra={
                    "node": name,
                    "error": type(exc).__name__,
                    "detail": str(exc)[:200],
                    "request_id": state["request"].request_id,
                },
            )
            update = await fallback(state) if fallback is not None else {}
            if warning:
                update["warnings"] = [*update.get("warnings", []), warning]
        update["timings"] = {**update.get("timings", {}), name: int((time.perf_counter() - t0) * 1000)}
        return update

    return node


def journeys_by_id(state: PlanState) -> dict[str, Journey]:
    return {j.journey_id: j for j in state.get("enriched") or state.get("candidates") or []}


# ---------------------------------------------------------------- display enrichment (O3)
def _endpoint(ep: LegEndpoint, points: dict[str, tuple[float, float]]) -> LegEndpoint:
    if ep.lat is None and ep.stop_id and ep.stop_id in points:
        lat, lon = points[ep.stop_id]
        return ep.model_copy(update={"lat": lat, "lon": lon})
    return ep


def enrich_journey(j: Journey, points: dict[str, tuple[float, float]]) -> Journey:
    legs: list[Leg] = []
    for leg in j.legs:
        update: dict[str, Any] = {"from_": _endpoint(leg.from_, points), "to": _endpoint(leg.to, points)}
        if leg.route_short_name is None and leg.route_id and leg.mode in ("bus", "metro", "train"):
            update["route_short_name"] = leg.route_id.split(":", 1)[1]
        legs.append(leg.model_copy(update=update))
    polyline = j.polyline
    if not polyline:
        pts: list[LatLon] = []
        for leg in legs:
            path = leg.polyline or [
                LatLon(lat=e.lat, lon=e.lon)
                for e in (leg.from_, leg.to)
                if e.lat is not None and e.lon is not None
            ]
            pts.extend(path if not pts or not path or path[0] != pts[-1] else path[1:])
        polyline = pts or None
    return j.model_copy(update={"legs": legs, "polyline": polyline})


def enrich_buses(advice: NextBusAdvice | None, journey: Journey | None) -> NextBusAdvice | None:
    if advice is None or journey is None:
        return advice
    leg = next((lg for lg in journey.legs if lg.mode == "bus"), None)
    if leg is None:
        return advice
    buses: list[Bus] = []
    for b in advice.buses:
        buses.append(
            b.model_copy(
                update={
                    "route_short_name": b.route_short_name or leg.route_short_name,
                    "stop_name": b.stop_name or leg.from_.stop_name or leg.from_.name,
                    "lat": b.lat if b.lat is not None else leg.from_.lat,
                    "lon": b.lon if b.lon is not None else leg.from_.lon,
                }
            )
        )
    return advice.model_copy(update={"buses": buses})


# ---------------------------------------------------------------- graph
def build_graph(orch: Orchestrator) -> Any:
    deps = orch.deps
    settings = get_settings

    # ------------------------------------------------------------ start / conversation / clarify
    async def start(state: PlanState) -> dict[str, Any]:
        req = state["request"]
        cache = orch.cache()
        partial = await cache.get_partial(req.request_id) if cache is not None else None
        if req.input_type != "form":
            return {"path": "conversation", "partial": partial}
        parsed, night = from_form(req, state["user"], settings(), partial)
        return {"path": "plan", "parsed": parsed, "night_mode": night, "partial": partial}

    async def start_fallback(state: PlanState) -> dict[str, Any]:  # Redis slow: plan without the partial
        req = state["request"]
        if req.input_type != "form":
            return {"path": "conversation", "partial": None}
        parsed, night = from_form(req, state["user"], settings(), None)
        return {"path": "plan", "parsed": parsed, "night_mode": night, "partial": None}

    def conversation_input(state: PlanState) -> ConversationInput:
        req, user = state["request"], state["user"]
        return ConversationInput(
            request_id=req.request_id,
            input_type=req.input_type,
            text=req.text,
            audio_url=req.audio_url,
            language_hint=req.language_hint or lang_or_default(user.language),
            user_location=req.user_location,
            now=req.now,
            user_defaults=UserDefaults(weights=user.weights, max_walk_m=user.max_walk_m),
        )

    def conversation_context(state: PlanState) -> conversation.ConversationContext:
        req, user = state["request"], state["user"]
        return conversation.ConversationContext(
            saved_places=saved_places_from(user.saved_places),
            night_override=night_override(req, user),
            ui_weights=req.ui_overrides.weights,
            partial=state.get("partial"),
        )

    def from_result(state: PlanState, result: conversation.ConversationResult) -> dict[str, Any]:
        req = state["request"]
        update: dict[str, Any] = {"transcript": result.transcript, "warnings": list(result.warnings)}
        if result.llm_failed and req.form is not None:  # the LLM failed: use the form / slider values
            parsed, night = from_form(req, state["user"], settings(), state.get("partial"))
            return {**update, "parsed": parsed, "night_mode": night}
        parsed = result.parsed
        night = False
        if parsed.origin is not None:
            city = city_for_point(parsed.origin.lat, parsed.origin.lon)
            night = night_mode_active(city, parsed.depart_after, night_override(req, state["user"]))
        return {**update, "parsed": parsed, "night_mode": night}

    async def converse(state: PlanState) -> dict[str, Any]:
        result = await conversation.parse(
            conversation_input(state), conversation_context(state), orch.conversation_deps()
        )
        state["deadline"].extend(result.asr_ms)  # ASR time is not part of the 1.8 s planning budget
        return from_result(state, result)

    async def converse_fallback(state: PlanState) -> dict[str, Any]:
        result = conversation.not_understood(conversation_input(state), conversation_context(state))
        update = from_result(state, result)
        update["warnings"] = [w for w in update["warnings"] if w != "llm_parse_failed"]  # the wrapper adds it
        return update

    def voice_extra_ms(state: PlanState) -> int:
        return settings().ASR_TIMEOUT_MS if state["request"].input_type == "voice" else 0

    def start_tts(state: PlanState, text: str, lang: str) -> dict[str, Any]:
        user = state["user"]
        if not user.voice_replies or not user.user_id or not text:
            return {}
        return {"tts_task": asyncio.create_task(orch.speak(text, lang, user.user_id))}

    async def clarify(state: PlanState) -> dict[str, Any]:
        parsed = state["parsed"]
        assert parsed is not None
        cache = orch.cache()
        if cache is not None:
            await cache.set_partial(parsed.request_id, parsed.model_dump(mode="json"))
        return {"status": "clarify", **start_tts(state, parsed.clarification_question or "", parsed.language)}

    async def clarify_fallback(state: PlanState) -> dict[str, Any]:
        return {"status": "clarify"}

    # ------------------------------------------------------------ route planner
    async def plan_routes(state: PlanState) -> dict[str, Any]:
        parsed = state["parsed"]
        assert parsed is not None and parsed.origin is not None and parsed.destination is not None
        out = await orch.plan_routes(
            RoutePlannerInput(
                origin=LatLon(lat=parsed.origin.lat, lon=parsed.origin.lon),
                destination=LatLon(lat=parsed.destination.lat, lon=parsed.destination.lon),
                depart_after=parsed.depart_after,
                arrive_by=parsed.constraints.arrive_by,
                modes_allowed=list(parsed.constraints.modes_allowed),
            ),
            remaining_ms=state["deadline"].remaining_ms(),
        )
        warnings = [ROUTING_PARTIAL] if out.warnings else []
        if out.status == "error" or not out.candidates:
            code = out.error_code or "no_routes"
            return {
                "route": out,
                "status": "error",
                "error_message": t(f"error.{code}", parsed.language),
                "warnings": [*warnings, code],
            }
        return {"route": out, "candidates": out.candidates, "warnings": warnings}

    async def plan_routes_fallback(state: PlanState) -> dict[str, Any]:
        lang = state["parsed"].language if state.get("parsed") else "en"  # type: ignore[union-attr]
        return {"status": "error", "error_message": t("error.routing_unavailable", lang)}

    # ------------------------------------------------------------ fork: last mile || transit scoring
    async def run_last_mile(state: PlanState) -> dict[str, Any]:
        parsed = state["parsed"]
        assert parsed is not None
        out = await last_mile.run(
            LastMileInput(
                candidates=state["candidates"],
                time=parsed.depart_after,
                preferences=parsed.weights,
                max_walk_m=parsed.constraints.max_walk_m,
                modes_allowed=list(parsed.constraints.modes_allowed),
            ),
            orch.last_mile_deps(state["request"].request_id),
        )
        return {"enriched": out.journeys, "warnings": out.warnings}

    async def last_mile_fallback(state: PlanState) -> dict[str, Any]:
        return {"enriched": state["candidates"]}

    async def run_transit(state: PlanState) -> dict[str, Any]:
        parsed = state["parsed"]
        assert parsed is not None
        prefetch = await scoring.score_transit(
            ScoringInput(
                journeys=state["candidates"], constraints=parsed.constraints, now=parsed.depart_after
            ),
            orch.scoring_deps(state["request"].request_id),
        )
        return {"prefetch": prefetch}

    async def transit_fallback(state: PlanState) -> dict[str, Any]:
        return {"prefetch": None}  # finish_scoring sends every crowd / delay item itself

    async def finish_scoring(state: PlanState) -> dict[str, Any]:
        parsed = state["parsed"]
        assert parsed is not None
        deps_ = orch.scoring_deps(state["request"].request_id)
        deps_.prefetch = state.get("prefetch")
        out = await scoring.run(
            ScoringInput(
                journeys=state["enriched"],
                constraints=parsed.constraints,
                now=parsed.depart_after,
                night_mode=night_override(state["request"], state["user"]),
            ),
            deps_,
        )
        return {"scored": out.scored, "night_mode": out.night_mode, "warnings": out.warnings}

    async def finish_fallback(state: PlanState) -> dict[str, Any]:
        """Local stubs only: no model service, Redis, DB, weather or traffic (a few milliseconds)."""
        parsed = state["parsed"]
        assert parsed is not None
        out = await scoring.run(
            ScoringInput(journeys=state["enriched"], constraints=parsed.constraints, now=parsed.depart_after),
            scoring.ScoringDeps(
                models=stub_models(),
                reference=StaticReferenceData(),
                use_cache=False,
                weather=_no_weather,
                traffic=_no_traffic,
            ),
        )
        return {"scored": out.scored, "night_mode": out.night_mode, "warnings": out.warnings}

    # ------------------------------------------------------------ next bus / what-if
    def decision_input(state: PlanState) -> DecisionInput:
        parsed = state["parsed"]
        assert parsed is not None
        return DecisionInput(
            scored_journeys=state.get("scored") or [],
            constraints=parsed.constraints,
            weights=parsed.weights,
            what_if=state.get("what_if") or [],
            next_bus_advice=state.get("next_bus"),
            language=parsed.language,
            journeys=state.get("enriched") or [],
            now=parsed.depart_after,
        )

    async def run_next_bus(state: PlanState) -> dict[str, Any]:
        parsed = state["parsed"]
        assert parsed is not None
        sel = decision.select(decision_input(state), state["request"].request_id)
        top = [r.journey for r in sel.ranked[:TOP_JOURNEYS]]
        include = state["deadline"].remaining_ms() >= WHATIF_MIN_REMAINING_MS
        out = await next_bus.run(
            NextBusWhatIfInput(
                top_journeys=top,
                now=parsed.depart_after,
                constraints=parsed.constraints,
                weights=parsed.weights,
                max_extra_wait_min=settings().MAX_EXTRA_WAIT_MIN,
                journeys=[
                    j for j in state.get("enriched") or [] if j.journey_id in {t.journey_id for t in top}
                ],
                language=parsed.language,
            ),
            orch.next_bus_deps(state["request"].request_id, state.get("night_mode")),
            include_whatif=include,
        )
        return {
            "next_bus": out.next_bus_advice,
            "what_if": out.what_if,
            "latest_safe_departure": out.latest_safe_departure,
            "warnings": out.warnings,
        }

    async def next_bus_fallback(state: PlanState) -> dict[str, Any]:
        return {"next_bus": None, "what_if": [], "latest_safe_departure": None}

    # ------------------------------------------------------------ decision / enrich / response
    async def run_decision(state: PlanState) -> dict[str, Any]:
        out = await decision.run(
            decision_input(state),
            decision.DecisionDeps(
                models=deps.models,
                user_id=state["user"].user_id,
                request_id=state["request"].request_id,
            ),
        )
        return {"decision": out}

    async def decision_fallback(state: PlanState) -> dict[str, Any]:
        return {"decision": decision.decide(decision_input(state), state["request"].request_id)}

    async def word_explanation(state: PlanState) -> dict[str, Any]:
        """LLM wording from the facts (number-checked), only while the deadline allows; then TTS starts."""
        d = state.get("decision")
        if d is None or not d.explanation_text:
            return {}
        budget = min(settings().LLM_EXPLAIN_TIMEOUT_MS, state["deadline"].remaining_ms() - EXPLAIN_RESERVE_MS)
        text, used = await explain.word(d.explanation_text, d.facts, d.language, orch.llm(), budget)
        update: dict[str, Any] = {"decision": d.model_copy(update={"explanation_text": text})} if used else {}
        return {**update, **start_tts(state, text, d.language)}

    async def explain_fallback(state: PlanState) -> dict[str, Any]:  # template text stays
        d = state.get("decision")
        return start_tts(state, d.explanation_text, d.language) if d is not None else {}

    async def enrich(state: PlanState) -> dict[str, Any]:
        journeys = state.get("enriched") or []
        missing = sorted(
            {
                ep.stop_id
                for j in journeys
                for leg in j.legs
                for ep in (leg.from_, leg.to)
                if ep.stop_id and ep.lat is None
            }
        )
        points = await orch.reference().stop_points(missing) if missing else {}
        enriched = [enrich_journey(j, points) for j in journeys]
        d = state.get("decision")
        top = next((j for j in enriched if d and d.ranked and j.journey_id == d.ranked[0].journey_id), None)
        return {"enriched": enriched, "next_bus": enrich_buses(state.get("next_bus"), top)}

    async def respond(state: PlanState) -> dict[str, Any]:
        response = build_response(state)
        audio = await finish_tts(state)
        if audio:
            response = response.model_copy(update={"audio_url": audio})
        return {"response": response}

    # ------------------------------------------------------------ wiring
    g: Any = StateGraph(PlanState)  # langgraph node typing is too narrow for wrapped nodes
    g.add_node("start", wrap("start", start, start_fallback))
    g.add_node(
        "conversation",
        wrap("conversation", converse, converse_fallback, "llm_parse_failed", extra_ms=voice_extra_ms),
    )
    g.add_node("clarify", wrap("clarify", clarify, clarify_fallback))
    g.add_node(
        "route_planner", wrap("route_planner", plan_routes, plan_routes_fallback, "routing_unavailable")
    )
    g.add_node("last_mile", wrap("last_mile", run_last_mile, last_mile_fallback, "lastmile_unavailable"))
    g.add_node("transit_scoring", wrap("transit_scoring", run_transit, transit_fallback))
    g.add_node("finish_scoring", wrap("finish_scoring", finish_scoring, finish_fallback, "scoring_fallback"))
    g.add_node(
        "next_bus_whatif", wrap("next_bus_whatif", run_next_bus, next_bus_fallback, "next_bus_unavailable")
    )
    g.add_node("decision", wrap("decision", run_decision, decision_fallback, "decision_fallback"))
    g.add_node("explain", wrap("explain", word_explanation, explain_fallback))
    g.add_node("enrich", wrap("enrich", enrich))
    g.add_node("response", respond)

    g.add_edge(START, "start")
    g.add_conditional_edges(
        "start",
        lambda s: "conversation" if s.get("path") == "conversation" else "route_planner",
        ["conversation", "route_planner"],
    )
    g.add_conditional_edges(
        "conversation",
        lambda s: "clarify" if s["parsed"] is None or s["parsed"].needs_clarification else "route_planner",
        ["clarify", "route_planner"],
    )
    g.add_edge("clarify", "response")
    g.add_conditional_edges(
        "route_planner",
        lambda s: "response" if s.get("status") == "error" else ["last_mile", "transit_scoring"],
        ["last_mile", "transit_scoring", "response"],
    )
    g.add_edge(["last_mile", "transit_scoring"], "finish_scoring")
    g.add_edge("finish_scoring", "next_bus_whatif")
    g.add_edge("next_bus_whatif", "decision")
    g.add_edge("decision", "enrich")
    g.add_edge("enrich", "explain")
    g.add_edge("explain", "response")
    g.add_edge("response", END)
    return g.compile()


# ---------------------------------------------------------------- response
def unique(codes: list[str]) -> list[str]:
    return list(dict.fromkeys(c for c in codes if c))


def build_response(state: PlanState) -> FinalResponse:
    req = state["request"]
    parsed = state.get("parsed")
    language = parsed.language if parsed else lang_or_default(req.language_hint)
    latency = state["deadline"].elapsed_ms()
    warnings = unique(state.get("warnings") or [])
    status = state.get("status") or "ok"
    if status == "clarify":
        assert parsed is not None
        return FinalResponse(
            request_id=req.request_id,
            language=language,
            status="clarify",
            clarification_question=parsed.clarification_question or t("clarify.route", language),
            warnings=warnings,
            latency_ms=latency,
            transcript=state.get("transcript"),
        )
    if status == "error":
        return FinalResponse(
            request_id=req.request_id,
            language=language,
            status="error",
            explanation_text=state.get("error_message") or t("error.routing_unavailable", language),
            warnings=warnings,
            latency_ms=latency,
        )
    d = state.get("decision")
    journeys = journeys_by_id(state)
    scored = {s.journey_id: s for s in state.get("scored") or []}
    recs = []
    for item in d.ranked if d else []:
        sj = scored[item.journey_id]
        recs.append(
            Recommendation(
                rank=item.rank,
                score=item.score,
                journey=journeys[item.journey_id],
                metrics=sj.metrics,
                reasons=item.reasons,
                model_versions=sj.model_versions,
            )
        )
    return FinalResponse(
        request_id=req.request_id,
        language=language,
        status="ok",
        recommendations=recs,
        removed=d.removed if d else [],
        next_bus_advice=state.get("next_bus"),
        what_if=state.get("what_if") or [],
        explanation_text=d.explanation_text if d else "",
        warnings=warnings,
        latency_ms=latency,
        latest_safe_departure=state.get("latest_safe_departure"),
        transcript=state.get("transcript"),
    )


# ---------------------------------------------------------------- spoken reply (voice_replies)
async def finish_tts(state: PlanState) -> str | None:
    """The TTS audio_url if it is ready within what is left of the deadline; never waits longer."""
    task = state.get("tts_task")
    if task is None:
        return None
    wait_s = max(0, state["deadline"].remaining_ms()) / 1000
    try:
        result: str | None = await asyncio.wait_for(asyncio.shield(task), timeout=wait_s)
        return result
    except TimeoutError:
        task.cancel()
        return None
    except Exception as exc:  # TTS is optional
        log.info("tts_unavailable", extra={"error": type(exc).__name__})
        return None


# ---------------------------------------------------------------- stub-only fallback scoring
_stub_client: ModelClient | None = None


def stub_models() -> ModelClient:
    """A ModelClient that always answers with the local stubs (never opens a connection)."""
    global _stub_client
    if _stub_client is None:
        s = get_settings().model_copy(
            update={
                f"USE_STUB_{m.upper()}": True
                for m in ("crowd", "delay", "eta", "safety", "lastmile", "fare", "rank")
            }
        )
        _stub_client = ModelClient(
            settings=s,
            call_logger=None,
            http=httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(503))),
        )
    return _stub_client


async def _no_weather(pairs: Any, cache: Any) -> dict[Any, Any]:
    return {}


async def _no_traffic(queries: Any, cache: Any) -> TrafficBatch:
    return TrafficBatch(
        [
            RoadEta(fallback_eta_min(q.vehicle, q.city, q.distance_km, q.depart, q.is_holiday), "fallback")
            for q in queries
        ],
        ["traffic_unavailable"] if queries else [],
    )
