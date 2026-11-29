"""FALLBACK D1: build a valid Pune GTFS from curated published data (Doc 1 §6 D1 step 3).

Used when Transitland has no PMPML feed or TRANSITLAND_API_KEY is missing (d1_gtfs.py calls this automatically).
Input: manual/pune/stops.csv and manual/pune/routes.csv (real corridors, stop names in en/mr/hi, approximate published
coordinates). Output, two feeds so a real feed can later replace either one:
  pmpml      PMPML bus corridors (incl. 125 Hinjewadi -> COEP -> Pune Station)
  punemetro  Pune Metro Purple (PCMC - Swargate) and Aqua (Vanaz - Ramwadi)
Each feed: agency, stops, routes (+ non-standard bus_type column, ignored by OTP), trips, stop_times (with
shape_dist_traveled in km), calendar, feed_info and translations (stop names in mr/hi).

Timetables are headway-based: weekdays use the peak headway 08-11 and 17-20 and the off-peak headway otherwise,
Saturday the off-peak headway, Sunday off-peak + 5 min (always clamped to 8-20 min). Service runs 06:00-23:00.
Run times = distance x detour factor / scheduled speed. Everything is marked is_built_from_published_data in
raw/gtfs/README.md and feed_info.txt. Never use this feed to claim schedule accuracy.

    python build_gtfs_pune.py [--no-metro] [--day YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
import csv
import io
import shutil
import sys
import zipfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dl  # noqa: E402
import gtfs_check  # noqa: E402

DETOUR = {"bus": 1.10, "metro": 1.15, "train": 1.05}
ROUTE_TYPE = {"bus": 3, "metro": 1, "train": 2}
SERVICE_START, SERVICE_END = 6 * 60, 23 * 60
PEAK_HOURS = ((8, 11), (17, 20))
MIN_HEADWAY, MAX_HEADWAY = 8, 20
SERVICES = {
    "WK": (1, 1, 1, 1, 1, 0, 0),
    "SA": (0, 0, 0, 0, 0, 1, 0),
    "SU": (0, 0, 0, 0, 0, 0, 1),
}
CALENDAR_RANGE = ("20260101", "20271231")
AGENCIES = {
    "PMPML": ("Pune Mahanagar Parivahan Mahamandal Ltd (PMPML)", "https://pmpml.org"),
    "MahaMetro": ("Maharashtra Metro Rail Corporation (Pune Metro)", "https://www.punemetrorail.org"),
}
FEEDS = {"pmpml": ("bus",), "punemetro": ("metro",)}


@dataclass(frozen=True)
class Timetable:
    """How a city's headway sheet becomes trips (build_gtfs_city.py passes its own for Mumbai and Nashik)."""

    peak_hours: tuple[tuple[int, int], ...] = PEAK_HOURS
    min_headway: int = MIN_HEADWAY
    max_headway: int = MAX_HEADWAY
    sunday_extra: int = 5


@dataclass
class Stop:
    stop_id: str
    name: str
    name_mr: str
    name_hi: str
    lat: float
    lon: float
    interpolated: bool = False  # no known position: placed between its neighbours on a route


@dataclass
class RouteDef:
    route_id: str
    short_name: str
    long_name: str
    agency: str
    mode: str
    bus_type: str
    stops: list[str]
    headway_peak: int
    headway_offpeak: int
    speed_kmh: float
    anchor_stop: str
    first_anchor: int  # minutes after midnight
    service_start: int = SERVICE_START
    service_end: int = SERVICE_END


def _hm(value: str, default: int) -> int:
    if not value:
        return default
    h, m = value.split(":")[:2]
    return int(h) * 60 + int(m)


def fmt_time(minutes: float) -> str:
    m = int(round(minutes))
    return f"{m // 60:02d}:{m % 60:02d}:00"


def place_unlocated(stops: Mapping[str, Stop], routes: Sequence[RouteDef]) -> None:
    """Give every stop without a position one, evenly between the located stops around it on a route.
    The first route that spans it decides. Raises when a stop has no located stop on both sides anywhere."""
    todo = {s.stop_id for s in stops.values() if s.interpolated}
    progress = True
    while todo and progress:
        progress = False
        for route in routes:
            known = [i for i, sid in enumerate(route.stops) if sid not in todo]
            for a, b in zip(known, known[1:], strict=False):
                start, end = stops[route.stops[a]], stops[route.stops[b]]
                for i in range(a + 1, b):
                    stop = stops[route.stops[i]]
                    if stop.stop_id not in todo:
                        continue
                    f = (i - a) / (b - a)
                    stop.lat = round(start.lat + (end.lat - start.lat) * f, 6)
                    stop.lon = round(start.lon + (end.lon - start.lon) * f, 6)
                    todo.discard(stop.stop_id)
                    progress = True
    used = {sid for r in routes for sid in r.stops}
    if todo & used:
        raise ValueError(f"stops without a position and no located neighbours: {sorted(todo & used)}")


