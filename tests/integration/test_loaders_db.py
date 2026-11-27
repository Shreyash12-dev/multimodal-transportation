"""Loaders and data lookups against the docker PostGIS (marker needs_services).

Every test writes inside a transaction that is rolled back, so the loaded city data is never touched.
Run with .\\tasks.ps1 test-services (api container) or in CI.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.data import gazetteer, headways, holidays
from app.utils.time import IST
from scripts import (
    build_headways,
    load_fares,
    load_gazetteer,
    load_gtfs,
    load_holidays,
    load_osm_features,
    seed_db,
)
from scripts._common import PROCESSED, read_csv_rows, read_feed
from tests.conftest import MINI_GTFS, ROOT

pytestmark = pytest.mark.needs_services
SHEET = ROOT / "ml" / "TravelAI" / "04_notebooks" / "data_download" / "manual" / "gazetteer" / "pune.csv"


@pytest.fixture
async def tx(engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    async with engine.connect() as conn:
        trans = await conn.begin()
        try:
            yield conn
        finally:
            await trans.rollback()


async def scalar(conn: AsyncConnection, sql: str, **params: object) -> object:
    return (await conn.execute(text(sql), params)).scalar_one()


async def test_gtfs_and_headways_load_and_lookup(tx: AsyncConnection) -> None:
    feeds = [read_feed(MINI_GTFS)]
    stops, routes, _ = load_gtfs.parse(feeds, "nashik")
    await load_gtfs.write_conn(tx, "nashik", stops, routes)
    assert await scalar(tx, "SELECT count(*) FROM stops WHERE city = 'nashik'") == 6
    row = (
        await tx.execute(
            text("SELECT name_mr, stop_type, ST_Y(geom) AS lat FROM stops WHERE stop_id = 'NSK:S1'")
        )
    ).one()
    assert row.name_mr == "अल्फा कॉलेज" and row.stop_type == "college" and abs(row.lat - 18.53) < 1e-6
    assert await scalar(tx, "SELECT mode FROM routes WHERE route_id = 'NSK:M'") == "metro"

    rows = build_headways.compute_headways(build_headways.departures(feeds, "nashik"))
    await build_headways.write_conn(tx, "nashik", rows)
    gaps = await headways.lookup(tx, "NSK:R1", "NSK:S1", datetime(2026, 11, 10, 7, 30, tzinfo=IST), "weekday")
    assert gaps.next_gap_min == 12.5 and gaps.source == "stop_hour"


async def test_gazetteer_trigram_search_in_postgres(tx: AsyncConnection) -> None:
    await load_gazetteer.write_conn(tx, "pune", load_gazetteer.to_rows(gazetteer.load_csv(SHEET), "pune"))
    for q, expected in (
        ("COEP", "COEP Technological University"),
        ("Dagdusheth", "Shreemant Dagdusheth Halwai Ganpati Temple"),
        ("dagadusheth", "Shreemant Dagdusheth Halwai Ganpati Temple"),
        ("दगडूशेठ", "Shreemant Dagdusheth Halwai Ganpati Temple"),
        ("शनिवारवाडा", "Shaniwar Wada"),
        ("near Swargate", "Swargate Bus Stand"),
        ("hinjewadi phase 1", "Hinjewadi Phase 1"),
    ):
        hits = await gazetteer.search_db(tx, q, city="pune")
        assert hits and hits[0].name_en == expected, (q, hits[:2])


async def test_seed_demo_user_and_saved_college(tx: AsyncConnection) -> None:
    await load_gazetteer.write_conn(tx, "pune", load_gazetteer.to_rows(gazetteer.load_csv(SHEET), "pune"))
    await seed_db.write_conn(tx, seed_db.plan())
    await seed_db.write_conn(tx, seed_db.plan())  # idempotent
    assert await scalar(tx, "SELECT count(*) FROM users WHERE id = 'u_demo'") == 1
    assert await scalar(tx, "SELECT max_walk_m FROM user_preferences WHERE user_id = 'u_demo'") == 800
    saved = await gazetteer.load_saved_places(tx, "u_demo")
    hit = (await gazetteer.search_db(tx, "college", city="pune", saved_places=saved))[0]
    assert hit.match == "saved" and (hit.lat, hit.lon) == pytest.approx((18.5293, 73.8568))


async def test_reference_tables_load(tx: AsyncConnection) -> None:
    fares = load_fares.parse(read_csv_rows(PROCESSED / "fare_rules.csv"), {"pune"})
    await load_fares.write_conn(tx, {"pune"}, fares)
    assert await scalar(tx, "SELECT count(*) FROM fare_rules WHERE city = 'pune'") == len(fares)

    diwali = {"date": "2026-11-10", "city": "", "kind": "public_holiday", "name": "Diwali"}
    ganesh = {"date": "2026-09-16", "city": "pune", "kind": "festival", "name": "Ganeshotsav"}
    hol = load_holidays.parse(
        [{**diwali, "event_flag": "festival"}, {**ganesh, "event_flag": "festival_major"}]
    )
    await load_holidays.write_conn(tx, hol)
    cal = await holidays.load_from_db(tx)
    assert cal.is_holiday(datetime(2026, 11, 10, 8, 0, tzinfo=IST), "pune")
    assert cal.event_flag(datetime(2026, 9, 16, 8, 0, tzinfo=IST), "pune") == "festival_major"

    line = {"type": "LineString", "coordinates": [[73.85, 18.53], [73.86, 18.54]]}
    props = {"kind": "footway", "osm_type": "way", "osm_id": 1, "tags": {"highway": "footway"}}
    osm = load_osm_features.parse(
        {"features": [{"type": "Feature", "geometry": line, "properties": props}]}, "pune"
    )
    await load_osm_features.write_conn(tx, "pune", osm)
    assert await scalar(tx, "SELECT GeometryType(geom) FROM osm_features WHERE city = 'pune'") == "LINESTRING"
