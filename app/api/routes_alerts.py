"""(+) GET /v1/alerts?booking_id= and POST /v1/alerts/{id}/read (Backend Guide §6, Frontend S13).

GET returns the unread alerts of one of the caller's bookings (oldest first); with include_read=true every
alert of the booking (a reinstalled app fetching earlier ones). GET changes nothing (Known issue 72: it used
to mark what it returned as read, so a lost answer lost the alert). The app keeps each alert, then
acknowledges it with POST /v1/alerts/{id}/read, and the next poll no longer returns it. Repeating the POST
is harmless.
Another user's booking or alert, or an unknown id -> 404.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import SessionDep, UserDep
from app.clients.push_client import PushClient, get_push_client
from app.core.errors import NotFound
from app.data import bookings as store
from app.schemas.common import BookingId, Contract
from app.schemas.response import Alert, AlertsResponse
from app.utils.time import to_ist

router = APIRouter(prefix="/v1", tags=["alerts"])


def push_dep() -> PushClient:
    """Overridable in tests (no FCM)."""
    return get_push_client()


PushDep = Annotated[PushClient, Depends(push_dep)]


class AlertRead(Contract):
    id: str
    read: bool


@router.get("/alerts", response_model=AlertsResponse)
async def get_alerts(
    booking_id: Annotated[BookingId, Query()],
    user: UserDep,
    session: SessionDep,
    include_read: Annotated[bool, Query()] = False,
) -> AlertsResponse:
    if await store.get_booking(session, user.id, booking_id) is None:
        raise NotFound("Booking not found")
    rows = await store.unread_alerts(session, booking_id, include_read=include_read)
    return AlertsResponse(
        alerts=[
            Alert(
                id=a.id,
                booking_id=a.booking_id,
                type=a.type,
                message=a.message,
                suggested_action=a.suggested_action,
                read=a.read,
                created_at=to_ist(a.created_at) if a.created_at else None,
            )
            for a in rows
        ]
    )


@router.post("/alerts/{alert_id}/read", response_model=AlertRead)
async def mark_read(
    alert_id: Annotated[str, Path(pattern=r"^a_[A-Za-z0-9]+$", max_length=32)],
    user: UserDep,
    session: SessionDep,
) -> AlertRead:
    if not await store.mark_alert_read(session, user.id, alert_id):
        raise NotFound("Alert not found")
    return AlertRead(id=alert_id, read=True)
