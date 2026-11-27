"""Compute median headways per route, stop, hour and day type (Backend Guide §11 step 3).

    python scripts/build_headways.py --city pune [--feed DIR ...] [--dry-run]

From GTFS trips + stop_times + calendar (calendar_dates-only services use the weekdays of their added dates):
 1. every departure is filed under (route, stop, direction, day_type) - day types weekday / saturday / sunday
 from
    the service's calendar days;
 2. consecutive departures give gaps (equal times collapse; gaps over 120 min are service breaks and
 dropped); each
    gap is filed under the hour of the LATER departure (the gap a rider arriving in that hour sees);
 3. median gap per (route, stop, hour, day_type), both directions pooled, rounded to 0.1 min.
Holiday rows copy the Sunday rows (Indian operators run the Sunday/holiday timetable) unless a feed has its
own.
IDs use the same prefixing as load_gtfs.py. The city's rows in headways are replaced in one transaction.
"""

from __future__ import annotations

import datetime as dt
import statistics
import sys
from collections import defaultdict
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path
from typing import Any, Final

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.headways import HeadwayRow
from scripts._common import (
    CITY_PREFIX,
    Feed,
    base_parser,
    default_feeds,
    gtfs_time_min,
    read_feed,
    replace_rows,
    run,
    with_connection,
)
from scripts.load_gtfs import assign_ids

MAX_GAP_MIN: Final = 120.0
WEEKDAYS: Final = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def service_day_types(feed: Feed) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for c in feed.table("calendar"):
        for i, day in enumerate(WEEKDAYS):
            if c.get(day) == "1":
                out[c["service_id"]].add("weekday" if i < 5 else "saturday" if i == 5 else "sunday")
    for cd in feed.table("calendar_dates"):
        if cd.get("exception_type") == "1" and cd["service_id"] not in out:
            try:
                wd = dt.datetime.strptime(cd["date"], "%Y%m%d").weekday()
            except ValueError:
                continue
            out.setdefault(cd["service_id"], set())
            out[cd["service_id"]].add("weekday" if wd < 5 else "saturday" if wd == 5 else "sunday")
    return out


def departures(feeds: Sequence[Feed], city: str) -> dict[tuple[str, str, str, str], list[float]]:
    """(route_id, stop_id, direction, day_type) -> departure minutes (prefixed ids)."""
    ids = assign_ids(feeds, city)
    out: dict[tuple[str, str, str, str], list[float]] = defaultdict(list)
    for feed in feeds:
        days = service_day_types(feed)
        trips = {t["trip_id"]: t for t in feed.table("trips")}
        for st in feed.table("stop_times"):
            trip = trips.get(st["trip_id"])
            t = gtfs_time_min(st.get("departure_time") or st.get("arrival_time") or "")
            if trip is None or t is None:
                continue
            route = ids.routes.get((feed.name, trip["route_id"]))
            stop = ids.stops.get((feed.name, st["stop_id"]))
            if not route or not stop:
                continue
            for day_type in days.get(trip["service_id"], ()):
                out[(route, stop, trip.get("direction_id") or "0", day_type)].append(t)
    return out


def compute_headways(deps: dict[tuple[str, str, str, str], list[float]]) -> list[HeadwayRow]:
    pooled: dict[tuple[str, str, int, str], list[float]] = defaultdict(list)
    for (route, stop, _direction, day_type), times in deps.items():
        ts = sorted(set(round(x, 2) for x in times))
        for a, b in pairwise(ts):
            gap = b - a
            if 0 < gap <= MAX_GAP_MIN:
                pooled[(route, stop, int(b // 60) % 24, day_type)].append(gap)
    rows = [HeadwayRow(r, s, h, d, round(statistics.median(g), 1)) for (r, s, h, d), g in pooled.items()]
    has_holiday = {(r.route_id, r.stop_id) for r in rows if r.day_type == "holiday"}
    rows += [
        HeadwayRow(r.route_id, r.stop_id, r.hour, "holiday", r.median_gap_min)
        for r in rows
        if r.day_type == "sunday" and (r.route_id, r.stop_id) not in has_holiday
    ]
    rows.sort(key=lambda r: (r.route_id, r.stop_id, r.day_type, r.hour))
    return rows


INSERT = (
    "INSERT INTO headways (route_id, stop_id, hour, day_type, median_gap_min) "
    "VALUES (:route_id, :stop_id, :hour, :day_type, :median_gap_min)"
)


async def write_conn(conn: Any, city: str, rows: list[HeadwayRow]) -> None:
    await replace_rows(
        conn,
        "DELETE FROM headways WHERE route_id LIKE :p",
        {"p": f"{CITY_PREFIX[city]}:%"},
        INSERT,
        [r.__dict__ for r in rows],
    )


async def write(city: str, rows: list[HeadwayRow]) -> None:
    await with_connection(lambda conn: write_conn(conn, city, rows))


def main(argv: list[str] | None = None) -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--feed", action="append", type=Path)
    args = ap.parse_args(argv)
    paths = args.feed or default_feeds(args.city)
    if not paths:
        print(f"no GTFS feeds for {args.city}")
        return 1
    rows = compute_headways(departures([read_feed(p) for p in paths], args.city))
    routes = {r.route_id for r in rows}
    gaps = [r.median_gap_min for r in rows if r.day_type == "weekday"]
    print(
        f"{args.city}: {len(rows)} headway rows for {len(routes)} routes; weekday median gap "
        f"{statistics.median(gaps) if gaps else 'n/a'} min"
    )
    if args.dry_run:
        return 0
    run(write(args.city, rows))
    print("headways written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
