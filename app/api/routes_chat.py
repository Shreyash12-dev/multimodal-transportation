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
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Annotated, Any, Final

from fastapi import APIRouter, BackgroundTasks, Depends

from app.agents.orchestrator.agent import Orchestrator, PlanOutcome, get_orchestrator
from app.agents.orchestrator.state import UserContext
from app.api.deps import CacheDep, SessionDep, UserDep, plan_rate_limit
from app.core.config import get_settings
from app.core.errors import ClockSkew, Conflict
from app.core.logging import get_logger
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
            "plan_persist_failed", extra={"error": repr(exc), "request_id": outcome.response.request_id}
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
    if not get_settings().DEMO_MODE and abs(body.now - now_ist()) > MAX_CLOCK_SKEW:
        raise ClockSkew("`now` differs from the server time by more than 5 minutes. Check the device clock.")

    stored = await plans.load_plan(session, body.request_id)
    if stored is not None:
        if stored.user_id != user.id:
            raise Conflict("This request_id is already used. Send a new request_id.")
        if stored.status == "ok" and stored.response is not None:
            replay = FinalResponse.model_validate(stored.response)
            return replay.model_copy(update={"latency_ms": int((time.perf_counter() - t0) * 1000)})

    request = body.model_copy(update={"user_id": user.id})
    outcome = await orchestrator.run(request, await user_context(session, user.id))
    response = outcome.response.model_copy(update={"latency_ms": int((time.perf_counter() - t0) * 1000)})
    outcome.response = response
    plans.mark_pending(body.request_id)
    background.add_task(_save_then_release, saver, outcome, user.id, body.input_type, cache)
    log.info(
        "plan_done",
        extra={
            "status": response.status,
            "latency_ms": response.latency_ms,
            "timings": outcome.timings,
            "request_id": body.request_id,
        },
    )
    return response
