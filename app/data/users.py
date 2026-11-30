"""(+) Users, preferences, saved places, refresh tokens and Delete my data (Backend Guide §5, §13).

Privacy: users hold only phone_hash. Delete my data removes the users row; every user-owned table cascades
(user_preferences, saved_places, device_tokens, refresh_tokens, plan_requests -> plan_results,
bookings -> trip_ratings and alerts). crowd_feedback and route_choices carry no user id and are untouched.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any

from geoalchemy2.elements import WKTElement
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.data import db
from app.schemas.common import DEFAULT_WEIGHTS

SAVED_LABELS = ("home", "college", "work")


def new_user_id() -> str:
    return f"u_{secrets.token_hex(6)}"


async def get_or_create_user(
    session: AsyncSession, phone_hash: str, language: str | None
) -> tuple[str, bool]:
    """(user_id, created). Concurrent first logins for one number end with one row (ON CONFLICT)."""
    uid = new_user_id()
    inserted = (
        await session.execute(
            pg_insert(db.User)
            .values(id=uid, phone_hash=phone_hash, language=language or "en")
            .on_conflict_do_nothing(index_elements=["phone_hash"])
            .returning(db.User.id)
        )
    ).scalar_one_or_none()
    if inserted is not None:
        await session.execute(
            pg_insert(db.UserPreferences)
            .values(user_id=uid, weights=dict(DEFAULT_WEIGHTS))
            .on_conflict_do_nothing(index_elements=["user_id"])
        )
        return uid, True
    existing = (
        await session.execute(select(db.User.id).where(db.User.phone_hash == phone_hash))
    ).scalar_one()
    return existing, False


# ---------------------------------------------------------------- refresh tokens
async def store_refresh_token(session: AsyncSession, user_id: str, jti: str, exp: int) -> None:
    await session.execute(
        pg_insert(db.RefreshToken).values(
            jti=jti, user_id=user_id, expires_at=datetime.fromtimestamp(exp, UTC)
        )
    )


async def consume_refresh_token(session: AsyncSession, user_id: str, jti: str) -> str:
    """Revoke the token for rotation. Returns 'ok', 'unknown', 'expired' or 'reused' (theft: all revoked)."""
    row = (
        await session.execute(
            select(db.RefreshToken).where(db.RefreshToken.jti == jti, db.RefreshToken.user_id == user_id)
        )
    ).scalar_one_or_none()
    if row is None:
        return "unknown"
    now = datetime.now(UTC)
    if row.revoked_at is not None:
        await revoke_all_refresh_tokens(session, user_id)
        return "reused"
    if row.expires_at <= now:
        return "expired"
    if not await revoke_refresh_token(session, user_id, jti):
        # revoked between the read and here: the same token was presented twice at once
        await revoke_all_refresh_tokens(session, user_id)
        return "reused"
    return "ok"


async def revoke_refresh_token(session: AsyncSession, user_id: str, jti: str) -> bool:
    """Revoke one token; True only for the caller that actually revoked it."""
    revoked = await session.execute(
        update(db.RefreshToken)
        .where(
            db.RefreshToken.jti == jti,
            db.RefreshToken.user_id == user_id,
            db.RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=func.now())
        .returning(db.RefreshToken.jti)
    )
    return revoked.scalar_one_or_none() is not None


async def revoke_all_refresh_tokens(session: AsyncSession, user_id: str) -> None:
    await session.execute(
        update(db.RefreshToken)
        .where(db.RefreshToken.user_id == user_id, db.RefreshToken.revoked_at.is_(None))
        .values(revoked_at=func.now())
    )


# ---------------------------------------------------------------- preferences
async def get_preferences(session: AsyncSession, user_id: str) -> dict[str, Any]:
    p = (
        await session.execute(select(db.UserPreferences).where(db.UserPreferences.user_id == user_id))
    ).scalar_one_or_none()
    language = (await session.execute(select(db.User.language).where(db.User.id == user_id))).scalar_one()
    prefs: dict[str, Any] = {
        "weights": dict(DEFAULT_WEIGHTS),
        "max_walk_m": 800,
        "language": language,
        "night_mode": "auto",
        "voice_replies": False,
    }
    if p is not None:
        prefs.update(
            weights=p.weights or dict(DEFAULT_WEIGHTS),
            max_walk_m=p.max_walk_m,
            night_mode=p.night_mode,
            voice_replies=p.voice_replies,
        )
    prefs["saved_places"] = await get_saved_places(session, user_id)
    return prefs


async def put_preferences(
    session: AsyncSession,
    user_id: str,
    *,
    weights: dict[str, float],
    max_walk_m: int,
    language: str,
    night_mode: str,
    voice_replies: bool,
) -> None:
    values = {
        "weights": weights,
        "max_walk_m": max_walk_m,
        "night_mode": night_mode,
        "voice_replies": voice_replies,
    }
    await session.execute(
        pg_insert(db.UserPreferences)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    await session.execute(update(db.User).where(db.User.id == user_id).values(language=language))


async def get_saved_places(session: AsyncSession, user_id: str) -> dict[str, dict[str, Any]]:
    rows = await session.execute(
        select(
            db.SavedPlace.label,
            db.SavedPlace.name,
            db.SavedPlace.city,
            func.ST_Y(db.SavedPlace.geom).label("lat"),
            func.ST_X(db.SavedPlace.geom).label("lon"),
        )
        .where(db.SavedPlace.user_id == user_id, db.SavedPlace.label.in_(SAVED_LABELS))
        .order_by(db.SavedPlace.label)
    )
    return {r.label: {"name": r.name, "lat": float(r.lat), "lon": float(r.lon), "city": r.city} for r in rows}


async def replace_saved_places(
    session: AsyncSession, user_id: str, places: dict[str, dict[str, Any] | None]
) -> None:
    """Set home/college/work to exactly `places` (missing or None labels are removed)."""
    await session.execute(
        delete(db.SavedPlace).where(db.SavedPlace.user_id == user_id, db.SavedPlace.label.in_(SAVED_LABELS))
    )
    for label in SAVED_LABELS:
        p = places.get(label)
        if p is None:
            continue
        await session.execute(
            pg_insert(db.SavedPlace).values(
                user_id=user_id,
                label=label,
                name=p["name"],
                city=p["city"],
                geom=WKTElement(f"POINT({p['lon']} {p['lat']})", srid=4326),
            )
        )


# ---------------------------------------------------------------- devices
async def add_device_token(session: AsyncSession, user_id: str, fcm_token: str) -> None:
    """One phone belongs to the account that last registered it: another user's trip alerts must not reach
    it after a different person signs in."""
    await session.execute(
        delete(db.DeviceToken).where(db.DeviceToken.fcm_token == fcm_token, db.DeviceToken.user_id != user_id)
    )
    await session.execute(
        pg_insert(db.DeviceToken).values(user_id=user_id, fcm_token=fcm_token).on_conflict_do_nothing()
    )


# ---------------------------------------------------------------- Delete my data
async def request_ids(session: AsyncSession, user_id: str) -> list[str]:
    """The user's plan requests (their Redis entries are removed with the account)."""
    rows = await session.execute(select(db.PlanRequest.request_id).where(db.PlanRequest.user_id == user_id))
    return list(rows.scalars())


async def delete_user(session: AsyncSession, user_id: str) -> bool:
    """Remove the user and, by cascade, every user-owned row. Anonymous tables are not touched."""
    deleted = (
        await session.execute(delete(db.User).where(db.User.id == user_id).returning(db.User.id))
    ).scalar_one_or_none()
    return deleted is not None
