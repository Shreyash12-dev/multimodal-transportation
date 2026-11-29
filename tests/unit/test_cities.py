"""Phase 15: the per-city settings, and the Mumbai / Nashik data sheets that are committed to Git."""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from app.agents.conversation import geocode
from app.agents.scoring.agent import rail_crowd
from app.data.gazetteer import GazetteerEntry, GazetteerIndex, load_csv, rank
from app.schemas.common import PREFIX_BY_CITY
from app.stubs import fare_stub
from app.utils import cities
from app.utils.geo import city_containing, haversine_m
from app.utils.time import IST
from tests.conftest import FIXTURES, load_fixture

ROOT = Path(__file__).resolve().parents[2]
DOWNLOAD = ROOT / "ml" / "TravelAI" / "04_notebooks" / "data_download"
sys.path.insert(0, str(DOWNLOAD))

import _dl  # noqa: E402
import build_gtfs_city  # noqa: E402
import build_gtfs_pune  # noqa: E402
import d2b_osm_lines  # noqa: E402
import d7_holidays  # noqa: E402

from scripts import load_gtfs  # noqa: E402
from scripts._common import read_feed  # noqa: E402

NEW_CITIES = ("mumbai", "nashik")


def sheet(city: str, name: str) -> list[dict[str, str]]:
    return _dl.read_csv(DOWNLOAD / "manual" / name / f"{city}.csv")


# ---------------------------------------------------------------- settings
def test_one_definition_of_the_cities() -> None:
    assert {k: c.prefix for k, c in cities.CITIES.items()} == dict(PREFIX_BY_CITY)
    # the download scripts keep their own copy (they run without the app)
    assert {k: c.bbox for k, c in cities.CITIES.items()} == _dl.CITY_BBOX
    assert {k: c.center for k, c in cities.CITIES.items()} == _dl.CITY_CENTER
    for key, c in cities.CITIES.items():
        assert city_containing(*c.center) == key
        assert c.bus_feed in c.feeds
    feeds = [f for c in cities.CITIES.values() for f in c.feeds]
    assert len(feeds) == len(set(feeds)), "a feed id belongs to one city"


def test_config_fixture_has_the_current_boxes() -> None:
    got = {c["city"]: c for c in load_fixture("config.json")["cities"]}
    assert set(got) == set(cities.CITIES)
    for key, c in cities.CITIES.items():
        box = got[key]["bbox"]
        assert (box["min_lon"], box["min_lat"], box["max_lon"], box["max_lat"]) == c.bbox
    assert (FIXTURES / "config.json").exists()


def test_mumbai_box_holds_kalyan_and_bhayandar() -> None:
    assert city_containing(19.2355, 73.1302) == "mumbai"  # Kalyan Junction
    assert city_containing(19.3110, 72.8530) == "mumbai"  # Bhayandar


@pytest.mark.parametrize("graph", ["pune", "mumbai", "nashik", "all"])
def test_routing_configs_use_known_feeds(graph: str) -> None:
    config = json.loads((ROOT / "routing" / graph / "build-config.json").read_text(encoding="utf-8"))
    feeds = [f["feedId"] for f in config["transitFeeds"]]
    assert set(feeds) <= set(cities.FEED_CITY)
    wanted = cities.CITIES if graph == "all" else {graph: cities.CITIES[graph]}
    for key, c in wanted.items():
        assert c.bus_feed in feeds
        assert any(o["source"] == f"{key}.osm.pbf" for o in config["osm"])
    for f in config["transitFeeds"]:  # build_otp_graph.ps1 finds the zip by this name
        assert f["source"].removesuffix(".gtfs.zip") in _dl.OPERATORS


@pytest.mark.parametrize(
    ("place", "lat", "lon", "allowed"),
    [
        ("CSMT", 18.9405, 72.8355, False),
        ("Gateway of India", 18.9220, 72.8346, False),
        ("Dadar", 19.0186, 72.8435, False),
        ("Mahim", 19.0410, 72.8405, False),
        ("Bandra station", 19.0547, 72.8406, True),
        ("BKC", 19.0671, 72.8657, True),
        ("Sion station", 19.0470, 72.8640, True),
        ("Chembur", 19.0542, 72.8934, True),
        ("Vashi", 19.0631, 72.9988, True),
        ("Belapur", 19.0180, 73.0390, True),
    ],
)
def test_autos_stay_out_of_the_island_city(place: str, lat: float, lon: float, allowed: bool) -> None:
    assert cities.auto_allowed("mumbai", (lat, lon)) is allowed, place