def load_inputs(
    manual_dir: Path, sheets: Sequence[tuple[str, str]] = (("stops.csv", "routes.csv"),),
) -> tuple[dict[str, Stop], list[RouteDef]]:
    """Stops and routes from the (stops, routes) sheet pairs that exist in manual_dir. A stop may leave lat and
    lon empty; it is then placed between its neighbours (place_unlocated)."""
    stops: dict[str, Stop] = {}
    routes: list[RouteDef] = []
    pairs = [(s, r) for s, r in sheets if (manual_dir / s).exists() and (manual_dir / r).exists()]
    if not pairs:
        raise FileNotFoundError(f"no stop / route sheets in {manual_dir}")
    for stop_sheet, _ in pairs:
        for r in _dl.read_csv(manual_dir / stop_sheet):
            if r["stop_id"] in stops:
                raise ValueError(f"stop {r['stop_id']} is defined twice")
            located = bool(r.get("lat")) and bool(r.get("lon"))
            stops[r["stop_id"]] = Stop(
                r["stop_id"], r["name"], r.get("name_mr", ""), r.get("name_hi", ""),
                float(r["lat"]) if located else 0.0, float(r["lon"]) if located else 0.0, not located)
    for _, route_sheet in pairs:
        for r in _dl.read_csv(manual_dir / route_sheet):
            seq = [s for s in r["stops"].split("|") if s]
            missing = [s for s in seq if s not in stops]
            if missing:
                raise ValueError(f"route {r['route_id']}: unknown stops {missing}")
            start = _hm(r.get("service_start", ""), SERVICE_START)
            routes.append(RouteDef(
                route_id=r["route_id"], short_name=r["short_name"], long_name=r["long_name"], agency=r["agency"],
                mode=r["mode"], bus_type=r.get("bus_type", ""), stops=seq,
                headway_peak=int(r["headway_peak_min"]), headway_offpeak=int(r["headway_offpeak_min"]),
                speed_kmh=float(r["speed_kmh"]), anchor_stop=r.get("anchor_stop") or seq[0],
                first_anchor=_hm(r.get("first_anchor", ""), start),
                service_start=start, service_end=_hm(r.get("service_end", ""), SERVICE_END),
            ))
    place_unlocated(stops, routes)
    return stops, routes


