"""D2 metro and suburban rail timetables -> GTFS for OTP (Doc 1 §6 D2).

There is no guaranteed public API for Maha-Metro / MMRDA / Indian Railways (NTES) timetables and scraping NTES is not
permitted without checking terms, so timetables are TYPED by hand from the official PDFs/pages into CSV:

  manual/<city>/rail_stations.csv   line, station, sequence, lat, lon, name_mr, name_hi
  manual/<city>/<kind>_timetable.csv  line, trip_no, station, sequence, departure_time, day_type
      (Doc 1 columns line, station, sequence, departure_time, day_type, plus trip_no to group rows into runs;
       day_type = weekday | saturday | sunday | daily)

This script
 1. writes empty dated CSV templates to raw/railways/ (once per day, never overwritten);
 2. copies any filled timetable untouched to raw/railways/ (dated) and a cleaned CSV to processed/;
 3. converts it to a GTFS feed in interim/gtfs/<city>_rail/ (kind rail) or interim/gtfs/<city>metro/ (kind metro,
    which replaces the headway-based metro feed from build_gtfs_pune.py - rebuild that one with --no-metro),
    validates it and zips it to processed/gtfs/ for OTP (routing/ in Backend Guide §11 step 1).

    python d2_metro_rail.py [--city pune] [--kind rail|metro]
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dl  # noqa: E402
import gtfs_check  # noqa: E402
from build_gtfs_pune import CALENDAR_RANGE, write_table, zip_folder  # noqa: E402

TIMETABLE_FIELDS = ("line", "trip_no", "station", "sequence", "departure_time", "day_type")
STATION_FIELDS = ("line", "station", "sequence", "lat", "lon", "name_mr", "name_hi")
DAY_SERVICES = {
    "weekday": ("WK", (1, 1, 1, 1, 1, 0, 0)),
    "saturday": ("SA", (0, 0, 0, 0, 0, 1, 0)),
    "sunday": ("SU", (0, 0, 0, 0, 0, 0, 1)),
    "daily": ("DLY", (1, 1, 1, 1, 1, 1, 1)),
}
AGENCY = {
    "rail": ("CR", "Indian Railways - Central Railway (suburban)", "https://enquiry.indianrail.gov.in"),
    "metro": ("MahaMetro", "Maharashtra Metro Rail Corporation (Pune Metro)", "https://www.punemetrorail.org"),
}
ROUTE_TYPE = {"rail": 2, "metro": 1}


def write_templates(day: str | None = None) -> list[Path]:
    header = ",".join(TIMETABLE_FIELDS) + "\n"
    example = "# example: Pune-Lonavala local,99801,Pune Junction,1,05:57:00,daily\n"
    out = []
    for name in ("metro_timetable_template", "suburban_rail_template"):
        out.append(_dl.save_raw(_dl.raw_path("railways", name, "csv", day), (header + example).encode("utf-8")))
    stations = ",".join(STATION_FIELDS) + "\n"
    out.append(_dl.save_raw(_dl.raw_path("railways", "rail_stations_template", "csv", day), stations.encode()))
    return out


def slug(text: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in text.strip()).strip("_").upper()[:40]


def timetable_to_gtfs(
    stations: list[dict[str, str]], timetable: list[dict[str, str]], folder: Path, kind: str = "rail",
) -> dict[str, Any]:
    """Convert typed station + timetable rows into a GTFS feed folder. Returns counts + validation problems."""
    import shutil

    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    station_rows: dict[str, dict[str, str]] = {}
    for s in stations:
        station_rows.setdefault(s["station"], s)
    unknown = sorted({r["station"] for r in timetable} - set(station_rows))
    if unknown:
        raise ValueError(f"timetable stations missing from rail_stations.csv: {unknown}")
    stop_id = {name: f"R_{slug(name)}" for name in station_rows}

    runs: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    for r in timetable:
        day = r.get("day_type", "daily").strip().lower() or "daily"
        if day not in DAY_SERVICES:
            raise ValueError(f"day_type {day!r} not in {list(DAY_SERVICES)}")
        runs[(r["line"], r["trip_no"], day)].append(r)

    agency_id, agency_name, agency_url = AGENCY[kind]
    lines = sorted({line for line, _, _ in runs})
    route_id = {line: f"{'RL' if kind == 'rail' else 'ML'}_{slug(line)}" for line in lines}
    trips, stop_times = [], []
    for (line, trip_no, day), rows in sorted(runs.items()):
        rows.sort(key=lambda x: int(x["sequence"]))
        trip_id = f"{route_id[line]}_{slug(trip_no)}_{DAY_SERVICES[day][0]}"
        first_seq, last_seq = int(rows[0]["sequence"]), int(rows[-1]["sequence"])
        trips.append({"route_id": route_id[line], "service_id": DAY_SERVICES[day][0], "trip_id": trip_id,
                      "trip_headsign": rows[-1]["station"], "direction_id": 0 if last_seq > first_seq else 1})
        for i, r in enumerate(rows):
            t = r["departure_time"] if r["departure_time"].count(":") == 2 else r["departure_time"] + ":00"
            stop_times.append({"trip_id": trip_id, "arrival_time": t, "departure_time": t,
                               "stop_id": stop_id[r["station"]], "stop_sequence": i + 1})
    used_days = sorted({d for _, _, d in runs})
    write_table(folder, "agency.txt", ("agency_id", "agency_name", "agency_url", "agency_timezone"),
                [{"agency_id": agency_id, "agency_name": agency_name, "agency_url": agency_url,
                  "agency_timezone": "Asia/Kolkata"}])
    write_table(folder, "stops.txt", ("stop_id", "stop_name", "stop_lat", "stop_lon", "location_type"),
                [{"stop_id": stop_id[n], "stop_name": n, "stop_lat": s["lat"], "stop_lon": s["lon"],
                  "location_type": 0} for n, s in station_rows.items()])
    write_table(folder, "routes.txt", ("route_id", "agency_id", "route_short_name", "route_long_name", "route_type"),
                [{"route_id": route_id[ln], "agency_id": agency_id, "route_short_name": ln[:12],
                  "route_long_name": ln, "route_type": ROUTE_TYPE[kind]} for ln in lines])
    write_table(folder, "trips.txt", ("route_id", "service_id", "trip_id", "trip_headsign", "direction_id"), trips)
    write_table(folder, "stop_times.txt",
                ("trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence"), stop_times)
    write_table(folder, "calendar.txt", ("service_id", "monday", "tuesday", "wednesday", "thursday", "friday",
                                         "saturday", "sunday", "start_date", "end_date"),
                [{"service_id": DAY_SERVICES[d][0],
                  **dict(zip(("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"),
                             DAY_SERVICES[d][1], strict=True)),
                  "start_date": CALENDAR_RANGE[0], "end_date": CALENDAR_RANGE[1]} for d in used_days])
    translations = [
        {"table_name": "stops", "field_name": "stop_name", "language": lang, "translation": s[f"name_{lang}"],
         "record_id": stop_id[n]}
        for n, s in station_rows.items() for lang in ("mr", "hi") if s.get(f"name_{lang}")
    ]
    write_table(folder, "translations.txt",
                ("table_name", "field_name", "language", "translation", "record_id"), translations)
    problems, stats = gtfs_check.validate(folder)
    return {"problems": problems, **stats}


def main(argv: list[str] | None = None) -> int:
    _dl.setup_logging()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city", default="pune", choices=list(_dl.CITY_PREFIX))
    ap.add_argument("--kind", default="rail", choices=["rail", "metro"])
    args = ap.parse_args(argv)
    for p in write_templates():
        print(f"template: {p}")
    manual = _dl.MANUAL / args.city
    stations_csv, timetable_csv = manual / "rail_stations.csv", manual / f"{args.kind}_timetable.csv"
    if not timetable_csv.exists():
        print(f"no typed timetable at {timetable_csv}: fill the template from the official timetable "
              f"(headway-based metro feed from build_gtfs_pune.py stays in use)")
        return 0
    if not stations_csv.exists():
        print(f"missing {stations_csv}")
        return 1
    _dl.copy_manual_to_raw(timetable_csv, "railways", f"{args.city}_{args.kind}_timetable")
    stations, timetable = _dl.read_csv(stations_csv), _dl.read_csv(timetable_csv)
    _dl.write_csv(_dl.PROCESSED / f"{args.city}_{args.kind}_timetable.csv", timetable, TIMETABLE_FIELDS)
    # the metro feed name matches the one build_gtfs_pune.py / build_gtfs_city.py write (punemetro, mumbai_metro)
    metro_feed = "punemetro" if args.city == "pune" else f"{args.city}_metro"
    feed = f"{args.city}_rail" if args.kind == "rail" else metro_feed
    folder = _dl.INTERIM / "gtfs" / feed
    res = timetable_to_gtfs(stations, timetable, folder, args.kind)
    out_zip = _dl.PROCESSED / "gtfs" / _dl.dated_name(feed, "zip")
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    out_zip.write_bytes(zip_folder(folder))
    gtfs_check.write_readme_section(_dl.RAW / "gtfs" / "README.md", feed, timetable_csv.name, res["problems"], res,
                                    built_from_published_data=True, notes="typed from official timetable")
    print(f"{feed}: {res['routes']} routes, {res['trips']} trips -> {folder} "
          f"({'OK' if not res['problems'] else res['problems']}); OTP zip {out_zip}")
    return 1 if res["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
