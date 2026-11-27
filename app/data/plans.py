"""(+) plan_requests / plan_results persistence for POST /v1/plan (Backend Guide §5-6).

plan_requests   one row per request_id (90 days): user, input type, language, parsed request, status,
                latency, warnings. A clarification answer reuses the request_id: the row is updated.
plan_results    the final response and every candidate journey (after the last mile) for 24 hours, so
                booking (O2: request_id + journey_id) can find the journey. Also Redis journeys:{request_id}
                (2 h).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.data import db
from app.schemas.journey import Journey
from app.schemas.request import ParsedRequest
from app.schemas.response import FinalResponse

RESULT_TTL: Final = timedelta(hours=24)
PENDING_WAIT_S: Final = 3.0

# Plans whose rows are still being written (POST /v1/plan persists after the response). POST /v1/book waits
# for one of these instead of answering 404 to a client that books immediately. Per process: with several API
# processes a booking can still land elsewhere first, and the app then retries.
_pending: dict[str, asyncio.Event] = {}


def mark_pending(request_id: str) -> None:
    _pending.setdefault(request_id, asyncio.Event())


def mark_saved(request_id: str) -> None:
    event = _pending.pop(request_id, None)
    if event is not None:
        event.set()


async def wait_saved(request_id: str, timeout_s: float = PENDING_WAIT_S) -> bool:
    """True when a save of this request was in flight and has finished (or was not pending at all: False)."""
    event = _pending.get(request_id)
    if event is None:
        return False
    try:
        await asyncio.wait_for(event.wait(), timeout_s)
    except TimeoutError:
        return False
    return True


@dataclass(frozen=True)
class StoredPlan:
    user_id: str | None
    status: str
    response: dict[str, Any] | None  # None when the result row is missing or expired


async def load_plan(session: AsyncSession, request_id: str, now: datetime | None = None) -> StoredPlan | None:
    row = (
        await session.execute(
            select(db.PlanRequest.user_id, db.PlanRequest.status).where(
                db.PlanRequest.request_id == request_id
            )
        )
    ).one_or_none()
    if row is None:
        return None
    result = (
        await session.execute(
            select(db.PlanResult.response, db.PlanResult.expires_at).where(
                db.PlanResult.request_id == request_id
            )
        )
    ).one_or_none()
    current = now or datetime.now(UTC)
    response = result.response if result is not None and result.expires_at > current else None
    return StoredPlan(user_id=row.user_id, status=row.status, response=response)


async def save_plan(
    session: AsyncSession,
    *,
    user_id: str | None,
    input_type: str,
    response: FinalResponse,
    parsed: ParsedRequest | None,
    journeys: list[Journey],
    now: datetime | None = None,
) -> None:
    """Upsert plan_requests and plan_results for one request."""
    values = {
        "request_id": response.request_id,
        "user_id": user_id,
        "input_type": input_type,
        "language": response.language,
        "parsed_request": parsed.model_dump(mode="json") if parsed is not None else None,
        "status": response.status,
        "latency_ms": response.latency_ms,
        "warnings": list(response.warnings),
    }
    await session.execute(
        pg_insert(db.PlanRequest)
        .values(**values)
        .on_conflict_do_update(
            index_elements=["request_id"],
            set_={k: v for k, v in values.items() if k not in ("request_id", "user_id")},
        )
    )
    result = {
        "request_id": response.request_id,
        "response": response.model_dump(mode="json"),
        "journeys": [j.model_dump(mode="json") for j in journeys],
        "expires_at": (now or datetime.now(UTC)) + RESULT_TTL,
    }
    await session.execute(
        pg_insert(db.PlanResult)
        .values(**result)
        .on_conflict_do_update(
            index_elements=["request_id"], set_={k: v for k, v in result.items() if k != "request_id"}
        )
    )
