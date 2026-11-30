"""PostgreSQL + PostGIS access: async SQLAlchemy 2 engine/sessions and every table (Backend Guide §5).

The engine is created lazily so importing this module never needs the psycopg driver (the Windows dev venv
cannot load libpq; DB work runs in Docker/CI). Geometry columns are SRID 4326; spatial (GIST) and trigram
(GIN) indexes are declared here and created by the Alembic migration with the same names.

Privacy (CLAUDE.md rule 10): users store only phone_hash; crowd_feedback and route_choices have no user id;
every other user-owned row cascades on user delete ("Delete my data").
"""

from __future__ import annotations

import datetime as dt
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY as PG_ARRAY
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.config import get_settings

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

CITIES_SQL = "('pune', 'mumbai', 'nashik')"
# IMMUTABLE wrapper so a trigram index can cover text[] aliases (array_to_string itself is only STABLE).
ALIASES_TEXT_FN = "travel_immutable_array_to_string"


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _point() -> Geometry:
    return Geometry(geometry_type="POINT", srid=4326, spatial_index=False)


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def _city_check() -> CheckConstraint:
    return CheckConstraint(f"city IN {CITIES_SQL}", name="city")


def _trgm(name: str, column: str) -> Index:
    """GIN trigram index; the operator class goes in postgresql_ops so Alembic can compare it."""
    return Index(name, column, postgresql_using="gin", postgresql_ops={column: "gin_trgm_ops"})


# ================================================================== users and requests
class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # u_...
    phone_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    language: Mapped[str] = mapped_column(String(2), server_default="en", nullable=False)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (CheckConstraint("language IN ('en', 'hi', 'mr')", name="language"),)


class UserPreferences(Base):
    __tablename__ = "user_preferences"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    weights: Mapped[dict[str, float] | None] = mapped_column(JSONB)
    max_walk_m: Mapped[int] = mapped_column(Integer, server_default="800", nullable=False)
    night_mode: Mapped[str] = mapped_column(String(4), server_default="auto", nullable=False)
    voice_replies: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    __table_args__ = (CheckConstraint("night_mode IN ('auto', 'on', 'off')", name="night_mode"),)


class DeviceToken(Base):
    """(+) FCM push tokens."""

    __tablename__ = "device_tokens"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    fcm_token: Mapped[str] = mapped_column(Text, primary_key=True)
    created_at: Mapped[datetime] = _created_at()


class RefreshToken(Base):
    """(+) Issued refresh tokens (by JWT id). Rotated on every /v1/auth/refresh; a revoked token presented
    again revokes the user's whole set (token theft). Added in revision 0003; cascades on user delete."""

    __tablename__ = "refresh_tokens"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (Index("ix_refresh_tokens_user_id", "user_id"),)


class SavedPlace(Base):
    """(+) A user's saved places ("college", "home", "work" ...): lets "reach college" resolve without asking.

    Added in revision 0002. User-owned: removed by Delete my data (cascade)."""

    __tablename__ = "saved_places"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    label: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[str | None] = mapped_column(String(8))
    geom: Mapped[Any] = mapped_column(_point(), nullable=False)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (CheckConstraint(f"city IS NULL OR city IN {CITIES_SQL}", name="city"),)


class PlanRequest(Base):
    """One row per /v1/plan call. Kept 90 days (retention)."""

    __tablename__ = "plan_requests"

    request_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    input_type: Mapped[str] = mapped_column(String(8), nullable=False)
    language: Mapped[str | None] = mapped_column(String(2))
    parsed_request: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(8), nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    warnings: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}", nullable=False)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        CheckConstraint("input_type IN ('text', 'voice', 'form')", name="input_type"),
        CheckConstraint("status IN ('ok', 'clarify', 'error')", name="status"),
        Index("ix_plan_requests_user_id", "user_id"),
        Index("ix_plan_requests_created_at", "created_at"),
    )


class PlanResult(Base):
    """Response + journeys so booking can find a journey. Kept 24 hours (expires_at)."""

    __tablename__ = "plan_results"

    request_id: Mapped[str] = mapped_column(
        ForeignKey("plan_requests.request_id", ondelete="CASCADE"), primary_key=True
    )
    response: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    journeys: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (Index("ix_plan_results_expires_at", "expires_at"),)