def headway(route: RouteDef, service: str, minute: float, timetable: Timetable = Timetable()) -> int:
    hour = int(minute // 60)
    peak = any(a <= hour < b for a, b in timetable.peak_hours)
    if service == "WK":
        h = route.headway_peak if peak else route.headway_offpeak
    elif service == "SA":
        h = route.headway_offpeak
    else:
        h = route.headway_offpeak + timetable.sunday_extra
    return max(timetable.min_headway, min(timetable.max_headway, h))


def cumulative(route: RouteDef, seq: Sequence[str], stops: Mapping[str, Stop]) -> tuple[list[float], list[float]]:
    """(cumulative km along the route, cumulative run minutes) for each stop in seq."""
    km, mins = [0.0], [0.0]
    factor = DETOUR.get(route.mode, 1.1)
    for a, b in zip(seq, seq[1:], strict=False):
        sa, sb = stops[a], stops[b]
        d = _dl.haversine_m(sa.lat, sa.lon, sb.lat, sb.lon) / 1000 * factor
        km.append(km[-1] + d)
        mins.append(mins[-1] + d / route.speed_kmh * 60)
    return km, mins


def build_trips(
    route: RouteDef, stops: Mapping[str, Stop], timetable: Timetable = Timetable(),
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    trips: list[dict[str, Any]] = []
    stop_times: list[dict[str, Any]] = []
    for direction, seq in ((0, route.stops), (1, list(reversed(route.stops)))):
        anchor = route.anchor_stop if direction == 0 else seq[0]
        km, mins = cumulative(route, seq, stops)
        anchor_off = mins[seq.index(anchor)]
        first = route.first_anchor if direction == 0 else route.service_start
        headsign = stops[seq[-1]].name
        for service in SERVICES:
            t = float(first)
            while t <= route.service_end:
                start = t - anchor_off
                suffix = "" if service == "WK" else f"_{service}"
                trip_id = f"{route.route_id}_{int(t) // 60:02d}{int(t) % 60:02d}_{direction + 1:02d}{suffix}"
                trips.append({"route_id": route.route_id, "service_id": service, "trip_id": trip_id,
                              "trip_headsign": headsign, "direction_id": direction})
                for i, sid in enumerate(seq):
                    clock = fmt_time(start + mins[i])
                    stop_times.append({"trip_id": trip_id, "arrival_time": clock, "departure_time": clock,
                                       "stop_id": sid, "stop_sequence": i + 1,
                                       "shape_dist_traveled": f"{km[i]:.3f}"})
                t += headway(route, service, t, timetable)
    return trips, stop_times


def write_table(folder: Path, name: str, fields: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> None:
    with (folder / name).open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(fields), extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def zip_folder(folder: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(folder.glob("*.txt")):
            zf.write(p, p.name)
    return buf.getvalue()


def write_feed(
    folder: Path, stops: Mapping[str, Stop], routes: Sequence[RouteDef], version: str, *,
    agency_names: Mapping[str, tuple[str, str]] = AGENCIES, timetable: Timetable = Timetable(),
    source: str = "manual/pune/*.csv (build_gtfs_pune.py)",
) -> dict[str, int]:
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    used = sorted({s for r in routes for s in r.stops})
    agencies = sorted({r.agency for r in routes})
    trips: list[dict[str, Any]] = []
    stop_times: list[dict[str, Any]] = []
    for r in routes:
        t, st = build_trips(r, stops, timetable)
        trips += t
        stop_times += st
    write_table(folder, "agency.txt", ("agency_id", "agency_name", "agency_url", "agency_timezone", "agency_lang"),
                [{"agency_id": a, "agency_name": agency_names[a][0], "agency_url": agency_names[a][1],
                  "agency_timezone": "Asia/Kolkata", "agency_lang": "en"} for a in agencies])
    write_table(folder, "stops.txt", ("stop_id", "stop_name", "stop_lat", "stop_lon", "location_type"),
                [{"stop_id": s, "stop_name": stops[s].name, "stop_lat": f"{stops[s].lat:.6f}",
                  "stop_lon": f"{stops[s].lon:.6f}", "location_type": 0} for s in used])
    write_table(folder, "routes.txt",
                ("route_id", "agency_id", "route_short_name", "route_long_name", "route_type", "bus_type"),
                [{"route_id": r.route_id, "agency_id": r.agency, "route_short_name": r.short_name,
                  "route_long_name": r.long_name, "route_type": ROUTE_TYPE[r.mode], "bus_type": r.bus_type}
                 for r in routes])
    write_table(folder, "trips.txt", ("route_id", "service_id", "trip_id", "trip_headsign", "direction_id"), trips)
    write_table(folder, "stop_times.txt", ("trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence",
                                           "shape_dist_traveled"), stop_times)
    write_table(folder, "calendar.txt", ("service_id", "monday", "tuesday", "wednesday", "thursday", "friday",
                                         "saturday", "sunday", "start_date", "end_date"),
                [{"service_id": sid, **dict(zip(("monday", "tuesday", "wednesday", "thursday", "friday",
                                                  "saturday", "sunday"), days, strict=True)),
                  "start_date": CALENDAR_RANGE[0], "end_date": CALENDAR_RANGE[1]} for sid, days in SERVICES.items()])
    write_table(folder, "feed_info.txt", ("feed_publisher_name", "feed_publisher_url", "feed_lang", "feed_version"),
                [{"feed_publisher_name": "TravelAI - built from published data (not an official feed)",
                  "feed_publisher_url": "https://github.com/", "feed_lang": "en", "feed_version": version}])
    translations = []
    for s in used:
        for lang, text in (("mr", stops[s].name_mr), ("hi", stops[s].name_hi)):
            if text:
                translations.append({"table_name": "stops", "field_name": "stop_name", "language": lang,
                                     "translation": text, "record_id": s})
    write_table(folder, "translations.txt",
                ("table_name", "field_name", "language", "translation", "record_id"), translations)
    (folder / "BUILT_FROM_PUBLISHED_DATA").write_text(
        f"is_built_from_published_data=true\nsource={source}\n", encoding="utf-8")
    return {"routes": len(routes), "trips": len(trips), "stop_times": len(stop_times), "stops": len(used)}


def build(
    manual_dir: Path = _dl.MANUAL / "pune", interim_root: Path = _dl.INTERIM / "gtfs",
    raw_dir: Path = _dl.RAW / "gtfs", day: str | None = None, metro: bool = True, readme: bool = True,
) -> dict[str, dict[str, Any]]:
    stops, routes = load_inputs(manual_dir)
    day = day or _dl.today()
    out: dict[str, dict[str, Any]] = {}
    for feed, modes in FEEDS.items():
        if feed == "punemetro" and not metro:
            continue
        chosen = [r for r in routes if r.mode in modes]
        folder = interim_root / feed
        counts = write_feed(folder, stops, chosen, version=day)
        zip_path = _dl.save_raw(raw_dir / _dl.dated_name(f"{feed}_built", "zip", day), zip_folder(folder))
        problems, stats = gtfs_check.validate(folder)
        if readme:
            gtfs_check.write_readme_section(
                raw_dir / "README.md", feed, zip_path.name, problems, stats, built_from_published_data=True,
                notes="fallback feed from manual/pune (approx coordinates, headway-based timetable, corridor codes "
                      "Cxx instead of unverified PMPML numbers)")
        out[feed] = {"folder": str(folder), "zip": str(zip_path), "problems": problems, **counts}
    return out


def main(argv: list[str] | None = None) -> int:
    _dl.setup_logging()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-metro", action="store_true", help="skip the punemetro feed (a timetable feed replaces it)")
    ap.add_argument("--day", help="date for file names (default today)")
    args = ap.parse_args(argv)
    result = build(day=args.day, metro=not args.no_metro)
    bad = False
    for feed, info in result.items():
        status = "OK" if not info["problems"] else "PROBLEMS: " + "; ".join(info["problems"])
        bad |= bool(info["problems"])
        print(f"{feed}: {info['routes']} routes, {info['trips']} trips, {info['stop_times']} stop_times -> "
              f"{info['folder']} ({status})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
