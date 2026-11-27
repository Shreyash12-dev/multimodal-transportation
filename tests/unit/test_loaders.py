"""Data loaders (scripts/) on tests/fixtures/mini_gtfs and the committed sheets: parse steps only (no
database)."""

from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

import pytest

from app.utils.geo import GridIndex
from scripts import (
    build_headways,
    load_fares,
    load_gazetteer,
    load_gtfs,
    load_holidays,
    load_osm_features,
    seed_db,
)
from scripts._common import read_feed
from tests.conftest import MINI_GTFS, ROOT

MANUAL = ROOT / "ml" / "TravelAI" / "04_notebooks" / "data_download" / "manual"


@pytest.fixture
def mini() -> list:  # type: ignore[type-arg]
    return [read_feed(MINI_GTFS)]


# ---------------------------------------------------------------- load_gtfs
def test_ids_get_city_prefix(mini: list) -> None:  # type: ignore[type-arg]
    stops, routes, _ = load_gtfs.parse(mini, "pune")
    ids = {s["stop_id"] for s in stops}
    assert ids == {"PUN:S1", "PUN:S2", "PUN:S3", "PUN:S4", "PUN:M1", "PUN:M2"}  # PUN:S4 kept as is
    assert {r["route_id"] for r in routes} == {"PUN:R1", "PUN:M"}
    _, routes_nsk, _ = load_gtfs.parse(mini, "nashik")
    assert {r["route_id"] for r in routes_nsk} == {"NSK:R1", "NSK:M"}


def test_routes_mode_and_bus_type(mini: list) -> None:  # type: ignore[type-arg]
    _, routes, _ = load_gtfs.parse(mini, "pune")
    by_id = {r["route_id"]: r for r in routes}
    assert by_id["PUN:R1"] == {
        "route_id": "PUN:R1",
        "city": "pune",
        "short_name": "1",
        "mode": "bus",
        "bus_type": "ac",
    }
    assert by_id["PUN:M"]["mode"] == "metro" and by_id["PUN:M"]["bus_type"] is None


def test_stop_types_and_translated_names(mini: list) -> None:  # type: ignore[type-arg]
    stops, _, _ = load_gtfs.parse(mini, "pune")
    s = {x["stop_id"]: x for x in stops}
    assert s["PUN:S1"]["stop_type"] == "college"  # "Alpha College"
    assert s["PUN:S3"]["stop_type"] == "station"  # "Gamma Station"
    assert s["PUN:S4"]["stop_type"] == "it_park"  # "Hinjewadi Phase 1 Gate"
    assert s["PUN:M1"]["stop_type"] == "station"  # served by metro
    assert s["PUN:S2"]["stop_type"] == "other"
    assert s["PUN:S1"]["name_mr"] == "अल्फा कॉलेज"  # translations.txt by record_id
    assert s["PUN:S2"]["name_hi"] == "बीटा चौक"  # translations.txt by field_value


def test_stop_type_from_nearby_osm_poi(mini: list) -> None:  # type: ignore[type-arg]
    pois = GridIndex([(18.5312, 73.8602, "college"), (18.5450, 73.8700, "it_park")])  # ~25 m from Beta Chowk
    stops, _, _ = load_gtfs.parse(mini, "pune", pois=pois)
    assert {x["stop_id"]: x["stop_type"] for x in stops}["PUN:S2"] == "college"
    assert load_gtfs.classify_stop("Plain Stop", 18.5450, 73.8730, set(), pois) == "it_park"  # 330 m < 400 m
    assert load_gtfs.classify_stop("Plain Stop", 18.5450, 73.8760, set(), pois) == "other"  # 630 m


def test_gazetteer_names_fill_missing_translations(mini: list) -> None:  # type: ignore[type-arg]
    gaz = {"gamma station": ("गामा स्टेशन", "गामा स्थानक")}
    stops, _, _ = load_gtfs.parse(mini, "pune", gaz_names=gaz)
    s3 = {x["stop_id"]: x for x in stops}["PUN:S3"]
    assert (s3["name_hi"], s3["name_mr"]) == ("गामा स्टेशन", "गामा स्थानक")


