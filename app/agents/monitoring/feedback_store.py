"""Agent 9 step 1: store crowd feedback and trip ratings (Backend Guide §6 POST /v1/feedback, §9 Agent 9).

crowd_feedback rows never carry a user id (CLAUDE.md rule 10); city comes from the route_id prefix. A rating
is accepted only for a booking that belongs to the caller, and goes to trip_ratings.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.data import db
from app.schemas.response import CrowdFeedback, RatingRequest


async def save_crowd_feedback(session: AsyncSession, fb: CrowdFeedback) -> int:
    """Insert one anonymous crowd tap; returns its row id."""
    row_id = (
        await session.execute(
            pg_insert(db.CrowdFeedback)
            .values(
                city=fb.city,
                route_id=fb.route_id,
                stop_id=fb.stop_id,
                time=fb.time,
                crowd=fb.crowd,
                could_board=fb.could_board,
            )
            .returning(db.CrowdFeedback.id)
        )
    ).scalar_one()
    return int(row_id)


async def user_owns_booking(session: AsyncSession, user_id: str, booking_id: str) -> bool:
    found = (
        await session.execute(
            select(db.Booking.booking_id).where(
                db.Booking.booking_id == booking_id, db.Booking.user_id == user_id
            )
        )
    ).scalar_one_or_none()
    return found is not None


async def save_rating(session: AsyncSession, rating: RatingRequest) -> None:
    await session.execute(pg_insert(db.TripRating).values(booking_id=rating.booking_id, stars=rating.stars))
