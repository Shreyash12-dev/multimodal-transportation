"""DbReferenceData against the docker PostGIS (marker needs_services).

Rows are inserted inside the rolled-back test transaction, in Nashik where no real data is loaded yet,
so the real Pune rows never interfere.
"""

from __future__ import annotations

import contextlib
import datetime as dt
from collections.abc import AsyncIterator
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.data.reference import DbReferenceData

pytestmark = pytest.mark.needs_services

STAND = (20.0000, 73.7800)
STOP = (20.0100, 73.7900)
LINE = [(19.9950, 73.7700), (19.9950, 73.7720)]  # ~210 m east-west


def reference(session: AsyncSession) -> DbReferenceData:
    @contextlib.asynccontextmanager
    async def sessions() -> AsyncIterator[AsyncSession]:
        yield session

    return DbReferenceData(sessions=sessions, timeout_s=5.0)


async def insert(session: AsyncSession) -> None:
    stmts: list[tuple[str, dict[str, Any]]] = [
        (
            "INSERT INTO auto_stands (city, name, geom) VALUES ('nashik', 'Test stand', "
            "ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))",
            {"lat": STAND[0], "lon": STAND[1]},
        ),
        (
            "INSERT INTO stops (stop_id, city, name, geom) VALUES ('NSK:T_1', 'nashik', 'Test stop', "
            "ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))",
            {"lat": STOP[0], "lon": STOP[1]},
        ),
        (
            "INSERT INTO routes (route_id, city, short_name, mode, bus_type) VALUES "
            "('NSK:T9', 'nashik', 'T9', 'bus', 'electric'), ('NSK:T8', 'nashik', 'T8', 'bus', NULL)",
            {},
        ),
        (
            "INSERT INTO headways (route_id, stop_id, hour, day_type, median_gap_min) VALUES "
            "('NSK:T9', 'NSK:T_1', 8, 'weekday', 12), ('NSK:T9', 'NSK:T_1', 7, 'weekday', 20)",
            {},
        ),
        (
            "INSERT INTO holidays_events (date, city, kind, name, event_flag) VALUES "
            "('2031-01-02', 'nashik', 'public_holiday', 'Test day', 'festival')",
            {},
        ),
        # a raised kerb ~11 m north of the line, a footway on it, a wheelchair node 200 m away
        (
            "INSERT INTO osm_features (city, kind, geom, tags) VALUES "
            "('nashik', 'kerb', ST_SetSRID(ST_MakePoint(73.7710, 19.9951), 4326), '{\"kerb\": \"raised\"}'), "
            "('nashik', 'footway', ST_GeomFromText('LINESTRING(73.7700 19.9950, 73.7720 19.9950)', 4326), "
            ' \'{"highway": "footway", "surface": "paving_stones"}\'), '
            "('nashik', 'wheelchair', ST_SetSRID(ST_MakePoint(73.7710, 19.9970), 4326), "
            '\'{"wheelchair": "yes"}\')',
            {},
        ),
    ]
    for sql, params in stmts:
        await session.execute(text(sql), params)


async def test_nearest_auto_stand_distance(session: AsyncSession) -> None:
    await insert(session)
    ref = reference(session)
    near = (STAND[0] + 0.001, STAND[1])  # ~111 m north
    (d,) = await ref.auto_stand_distances([near])
    assert d == pytest.approx(110.6, abs=1.5)
    assert await ref.auto_stand_distances([]) == []


async def test_walk_features_within_radius(session: AsyncSession) -> None:
    await insert(session)
    ref = reference(session)
    (found,) = await ref.walk_features([LINE], radius_m=25)
    kinds = {f.kind: f for f in found}
    assert set(kinds) == {"kerb", "footway"}  # the wheelchair node is 220 m away
    assert kinds["kerb"].tags == {"kerb": "raised"}
    assert kinds["kerb"].distance_m == pytest.approx(11.1, abs=1.0)
    assert kinds["footway"].distance_m == pytest.approx(0, abs=0.5)
    wide, none = await ref.walk_features([LINE, [(19.9, 73.69), (19.9001, 73.69)]], radius_m=300)
    assert "wheelchair" in {f.kind for f in wide} and none == []


async def test_bus_types_headways_stops_and_calendar(session: AsyncSession) -> None:
    await insert(session)
    ref = reference(session)
    assert await ref.bus_types(["NSK:T9", "NSK:T8", "NSK:NOPE"]) == {"NSK:T9": "electric", "NSK:T8": None}
    table = await ref.headways(["NSK:T9"])
    gaps = table.gaps(
        "NSK:T9",
        "NSK:T_1",
        dt.datetime(2031, 1, 6, 8, 10, tzinfo=dt.timezone(dt.timedelta(hours=5, minutes=30))),
    )
    assert (gaps.next_gap_min, gaps.prev_gap_min) == (12, 20)
    assert await ref.stop_points(["NSK:T_1", "NSK:NOPE"]) == {"NSK:T_1": pytest.approx(STOP)}
    cal = await ref.calendar()
    assert (
        cal.is_holiday(dt.date(2031, 1, 2), "nashik")
        and cal.event_flag(dt.date(2031, 1, 2), "nashik") == "festival"
    )


async def test_database_errors_give_empty_results_and_cool_down() -> None:
    @contextlib.asynccontextmanager
    async def broken() -> AsyncIterator[Any]:
        raise ConnectionError("db down")
        yield  # pragma: no cover

    ref = DbReferenceData(sessions=broken)
    assert await ref.auto_stand_distances([STAND]) == [None]
    assert await ref.walk_features([LINE]) == [[]]
    assert await ref.bus_types(["NSK:T9"]) == {}
    assert len(await ref.calendar()) == 0
    assert ref._down_until > 0  # skipped for the cool-down
