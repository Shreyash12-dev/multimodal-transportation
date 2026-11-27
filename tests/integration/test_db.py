"""Database against the docker PostGIS (marker needs_services): migration applied, models match it, PostGIS
distance and trigram search work, retention and cascades behave, model_call_log is written."""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timedelta
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from geoalchemy2 import WKTElement
from sqlalchemy import delete, func, inspect, select, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.clients.model_client import CallRecord, db_call_logger
from app.data import db
from app.data.retention import purge_expired_plan_results, purge_old_plan_requests
from app.utils.time import IST

pytestmark = pytest.mark.needs_services

NOW = datetime(2026, 11, 10, 7, 40, tzinfo=IST)


def pt(lat: float, lon: float) -> WKTElement:
    return WKTElement(f"POINT({lon} {lat})", srid=4326)


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371008.8 * math.asin(math.sqrt(h))


# ---------------------------------------------------------------- schema
async def test_extensions_tables_and_revision(conn: AsyncConnection) -> None:
    ext = (await conn.execute(text("SELECT extname FROM pg_extension"))).scalars().all()
    assert {"postgis", "pg_trgm"} <= set(ext)
    tables = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    assert set(db.TABLE_NAMES) <= tables
    assert len(db.TABLE_NAMES) == 21  # 19 from 0001 + saved_places (0002) + refresh_tokens (0003)
    rev = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
    assert rev == "0004_booking_journey"


async def test_all_declared_indexes_exist(conn: AsyncConnection) -> None:
    rows = await conn.execute(text("SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'"))
    defs = {name: definition for name, definition in rows.all()}
    for table in db.Base.metadata.tables.values():
        for ix in table.indexes:
            assert ix.name in defs, f"missing index {ix.name}"
    assert "USING gist (geom)" in defs["ix_stops_geom"]
    assert "gin_trgm_ops" in defs["ix_gazetteer_aliases_trgm"]
    assert "travel_immutable_array_to_string(aliases)" in defs["ix_gazetteer_aliases_trgm"]
    assert "(route_id, stop_id, hour, day_type)" in defs["pk_headways"]


async def test_models_match_migrated_schema(conn: AsyncConnection) -> None:
    def diff(sync_conn: Any) -> list[Any]:
        ctx = MigrationContext.configure(
            sync_conn, opts={"include_object": db.include_object, "compare_type": True}
        )
        return list(compare_metadata(ctx, db.Base.metadata))

    assert await conn.run_sync(diff) == []


def test_no_user_id_on_anonymous_tables() -> None:
    for name in ("crowd_feedback", "route_choices"):
        assert "user_id" not in db.Base.metadata.tables[name].columns


# ---------------------------------------------------------------- PostGIS
async def test_postgis_distance_and_nearest(session: AsyncSession) -> None:
    hinjewadi, coep, swargate = (18.5913, 73.7389), (18.5293, 73.8568), (18.5018, 73.8636)
    session.add_all(
        [
            db.Stop(stop_id="PUN:T_HIN", city="pune", name="Hinjewadi Phase 1", geom=pt(*hinjewadi)),
            db.Stop(
                stop_id="PUN:T_COEP", city="pune", name="COEP Hostel", geom=pt(*coep), stop_type="college"
            ),
            db.Stop(
                stop_id="PUN:T_SWG", city="pune", name="Swargate", geom=pt(*swargate), stop_type="station"
            ),
        ]
    )
    await session.flush()
    origin = func.ST_SetSRID(func.ST_MakePoint(hinjewadi[1], hinjewadi[0]), 4326)
    meters = func.ST_Distance(func.Geography(db.Stop.geom), func.Geography(origin))
    rows = (
        await session.execute(
            select(db.Stop.stop_id, meters)
            .where(db.Stop.stop_id.like("PUN:T_%"))
            .order_by(db.Stop.geom.op("<->")(origin))
        )
    ).all()
    assert [r[0] for r in rows] == ["PUN:T_HIN", "PUN:T_COEP", "PUN:T_SWG"]
    assert rows[0][1] == pytest.approx(0, abs=0.01)
    assert rows[1][1] == pytest.approx(haversine_m(hinjewadi, coep), rel=0.005)  # ~14 km
    within = await session.execute(
        select(func.count()).where(
            db.Stop.stop_id.like("PUN:T_%"),
            func.ST_DWithin(func.Geography(db.Stop.geom), func.Geography(origin), 15000),
        )
    )
    assert within.scalar_one() == 2


# ---------------------------------------------------------------- trigram search
async def test_trigram_search_names_aliases_and_marathi(session: AsyncSession) -> None:
    session.add_all(
        [
            db.Gazetteer(city="pune", name_en="Dagdusheth Halwai Ganpati Temple", name_mr="दगडूशेठ हलवाई गणपती",
                         aliases=["Dagdu Sheth Ganpati", "Shrimant Dagdusheth"], kind="landmark",
                         geom=pt(18.5164, 73.8561)),
            db.Gazetteer(city="pune", name_en="College of Engineering Pune", aliases=["COEP"], kind="college",
                         geom=pt(18.5293, 73.8568)),
            db.Gazetteer(city="pune", name_en="Swargate Bus Stand", kind="station",
                         geom=pt(18.5018, 73.8636)),
        ]
    )  # fmt: skip
    await session.flush()

    async def best(column: Any, query: str) -> str | None:
        stmt = (
            select(db.Gazetteer.name_en)
            .where(column.op("%")(query))
            .order_by(func.similarity(column, query).desc())
            .limit(1)
        )
        return (await session.execute(stmt)).scalar_one_or_none()

    assert await best(db.Gazetteer.name_en, "dagdusheth ganpati") == "Dagdusheth Halwai Ganpati Temple"
    assert await best(db.Gazetteer.name_en, "swargate stand") == "Swargate Bus Stand"
    assert await best(db.Gazetteer.name_mr, "दगडूशेठ गणपती") == "Dagdusheth Halwai Ganpati Temple"
    aliases = func.travel_immutable_array_to_string(db.Gazetteer.aliases)
    assert await best(aliases, "coep") == "College of Engineering Pune"
    assert await best(aliases, "dagdu sheth") == "Dagdusheth Halwai Ganpati Temple"

    session.add(
        db.Stop(stop_id="PUN:T_SHV", city="pune", name="Shivajinagar Station", geom=pt(18.5314, 73.8446))
    )
    await session.flush()
    stop = await session.execute(
        select(db.Stop.stop_id)
        .where(db.Stop.name.op("%")("shivaji nagar"))
        .where(db.Stop.stop_id.like("PUN:T\\_%"))  # only this test's rows (real stops may be loaded)
        .order_by(func.similarity(db.Stop.name, "shivaji nagar").desc())
    )
    assert stop.scalars().first() == "PUN:T_SHV"


