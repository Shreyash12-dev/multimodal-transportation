"""Load GTFS stops and routes with city-prefixed IDs (Backend Guide §11 step 2).

    python scripts/load_gtfs.py --city pune [--feed DIR ...] [--dry-run]

- Feeds: interim/gtfs/<operator>/ of the city (pmpml, punemetro, pune_rail ... see _common.OPERATORS) or
--feed.
- IDs get the city prefix: S_2231 -> PUN:S_2231, 125 -> PUN:125. A stop id reused by another feed for a
different
  place (> 50 m apart) is namespaced as PUN:<feed>_<id> (assign_ids, shared with build_headways.py).
- stop_type (college / it_park / station / other): station when served by metro or train or named like a
station;
  else name patterns (College, University, COEP, IT Park, Hinjewadi Phase ...); else the nearest OSM POI
  within
  range (college/university 250 m, IT park 400 m, rail/metro station 150 m) from
  processed/osm_features_<city>.geojson.
- name_hi / name_mr: GTFS translations.txt (stop_name, by record_id or field_value), else an exact name match
in
  processed/gazetteer_<city>.csv.
- routes: route_short_name, mode from route_type (bus / metro / train), bus_type from the optional bus_type
column.
Rows of the city are replaced in one transaction.
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.gazetteer import load_csv as load_gazetteer_csv
from app.data.gazetteer import normalise
from app.utils.geo import GridIndex, haversine_m
from scripts._common import (
    PROCESSED,
    Feed,
    base_parser,
    default_feeds,
    point_wkt,
    prefixed,
    read_feed,
    replace_rows,
    run,
    with_connection,
)

COLLISION_M: Final = 50.0
POI_RADIUS_M: Final = {"station": 150.0, "college": 250.0, "it_park": 400.0}
POI_KINDS: Final = {
    "rail_station": "station",
    "metro_station": "station",
    "college": "college",
    "university": "college",
    "it_park": "it_park",
}
STATION_NAME = re.compile(r"\b(station|metro|railway|junction|jn)\b|स्टेशन|स्थानक|मेट्रो", re.I)
COLLEGE_NAME = re.compile(
    r"\b(college|university|institute|vidyapeeth|coep|iit|engineering)\b|कॉलेज|महाविद्यालय|विद्यापीठ", re.I
)
IT_PARK_NAME = re.compile(
    r"\b(it park|tech ?park|infotech|eon|magarpatta|hinjewadi phase|phase [123]|cyber ?city)\b", re.I
)


def route_mode(route_type: str) -> str:
    try:
        t = int(route_type)
    except ValueError:
        return "bus"
    if t in (1, 0, 5, 7, 12) or 400 <= t < 500 or 900 <= t < 1000:
        return "metro"
    if t == 2 or 100 <= t < 200:
        return "train"
    return "bus"


# ---------------------------------------------------------------- id assignment (shared with build_headways)
@dataclass
class IdMap:
    stops: dict[tuple[str, str], str] = field(default_factory=dict)  # (feed, raw stop_id) -> final id
    routes: dict[tuple[str, str], str] = field(default_factory=dict)  # (feed, raw route_id) -> final id
    trips: dict[tuple[str, str], str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def assign_ids(feeds: Sequence[Feed], city: str) -> IdMap:
    ids = IdMap()
    seen_stop: dict[str, tuple[float, float]] = {}
    seen_route: set[str] = set()
    for feed in feeds:
        for s in feed.table("stops"):
            raw = s["stop_id"]
            final = prefixed(city, raw)
            try:
                pos = (float(s["stop_lat"]), float(s["stop_lon"]))
            except (KeyError, ValueError):
                continue
            if final in seen_stop and haversine_m(*seen_stop[final], *pos) > COLLISION_M:
                final = prefixed(city, f"{feed.name}_{raw}")
                ids.warnings.append(f"stop id {raw} reused by feed {feed.name}: namespaced as {final}")
            seen_stop.setdefault(final, pos)
            ids.stops[(feed.name, raw)] = final
        for r in feed.table("routes"):
            final = prefixed(city, r["route_id"])
            if final in seen_route:
                final = prefixed(city, f"{feed.name}_{r['route_id']}")
                ids.warnings.append(
                    f"route id {r['route_id']} reused by feed {feed.name}: namespaced as {final}"
                )
            seen_route.add(final)
            ids.routes[(feed.name, r["route_id"])] = final
        for t in feed.table("trips"):
            ids.trips[(feed.name, t["trip_id"])] = prefixed(city, t["trip_id"])
    return ids


# ---------------------------------------------------------------- stop_type and names
def load_pois(path: Path | None) -> GridIndex[str] | None:
    if not path or not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    items = []
    for f in data.get("features", []):
        kind = POI_KINDS.get(f["properties"].get("kind", ""))
        if kind and f["geometry"]["type"] == "Point":
            lon, lat = f["geometry"]["coordinates"]
            items.append((lat, lon, kind))
    return GridIndex(items, cell_m=400.0)


def classify_stop(name: str, lat: float, lon: float, modes: set[str], pois: GridIndex[str] | None) -> str:
    """Served mode / stop name first (strong signals), then the nearest OSM POI within its radius."""
    if modes & {"metro", "train"} or STATION_NAME.search(name):
        return "station"
    if COLLEGE_NAME.search(name):
        return "college"
    if IT_PARK_NAME.search(name):
        return "it_park"
    if pois is not None:
        best: tuple[float, str] | None = None
        for d, kind in pois.near(lat, lon, max(POI_RADIUS_M.values())):
            if d <= POI_RADIUS_M[kind] and (best is None or d < best[0]):
                best = (d, kind)
        if best:
            return best[1]
    return "other"


def translations(feed: Feed) -> tuple[dict[tuple[str, str], str], dict[tuple[str, str], str]]:
    """((record_id, lang) -> text, (stop_name, lang) -> text) for stops.stop_name."""
    by_id: dict[tuple[str, str], str] = {}
    by_value: dict[tuple[str, str], str] = {}
    for t in feed.table("translations"):
        if t.get("table_name") not in ("stops", "") or t.get("field_name", "stop_name") != "stop_name":
            continue
        lang = (t.get("language") or "").lower()[:2]
        if lang not in ("hi", "mr"):
            continue
        if t.get("record_id"):
            by_id[(t["record_id"], lang)] = t["translation"]
        elif t.get("field_value"):
            by_value[(t["field_value"], lang)] = t["translation"]
    return by_id, by_value


def gazetteer_names(path: Path | None) -> dict[str, tuple[str | None, str | None]]:
    if not path or not path.exists():
        return {}
    out: dict[str, tuple[str | None, str | None]] = {}
    for e in load_gazetteer_csv(path):
        for n in (e.name_en, *e.aliases):
            out.setdefault(normalise(n), (e.name_hi, e.name_mr))
    return out


# ---------------------------------------------------------------- parse
def parse(
    feeds: Sequence[Feed],
    city: str,
    pois: GridIndex[str] | None = None,
    gaz_names: dict[str, tuple[str | None, str | None]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], IdMap]:
    ids = assign_ids(feeds, city)
    gaz_names = gaz_names or {}
    stop_modes: dict[str, set[str]] = defaultdict(set)
    routes: dict[str, dict[str, Any]] = {}
    for feed in feeds:
        route_of_trip = {t["trip_id"]: t["route_id"] for t in feed.table("trips")}
        mode_of_route = {r["route_id"]: route_mode(r.get("route_type", "3")) for r in feed.table("routes")}
        for st in feed.table("stop_times"):
            raw_route = route_of_trip.get(st["trip_id"])
            sid = ids.stops.get((feed.name, st["stop_id"]))
            if raw_route and sid:
                stop_modes[sid].add(mode_of_route.get(raw_route, "bus"))
        for r in feed.table("routes"):
            rid = ids.routes[(feed.name, r["route_id"])]
            routes[rid] = {
                "route_id": rid,
                "city": city,
                "short_name": (r.get("route_short_name") or r.get("route_long_name") or "")[:32] or None,
                "mode": mode_of_route[r["route_id"]],
                "bus_type": (r.get("bus_type") or None),
            }
    stops: dict[str, dict[str, Any]] = {}
    for feed in feeds:
        by_id, by_value = translations(feed)
        for s in feed.table("stops"):
            sid = ids.stops.get((feed.name, s["stop_id"]))
            if not sid or sid in stops or s.get("location_type", "0") not in ("", "0"):
                continue
            name = s.get("stop_name", "").strip() or sid
            lat, lon = float(s["stop_lat"]), float(s["stop_lon"])
            gz_hi, gz_mr = gaz_names.get(normalise(name), (None, None))
            stops[sid] = {
                "stop_id": sid,
                "city": city,
                "name": name,
                "name_hi": by_id.get((s["stop_id"], "hi")) or by_value.get((name, "hi")) or gz_hi,
                "name_mr": by_id.get((s["stop_id"], "mr")) or by_value.get((name, "mr")) or gz_mr,
                "lat": lat,
                "lon": lon,
                "stop_type": classify_stop(name, lat, lon, stop_modes.get(sid, set()), pois),
            }
    return list(stops.values()), list(routes.values()), ids


# ---------------------------------------------------------------- write
INSERT_STOP = (
    "INSERT INTO stops (stop_id, city, name, name_hi, name_mr, geom, stop_type) "
    "VALUES (:stop_id, :city, :name, :name_hi, :name_mr, ST_GeomFromEWKT(:geom), :stop_type)"
)
INSERT_ROUTE = (
    "INSERT INTO routes (route_id, city, short_name, mode, bus_type) "
    "VALUES (:route_id, :city, :short_name, :mode, :bus_type)"
)


async def write_conn(conn: Any, city: str, stops: list[dict[str, Any]], routes: list[dict[str, Any]]) -> None:
    stop_rows = [
        {**{k: v for k, v in s.items() if k not in ("lat", "lon")}, "geom": point_wkt(s["lat"], s["lon"])}
        for s in stops
    ]
    await replace_rows(conn, "DELETE FROM stops WHERE city = :city", {"city": city}, INSERT_STOP, stop_rows)
    await replace_rows(conn, "DELETE FROM routes WHERE city = :city", {"city": city}, INSERT_ROUTE, routes)


async def write(city: str, stops: list[dict[str, Any]], routes: list[dict[str, Any]]) -> None:
    await with_connection(lambda conn: write_conn(conn, city, stops, routes))


def main(argv: list[str] | None = None) -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--feed", action="append", type=Path, help="GTFS folder or zip (repeatable)")
    ap.add_argument(
        "--osm", type=Path, help="osm_features GeoJSON (default processed/osm_features_<city>.geojson)"
    )
    ap.add_argument("--gazetteer", type=Path, help="default processed/gazetteer_<city>.csv")
    args = ap.parse_args(argv)
    paths = args.feed or default_feeds(args.city)
    if not paths:
        print(f"no GTFS feeds for {args.city} in interim/gtfs/ (run data_download/d1_gtfs.py)")
        return 1
    feeds = [read_feed(p) for p in paths]
    pois = load_pois(args.osm or PROCESSED / f"osm_features_{args.city}.geojson")
    gaz = gazetteer_names(args.gazetteer or PROCESSED / f"gazetteer_{args.city}.csv")
    stops, routes, ids = parse(feeds, args.city, pois, gaz)
    for w in ids.warnings:
        print(f"WARNING {w}")
    types: dict[str, int] = defaultdict(int)
    for s in stops:
        types[s["stop_type"]] += 1
    named = sum(1 for s in stops if s["name_mr"] or s["name_hi"])
    print(
        f"{args.city}: feeds {[f.name for f in feeds]} -> {len(stops)} stops ({dict(types)}; "
        f"{named} with hi/mr names; OSM POIs {'yes' if pois else 'no'}), {len(routes)} routes"
    )
    if args.dry_run:
        return 0
    run(write(args.city, stops, routes))
    print("stops and routes written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
