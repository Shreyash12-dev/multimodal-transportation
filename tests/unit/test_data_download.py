"""Data download scripts (ml/TravelAI/04_notebooks/data_download): raw-file rules, the Pune GTFS fallback,
fares,
holidays, OSM classification, rail timetable conversion and gazetteer merge. No network."""

from __future__ import annotations

import csv
import sys
from collections import defaultdict
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import ROOT

DL = ROOT / "ml" / "TravelAI" / "04_notebooks" / "data_download"
if str(DL) not in sys.path:
    sys.path.insert(0, str(DL))

import _dl  # noqa: E402
import build_gtfs_pune  # noqa: E402
import d2_metro_rail  # noqa: E402
import d3_osm  # noqa: E402
import d4_fares  # noqa: E402
import d5_gazetteer  # noqa: E402
import d7_holidays  # noqa: E402
import gtfs_check  # noqa: E402

ORIGIN = (18.5913, 73.7389)  # Hinjewadi Phase 1 (acceptance demo)


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------- raw files
def test_raw_files_are_dated_and_never_overwritten(tmp_path: Path) -> None:
    p = tmp_path / _dl.dated_name("pmpml", "zip", "2026-11-09")
    assert p.name == "pmpml_2026-11-09.zip"
    _dl.save_raw(p, b"first")
    _dl.save_raw(p, b"second")
    assert p.read_bytes() == b"first"


def test_latest_raw_picks_newest_date(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_dl, "RAW", tmp_path)
    for day in ("2026-10-01", "2026-11-09", "2026-09-30"):
        _dl.save_raw(_dl.raw_path("gtfs", "pmpml", "zip", day), b"x")
    _dl.save_raw(_dl.raw_path("gtfs", "pmpml_built", "zip", "2026-12-01"), b"x")
    latest = _dl.latest_raw("gtfs", "pmpml", "zip")
    assert latest is not None and latest.name == "pmpml_2026-11-09.zip"


# ---------------------------------------------------------------- Pune GTFS fallback
@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    base = tmp_path_factory.mktemp("gtfs")
    out = build_gtfs_pune.build(
        interim_root=base / "interim", raw_dir=base / "raw", day="2026-11-27", readme=False
    )
    return {"base": base, "result": out}


def test_built_pune_gtfs_is_valid(built: dict[str, Any]) -> None:
    for feed in ("pmpml", "punemetro"):
        info = built["result"][feed]
        assert info["problems"] == [], info["problems"]
        assert Path(info["zip"]).name == f"{feed}_built_2026-11-27.zip"
        assert (Path(info["folder"]) / "BUILT_FROM_PUBLISHED_DATA").exists()
    assert built["result"]["pmpml"]["routes"] + built["result"]["punemetro"]["routes"] >= 15


def test_built_feed_has_corridors_and_metro_lines(built: dict[str, Any]) -> None:
    pmpml = Path(built["result"]["pmpml"]["folder"])
    metro = Path(built["result"]["punemetro"]["folder"])
    routes = {r["route_id"]: r for r in rows(pmpml / "routes.txt")}
    assert "125" in routes and routes["125"]["route_type"] == "3"
    assert len(routes) >= 15
    lines = {r["route_id"]: r for r in rows(metro / "routes.txt")}
    assert set(lines) == {"PL", "AL"} and all(r["route_type"] == "1" for r in lines.values())
    st = rows(metro / "stop_times.txt")
    by_trip: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in st:
        by_trip[r["trip_id"]].append(r)
    ends = {(t[0]["stop_id"], t[-1]["stop_id"]) for t in by_trip.values()}
    assert ("M_P01", "M_P14") in ends and ("M_A01", "M_A16") in ends  # PCMC-Swargate, Vanaz-Ramwadi
    stops = {s["stop_id"]: s for s in rows(metro / "stops.txt")}
    assert abs(float(stops["M_CC"]["stop_lat"]) - 18.528) < 0.002  # Civil Court interchange next to COEP


def test_built_feed_headways_and_service_window(built: dict[str, Any]) -> None:
    for feed in ("pmpml", "punemetro"):
        folder = Path(built["result"][feed]["folder"])
        trips = {t["trip_id"]: t for t in rows(folder / "trips.txt")}
        first: dict[str, float] = {}
        for r in rows(folder / "stop_times.txt"):
            if r["stop_sequence"] == "1":
                first[r["trip_id"]] = gtfs_check.parse_time_min(r["departure_time"]) or 0
        starts: dict[tuple[str, str, str], list[float]] = defaultdict(list)
        for tid, t0 in first.items():
            t = trips[tid]
            starts[(t["route_id"], t["service_id"], t["direction_id"])].append(t0)
        for key, times in starts.items():
            times.sort()
            assert times[0] >= 6 * 60 and times[-1] <= 23 * 60, key
            gaps = [b - a for a, b in pairwise(times)]
            assert gaps and min(gaps) >= 8 - 1e-6 and max(gaps) <= 20 + 1e-6, (key, min(gaps), max(gaps))


