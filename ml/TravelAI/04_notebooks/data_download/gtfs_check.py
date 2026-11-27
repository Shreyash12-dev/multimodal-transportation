"""GTFS validation used by d1_gtfs.py, build_gtfs_pune.py and d2_metro_rail.py (Doc 1 §6 D1 step 5).

validate(feed_dir) -> (problems, stats). A feed passes when problems is empty: required files present, stops/routes/
stop_times not empty, every stop has coordinates inside India, every stop_time points at a known trip and stop, times
parse and never go backwards within a trip. write_readme_section() records the result in raw/gtfs/README.md.
"""

from __future__ import annotations

import csv
import datetime as dt
from collections import defaultdict
from pathlib import Path
from typing import Any

REQUIRED = ("agency.txt", "stops.txt", "routes.txt", "trips.txt", "stop_times.txt")
INDIA_BBOX = (68.0, 6.0, 98.0, 37.5)  # min_lon, min_lat, max_lon, max_lat


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(fh)]


def parse_time_min(value: str) -> float | None:
    """GTFS HH:MM:SS (hours may exceed 24) -> minutes after midnight."""
    try:
        h, m, s = (int(x) for x in value.split(":"))
    except ValueError:
        return None
    return h * 60 + m + s / 60


def validate(feed_dir: Path) -> tuple[list[str], dict[str, Any]]:
    problems: list[str] = []
    for name in REQUIRED:
        if not (feed_dir / name).exists():
            problems.append(f"missing {name}")
    if not (feed_dir / "calendar.txt").exists() and not (feed_dir / "calendar_dates.txt").exists():
        problems.append("missing calendar.txt and calendar_dates.txt")
    elif not _rows(feed_dir / "calendar.txt") and not _rows(feed_dir / "calendar_dates.txt"):
        problems.append("calendar.txt / calendar_dates.txt are empty")

    stops = _rows(feed_dir / "stops.txt")
    routes = _rows(feed_dir / "routes.txt")
    trips = _rows(feed_dir / "trips.txt")
    stop_times = _rows(feed_dir / "stop_times.txt")
    for label, rows in (("stops", stops), ("routes", routes), ("trips", trips), ("stop_times", stop_times)):
        if not rows:
            problems.append(f"{label}.txt is empty")

    min_lon, min_lat, max_lon, max_lat = INDIA_BBOX
    stop_ids = set()
    bad_coords = 0
    for s in stops:
        stop_ids.add(s.get("stop_id", ""))
        try:
            lat, lon = float(s.get("stop_lat", "")), float(s.get("stop_lon", ""))
        except ValueError:
            bad_coords += 1
            continue
        if not (min_lat <= lat <= max_lat and min_lon <= lon <= max_lon):
            bad_coords += 1
    if bad_coords:
        problems.append(f"{bad_coords} stops with missing or out-of-India coordinates")

    trip_ids = {t.get("trip_id", "") for t in trips}
    route_ids = {r.get("route_id", "") for r in routes}
    orphan_trips = sum(1 for t in trips if t.get("route_id") not in route_ids)
    if orphan_trips:
        problems.append(f"{orphan_trips} trips reference unknown routes")

    unknown_stop = unknown_trip = bad_time = backwards = 0
    by_trip: dict[str, list[tuple[int, float]]] = defaultdict(list)
    for st in stop_times:
        if st.get("stop_id") not in stop_ids:
            unknown_stop += 1
        if st.get("trip_id") not in trip_ids:
            unknown_trip += 1
        t = parse_time_min(st.get("departure_time") or st.get("arrival_time") or "")
        if t is None:
            bad_time += 1
            continue
        try:
            seq = int(st.get("stop_sequence", "0"))
        except ValueError:
            seq = 0
        by_trip[st.get("trip_id", "")].append((seq, t))
    for times in by_trip.values():
        times.sort()
        if any(b[1] < a[1] for a, b in zip(times, times[1:], strict=False)):
            backwards += 1
    for count, msg in (
        (unknown_stop, "stop_times reference unknown stops"),
        (unknown_trip, "stop_times reference unknown trips"),
        (bad_time, "stop_times with unparseable times"),
        (backwards, "trips whose times go backwards"),
    ):
        if count:
            problems.append(f"{count} {msg}")

    stats = {
        "stops": len(stops),
        "routes": len(routes),
        "trips": len(trips),
        "stop_times": len(stop_times),
        "route_short_names": sorted({r.get("route_short_name", "") for r in routes})[:50],
    }
    return problems, stats


def write_readme_section(
    readme: Path, feed: str, source_file: str, problems: list[str], stats: dict[str, Any], *,
    built_from_published_data: bool, notes: str = "",
) -> None:
    """Append one dated validation section to raw/gtfs/README.md (existing text is kept)."""
    readme.parent.mkdir(parents=True, exist_ok=True)
    head = "" if readme.exists() else (
        "# Raw GTFS (D1)\n\nSave each feed untouched as `<operator>_<YYYY-MM-DD>.zip`; unzip into "
        "`01_data/interim/gtfs/<operator>/`.\n\n## Validation notes\n"
    )
    lines = [
        f"\n### {feed} - {dt.date.today().isoformat()}",
        f"- file: `{source_file}`",
        f"- is_built_from_published_data: {str(built_from_published_data).lower()}",
        f"- stops {stats.get('stops')}, routes {stats.get('routes')}, trips {stats.get('trips')}, "
        f"stop_times {stats.get('stop_times')}",
        f"- validation: {'OK' if not problems else 'PROBLEMS'}",
        *[f"  - {p}" for p in problems],
    ]
    if notes:
        lines.append(f"- notes: {notes}")
    with readme.open("a", encoding="utf-8") as fh:
        fh.write(head + "\n".join(lines) + "\n")