# ---------------------------------------------------------------- constraints, cascades, retention
async def test_check_constraints(session: AsyncSession) -> None:
    from sqlalchemy.exc import IntegrityError

    bad = [
        db.CrowdFeedback(city="pune", route_id="PUN:1", stop_id="PUN:S_1", time=NOW, crowd="Full",
                         could_board=True),
        db.CrowdFeedback(city="delhi", route_id="PUN:1", stop_id="PUN:S_1", time=NOW, crowd="Packed",
                         could_board=True),
        db.Headway(route_id="PUN:1", stop_id="PUN:S_1", hour=24, day_type="weekday", median_gap_min=10),
    ]  # fmt: skip
    for row in bad:
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(row)
                await session.flush()


async def test_delete_my_data_cascades(session: AsyncSession) -> None:
    uid = f"u_{uuid.uuid4().hex[:8]}"
    session.add(db.User(id=uid, phone_hash="h" + uid, language="mr"))
    await session.flush()
    session.add_all(
        [
            db.UserPreferences(user_id=uid, weights={"time": 1.0}),
            db.DeviceToken(user_id=uid, fcm_token="tok"),
            db.SavedPlace(user_id=uid, label="college", name="COEP", geom="SRID=4326;POINT(73.8568 18.5293)"),
            db.PlanRequest(request_id=f"r_{uid}", user_id=uid, input_type="text", status="ok"),
            db.Booking(booking_id=f"b_{uid[2:]}", user_id=uid, request_id=f"r_{uid}", journey_id="j_001",
                       status="confirmed", total_cost_inr=35, qr_payload="TKT|b|j", valid_from=NOW,
                       valid_to=NOW + timedelta(hours=2)),
        ]
    )  # fmt: skip
    await session.flush()
    session.add(db.Alert(id=f"a_{uid[2:]}", booking_id=f"b_{uid[2:]}", type="delay", message="late"))
    session.add(db.TripRating(booking_id=f"b_{uid[2:]}", stars=4))
    await session.flush()

    await session.execute(delete(db.User).where(db.User.id == uid))
    for model, col in (
        (db.UserPreferences, db.UserPreferences.user_id),
        (db.DeviceToken, db.DeviceToken.user_id),
        (db.SavedPlace, db.SavedPlace.user_id),
        (db.PlanRequest, db.PlanRequest.user_id),
        (db.Booking, db.Booking.user_id),
    ):
        assert (
            await session.execute(select(func.count()).select_from(model).where(col == uid))
        ).scalar_one() == 0
    left = await session.execute(
        select(func.count()).select_from(db.Alert).where(db.Alert.booking_id == f"b_{uid[2:]}")
    )
    assert left.scalar_one() == 0


async def test_retention(session: AsyncSession) -> None:
    tag = uuid.uuid4().hex[:6]
    old, recent = f"r_old{tag}", f"r_new{tag}"
    session.add_all(
        [
            db.PlanRequest(
                request_id=old, input_type="form", status="ok", created_at=NOW - timedelta(days=91)
            ),
            db.PlanRequest(
                request_id=recent, input_type="form", status="ok", created_at=NOW - timedelta(hours=1)
            ),
        ]
    )
    await session.flush()
    session.add_all(
        [
            db.PlanResult(request_id=old, response={}, journeys=[], expires_at=NOW - timedelta(days=90)),
            db.PlanResult(request_id=recent, response={}, journeys=[], expires_at=NOW - timedelta(minutes=5)),
        ]
    )
    await session.flush()

    assert await purge_expired_plan_results(session, NOW) >= 2
    assert await purge_old_plan_requests(session, NOW) >= 1
    ids = (
        await session.execute(
            select(db.PlanRequest.request_id).where(db.PlanRequest.request_id.in_([old, recent]))
        )
    ).scalars()
    assert set(ids) == {recent}


# ---------------------------------------------------------------- model_call_log
async def test_db_call_logger_writes_row(engine: Any) -> None:
    rid = f"r_log{uuid.uuid4().hex[:8]}"
    await db_call_logger(CallRecord(rid, "crowd", "crowd-v0.1.0-rules", True, 3, None))
    async with engine.begin() as conn:
        row = (
            await conn.execute(
                select(db.ModelCallLog.model, db.ModelCallLog.used_stub).where(
                    db.ModelCallLog.request_id == rid
                )
            )
        ).one()
        assert tuple(row) == ("crowd", True)
        await conn.execute(delete(db.ModelCallLog).where(db.ModelCallLog.request_id == rid))
