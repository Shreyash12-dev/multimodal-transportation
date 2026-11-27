"""Load the place gazetteer (D5) into gazetteer (Backend Guide §11 step 5).

    python scripts/load_gazetteer.py --city pune [--csv PATH] [--dry-run]

Input: processed/gazetteer_<city>.csv from data_download/d5_gazetteer.py (manual sheet + OSM landmarks); if
it does
not exist yet, the manual sheet data_download/manual/gazetteer/<city>.csv is loaded directly. aliases ('|'
separated)
become a text[] (trigram indexed through travel_immutable_array_to_string). The city's rows are replaced.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.gazetteer import GazetteerEntry, load_csv
from scripts._common import PROCESSED, TRAVELAI, base_parser, point_wkt, replace_rows, run, with_connection

MANUAL = TRAVELAI / "04_notebooks" / "data_download" / "manual" / "gazetteer"


def source_csv(city: str, explicit: Path | None) -> Path | None:
    for p in (explicit, PROCESSED / f"gazetteer_{city}.csv", MANUAL / f"{city}.csv"):
        if p and p.exists():
            return p
    return None


def to_rows(entries: list[GazetteerEntry], city: str) -> list[dict[str, Any]]:
    return [
        {
            "city": city,
            "name_en": e.name_en,
            "name_hi": e.name_hi,
            "name_mr": e.name_mr,
            "aliases": list(e.aliases),
            "kind": e.kind[:32],
            "geom": point_wkt(e.lat, e.lon),
        }
        for e in entries
        if e.city == city
    ]


INSERT = (
    "INSERT INTO gazetteer (city, name_en, name_hi, name_mr, aliases, kind, geom) "
    "VALUES (:city, :name_en, :name_hi, :name_mr, :aliases, :kind, ST_GeomFromEWKT(:geom))"
)


async def write_conn(conn: Any, city: str, rows: list[dict[str, Any]]) -> None:
    await replace_rows(conn, "DELETE FROM gazetteer WHERE city = :city", {"city": city}, INSERT, rows)


async def write(city: str, rows: list[dict[str, Any]]) -> None:
    await with_connection(lambda conn: write_conn(conn, city, rows))


def main(argv: list[str] | None = None) -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--csv", type=Path)
    args = ap.parse_args(argv)
    path = source_csv(args.city, args.csv)
    if not path:
        print(f"no gazetteer CSV for {args.city}")
        return 1
    rows = to_rows(load_csv(path), args.city)
    print(f"gazetteer: {len(rows)} places for {args.city} from {path.name}")
    if args.dry_run:
        return 0
    run(write(args.city, rows))
    print("gazetteer written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
