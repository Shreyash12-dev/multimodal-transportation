"""D1 / D2 stop sequences from OpenStreetMap route relations -> manual/<city>/osm_stops.csv + osm_routes.csv.

Metro and suburban rail lines (and a few bus routes) are mapped in OSM as route relations with their stops in
order. manual/<city>/osm_lines.csv selects the relations and gives what OSM does not have: the line's short name,
agency, headways, speed and service hours. This script reads the city extract (d3_osm.py --clip) and writes the
two sheets build_gtfs_city.py reads. The sheets are committed, so building the feeds needs no OSM file.

Stops of one feed that share a cleaned name within 200 m become one stop (e.g. a station used by two lines).
Marathi / Hindi names come from the stop's name:mr / name:hi tags, else a station node within 400 m.
Stops outside the city box are absent from the extract, so lines end at the last stop inside it.

    pip install osmium==4.0.2
    python d2b_osm_lines.py --city mumbai

Licence: OpenStreetMap data (c) OpenStreetMap contributors, ODbL 1.0.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dl  # noqa: E402

MERGE_M = 200.0
NAME_M = 400.0
STOP_FIELDS = ("stop_id", "name", "name_mr", "name_hi", "lat", "lon", "coord_quality", "notes")
ROUTE_FIELDS = ("route_id", "short_name", "long_name", "agency", "mode", "bus_type", "stops", "headway_peak_min",
                "headway_offpeak_min", "speed_kmh", "anchor_stop", "first_anchor", "service_start", "service_end",
                "number_verified", "source_url", "notes")
FEED_PREFIX = {"train": "R", "metro": "M", "bus": "BO"}  # BO: OSM bus stops, apart from the typed B_ ones
# qualifiers that name the line, not the place: "Dadar (Central)", "Dahisar (East) [Line 7]", "Andheri (WR)"
NOISE = re.compile(
    r"\s*[\[(]\s*(line\s*\w+|local|suburban|central|western|harbour line|western line|wr|cr|eastbound|westbound)"
    r"\s*[\])]", re.I)
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def clean_name(name: str) -> str:
    name = " ".join(name.split())  # some OSM names carry line breaks
    text = NOISE.sub("", name).strip()
    return re.sub(r"\s+Station$", "", text).strip() or name


def slug(text: str) -> str:
    return re.sub(r"_+", "_", "".join(ch if ch.isalnum() and ch.isascii() else "_" for ch in text)).strip("_").upper()[:32]


def read_relations(pbf: Path, ids: set[int]) -> tuple[dict[int, list[dict[str, Any]]], list[dict[str, Any]]]:
    """(relation id -> ordered stops {name, name_mr, name_hi, lat, lon}, station nodes with a Devanagari name)."""
    import osmium

    members: dict[int, list[tuple[str, int, str]]] = {}

    class Relations(osmium.SimpleHandler):  # type: ignore[misc]
        def relation(self, r: Any) -> None:
            if r.id in ids:
                members[r.id] = [(m.type, m.ref, m.role) for m in r.members]

    Relations().apply_file(str(pbf))
    wanted = {ref for m in members.values() for kind, ref, role in m if kind == "n"}
    nodes: dict[int, dict[str, Any]] = {}
    stations: list[dict[str, Any]] = []

    class Nodes(osmium.SimpleHandler):  # type: ignore[misc]
        def node(self, n: Any) -> None:
            if not n.tags:
                return
            tags = {t.k: t.v for t in n.tags}
            point = {"lat": n.location.lat, "lon": n.location.lon, "tags": tags}
            if n.id in wanted:
                nodes[n.id] = point
            if tags.get("railway") in ("station", "halt") or tags.get("public_transport") == "station":
                stations.append(point)

    Nodes().apply_file(str(pbf))
    out: dict[int, list[dict[str, Any]]] = {}
    for rid, refs in members.items():
        stops = [(ref, role) for kind, ref, role in refs if kind == "n" and role.startswith("stop")]
        if not stops:
            stops = [(ref, role) for kind, ref, role in refs if kind == "n" and role.startswith("platform")]
        seq = []
        for ref, _ in stops:
            node = nodes.get(ref)
            if node is None:
                continue
            tags = node["tags"]
            name = tags.get("name:en") or tags.get("name", "")
            if not name:
                continue
            seq.append({"name": clean_name(name), "lat": node["lat"], "lon": node["lon"],
                        "name_mr": tags.get("name:mr", ""), "name_hi": tags.get("name:hi", "")})
        out[rid] = seq
    return out, stations


def local_name(stop: dict[str, Any], stations: list[dict[str, Any]], lang: str) -> str:
    """The stop's own Devanagari name, else that of the nearest station node within NAME_M with the same name."""
    own = str(stop.get(f"name_{lang}") or "")
    if _DEVANAGARI.search(own):
        return clean_name(own)
    key = slug(stop["name"])
    best: tuple[float, str] | None = None
    for s in stations:
        value = s["tags"].get(f"name:{lang}", "")
        if not _DEVANAGARI.search(value):
            continue
        d = _dl.haversine_m(stop["lat"], stop["lon"], s["lat"], s["lon"])
        english = slug(clean_name(s["tags"].get("name:en") or s["tags"].get("name", "")))
        if d <= NAME_M and (english == key or not english) and (best is None or d < best[0]):
            best = (d, value)
    return clean_name(best[1]) if best else ""