def test_autos_run_everywhere_else() -> None:
    assert cities.auto_allowed("pune", (18.5293, 73.8568))
    assert cities.auto_allowed("nashik", (19.9999, 73.7808))


def test_mumbai_locals_are_the_most_crowded_in_peaks() -> None:
    peak = datetime(2026, 11, 25, 9, 0, tzinfo=IST)
    mumbai = rail_crowd("mumbai", "train", peak, False)
    assert mumbai[0] == "High" and mumbai[2] < 0.05
    assert mumbai[1] > rail_crowd("pune", "train", peak, False)[1]
    assert rail_crowd("mumbai", "metro", peak, False)[1] > rail_crowd("pune", "metro", peak, False)[1]
    assert rail_crowd("mumbai", "train", peak.replace(hour=14), False)[1] < mumbai[1]


# ---------------------------------------------------------------- fares
def test_provisional_fare_rows_are_estimates() -> None:
    def fare(city: str, mode: str, km: float) -> dict[str, Any]:
        item = {"city": city, "mode": mode, "distance_km": km, "time": "2026-11-25T08:00:00+05:30"}
        return fare_stub.predict([item])[0]

    fare_stub.reset_fare_rules()  # the committed D4 table
    assert fare("mumbai", "bus", 8)["is_estimate"] is False  # reported BEST slabs
    assert fare("mumbai", "bus", 8)["fare_inr"] == 15
    assert fare("mumbai", "train", 8)["is_estimate"] is True  # provisional suburban fares
    assert fare("nashik", "bus", 8)["is_estimate"] is True
    assert fare("pune", "bus", 18)["is_estimate"] is False and fare("pune", "bus", 28)["is_estimate"] is True
    assert fare("nashik", "auto", 1.0)["fare_inr"] == 35  # RTO Nashik, July 2026


def test_provisional_is_read_from_database_rows_too() -> None:
    try:
        row = {"city": "nashik", "mode": "bus", "kind": "slab", "max_km": 99, "base_fare": 10}
        item = {"city": "nashik", "mode": "bus", "distance_km": 3, "time": "2026-11-25T08:00:00+05:30"}
        fare_stub.set_fare_rules([{**row, "source": "https://citilinc.nmc.gov.in (provisional)"}])
        assert fare_stub.predict([item])[0]["is_estimate"] is True
        fare_stub.set_fare_rules([{**row, "source": "https://citilinc.nmc.gov.in (official)"}])
        assert fare_stub.predict([item])[0]["is_estimate"] is False
    finally:
        fare_stub.reset_fare_rules()


# ---------------------------------------------------------------- GTFS built from the committed sheets
@pytest.mark.parametrize("city", NEW_CITIES)
def test_city_feeds_build_and_load_without_collisions(city: str, tmp_path: Path) -> None:
    built = build_gtfs_city.build(
        city, interim_root=tmp_path / "gtfs", raw_dir=tmp_path / "raw", day="2026-11-29", readme=False
    )
    assert set(built) == set(build_gtfs_city.CITY_FEEDS[city])
    assert all(info["problems"] == [] for info in built.values()), built
    feeds = [read_feed(Path(info["folder"])) for info in built.values()]
    stops, routes, ids = load_gtfs.parse(feeds, city)
    assert ids.warnings == [], "stop and route ids must be unique across a city's feeds"
    prefix = cities.CITIES[city].prefix + ":"
    assert all(s["stop_id"].startswith(prefix) for s in stops)
    assert all(city_containing(s["lat"], s["lon"]) == city for s in stops)
    assert all(r["route_id"].startswith(prefix) for r in routes)
    # Marathi names: all typed stops; OSM stops only where OSM has them (mapped BEST stops mostly do not)
    named = sum(1 for s in stops if s["name_mr"])
    assert named >= len(stops) * (0.6 if city == "mumbai" else 1.0)
    for feed in feeds:
        info = (Path(built[feed.name]["folder"]) / "BUILT_FROM_PUBLISHED_DATA").read_text(encoding="utf-8")
        assert "is_built_from_published_data=true" in info and f"manual/{city}/" in info


def test_mumbai_feeds_have_the_lines(tmp_path: Path) -> None:
    built = build_gtfs_city.build(
        "mumbai", interim_root=tmp_path / "gtfs", raw_dir=tmp_path / "raw", day="2026-11-29", readme=False
    )
    names = {
        feed: {r["route_short_name"] for r in read_feed(Path(i["folder"])).table("routes")}
        for feed, i in built.items()
    }
    assert {"Line 1", "Line 2A", "Line 2B", "Line 3", "Line 7", "Line 9"} == names["mumbai_metro"]
    assert {"Western Slow", "Western Fast", "Central Slow", "Central Fast"} <= names["mumbai_rail"]
    assert {"Harbour Panvel", "Harbour Goregaon"} <= names["mumbai_rail"]
    assert {"M01", "M02", "211", "424"} <= names["best"]
    modes = {r["route_type"] for r in read_feed(Path(built["mumbai_rail"]["folder"])).table("routes")}
    assert modes == {"2"}