def test_stop_id_collision_between_feeds_is_namespaced(tmp_path: Path, mini: list) -> None:  # type: ignore[type-arg]
    other = tmp_path / "other"
    shutil.copytree(MINI_GTFS, other)
    text = (other / "stops.txt").read_text(encoding="utf-8").replace("18.53,73.85", "19.0,72.8")
    (other / "stops.txt").write_text(text, encoding="utf-8")
    ids = load_gtfs.assign_ids([mini[0], read_feed(other)], "pune")
    assert ids.stops[("other", "S1")] == "PUN:other_S1"
    assert ids.stops[("other", "S2")] == "PUN:S2"  # same place: shared id
    assert any("S1" in w for w in ids.warnings)


# ---------------------------------------------------------------- build_headways
def test_headways_median_gap_per_route_stop_hour(mini: list) -> None:  # type: ignore[type-arg]
    rows = build_headways.compute_headways(build_headways.departures(mini, "pune"))
    h = {(r.route_id, r.stop_id, r.hour, r.day_type): r.median_gap_min for r in rows}
    # S1 weekday hour 7: direction 0 gaps 10, 10, 15 + direction 1 gap 20 -> median 12.5; hour 8: 30
    assert h[("PUN:R1", "PUN:S1", 7, "weekday")] == 12.5
    assert h[("PUN:R1", "PUN:S1", 8, "weekday")] == 30.0
    assert h[("PUN:R1", "PUN:S1", 7, "saturday")] == 30.0
    assert h[("PUN:M", "PUN:M1", 7, "weekday")] == 8.0
    assert h[("PUN:M", "PUN:M1", 7, "sunday")] == 20.0
    assert h[("PUN:M", "PUN:M1", 7, "holiday")] == 20.0  # holiday copies Sunday
    assert ("PUN:R1", "PUN:S1", 7, "holiday") not in h  # no Sunday service -> no holiday rows
    assert all(0 <= r.hour <= 23 for r in rows)


def test_headways_drop_service_breaks() -> None:
    deps = {("PUN:X", "PUN:A", "0", "weekday"): [6 * 60, 6 * 60 + 15, 10 * 60, 10 * 60 + 15, 10 * 60 + 15]}
    rows = build_headways.compute_headways(deps)
    assert [(r.hour, r.median_gap_min) for r in rows] == [
        (6, 15.0),
        (10, 15.0),
    ]  # 225-min gap dropped, dup merged


# ---------------------------------------------------------------- other loaders
def test_load_fares_parse_committed_table() -> None:
    from scripts._common import PROCESSED, read_csv_rows

    rows = load_fares.parse(read_csv_rows(PROCESSED / "fare_rules.csv"), {"pune"})
    assert rows and all(r["city"] == "pune" for r in rows)
    auto = next(r for r in rows if r["mode"] == "auto")
    assert auto["kind"] == "meter" and auto["per_km"] > 0 and auto["night_pct"] == 25
    assert isinstance(auto["effective_date"], dt.date) and auto["source"].startswith("http")


def test_load_gazetteer_rows_have_alias_arrays() -> None:
    from app.data.gazetteer import load_csv

    rows = load_gazetteer.to_rows(load_csv(MANUAL / "gazetteer" / "pune.csv"), "pune")
    coep = next(r for r in rows if r["name_en"].startswith("COEP"))
    assert "college" in coep["aliases"] and coep["geom"].startswith("SRID=4326;POINT(73.8568")


def test_load_holidays_parse() -> None:
    rows = load_holidays.parse(
        [
            {
                "date": "2026-11-10",
                "city": "",
                "kind": "public_holiday",
                "name": "Diwali",
                "event_flag": "festival_major",
            }
        ]
    )
    assert rows == [
        {
            "date": dt.date(2026, 11, 10),
            "city": None,
            "kind": "public_holiday",
            "name": "Diwali",
            "event_flag": "festival_major",
        }
    ]


def test_load_osm_features_parse() -> None:
    data = {
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [73.85, 18.53]},
                "properties": {"kind": "police", "osm_type": "node", "osm_id": 7, "tags": {"name": "Police"}},
            },
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": []},
                "properties": {"kind": "mall"},
            },
        ]
    }
    rows = load_osm_features.parse(data, "pune")
    assert len(rows) == 1 and rows[0]["kind"] == "police" and '"osm_id":"node/7"' in rows[0]["tags"]


def test_seed_plan_hashes_phone_and_saves_college() -> None:
    p = seed_db.plan()
    assert p["user"]["id"] == "u_demo"
    assert "9999999999" not in p["user"]["phone_hash"] and len(p["user"]["phone_hash"]) == 64
    assert p["places"][0]["label"] == "college" and "73.8568" in p["places"][0]["geom"]
