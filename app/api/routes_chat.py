"""POST /v1/plan (Backend Guide §6, Doc 2 §5 Agent 1). The orchestrator input and output.

1. Body validated by OrchestratorInput. user_id comes from the access token; a user_id in the body is ignored.
   `now` must be within 5 minutes of the server clock (400 clock_skew), unless DEMO_MODE (the acceptance demo
   uses a fixed 2026 time).
2. Idempotent by request_id: a request that already finished with status ok returns the stored response (safe
   retry). A request_id of another user is 409. A clarify (or error) row is not final: the same request_id
   arriving again is the clarification answer (or a retry) and runs the orchestrator, which merges the
   partial parse saved in Redis.
3. The orchestrator (LangGraph) runs agents 2-7 with the user's saved defaults.
4. After the response is sent: plan_requests + plan_results (24 h) upserted, journeys:{request_id} in Redis
   (2 h). model_call_log rows are written by ModelClient with this request_id.
5. FinalResponse with latency_ms of this call. Rate limit: 30 plan calls per minute per user.

(+) POST /v1/plan/stream: the same body, checks, rate limit and stored result, answered as server-sent events
(Backend Guide §12 "return the ranked list first"):

    event: ranked        FinalResponse, explanation_text "" and audio_url null: show the list now
    event: explanation   {"request_id", "explanation_text", "audio_url"}
    event: done          the complete FinalResponse, exactly what /v1/plan answers (always sent, last)
    event: error         {"error": {"code", "message"}, "request_id"} instead of done, if the planner broke

ranked and explanation come only with status ok; clarify and error answers are a single done event. Planning
and saving run on their own task, so a client that disconnects does not lose the plan.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import timedelta
from typing import Annotated, Any, Final

import orjson
from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import StreamingResponse

from app.agents.orchestrator.agent import Orchestrator, PlanOutcome, get_orchestrator
from app.agents.orchestrator.state import UserContext
from app.api.deps import CacheDep, CurrentUser, SessionDep, UserDep, plan_rate_limit
from app.core import metrics
from app.core.config import get_settings
from app.core.errors import ClockSkew, Conflict, error_body
from app.core.logging import get_logger, request_id_var
from app.data import plans, users
from app.data.cache import Cache
from app.data.db import session_scope
from app.schemas.common import Weights
from app.schemas.request import OrchestratorInput
from app.schemas.response import FinalResponse
from app.utils.time import now_ist

log = get_logger(__name__)
router = APIRouter(prefix="/v1", tags=["plan"])

MAX_CLOCK_SKEW: Final = timedelta(minutes=5)
_running: set[asyncio.Task[None]] = set()  # stream producers still planning or saving

Saver = Callable[[PlanOutcome, str, str, Cache], Awaitable[None]]


def orchestrator_dep() -> Orchestrator:
    """Overridable in tests (fixed demo data)."""
    return get_orchestrator()


async def save_outcome(outcome: PlanOutcome, user_id: str, input_type: str, cache: Cache) -> None:
    """Default persistence: its own DB session (runs after the response). Never raises."""
    try:
        async with session_scope() as session:
            await plans.save_plan(
                session,
                user_id=user_id,
                input_type=input_type,
                response=outcome.response,
                parsed=outcome.parsed,
                journeys=outcome.journeys,
            )
        if outcome.response.status == "ok":
            await cache.set_journeys(
                outcome.response.request_id, [j.model_dump(mode="json") for j in outcome.journeys]
            )
    except Exception as exc:  # persistence must never break a plan that was already answered
        log.error(
            "plan_persist_failed",
            extra={"error": type(exc).__name__, "request_id": outcome.response.request_id},
        )


async def _save_then_release(
    saver: Saver, outcome: PlanOutcome, user_id: str, input_type: str, cache: Cache
) -> None:
    try:
        await saver(outcome, user_id, input_type, cache)
    finally:
        plans.mark_saved(outcome.response.request_id)  # a waiting POST /v1/book may go on


def saver_dep() -> Saver:
    """Overridable in tests (the rolled-back test session)."""
    return save_outcome


async def user_context(session: Any, user_id: str) -> UserContext:
    prefs = await users.get_preferences(session, user_id)
    weights = prefs.get("weights")
    return UserContext(
        user_id=user_id,
        language=prefs.get("language"),
        weights=Weights.model_validate(weights) if weights else None,
        max_walk_m=prefs.get("max_walk_m"),
        night_mode=prefs.get("night_mode") or "auto",
        voice_replies=bool(prefs.get("voice_replies")),
        saved_places=prefs.get("saved_places") or {},
    )


async def _check(body: OrchestratorInput, user: CurrentUser, session: Any) -> FinalResponse | None:
    """Clock and request_id checks; the stored answer when this request already finished."""
    request_id_var.set(body.request_id)  # every log line of this plan carries its request_id
    if not get_settings().DEMO_MODE and abs(body.now - now_ist()) > MAX_CLOCK_SKEW:
        raise ClockSkew("`now` differs from the server time by more than 5 minutes. Check the device clock.")
    stored = await plans.load_plan(session, body.request_id)
    if stored is None:
        return None
    if stored.user_id != user.id:
        raise Conflict("This request_id is already used. Send a new request_id.")
    if stored.status != "ok" or stored.response is None:
        return None
    return FinalResponse.model_validate(stored.response)


def _finish(outcome: PlanOutcome, t0: float) -> FinalResponse:
    """Stamp the handler's latency, count the plan and log it."""
    response = outcome.response.model_copy(update={"latency_ms": _ms_since(t0)})
    outcome.response = response
    metrics.observe_plan(response.status, outcome.timings, response.warnings)
    log.info(
        "plan_done",
        extra={"status": response.status, "latency_ms": response.latency_ms, "timings": outcome.timings},
    )
    return response


