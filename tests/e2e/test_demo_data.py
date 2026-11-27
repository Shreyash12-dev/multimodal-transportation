"""Acceptance-demo DATA check (Phase 4): the fixture dataset tests/fixtures/demo_gtfs reproduces the demo
numbers.

Hinjewadi Phase 1 -> COEP at 2026-11-10 07:40: bus PUN:125 boards within ~350 m, rides ~38 min for Rs 35;
Metro + auto
costs ~Rs 120 (over the Rs 100 budget). Fares come from the fare stub with the fixture-only demo fare table.
The real
Pune data differs (bus Rs 40, no metro near Hinjewadi); see tests/fixtures/demo_gtfs/README.md. The full
request
(orchestrator) is tests/e2e/test_demo_request.py from Phase 8, which uses the same fixtures.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import pytest

from app.stubs import fare_stub
from app.utils.geo import haversine_m
from scripts._common import INTERIM_GTFS, gtfs_time_min, read_feed
from scripts.load_gtfs import parse
from tests.conftest import DEMO_GTFS

EXPECTED: dict[str, Any] = json.loads((DEMO_GTFS / "expected.json").read_text(encoding="utf-8"))
NOW = datetime.fromisoformat(EXPECTED["now"])
ORIGIN = (EXPECTED["origin"]["lat"], EXPECTED["origin"]["lon"])
DEST = (EXPECTED["destination"]["lat"], EXPECTED["destination"]["lon"])


def fare(mode: str, km: float, when: str = EXPECTED["now"]) -> dict[str, Any]:
    road = mode in ("auto", "cab")
    out: dict[str, Any] = fare_stub.predict(
        [
            {
                "city": "pune",
                "mode": mode,
                "distance_km": round(km, 2),
                "time": when,
                "from_stop_id": None if road else "PUN:A",
                "to_stop_id": None if road else "PUN:B",
                "wait_min": 3 if road else None,
            }
        ]
    )[0]
    return out


def bus_option(feed_dir: Any) -> dict[str, Any]:
    """Nearest 125 stop to the origin, next trip after walking there, ride to the stop nearest COEP."""
    feed = read_feed(feed_dir)
    stops, _, ids = parse([feed], "pune")
    pos = {s["stop_id"]: (s["lat"], s["lon"]) for s in stops}
    raw_route = next(r["route_id"] for r in feed.table("routes") if r.get("route_short_name") == "125")
    trips = {
        t["trip_id"]
        for t in feed.table("trips")
        if t["route_id"] == raw_route and t.get("direction_id", "0") == "0"
    }
    by_trip: dict[str, list[dict[str, str]]] = {}
    for st in feed.table("stop_times"):
        if st["trip_id"] in trips:
            by_trip.setdefault(st["trip_id"], []).append(st)
    route_stops = {ids.stops[(feed.name, st["stop_id"])] for t in by_trip.values() for st in t}
    board = min(route_stops, key=lambda s: haversine_m(*ORIGIN, *pos[s]))
    alight = min(route_stops, key=lambda s: haversine_m(*DEST, *pos[s]))
    walk_m = haversine_m(*ORIGIN, *pos[board])
    ready = NOW.hour * 60 + NOW.minute + walk_m / EXPECTED["walk_m_per_min"]
    best = None
    for tid, sts in by_trip.items():
        t = {ids.stops[(feed.name, s["stop_id"])]: s for s in sts}
        if board not in t or alight not in t:
            continue
        dep = gtfs_time_min(t[board]["departure_time"]) or 0
        if dep >= ready and (best is None or dep < best[0]):
            km = float(t[alight].get("shape_dist_traveled") or 0) - float(
                t[board].get("shape_dist_traveled") or 0
            )
            best = (dep, gtfs_time_min(t[alight]["arrival_time"]) or 0, tid, km)
    assert best, "no 125 trip after the demo time"
    dep, arr, tid, km = best
    return {
        "board": board,
        "alight": alight,
        "walk_m": walk_m,
        "trip_id": ids.trips[(feed.name, tid)],
        "ride_min": arr - dep,
        "km": km,
    }


@pytest.mark.usefixtures("demo_fares")
def test_demo_bus_125_from_fixture_data() -> None:
    exp = EXPECTED["bus"]
    bus = bus_option(DEMO_GTFS)
    assert bus["board"] == exp["board_stop_id"] and bus["walk_m"] <= exp["max_board_dist_m"]
    assert bus["alight"] == exp["alight_stop_id"]
    assert bus["trip_id"] == exp["first_trip_id"]
    assert abs(bus["ride_min"] - exp["ride_min"]) <= exp["ride_min_tolerance"]
    bus_fare = fare("bus", bus["km"])
    assert bus_fare["fare_inr"] == exp["fare_inr"] and bus_fare["is_estimate"] is False
    assert bus_fare["fare_inr"] <= EXPECTED["budget_inr"]


@pytest.mark.usefixtures("demo_fares")
def test_demo_metro_plus_auto_is_about_120_and_over_budget() -> None:
    exp = EXPECTED["metro_auto"]
    feed = read_feed(DEMO_GTFS)
    stops, _, ids = parse([feed], "pune")
    pos = {s["stop_id"]: (s["lat"], s["lon"]) for s in stops}
    station, end = exp["auto_to_stop_id"], exp["metro_to_stop_id"]
    auto_km = haversine_m(*ORIGIN, *pos[station]) / 1000 * EXPECTED["road_factor"]
    metro_trip = next(t for t in feed.table("trips") if t["route_id"] == "L3F")
    sts = {
        ids.stops[(feed.name, s["stop_id"])]: s
        for s in feed.table("stop_times")
        if s["trip_id"] == metro_trip["trip_id"]
    }
    metro_km = float(sts[end]["shape_dist_traveled"]) - float(sts[station]["shape_dist_traveled"])
    auto, metro = fare("auto", auto_km), fare("metro", metro_km)
    total = auto["fare_inr"] + metro["fare_inr"]
    assert abs(total - exp["total_inr"]) <= exp["total_tolerance_inr"], (auto, metro)
    assert total > EXPECTED["budget_inr"]  # removed as over_budget in the demo
    assert auto["is_estimate"] is True  # auto fare is labelled an estimate
    assert haversine_m(*pos[end], *DEST) < 300  # walk from Civil Court to COEP


def test_real_pune_data_supports_the_bus_leg() -> None:
    """The loaded/built Pune feed (if present on this machine) has the same 125 boarding stop and ride
    time."""
    feed_dir = INTERIM_GTFS / "pmpml"
    if not (feed_dir / "stop_times.txt").exists():
        pytest.skip("Pune GTFS not built here (run data_download/d1_gtfs.py)")
    bus = bus_option(feed_dir)
    assert bus["board"] == EXPECTED["bus"]["board_stop_id"] and bus["walk_m"] <= 350
    assert abs(bus["ride_min"] - EXPECTED["bus"]["ride_min"]) <= EXPECTED["bus"]["ride_min_tolerance"]
