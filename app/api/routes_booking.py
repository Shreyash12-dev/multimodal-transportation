"""POST /v1/book, GET /v1/bookings, GET /v1/bookings/{id} (Backend Guide §6, Frontend S11, S12, S15).

The user always comes from the token (a user_id in the body is ignored). Tickets are always demo.
GET /v1/bookings?when=upcoming|past|all: upcoming = not finished yet (soonest first), past = finished (newest
first), all (default) = newest first. Each booking carries its journey, phase and whether it was rated (S15's
"Rate this ride").
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.agents.booking import agent as booking_agent
from app.api.deps import SessionDep, UserDep, user_limit
from app.core.errors import NotFound
from app.data import bookings as store
from app.schemas.common import BookingId
from app.schemas.response import BookingRequest, BookingResponse, BookingsResponse
from app.utils.time import now_ist

router = APIRouter(prefix="/v1", tags=["booking"])


@router.post(
    "/book",
    response_model=BookingResponse,
    dependencies=[Depends(user_limit("book", "BOOK_RATE_LIMIT_PER_MIN"))],
)
async def book(body: BookingRequest, user: UserDep, session: SessionDep) -> BookingResponse:
    return await booking_agent.run(body, session, user.id, now_ist())


@router.get("/bookings", response_model=BookingsResponse)
async def list_bookings(
    user: UserDep,
    session: SessionDep,
    when: Annotated[Literal["upcoming", "past", "all"], Query()] = "all",
) -> BookingsResponse:
    now = now_ist()
    rows = await store.list_bookings(session, user.id, when, now)
    return BookingsResponse(bookings=[booking_agent.response_from_row(b, now, rated) for b, rated in rows])


@router.get("/bookings/{booking_id}", response_model=BookingResponse)
async def get_booking(booking_id: BookingId, user: UserDep, session: SessionDep) -> BookingResponse:
    found = await store.get_booking(session, user.id, booking_id)
    if found is None:
        raise NotFound("Booking not found")
    return booking_agent.response_from_row(found[0], now_ist(), found[1])