def test_route_125_matches_the_demo(built: dict[str, Any]) -> None:
    folder = Path(built["result"]["pmpml"]["folder"])
    stops = {s["stop_id"]: s for s in rows(folder / "stops.txt")}
    ph1 = stops["S_2231"]
    assert _dl.haversine_m(*ORIGIN, float(ph1["stop_lat"]), float(ph1["stop_lon"])) <= 350
    trip = [r for r in rows(folder / "stop_times.txt") if r["trip_id"] == "125_0750_01"]
    times = {r["stop_id"]: gtfs_check.parse_time_min(r["departure_time"]) for r in trip}
    assert times["S_2231"] == 7 * 60 + 50
    ride = (times["S_3302"] or 0) - (times["S_2231"] or 0)
    assert 35 <= ride <= 41  # ~38 min Hinjewadi Ph1 -> COEP
    translations = rows(folder / "translations.txt")
    assert any(t["record_id"] == "S_3302" and t["language"] == "mr" for t in translations)


def test_gtfs_check_reports_problems(tmp_path: Path) -> None:
    (tmp_path / "stops.txt").write_text("stop_id,stop_name,stop_lat,stop_lon\nA,A,,\nB,B,51.5,-0.1\n")
    (tmp_path / "routes.txt").write_text("route_id,route_short_name,route_type\n")
    (tmp_path / "trips.txt").write_text("route_id,service_id,trip_id\nR,WK,T\n")
    (tmp_path / "stop_times.txt").write_text(
        "trip_id,arrival_time,departure_time,stop_id,stop_sequence\nT,08:10:00,08:10:00,A,1\nT,08:00:00,08:00:00,Z,2\n"
    )
    problems, _ = gtfs_check.validate(tmp_path)
    text = " | ".join(problems)
    for expected in (
        "missing agency.txt",
        "routes.txt is empty",
        "2 stops with missing",
        "unknown stops",
        "unknown routes",
        "go backwards",
    ):
        assert expected in text, (expected, text)


# ---------------------------------------------------------------- fares
def test_manual_fare_sheets_validate() -> None:
    fare_rows = d4_fares.build_rows(_dl.MANUAL / "fares")
    assert d4_fares.validate_rows(fare_rows) == []
    pune = {(r["mode"], r["kind"]) for r in fare_rows if r["city"] == "pune"}
    assert {("bus", "slab"), ("metro", "slab"), ("auto", "meter"), ("taxi", "meter")} <= pune
    assert {r["city"] for r in fare_rows} == {"pune", "mumbai", "nashik"}
    assert all(r["source_url"].startswith("http") for r in fare_rows)


def test_fare_validation_catches_bad_rows() -> None:
    good = {
        "city": "pune",
        "mode": "bus",
        "kind": "slab",
        "max_km": "5",
        "base_fare": "10",
        "base_km": "",
        "per_km": "",
        "night_pct": "0",
        "min_fare": "10",
        "effective_date": "2025-06-01",
        "source_url": "https://pmpml.org",
        "verification": "news",
    }
    bad = [
        {**good, "max_km": "4"},  # slabs out of order after the good row
        {**good, "mode": "boat"},
        {**good, "source_url": ""},
        {**good, "kind": "meter", "per_km": ""},
        {**good, "effective_date": "June 2025"},
    ]
    problems = d4_fares.validate_rows([good, *bad])
    assert len(problems) == len(bad)


def test_processed_fare_table_is_the_d4_build() -> None:
    """processed/fare_rules.csv (committed, read by the fare stub) equals what d4_fares.py builds."""
    built = d4_fares.build_rows(_dl.MANUAL / "fares")
    committed = [r for r in rows(_dl.PROCESSED / "fare_rules.csv") if not r["city"].startswith("#")]
    key = ("city", "mode", "kind", "max_km", "base_fare", "per_km", "night_pct", "min_fare", "effective_date")
    assert [tuple(r[k] for k in key) for r in committed] == [tuple(r[k] for k in key) for r in built]


# ---------------------------------------------------------------- holidays
def test_holiday_sheet_expands_ranges_and_flags_demo_date() -> None:
    expanded = d7_holidays.expand(_dl.read_csv(_dl.MANUAL / "holidays" / "maharashtra_2026.csv"))
    by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in expanded:
        by_date[r["date"]].append(r)
    assert any(
        r["kind"] == "public_holiday" for r in by_date["2026-11-10"]
    )  # Diwali Balipratipada (the demo date until it moved to 12 Nov)
    ganesh = [r for r in expanded if r["name"].startswith("Ganeshotsav")]
    assert len(ganesh) == 10 and all(r["city"] == "pune" for r in ganesh)
    with pytest.raises(ValueError):
        d7_holidays.expand([{"date": "2026-01-01", "kind": "party", "name": "x", "event_flag": "none"}])