# ================================================================== bookings, choices, feedback, alerts
class Booking(Base):
    __tablename__ = "bookings"

    booking_id: Mapped[str] = mapped_column(String(32), primary_key=True)  # b_...
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    journey_id: Mapped[str] = mapped_column(String(64), nullable=False)
    passengers: Mapped[int] = mapped_column(SmallInteger, server_default="1", nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)
    total_cost_inr: Mapped[float] = mapped_column(Float, nullable=False)
    qr_payload: Mapped[str] = mapped_column(Text, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_to: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = _created_at()
    # (+) revision 0004: the journey copied at booking time (plan_results expires after 24 h)
    journey: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    route_ids: Mapped[list[str]] = mapped_column(PG_ARRAY(Text), server_default="{}", nullable=False)
    trip_ids: Mapped[list[str]] = mapped_column(PG_ARRAY(Text), server_default="{}", nullable=False)
    arrive_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # the user's deadline
    city: Mapped[str | None] = mapped_column(String(8))

    __table_args__ = (
        CheckConstraint("status IN ('confirmed', 'cancelled')", name="status"),
        CheckConstraint("passengers BETWEEN 1 AND 4", name="passengers"),
        Index("ix_bookings_user_id", "user_id"),
        Index("ix_bookings_request_id", "request_id"),
        Index("ix_bookings_route_ids", "route_ids", postgresql_using="gin"),
        Index("ix_bookings_valid_to", "valid_to"),
    )


class RouteChoice(Base):
    """Which route users pick (D16). No user id."""

    __tablename__ = "route_choices"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    chosen_journey_id: Mapped[str] = mapped_column(String(64), nullable=False)
    rank_position: Mapped[int | None] = mapped_column(SmallInteger)
    weights: Mapped[dict[str, float] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (Index("ix_route_choices_request_id", "request_id"),)


class CrowdFeedback(Base):
    """Crowd taps (D10), the ML person's main crowd training data. **No user id.**"""

    __tablename__ = "crowd_feedback"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    city: Mapped[str] = mapped_column(String(8), nullable=False)
    route_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stop_id: Mapped[str] = mapped_column(String(64), nullable=False)
    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    crowd: Mapped[str] = mapped_column(String(8), nullable=False)
    could_board: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        _city_check(),
        CheckConstraint("crowd IN ('Empty', 'Seats', 'Standing', 'Packed')", name="crowd"),
        Index("ix_crowd_feedback_route_id_stop_id_time", "route_id", "stop_id", "time"),
        Index("ix_crowd_feedback_created_at", "created_at"),
    )


class TripRating(Base):
    __tablename__ = "trip_ratings"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    booking_id: Mapped[str] = mapped_column(
        ForeignKey("bookings.booking_id", ondelete="CASCADE"), nullable=False
    )
    stars: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        CheckConstraint("stars BETWEEN 1 AND 5", name="stars"),
        Index("ix_trip_ratings_booking_id", "booking_id"),
    )


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # a_...
    booking_id: Mapped[str] = mapped_column(
        ForeignKey("bookings.booking_id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_action: Mapped[str | None] = mapped_column(String(32))
    read: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (Index("ix_alerts_booking_id_read", "booking_id", "read"),)


class ModelCallLog(Base):
    __tablename__ = "model_call_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    request_id: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(16), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(64))
    used_stub: Mapped[bool] = mapped_column(Boolean, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        Index("ix_model_call_log_request_id", "request_id"),
        Index("ix_model_call_log_model_created_at", "model", "created_at"),
    )


# ================================================================== GTFS-derived and reference data
class Stop(Base):
    __tablename__ = "stops"

    stop_id: Mapped[str] = mapped_column(String(64), primary_key=True)  # PUN:S_2231
    city: Mapped[str] = mapped_column(String(8), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    name_hi: Mapped[str | None] = mapped_column(Text)
    name_mr: Mapped[str | None] = mapped_column(Text)
    geom: Mapped[Any] = mapped_column(_point(), nullable=False)
    stop_type: Mapped[str] = mapped_column(String(8), server_default="other", nullable=False)

    __table_args__ = (
        _city_check(),
        CheckConstraint("stop_type IN ('college', 'it_park', 'station', 'other')", name="stop_type"),
        Index("ix_stops_geom", "geom", postgresql_using="gist"),
        _trgm("ix_stops_name_trgm", "name"),
        _trgm("ix_stops_name_hi_trgm", "name_hi"),
        _trgm("ix_stops_name_mr_trgm", "name_mr"),
    )


class Route(Base):
    __tablename__ = "routes"

    route_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    city: Mapped[str] = mapped_column(String(8), nullable=False)
    short_name: Mapped[str | None] = mapped_column(String(32))
    mode: Mapped[str] = mapped_column(String(8), nullable=False)
    bus_type: Mapped[str | None] = mapped_column(String(16))

    __table_args__ = (_city_check(), CheckConstraint("mode IN ('bus', 'metro', 'train')", name="mode"))


class Headway(Base):
    """Median gap between buses per route, stop, hour and day type (feeds prev/next_bus_gap_min)."""

    __tablename__ = "headways"

    route_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    stop_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    hour: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    day_type: Mapped[str] = mapped_column(String(8), primary_key=True)
    median_gap_min: Mapped[float] = mapped_column(Float, nullable=False)

    __table_args__ = (
        CheckConstraint("hour BETWEEN 0 AND 23", name="hour"),
        CheckConstraint("day_type IN ('weekday', 'saturday', 'sunday', 'holiday')", name="day_type"),
    )


class Gazetteer(Base):
    """Landmark search (D5), trigram indexed on all names and aliases."""

    __tablename__ = "gazetteer"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    city: Mapped[str] = mapped_column(String(8), nullable=False)
    name_en: Mapped[str] = mapped_column(Text, nullable=False)
    name_hi: Mapped[str | None] = mapped_column(Text)
    name_mr: Mapped[str | None] = mapped_column(Text)
    aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}", nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    geom: Mapped[Any] = mapped_column(_point(), nullable=False)

    __table_args__ = (
        _city_check(),
        Index("ix_gazetteer_geom", "geom", postgresql_using="gist"),
        _trgm("ix_gazetteer_name_en_trgm", "name_en"),
        _trgm("ix_gazetteer_name_hi_trgm", "name_hi"),
        _trgm("ix_gazetteer_name_mr_trgm", "name_mr"),
    )


# Trigram index over all aliases: an expression index needs the column object, so it follows the class.
Index(
    "ix_gazetteer_aliases_trgm",
    getattr(func, ALIASES_TEXT_FN)(Gazetteer.__table__.c.aliases).label("aliases_text"),
    postgresql_using="gin",
    postgresql_ops={"aliases_text": "gin_trgm_ops"},
)


class AutoStand(Base):
    __tablename__ = "auto_stands"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    city: Mapped[str] = mapped_column(String(8), nullable=False)
    name: Mapped[str | None] = mapped_column(Text)
    geom: Mapped[Any] = mapped_column(_point(), nullable=False)

    __table_args__ = (_city_check(), Index("ix_auto_stands_geom", "geom", postgresql_using="gist"))


class FareRule(Base):
    """D4 fare rules. kind/max_km/base_km/source are additive columns for slab fares and provenance."""

    __tablename__ = "fare_rules"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    city: Mapped[str] = mapped_column(String(8), nullable=False)
    mode: Mapped[str] = mapped_column(String(8), nullable=False)
    base_fare: Mapped[float] = mapped_column(Float, nullable=False)
    per_km: Mapped[float | None] = mapped_column(Float)
    night_pct: Mapped[float] = mapped_column(Float, server_default="0", nullable=False)
    min_fare: Mapped[float | None] = mapped_column(Float)
    effective_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    kind: Mapped[str] = mapped_column(String(8), server_default="meter", nullable=False)
    max_km: Mapped[float | None] = mapped_column(Float)
    base_km: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        _city_check(),
        CheckConstraint("mode IN ('bus', 'metro', 'train', 'auto', 'taxi', 'cab')", name="mode"),
        CheckConstraint("kind IN ('slab', 'meter')", name="kind"),
        Index("ix_fare_rules_city_mode", "city", "mode"),
    )


class HolidayEvent(Base):
    """is_holiday and event_flag (D7). city NULL = all cities."""

    __tablename__ = "holidays_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    city: Mapped[str | None] = mapped_column(String(8))
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    event_flag: Mapped[str] = mapped_column(String(32), server_default="none", nullable=False)

    __table_args__ = (
        CheckConstraint(f"city IS NULL OR city IN {CITIES_SQL}", name="city"),
        Index("ix_holidays_events_date_city", "date", "city"),
    )


class OsmFeature(Base):
    """(+) OSM features for safety and accessibility (street lamps, police, footways, kerbs, ...)."""

    __tablename__ = "osm_features"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    city: Mapped[str] = mapped_column(String(8), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    geom: Mapped[Any] = mapped_column(Geometry(srid=4326, spatial_index=False), nullable=False)
    tags: Mapped[dict[str, str] | None] = mapped_column(JSONB)

    __table_args__ = (
        _city_check(),
        Index("ix_osm_features_geom", "geom", postgresql_using="gist"),
        Index("ix_osm_features_city_kind", "city", "kind"),
    )


TABLE_NAMES = tuple(sorted(Base.metadata.tables))


def include_object(obj: Any, name: str | None, type_: str, reflected: bool, compare_to: Any) -> bool:
    """Alembic filter: only this app's tables (PostGIS adds spatial_ref_sys and tiger/topology itself)."""
    if type_ == "table":
        return name in Base.metadata.tables
    return True


# ================================================================== engine and sessions
_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def create_engine(url: str | None = None, **kwargs: Any) -> AsyncEngine:
    # hide_parameters: SQL errors are logged, and parameters hold phone hashes and coordinates
    return create_async_engine(
        url or get_settings().DATABASE_URL, pool_pre_ping=True, hide_parameters=True, **kwargs
    )


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        _engine = create_engine()
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    global _sessionmaker
    if _sessionmaker is None:
        _sessionmaker = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _sessionmaker


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Session that commits on success and rolls back on error."""
    async with get_sessionmaker()() as session:
        try:
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency."""
    async with session_scope() as session:
        yield session


async def dispose_engine() -> None:
    global _engine, _sessionmaker
    if _engine is not None:
        await _engine.dispose()
    _engine, _sessionmaker = None, None
