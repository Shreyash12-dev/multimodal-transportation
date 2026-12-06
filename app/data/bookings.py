"""(+) Bookings, route choices and alerts in Postgres (Backend Guide §5; Agents 8 and 9).

route_choices never carry a user id (CLAUDE.md rule 10). Bookings and alerts belong to a user and go with
Delete my data (cascade). Functions take a session and do not commit (the caller owns the transaction).
"""

from __future__ import annotations

import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.data import db


@dataclass(frozen=True)
class PlanForBooking:
    user_id: str | None
    response: dict[str, Any]
    journeys: list[dict[str, Any]]
    parsed: dict[str, Any] | None


async def load_plan(session: AsyncSession, request_id: str, now: datetime) -> PlanForBooking | None:
    """The stored plan if its result has not expired (plan_results lives 24 h)."""
    row = (
        await session.execute(
            select(
                db.PlanRequest.user_id,
                db.PlanRequest.parsed_request,
                db.PlanResult.response,
                db.PlanResult.journeys,
            )
            .join(db.PlanResult, db.PlanResult.request_id == db.PlanRequest.request_id)
            .where(db.PlanRequest.request_id == request_id, db.PlanResult.expires_at > now)
        )
    ).one_or_none()
    if row is None:
        return None
    return PlanForBooking(row.user_id, row.response, row.journeys, row.parsed_request)


async def find_booking(
    session: AsyncSession, user_id: str, request_id: str, journey_id: str
) -> db.Booking | None:
    """An existing confirmed booking of this plan option (safe retry of POST /v1/book)."""
    result = await session.execute(
        select(db.Booking).where(
            db.Booking.user_id == user_id,
            db.Booking.request_id == request_id,
            db.Booking.journey_id == journey_id,
            db.Booking.status == "confirmed",
        )
    )
    return result.scalars().first()


async def insert_booking(session: AsyncSession, values: dict[str, Any]) -> None:
    await session.execute(pg_insert(db.Booking).values(**values))


async def insert_route_choice(
    session: AsyncSession,
    request_id: str,
    journey_id: str,
    rank_position: int | None,
    weights: dict[str, float] | None,
) -> None:
    """D16: which option the user picked. No user id."""
    await session.execute(
        pg_insert(db.RouteChoice).values(
            request_id=request_id, chosen_journey_id=journey_id, rank_position=rank_position, weights=weights
        )
    )


def _rated() -> Any:
    return exists().where(db.TripRating.booking_id == db.Booking.booking_id)


async def list_bookings(
    session: AsyncSession, user_id: str, when: str, now: datetime
) -> list[tuple[db.Booking, bool]]:
    """(booking, rated). upcoming: not finished yet (valid_to >= now), soonest first; past: newest first."""
    q = select(db.Booking, _rated().label("rated")).where(db.Booking.user_id == user_id)
    if when == "upcoming":
        q = q.where(db.Booking.valid_to >= now).order_by(db.Booking.valid_from)
    elif when == "past":
        q = q.where(db.Booking.valid_to < now).order_by(db.Booking.valid_from.desc())
    else:
        q = q.order_by(db.Booking.valid_from.desc())
    rows = (await session.execute(q)).all()
    return [(row[0], bool(row[1])) for row in rows]


async def get_booking(session: AsyncSession, user_id: str, booking_id: str) -> tuple[db.Booking, bool] | None:
    row = (
        await session.execute(
            select(db.Booking, _rated().label("rated")).where(
                db.Booking.booking_id == booking_id, db.Booking.user_id == user_id
            )
        )
    ).one_or_none()
    return (row[0], bool(row[1])) if row is not None else None


# ---------------------------------------------------------------- monitoring
ACTIVE_BEFORE_MIN = 60  # a booking counts as active from 60 min before valid_from until valid_to


@dataclass(frozen=True)
class ActiveBooking:
    booking_id: str
    user_id: str | None
    language: str | None
    journey: dict[str, Any] | None
    route_ids: list[str]
    trip_ids: list[str]
    arrive_by: datetime | None
    valid_from: datetime
    valid_to: datetime