# ---------------------------------------------------------------- OSM
@pytest.mark.parametrize(
    ("tags", "geom", "kind"),
    [
        ({"highway": "street_lamp"}, "Point", "street_lamp"),
        ({"amenity": "police"}, "Point", "police"),
        ({"amenity": "taxi", "name": "Auto stand"}, "Point", "auto_stand"),
        ({"railway": "station", "station": "subway", "name": "Civil Court"}, "Point", "metro_station"),
        ({"railway": "station", "name": "Pune Junction"}, "Point", "rail_station"),
        ({"amenity": "place_of_worship", "religion": "hindu"}, "Point", "temple"),
        ({"landuse": "commercial", "name": "Rajiv Gandhi Infotech Park"}, "Point", "it_park"),
        ({"shop": "convenience", "opening_hours": "24/7"}, "Point", "shop_24h"),
        ({"highway": "footway"}, "LineString", "footway"),
        ({"highway": "residential", "lit": "yes"}, "LineString", "lit_way"),
        ({"barrier": "kerb", "kerb": "lowered"}, "Point", "kerb"),
        ({"wheelchair": "yes"}, "Point", "wheelchair"),
        ({"building": "yes"}, "Point", None),
    ],
)
def test_osm_classification(tags: dict[str, str], geom: str, kind: str | None) -> None:
    assert d3_osm.classify(tags, geom) == kind


def test_overpass_elements_become_features() -> None:
    data = {
        "elements": [
            {
                "type": "node",
                "id": 1,
                "lat": 18.53,
                "lon": 73.85,
                "tags": {"amenity": "police", "name": "Police"},
            },
            {
                "type": "way",
                "id": 2,
                "center": {"lat": 18.52, "lon": 73.85},
                "tags": {"amenity": "college", "name": "C"},
            },
            {
                "type": "way",
                "id": 3,
                "geometry": [{"lat": 18.5, "lon": 73.8}, {"lat": 18.51, "lon": 73.81}],
                "tags": {"highway": "footway"},
            },
            {"type": "node", "id": 4, "lat": 18.5, "lon": 73.8, "tags": {"building": "yes"}},
        ]
    }
    feats = d3_osm.overpass_to_features(data)
    assert [f["properties"]["kind"] for f in feats] == ["police", "college", "footway"]
    assert feats[2]["geometry"]["type"] == "LineString"


# ---------------------------------------------------------------- rail timetable -> GTFS
def test_rail_timetable_to_gtfs(tmp_path: Path) -> None:
    stations = [
        {
            "line": "L",
            "station": "Pune Junction",
            "sequence": "1",
            "lat": "18.5285",
            "lon": "73.8743",
            "name_mr": "पुणे जंक्शन",
            "name_hi": "",
        },
        {
            "line": "L",
            "station": "Shivajinagar",
            "sequence": "2",
            "lat": "18.5317",
            "lon": "73.8478",
            "name_mr": "",
            "name_hi": "",
        },
    ]
    timetable = [
        {
            "line": "L",
            "trip_no": "99801",
            "station": "Pune Junction",
            "sequence": "1",
            "departure_time": "05:57",
            "day_type": "daily",
        },
        {
            "line": "L",
            "trip_no": "99801",
            "station": "Shivajinagar",
            "sequence": "2",
            "departure_time": "06:03",
            "day_type": "daily",
        },
    ]
    res = d2_metro_rail.timetable_to_gtfs(stations, timetable, tmp_path / "feed", "rail")
    assert res["problems"] == [] and res["trips"] == 1 and res["stop_times"] == 2
    with pytest.raises(ValueError):
        d2_metro_rail.timetable_to_gtfs(stations, [{**timetable[0], "station": "Lonavala"}], tmp_path / "x")


# ---------------------------------------------------------------- gazetteer merge
def test_gazetteer_merge_keeps_manual_and_drops_osm_duplicates() -> None:
    manual = [
        {
            "city": "pune",
            "name_en": "Shaniwar Wada",
            "aliases": "Shaniwarwada",
            "kind": "landmark",
            "lat": "18.5195",
            "lon": "73.8553",
            "source": "manual",
        }
    ]
    osm = [
        {
            "city": "pune",
            "name_en": "Shaniwarwada",
            "kind": "landmark",
            "lat": 18.5196,
            "lon": 73.8552,
        },  # alias
        {"city": "pune", "name_en": "Fergusson College", "kind": "college", "lat": 18.5236, "lon": 73.8402},
        {"city": "pune", "name_en": "Fergusson College", "kind": "college", "lat": 18.5237, "lon": 73.8403},
    ]
    merged = d5_gazetteer.merge(manual, osm)
    assert [m["name_en"] for m in merged] == ["Shaniwar Wada", "Fergusson College"]


def test_gtfs_check_rejects_empty_calendar(built: dict[str, Any], tmp_path: Path) -> None:
    import shutil

    feed = tmp_path / "feed"
    shutil.copytree(built["result"]["pmpml"]["folder"], feed)
    (feed / "calendar.txt").write_text(
        "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
    )
    problems, _ = gtfs_check.validate(feed)
    assert problems == ["calendar.txt / calendar_dates.txt are empty"]
