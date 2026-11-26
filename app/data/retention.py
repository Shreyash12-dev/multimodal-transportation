"""Retention jobs (Backend Guide §5 "Retention and privacy"). Scheduled by the worker in a later phase.

- plan_requests older than 90 days are deleted (their plan_results go with them by ON DELETE CASCADE).
- plan_results past expires_at (24 h after the plan) are deleted.
Functions take a session and do not commit, so callers control the transaction.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import CursorResult, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.data.db import PlanRequest, PlanResult, session_scope
from app.utils.time import now_ist

PLAN_REQUESTS_KEEP_DAYS: Final = 90


async def purge_old_plan_requests(
    session: AsyncSession, now: datetime | None = None, keep_days: int = PLAN_REQUESTS_KEEP_DAYS
) -> int:
    cutoff = (now or now_ist()) - timedelta(days=keep_days)
    result = await session.execute(delete(PlanRequest).where(PlanRequest.created_at < cutoff))
    return _rowcount(result)


async def purge_expired_plan_results(session: AsyncSession, now: datetime | None = None) -> int:
    result = await session.execute(delete(PlanResult).where(PlanResult.expires_at < (now or now_ist())))
    return _rowcount(result)


async def run_retention(now: datetime | None = None) -> dict[str, int]:
    """Both purges in one transaction; returns the deleted row counts."""
    async with session_scope() as session:
        return {
            "plan_results": await purge_expired_plan_results(session, now),
            "plan_requests": await purge_old_plan_requests(session, now),
        }


def _rowcount(result: object) -> int:
    return int(result.rowcount) if isinstance(result, CursorResult) else 0
