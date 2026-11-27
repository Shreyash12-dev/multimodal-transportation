"""D12 safety signals -> processed/safety_features_<city>.geojson + safety_grid_<city>.csv (Doc 1 §5 D12, D14).

From processed/osm_features_<city>.geojson (d3_osm.py) keeps the safety/accessibility kinds: street_lamp, police,
hospital, clinic, shop_24h, shop (activity), lit_way, footway, kerb, wheelchair. scripts/load_osm_features.py loads
the GeoJSON into osm_features. The grid CSV counts features per ~500 m cell (same cell key as app/stubs grid_cell) so
the ML person can derive the safety factors (lighting, activity, police_distance); it is NOT read by the stub (the stub
reads processed/safety_features.csv, which the ML person writes once the factors are calibrated).

    python d12_safety.py [--city pune]
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dl  # noqa: E402

SAFETY_KINDS = ("street_lamp", "police", "hospital", "clinic", "shop_24h", "shop", "lit_way", "footway", "kerb",
                "wheelchair")
CELL_DEG = 0.005


def grid_cell(lat: float, lon: float) -> str:
    return f"{round(lat / CELL_DEG) * CELL_DEG:.3f},{round(lon / CELL_DEG) * CELL_DEG:.3f}"


def build(city: str, geojson: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    feats = [f for f in _dl.iter_geojson_features(geojson) if f["properties"]["kind"] in SAFETY_KINDS]
    counts: dict[str, dict[str, int]] = defaultdict(lambda: dict.fromkeys(SAFETY_KINDS, 0))
    for f in feats:
        coords = f["geometry"]["coordinates"]
        lon, lat = coords if f["geometry"]["type"] == "Point" else coords[len(coords) // 2]
        counts[grid_cell(lat, lon)][f["properties"]["kind"]] += 1
    grid = [{"city": city, "cell": cell, **c} for cell, c in sorted(counts.items())]
    return feats, grid


def main(argv: list[str] | None = None) -> int:
    _dl.setup_logging()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city", default="pune", choices=list(_dl.CITY_PREFIX))
    args = ap.parse_args(argv)
    src = _dl.PROCESSED / f"osm_features_{args.city}.geojson"
    if not src.exists():
        print(f"missing {src}: run d3_osm.py --city {args.city} --extract first")
        return 1
    feats, grid = build(args.city, src)
    out = _dl.write_json(_dl.PROCESSED / f"safety_features_{args.city}.geojson",
                         {"type": "FeatureCollection",
                          "metadata": {"city": args.city, "licence": "ODbL 1.0",
                                       "attribution": "(c) OpenStreetMap contributors"},
                          "features": feats})
    _dl.write_csv(_dl.PROCESSED / f"safety_grid_{args.city}.csv", grid, ("city", "cell", *SAFETY_KINDS))
    print(f"{out}: {len(feats)} features; {len(grid)} grid cells")
    return 0


if __name__ == "__main__":
    sys.exit(main())