def test_nashik_routes_join_cbs_and_nashik_road() -> None:
    stops, routes = build_gtfs_pune.load_inputs(DOWNLOAD / "manual" / "nashik", build_gtfs_city.SHEETS)
    direct = {r.route_id for r in routes if {"N_CBS", "N_NASHIK_ROAD"} <= set(r.stops)}
    assert {"201I", "203I"} <= direct
    guessed = [s for s in stops.values() if s.interpolated]
    assert guessed and all(city_containing(s.lat, s.lon) == "nashik" for s in guessed)
    # a stop without a known position lies between its located neighbours, not far off the route
    for route in routes:
        for a, b in zip(route.stops, route.stops[1:], strict=False):
            gap = haversine_m(stops[a].lat, stops[a].lon, stops[b].lat, stops[b].lon)
            assert gap < 4000, (route.route_id, a, b, round(gap))


def test_unlocated_stops_are_spread_between_neighbours() -> None:
    stop = build_gtfs_pune.Stop
    stops = {
        "a": stop("a", "A", "", "", 10.0, 70.0),
        "b": stop("b", "B", "", "", 0.0, 0.0, True),
        "c": stop("c", "C", "", "", 0.0, 0.0, True),
        "d": stop("d", "D", "", "", 10.3, 70.3),
    }
    route = build_gtfs_pune.RouteDef("r", "r", "r", "X", "bus", "", list("abcd"), 10, 10, 15, "a", 360)
    build_gtfs_pune.place_unlocated(stops, [route])
    assert (stops["b"].lat, stops["b"].lon) == (10.1, 70.1)
    assert (stops["c"].lat, stops["c"].lon) == (10.2, 70.2)
    lost = {"a": stops["a"], "z": stop("z", "Z", "", "", 0.0, 0.0, True)}
    end = build_gtfs_pune.RouteDef("r", "r", "r", "X", "bus", "", ["a", "z"], 10, 10, 15, "a", 360)
    with pytest.raises(ValueError, match="no located neighbours"):
        build_gtfs_pune.place_unlocated(lost, [end])


def test_service_hours_come_from_the_sheet() -> None:
    route = build_gtfs_pune.RouteDef(
        "r", "r", "r", "WR", "train", "", ["a", "b"], 4, 8, 34, "a", 255, service_start=255, service_end=330
    )
    stops = {
        "a": build_gtfs_pune.Stop("a", "A", "", "", 19.0, 72.84),
        "b": build_gtfs_pune.Stop("b", "B", "", "", 19.1, 72.84),
    }
    trips, times = build_gtfs_pune.build_trips(route, stops, build_gtfs_city.TIMETABLES["mumbai"])
    first = [t["departure_time"] for t in times if t["stop_sequence"] == 1]
    assert min(first) == "04:15:00" and max(first) <= "05:30:00"
    assert len({t["trip_id"] for t in trips}) == len(trips)


def test_osm_lines_merge_nearby_stops_and_clean_names() -> None:
    def at(name: str, lat: float) -> dict[str, Any]:
        return {
            "name": d2b_osm_lines.clean_name(name),
            "lat": lat,
            "lon": 72.84,
            "name_mr": "",
            "name_hi": "",
        }

    relations = {
        1: [at("Dadar (Central)", 19.0190), at("Parel Station", 19.0090)],
        2: [at("Dadar (Western)", 19.0191), at("Matunga", 19.0270)],
    }
    lines = [
        {"route_id": "A", "relation_id": "1", "mode": "train", "short_name": "A"},
        {"route_id": "B", "relation_id": "2", "mode": "train", "short_name": "B"},
    ]
    station = {"lat": 19.0191, "lon": 72.84, "tags": {"name": "Dadar", "name:mr": "दादर"}}
    stops, routes = d2b_osm_lines.build(lines, relations, [station])
    assert [s["name"] for s in stops] == ["Dadar", "Parel", "Matunga"]
    assert stops[0]["name_mr"] == "दादर" and stops[0]["stop_id"] == "R_DADAR"
    assert routes[1]["stops"] == "R_DADAR|R_MATUNGA"
    assert routes[1]["source_url"].endswith("/relation/2")


