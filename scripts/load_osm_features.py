"""Load OSM safety / accessibility / landmark features into osm_features (D3, D12, D14).

    python scripts/load_osm_features.py --city pune [--geojson PATH] [--dry-run]

Input: processed/osm_features_<city>.geojson from data_download/d3_osm.py (points and footway / lit
linestrings,
properties kind + tags). Each feature becomes one row (city, kind, geom, tags jsonb incl. name and osm id);
the
city's rows are replaced. Used later for the safety factors (lighting, police distance, activity) and
accessibility.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts._common import PROCESSED, base_parser, replace_rows, run, to_json, with_connection


def parse(data: dict[str, Any], city: str) -> list[dict[str, Any]]:
    rows = []
    for f in data.get("features", []):
        p = f.get("properties", {})
        if not p.get("kind") or f.get("geometry", {}).get("type") not in ("Point", "LineString"):
            continue
        tags = dict(p.get("tags") or {})
        if p.get("osm_type"):
            tags["osm_id"] = f"{p['osm_type']}/{p.get('osm_id')}"
        rows.append(
            {"city": city, "kind": str(p["kind"])[:32], "geom": to_json(f["geometry"]), "tags": to_json(tags)}
        )
    return rows


INSERT = (
    "INSERT INTO osm_features (city, kind, geom, tags) "
    "VALUES (:city, :kind, ST_SetSRID(ST_GeomFromGeoJSON(:geom), 4326), CAST(:tags AS jsonb))"
)


async def write_conn(conn: Any, city: str, rows: list[dict[str, Any]]) -> None:
    await replace_rows(conn, "DELETE FROM osm_features WHERE city = :city", {"city": city}, INSERT, rows)


async def write(city: str, rows: list[dict[str, Any]]) -> None:
    await with_connection(lambda conn: write_conn(conn, city, rows))


def main(argv: list[str] | None = None) -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--geojson", type=Path)
    args = ap.parse_args(argv)
    path = args.geojson or PROCESSED / f"osm_features_{args.city}.geojson"
    if not path.exists():
        print(f"missing {path} (run data_download/d3_osm.py --city {args.city} --extract)")
        return 1
    rows = parse(json.loads(path.read_text(encoding="utf-8")), args.city)
    kinds: dict[str, int] = {}
    for r in rows:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    print(
        f"osm_features: {len(rows)} for {args.city} "
        f"({', '.join(f'{k}={v}' for k, v in sorted(kinds.items()))})"
    )
    if args.dry_run:
        return 0
    run(write(args.city, rows))
    print("osm_features written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
