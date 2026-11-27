"""D11 auto stands + last-mile survey templates -> processed/auto_stands_<city>.csv (Doc 1 §6 D11).

Sources (merged, de-duplicated within 75 m):
- OSM amenity=taxi (auto / taxi stands) from processed/osm_features_<city>.geojson (d3_osm.py);
- manual/auto_stands/<city>.csv: seed list of stands at transit hubs;
- filled field surveys raw/lastmile_survey/auto_stand_survey_*.csv (city, name, lat, lon, vehicle, notes).
Also writes dated survey templates to raw/lastmile_survey/ (once per day, never overwritten):
- auto_stand_survey_template: city, name, lat, lon, vehicle, notes
- lastmile_wait_survey_template: lat, lon, time, vehicle, wait_min, got_ride (Doc 1 D11 columns; time ISO +05:30)
scripts/load_auto_stands.py loads the output into auto_stands (nearest_auto_stand_m for the last-mile model).

    python d11_auto_stands.py [--city pune]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dl  # noqa: E402

FIELDS = ("city", "name", "lat", "lon", "source")
DEDUPE_M = 75.0
STAND_TEMPLATE = "city,name,lat,lon,vehicle,notes\n"
WAIT_TEMPLATE = "lat,lon,time,vehicle,wait_min,got_ride\n# example: 18.5290,73.8750,2026-11-10T08:15:00+05:30,auto,4,yes\n"


def write_templates() -> list[Path]:
    return [
        _dl.save_raw(_dl.raw_path("lastmile_survey", "auto_stand_survey_template", "csv"), STAND_TEMPLATE.encode()),
        _dl.save_raw(_dl.raw_path("lastmile_survey", "lastmile_wait_survey_template", "csv"), WAIT_TEMPLATE.encode()),
    ]


def osm_stands(city: str, geojson: Path) -> list[dict[str, Any]]:
    out = []
    for f in _dl.iter_geojson_features(geojson):
        p = f["properties"]
        if p["kind"] != "auto_stand" or f["geometry"]["type"] != "Point":
            continue
        lon, lat = f["geometry"]["coordinates"]
        out.append({"city": city, "name": p.get("name") or "Auto stand (OSM)", "lat": round(lat, 6),
                    "lon": round(lon, 6), "source": f"osm:{p['osm_type']}/{p['osm_id']}"})
    return out


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for r in rows:
        lat, lon = float(r["lat"]), float(r["lon"])
        if any(_dl.haversine_m(lat, lon, float(k["lat"]), float(k["lon"])) < DEDUPE_M for k in kept):
            continue
        kept.append(r)
    return kept


def build(city: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    survey_dir = _dl.RAW / "lastmile_survey"
    for path in sorted(survey_dir.glob("auto_stand_survey_*.csv")) if survey_dir.exists() else []:
        if "template" in path.name:
            continue
        rows += [{"city": city, "name": r.get("name") or "Auto stand (survey)", "lat": r["lat"], "lon": r["lon"],
                  "source": f"survey:{path.name}"} for r in _dl.read_csv(path) if r.get("city", city) == city]
    manual = _dl.MANUAL / "auto_stands" / f"{city}.csv"
    if manual.exists():
        rows += [{"city": city, "name": r["name"], "lat": r["lat"], "lon": r["lon"], "source": "manual"}
                 for r in _dl.read_csv(manual)]
    geo = _dl.PROCESSED / f"osm_features_{city}.geojson"
    if geo.exists():
        rows += osm_stands(city, geo)
    return dedupe(rows)


def main(argv: list[str] | None = None) -> int:
    _dl.setup_logging()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city", default="pune", choices=list(_dl.CITY_PREFIX))
    args = ap.parse_args(argv)
    for p in write_templates():
        print(f"template: {p}")
    rows = build(args.city)
    out = _dl.write_csv(_dl.PROCESSED / f"auto_stands_{args.city}.csv", rows, FIELDS)
    by_src: dict[str, int] = {}
    for r in rows:
        key = str(r["source"]).split(":")[0]
        by_src[key] = by_src.get(key, 0) + 1
    print(f"{out}: {len(rows)} stands ({', '.join(f'{k} {v}' for k, v in sorted(by_src.items()))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
