"""Check the acceptance demo against the LOADED database (Phase 4 item 5) and print a report.

    python scripts/check_demo_data.py    (api container: docker compose run --rm -v ...:/srv api python ...)

Hinjewadi Phase 1 (18.5913, 73.7389) -> COEP, 2026-11-10 07:40:
- boarding stop of PUN:125 nearest the origin (PostGIS, stops served per headways) within ~350 m;
- PUN:125 headway at that stop around 07:40-08:00 (headways table);
- ride time Ph1 -> stop nearest COEP from the GTFS in interim/gtfs/pmpml (stop_times are not in the DB);
- fares from fare_rules (DB) through the fare stub: bus for the ride distance, and the real Metro + auto
  option (auto to the nearest metro station x 1.3 road factor + metro to Civil Court);
- "college" resolves to the demo user's saved place; COEP / Dagdusheth resolve through the gazetteer.
Exit code 0 when the loaded data supports the bus leg; fares that differ from the demo numbers are reported,
not failed (the e2e test uses tests/fixtures/demo_gtfs for those).
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data import gazetteer, headways
from app.stubs import fare_stub
from app.utils.geo import haversine_m
from app.utils.time import IST
from scripts._common import INTERIM_GTFS, gtfs_time_min, read_feed, run, with_connection

ORIGIN = (18.5913, 73.7389)
DEST = (18.5293, 73.8568)
NOW = datetime(2026, 11, 10, 7, 40, tzinfo=IST)
ROAD_FACTOR = 1.3


def fare(mode: str, km: float) -> int:
    road = mode in ("auto", "cab")
    item = {"city": "pune", "mode": mode, "distance_km": round(km, 2), "time": NOW.isoformat(),
            "from_stop_id": None if road else "PUN:A", "to_stop_id": None if road else "PUN:B",
            "wait_min": 3 if road else None}  # fmt: skip
    return int(fare_stub.predict([item])[0]["fare_inr"])


async def check(conn: Any) -> dict[str, Any]:
    from sqlalchemy import text

    rep: dict[str, Any] = {}
    rules = (await conn.execute(text("SELECT * FROM fare_rules WHERE city = 'pune'"))).mappings().all()
    fare_stub.set_fare_rules([dict(r) for r in rules])
    rep["fare_rules_rows"] = len(rules)

    q = text(
        "SELECT s.stop_id, s.name, ST_Distance(s.geom::geography, ST_MakePoint(:lon, :lat)::geography) AS d "
        "FROM stops s WHERE s.stop_id IN (SELECT DISTINCT stop_id FROM headways WHERE route_id = 'PUN:125') "
        "ORDER BY s.geom <-> ST_SetSRID(ST_MakePoint(:lon, :lat), 4326) LIMIT 1"
    )
    board = (await conn.execute(q, {"lat": ORIGIN[0], "lon": ORIGIN[1]})).one()
    alight = (await conn.execute(q, {"lat": DEST[0], "lon": DEST[1]})).one()
    rep["board"] = (board.stop_id, board.name, round(board.d))
    rep["alight"] = (alight.stop_id, alight.name, round(alight.d))
    gaps = await headways.lookup(conn, "PUN:125", board.stop_id, NOW)
    rep["headway_min"] = (gaps.prev_gap_min, gaps.next_gap_min, gaps.source)

    saved = await gazetteer.load_saved_places(conn, "u_demo")
    rep["college"] = (await gazetteer.search_db(conn, "college", city="pune", saved_places=saved))[0].name
    rep["COEP"] = (await gazetteer.search_db(conn, "COEP", city="pune"))[0].name_en
    rep["दगडूशेठ"] = (await gazetteer.search_db(conn, "दगडूशेठ", city="pune"))[0].name_en

    metro = (
        await conn.execute(
            text(
                "SELECT stop_id, name, ST_Y(geom) AS lat, ST_X(geom) AS lon FROM stops "
                "WHERE city = 'pune' AND stop_id LIKE 'PUN:M\\_%' "
                "ORDER BY geom <-> ST_SetSRID(ST_MakePoint(:lon, :lat), 4326) LIMIT 1"
            ),
            {"lat": ORIGIN[0], "lon": ORIGIN[1]},
        )
    ).one()
    rep["nearest_metro"] = (metro.stop_id, metro.name, round(haversine_m(*ORIGIN, metro.lat, metro.lon)))
    # A metro route (per headways) that serves the nearest station AND a metro stop within 600 m of COEP.
    link = (
        await conn.execute(
            text(
                "SELECT h2.route_id, s.stop_id, s.name, ST_Y(s.geom) AS lat, ST_X(s.geom) AS lon "
                "FROM headways h1 JOIN headways h2 ON h2.route_id = h1.route_id "
                "JOIN stops s ON s.stop_id = h2.stop_id "
                "WHERE h1.stop_id = :m AND s.stop_id LIKE 'PUN:M\\_%' "
                "AND ST_DWithin(s.geom::geography, ST_MakePoint(:lon, :lat)::geography, 600) "
                "ORDER BY s.geom <-> ST_SetSRID(ST_MakePoint(:lon, :lat), 4326) LIMIT 1"
            ),
            {"m": metro.stop_id, "lat": DEST[0], "lon": DEST[1]},
        )
    ).first()
    rep["metro_link"] = None
    if link:
        rep["metro_link"] = (
            link.route_id,
            link.name,
            haversine_m(metro.lat, metro.lon, link.lat, link.lon),
            round(haversine_m(link.lat, link.lon, *DEST)),
        )
    return rep


def ride_from_gtfs(board: str, alight: str) -> tuple[float, float, str] | None:
    feed_dir = INTERIM_GTFS / "pmpml"
    if not feed_dir.exists():
        return None
    feed = read_feed(feed_dir)
    b, a = board.split(":", 1)[1], alight.split(":", 1)[1]
    trips = {t["trip_id"] for t in feed.table("trips") if t["route_id"] == "125" and t["service_id"] == "WK"}
    by_trip: dict[str, dict[str, dict[str, str]]] = {}
    for st in feed.table("stop_times"):
        if st["trip_id"] in trips and st["stop_id"] in (a, b):
            by_trip.setdefault(st["trip_id"], {})[st["stop_id"]] = st
    best = None
    for tid, s in by_trip.items():
        if a in s and b in s and int(s[a]["stop_sequence"]) > int(s[b]["stop_sequence"]):
            dep = gtfs_time_min(s[b]["departure_time"]) or 0
            if dep >= 7 * 60 + 43 and (best is None or dep < best[0]):
                km = float(s[a]["shape_dist_traveled"]) - float(s[b]["shape_dist_traveled"])
                best = (dep, (gtfs_time_min(s[a]["arrival_time"]) or 0) - dep, km, tid)
    return (best[1], best[2], best[3]) if best else None


def main() -> int:
    rep = run(with_connection(check))
    ride = ride_from_gtfs(rep["board"][0], rep["alight"][0])
    print(f"fare_rules rows (pune): {rep['fare_rules_rows']}")
    print(f"board  PUN:125 at {rep['board'][1]} ({rep['board'][0]}), {rep['board'][2]} m from Hinjewadi Ph1")
    print(f"alight {rep['alight'][1]} ({rep['alight'][0]}), {rep['alight'][2]} m from COEP")
    print(
        f"headway at boarding stop ~07:40: prev {rep['headway_min'][0]} / next {rep['headway_min'][1]} min "
        f"({rep['headway_min'][2]})"
    )
    ok = rep["board"][2] <= 350
    if ride:
        ride_min, km, tid = ride
        bus_fare = fare("bus", km)
        print(
            f"ride   first trip after 07:43: {tid}, {ride_min:.0f} min, {km:.1f} km -> "
            f"bus fare Rs {bus_fare} (demo fixture: Rs 35)"
        )
        ok &= 35 <= ride_min <= 41
    _, m_name, m_dist = rep["nearest_metro"]
    if rep["metro_link"]:
        route, end_name, straight_m, walk_m = rep["metro_link"]
        auto_km = m_dist / 1000 * ROAD_FACTOR
        metro_km = straight_m / 1000 * 1.15
        total = fare("auto", auto_km) + fare("metro", metro_km)
        print(
            f"metro+auto (real data): auto {auto_km:.1f} km to {m_name} + {route} {metro_km:.1f} km "
            f"to {end_name} + walk {walk_m} m = Rs {total} (demo fixture: ~Rs 120)"
        )
    else:
        print(f"metro+auto: NO metro route links {m_name} to a stop near COEP")
        ok = False
    print(f"gazetteer: college -> {rep['college']}; COEP -> {rep['COEP']}; दगडूशेठ -> {rep['दगडूशेठ']}")
    print(
        "RESULT:", "bus leg and metro + auto alternative OK" if ok else "demo pair NOT supported by the data"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