async def active_bookings(
    session: AsyncSession,
    now: datetime,
    route_ids: Sequence[str] | None = None,
    booking_id: str | None = None,
) -> list[ActiveBooking]:
    """Confirmed bookings travelling now or within the next hour, optionally on any of route_ids."""
    conds = [
        db.Booking.status == "confirmed",
        db.Booking.valid_to >= now,
        db.Booking.valid_from <= now + timedelta(minutes=ACTIVE_BEFORE_MIN),
    ]
    if route_ids:
        conds.append(db.Booking.route_ids.overlap(list(route_ids)))
    if booking_id:
        conds.append(db.Booking.booking_id == booking_id)
    rows = await session.execute(
        select(db.Booking, db.User.language)
        .outerjoin(db.User, db.User.id == db.Booking.user_id)
        .where(and_(*conds))
    )
    return [
        ActiveBooking(
            b.booking_id,
            b.user_id,
            lang,
            b.journey,
            list(b.route_ids or []),
            list(b.trip_ids or []),
            b.arrive_by,
            b.valid_from,
            b.valid_to,
        )
        for b, lang in rows.all()
    ]


async def alert_exists(session: AsyncSession, booking_id: str, alert_type: str, message: str) -> bool:
    """The same alert was already given for this booking (never repeat a message)."""
    found = await session.execute(
        select(func.count())
        .select_from(db.Alert)
        .where(db.Alert.booking_id == booking_id, db.Alert.type == alert_type, db.Alert.message == message)
    )
    return int(found.scalar_one()) > 0


async def insert_alert(
    session: AsyncSession, booking_id: str, alert_type: str, message: str, suggested_action: str | None
) -> db.Alert:
    alert = db.Alert(
        id=f"a_{secrets.token_hex(6)}",
        booking_id=booking_id,
        type=alert_type,
        message=message,
        suggested_action=suggested_action,
    )
    session.add(alert)
    await session.flush()
    return alert


async def unread_alerts(
    session: AsyncSession, booking_id: str, mark_read: bool = False, include_read: bool = False
) -> list[db.Alert]:
    """Alerts of a booking, oldest first: unread only unless include_read. Reading never marks them read
    unless asked (Known issue 72: the app acknowledges each alert it has kept, POST /v1/alerts/{id}/read)."""
    query = select(db.Alert).where(db.Alert.booking_id == booking_id)
    if not include_read:
        query = query.where(db.Alert.read.is_(False))
    result = await session.execute(query.order_by(db.Alert.created_at))
    alerts = list(result.scalars().all())
    if mark_read and alerts:
        await session.execute(
            update(db.Alert).where(db.Alert.id.in_([a.id for a in alerts])).values(read=True)
        )
    return alerts


async def mark_alert_read(session: AsyncSession, user_id: str, alert_id: str) -> bool:
    """Mark one alert of one of the user's bookings read; False when there is no such alert for this user."""
    row = (
        await session.execute(
            select(db.Alert.id)
            .join(db.Booking, db.Booking.booking_id == db.Alert.booking_id)
            .where(db.Alert.id == alert_id, db.Booking.user_id == user_id)
        )
    ).scalar_one_or_none()
    if row is None:
        return False
    await session.execute(update(db.Alert).where(db.Alert.id == alert_id).values(read=True))
    return True


async def device_tokens(session: AsyncSession, user_id: str) -> list[str]:
    rows = await session.execute(select(db.DeviceToken.fcm_token).where(db.DeviceToken.user_id == user_id))
    return [str(t) for t in rows.scalars().all()]


async def delete_device_tokens(session: AsyncSession, tokens: Sequence[str]) -> None:
    """Tokens FCM reports as unregistered."""
    if tokens:
        from sqlalchemy import delete

        await session.execute(delete(db.DeviceToken).where(db.DeviceToken.fcm_token.in_(list(tokens))))
