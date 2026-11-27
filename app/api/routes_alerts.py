"""(+) GET /v1/alerts?booking_id= (Backend Guide §6, Frontend S13).

Returns the unread alerts of one of the caller's bookings (oldest first) and marks them read, so the S13 poll
(every 30 s) shows each alert once. Another user's booking or an unknown id -> 404.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import SessionDep, UserDep
from app.clients.push_client import PushClient, get_push_client
from app.core.errors import NotFound
from app.data import bookings as store
from app.schemas.common import BookingId
from app.schemas.response import Alert, AlertsResponse
from app.utils.time import to_ist

router = APIRouter(prefix="/v1", tags=["alerts"])


def push_dep() -> PushClient:
    """Overridable in tests (no FCM)."""
    return get_push_client()


PushDep = Annotated[PushClient, Depends(push_dep)]


@router.get("/alerts", response_model=AlertsResponse)
async def get_alerts(
    booking_id: Annotated[BookingId, Query()], user: UserDep, session: SessionDep
) -> AlertsResponse:
    if await store.get_booking(session, user.id, booking_id) is None:
        raise NotFound("Booking not found")
    rows = await store.unread_alerts(session, booking_id, mark_read=True)
    return AlertsResponse(
        alerts=[
            Alert(
                id=a.id,
                booking_id=a.booking_id,
                type=a.type,
                message=a.message,
                suggested_action=a.suggested_action,
                read=False,
                created_at=to_ist(a.created_at) if a.created_at else None,
            )
            for a in rows
        ]
    )