def _ms_since(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)


@router.post("/plan", response_model=FinalResponse, dependencies=[Depends(plan_rate_limit)])
async def plan(
    body: OrchestratorInput,
    user: UserDep,
    session: SessionDep,
    cache: CacheDep,
    background: BackgroundTasks,
    orchestrator: Annotated[Orchestrator, Depends(orchestrator_dep)],
    saver: Annotated[Saver, Depends(saver_dep)],
) -> FinalResponse:
    t0 = time.perf_counter()
    replay = await _check(body, user, session)
    if replay is not None:
        return replay.model_copy(update={"latency_ms": _ms_since(t0)})

    request = body.model_copy(update={"user_id": user.id})
    outcome = await orchestrator.run(request, await user_context(session, user.id))
    response = _finish(outcome, t0)
    plans.mark_pending(body.request_id)
    background.add_task(_save_then_release, saver, outcome, user.id, body.input_type, cache)
    return response


# ---------------------------------------------------------------- stream
def sse(event: str, data: str) -> bytes:
    return f"event: {event}\ndata: {data}\n\n".encode()


def _ranked_events(response: FinalResponse) -> list[bytes]:
    ranked = response.model_copy(update={"explanation_text": "", "audio_url": None})
    return [sse("ranked", ranked.model_dump_json(by_alias=True))]


def _explanation_event(response: FinalResponse) -> bytes:
    data = {
        "request_id": response.request_id,
        "explanation_text": response.explanation_text,
        "audio_url": response.audio_url,
    }
    return sse("explanation", orjson.dumps(data).decode())


async def _produce(
    events: asyncio.Queue[bytes | None],
    orchestrator: Orchestrator,
    request: OrchestratorInput,
    context: UserContext,
    saver: Saver,
    cache: Cache,
    t0: float,
) -> None:
    saving = False
    ranked_sent = False
    try:
        async for item in orchestrator.stream(request, context):
            if isinstance(item, PlanOutcome):
                response = _finish(item, t0)
                if response.status == "ok":
                    if not ranked_sent:
                        for event in _ranked_events(response):
                            events.put_nowait(event)
                    events.put_nowait(_explanation_event(response))
                events.put_nowait(sse("done", response.model_dump_json(by_alias=True)))
                events.put_nowait(None)  # the client has everything: saving happens after
                saving = True
                plans.mark_pending(request.request_id)
                assert request.user_id is not None
                await _save_then_release(saver, item, request.user_id, request.input_type, cache)
            else:
                ranked_sent = True
                plans.mark_pending(request.request_id)  # a booking sent now waits for the save
                for event in _ranked_events(item.model_copy(update={"latency_ms": _ms_since(t0)})):
                    events.put_nowait(event)
    except Exception as exc:  # the stream has started: report it as an event, never a broken connection
        log.error("plan_stream_failed", extra={"error": type(exc).__name__})
        events.put_nowait(sse("error", orjson.dumps(error_body("internal_error", "Internal error")).decode()))
    finally:
        if not saving:
            plans.mark_saved(request.request_id)
            events.put_nowait(None)


async def _drain(events: asyncio.Queue[bytes | None]) -> AsyncIterator[bytes]:
    while (event := await events.get()) is not None:
        yield event


@router.post(
    "/plan/stream",
    response_class=StreamingResponse,
    dependencies=[Depends(plan_rate_limit)],
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def plan_stream(
    body: OrchestratorInput,
    user: UserDep,
    session: SessionDep,
    cache: CacheDep,
    orchestrator: Annotated[Orchestrator, Depends(orchestrator_dep)],
    saver: Annotated[Saver, Depends(saver_dep)],
) -> StreamingResponse:
    t0 = time.perf_counter()
    events: asyncio.Queue[bytes | None] = asyncio.Queue()
    replay = await _check(body, user, session)  # errors here are ordinary JSON errors, before any event
    if replay is not None:
        response = replay.model_copy(update={"latency_ms": _ms_since(t0)})
        for event in [*_ranked_events(response), _explanation_event(response)]:
            events.put_nowait(event)
        events.put_nowait(sse("done", response.model_dump_json(by_alias=True)))
        events.put_nowait(None)
    else:
        request = body.model_copy(update={"user_id": user.id})
        context = await user_context(session, user.id)  # read before the stream: no DB session inside it
        task = asyncio.create_task(_produce(events, orchestrator, request, context, saver, cache, t0))
        _running.add(task)
        task.add_done_callback(_running.discard)
    return StreamingResponse(
        _drain(events),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
