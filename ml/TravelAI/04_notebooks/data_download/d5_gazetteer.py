"""D5 place gazetteer: manual sheet + OSM landmarks -> processed/gazetteer_<city>.csv (Doc 1 §6, Backend Guide §11).

Sources
- manual/gazetteer/<city>.csv: landmarks people say, with en/mr/hi names and transliteration aliases (COEP, 'college',
  Dagdusheth, Shaniwar Wada, Swargate, Hinjewadi Phase 1/2/3 ...). Copied untouched to raw/gazetteer/ (dated).
- processed/osm_features_<city>.geojson from d3_osm.py: named colleges, universities, stations, bus stations, temples,
  malls, hospitals, IT parks (name / name:mr / name:hi / alt_name / short_name tags).
Merge: manual rows win; an OSM row is dropped when its name matches a manual name or alias, or when the same kind with
a similar name lies within 300 m. Output columns: city, name_en, name_hi, name_mr, aliases (| separated), kind, lat,
lon, source. scripts/load_gazetteer.py loads it into the gazetteer table.

    python d5_gazetteer.py [--city pune]
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dl  # noqa: E402

FIELDS = ("city", "name_en", "name_hi", "name_mr", "aliases", "kind", "lat", "lon", "source")
LANDMARK_KINDS = {"college", "university", "rail_station", "metro_station", "bus_station", "temple", "mall",
                  "hospital", "it_park"}
DEDUPE_M = 300.0


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).casefold()
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def osm_rows(city: str, geojson: Path) -> list[dict[str, Any]]:
    rows = []
    for f in _dl.iter_geojson_features(geojson):
        p = f["properties"]
        if p["kind"] not in LANDMARK_KINDS or f["geometry"]["type"] != "Point":
            continue
        tags = p.get("tags", {})
        name = tags.get("name:en") or p.get("name") or ""
        if not name or not re.search(r"[A-Za-z]", name):
            continue  # name_en is required; Devanagari-only names stay as OSM name:mr/hi on other rows
        aliases = [tags[k] for k in ("alt_name", "short_name", "official_name", "old_name") if tags.get(k)]
        if p.get("name") and p["name"] != name:
            aliases.append(p["name"])
        lon, lat = f["geometry"]["coordinates"]
        rows.append({"city": city, "name_en": name, "name_hi": p.get("name_hi") or tags.get("name:hi", ""),
                     "name_mr": p.get("name_mr") or tags.get("name:mr", ""),
                     "aliases": "|".join(a for alias in aliases for a in alias.split(";") if a),
                     "kind": p["kind"], "lat": round(lat, 6), "lon": round(lon, 6),
                     "source": f"osm:{p['osm_type']}/{p['osm_id']}"})
    return rows


def merge(manual: list[dict[str, Any]], osm: list[dict[str, Any]]) -> list[dict[str, Any]]:
    names = set()
    for m in manual:
        names.add(norm(m["name_en"]))
        names.update(norm(a) for a in str(m.get("aliases", "")).split("|") if a)
    out = list(manual)
    seen_osm: set[tuple[str, str]] = set()
    for o in osm:
        n = norm(o["name_en"])
        if n in names or (n, o["kind"]) in seen_osm:
            continue
        near_dup = any(
            m["kind"] == o["kind"]
            and _dl.haversine_m(float(m["lat"]), float(m["lon"]), float(o["lat"]), float(o["lon"])) < DEDUPE_M
            and (n in norm(m["name_en"]) or norm(m["name_en"]) in n)
            for m in manual
        )
        if near_dup:
            continue
        seen_osm.add((n, o["kind"]))
        out.append(o)
    return out


def build(city: str, manual_csv: Path, osm_geojson: Path | None) -> list[dict[str, Any]]:
    manual = [dict(r) for r in _dl.read_csv(manual_csv)] if manual_csv.exists() else []
    osm = osm_rows(city, osm_geojson) if osm_geojson and osm_geojson.exists() else []
    return merge(manual, osm)


def main(argv: list[str] | None = None) -> int:
    _dl.setup_logging()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city", default="pune", choices=list(_dl.CITY_PREFIX))
    args = ap.parse_args(argv)
    manual_csv = _dl.MANUAL / "gazetteer" / f"{args.city}.csv"
    if manual_csv.exists():
        _dl.copy_manual_to_raw(manual_csv, "gazetteer", f"{args.city}_gazetteer_manual")
    osm_geojson = _dl.PROCESSED / f"osm_features_{args.city}.geojson"
    if not osm_geojson.exists():
        print(f"no {osm_geojson} (run d3_osm.py --extract): manual sheet only")
    rows = build(args.city, manual_csv, osm_geojson)
    out = _dl.write_csv(_dl.PROCESSED / f"gazetteer_{args.city}.csv", rows, FIELDS)
    n_manual = sum(1 for r in rows if r.get("source") == "manual")
    print(f"{out}: {len(rows)} places ({n_manual} manual, {len(rows) - n_manual} OSM)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