# ---------------------------------------------------------------- gazetteer, auto stands, holidays
def all_manual_places() -> list[GazetteerEntry]:
    return [e for c in cities.CITIES for e in load_csv(geocode.MANUAL_DIR / f"{c}.csv")]


@pytest.mark.parametrize(
    ("query", "city", "expected"),
    [
        ("Andheri", "mumbai", "Andheri Station"),
        ("अंधेरी", "mumbai", "Andheri Station"),
        ("Dadar", "mumbai", "Dadar Station"),
        ("CSMT", "mumbai", "Chhatrapati Shivaji Maharaj Terminus"),
        ("बीकेसी", "mumbai", "Bandra Kurla Complex"),
        ("Gateway of India", "mumbai", "Gateway of India"),
        ("गेटवे ऑफ इंडिया", "mumbai", "Gateway of India"),
        ("CBS", "nashik", "Nashik CBS (Central Bus Stand)"),
        ("सीबीएस", "nashik", "Nashik CBS (Central Bus Stand)"),
        ("Nashik Road station", "nashik", "Nashik Road Railway Station"),
        ("नासिक रोड स्टेशन", "nashik", "Nashik Road Railway Station"),
        ("Panchavati", "nashik", "Panchavati"),
        ("Trimbak Road", "nashik", "Trimbak Road"),
    ],
)
def test_city_landmarks_resolve(query: str, city: str, expected: str) -> None:
    hits = rank(query, all_manual_places(), user_location=cities.CITIES[city].center)
    assert hits and (hits[0].name_en, hits[0].city) == (expected, city), hits[:3]


@pytest.mark.parametrize("city", NEW_CITIES)
def test_manual_gazetteer_has_three_languages_inside_the_city(city: str) -> None:
    rows = sheet(city, "gazetteer")
    assert len(rows) >= 25
    for r in rows:
        assert r["name_en"] and r["name_mr"] and r["name_hi"] and r["aliases"], r
        assert city_containing(float(r["lat"]), float(r["lon"])) == city, r


@pytest.mark.parametrize(
    "text",
    ["अंधेरीहून", "बीकेसीला", "सीबीएसहून", "नाशिक रोड स्टेशनला", "नासिक रोड स्टेशन"],
)
async def test_example_prompts_places_resolve_with_case_endings(text: str) -> None:
    search = geocode.MemoryPlaceSearch(GazetteerIndex(all_manual_places()))
    found = await geocode.resolve(text, lang="mr", search=search)
    assert found.ok, (text, found)


async def test_the_users_city_wins_between_equal_names() -> None:
    entries = [
        GazetteerEntry("pune", "Shivaji Nagar", 18.53, 73.85, "area"),
        GazetteerEntry("nashik", "Shivaji Nagar", 20.005, 73.712, "area"),
    ]
    search = geocode.MemoryPlaceSearch(GazetteerIndex(entries))
    for city in ("pune", "nashik"):
        found = await geocode.resolve(
            "Shivaji Nagar", lang="en", search=search, user_location=cities.CITIES[city].center
        )
        assert found.place is not None
        assert city_containing(found.place.lat, found.place.lon) == city


async def test_a_similar_name_elsewhere_is_no_rival_for_a_local_one() -> None:
    entries = [
        GazetteerEntry("mumbai", "Hanuman Mandir Chowk", 19.05, 72.85, "temple"),
        GazetteerEntry("nashik", "Hanuman Mandir Chauk", 20.0, 73.78, "temple"),
    ]
    search = geocode.MemoryPlaceSearch(GazetteerIndex(entries))
    found = await geocode.resolve(
        "hanman mandir chok", lang="en", search=search, user_location=cities.CITIES["mumbai"].center
    )
    assert found.status != "ambiguous"
    assert found.place is None or city_containing(found.place.lat, found.place.lon) == "mumbai"


@pytest.mark.parametrize("city", NEW_CITIES)
def test_manual_auto_stands_are_where_autos_run(city: str) -> None:
    rows = sheet(city, "auto_stands")
    assert len(rows) >= 10
    for r in rows:
        point = (float(r["lat"]), float(r["lon"]))
        assert city_containing(*point) == city and cities.auto_allowed(city, point), r


def test_city_events_belong_to_their_city() -> None:
    rows = d7_holidays.expand(_dl.read_csv(_dl.MANUAL / "holidays" / "city_events_2026_2027.csv"))
    assert {r["city"] for r in rows} == {"mumbai", "nashik"}
    assert any(
        r["city"] == "nashik" and r["date"] == "2027-08-02" and r["event_flag"] == "festival_major"
        for r in rows
    )
    assert all(r["kind"] == "event" for r in rows), "city events are not public holidays"