def build(
    lines: list[dict[str, str]], relations: dict[int, list[dict[str, Any]]], stations: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    stops: list[dict[str, Any]] = []
    routes: list[dict[str, Any]] = []
    for line in lines:
        rid = int(line["relation_id"])
        seq = relations.get(rid) or []
        if len(seq) < 2:
            raise ValueError(f"relation {rid} ({line['route_id']}): fewer than 2 named stops in the extract")
        prefix = FEED_PREFIX[line["mode"]]
        ids: list[str] = []
        for stop in seq:
            found = next(
                (s for s in stops if s["stop_id"].startswith(f"{prefix}_") and s["name"] == stop["name"]
                 and _dl.haversine_m(stop["lat"], stop["lon"], float(s["lat"]), float(s["lon"])) <= MERGE_M),
                None,
            )
            if found is None:
                base = f"{prefix}_{slug(stop['name'])}"
                stop_id, n = base, 1
                while any(s["stop_id"] == stop_id for s in stops):
                    n += 1
                    stop_id = f"{base}_{n}"
                found = {"stop_id": stop_id, "name": stop["name"], "name_mr": local_name(stop, stations, "mr"),
                         "name_hi": local_name(stop, stations, "hi"), "lat": f"{stop['lat']:.6f}",
                         "lon": f"{stop['lon']:.6f}", "coord_quality": "osm", "notes": f"relation {rid}"}
                stops.append(found)
            if not ids or ids[-1] != found["stop_id"]:
                ids.append(found["stop_id"])
        routes.append({
            **{k: line.get(k, "") for k in ROUTE_FIELDS},
            "stops": "|".join(ids),
            "source_url": f"https://www.openstreetmap.org/relation/{rid}",
        })
    return stops, routes


def main(argv: list[str] | None = None) -> int:
    _dl.setup_logging()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city", default="mumbai", choices=list(_dl.CITY_BBOX))
    ap.add_argument("--pbf", type=Path, help="default: newest raw/osm/<city>_<date>.osm.pbf")
    args = ap.parse_args(argv)
    manual = _dl.MANUAL / args.city
    selection = manual / "osm_lines.csv"
    if not selection.exists():
        print(f"no {selection}: nothing to extract for {args.city}")
        return 0
    pbf = args.pbf or _dl.latest_raw("osm", args.city, "osm.pbf")
    if pbf is None:
        print("no city extract in raw/osm/: run d3_osm.py --clip first")
        return 1
    lines = _dl.read_csv(selection)
    relations, stations = read_relations(pbf, {int(x["relation_id"]) for x in lines})
    stops, routes = build(lines, relations, stations)
    overrides = manual / "osm_names.csv"  # corrections of wrong OSM translations: stop_id, name_mr, name_hi
    if overrides.exists():
        fixes = {r["stop_id"]: r for r in _dl.read_csv(overrides)}
        for s in stops:
            fix = fixes.get(s["stop_id"])
            if fix:
                s["name_mr"], s["name_hi"] = fix.get("name_mr", ""), fix.get("name_hi", "")
    header = ("# Built by d2b_osm_lines.py from OpenStreetMap relations (ODbL 1.0, (c) OpenStreetMap contributors); "
              f"selection: osm_lines.csv; extract: {pbf.name}. Headways and speeds are assumptions.")
    for name, fields, rows in (("osm_stops.csv", STOP_FIELDS, stops), ("osm_routes.csv", ROUTE_FIELDS, routes)):
        path = _dl.write_csv(manual / name, rows, fields)
        text = path.read_text(encoding="utf-8").split("\n", 1)
        path.write_text(f"{text[0]}\n\"{header}\"{',' * (len(fields) - 1)}\n{text[1]}", encoding="utf-8", newline="")
    named = sum(1 for s in stops if s["name_mr"] or s["name_hi"])
    print(f"{args.city}: {len(routes)} routes, {len(stops)} stops ({named} with mr/hi names) -> {manual}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
