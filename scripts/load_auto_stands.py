"""Load auto stands (D11 survey + OSM + seed list) into auto_stands (Backend Guide §11 step 5).

    python scripts/load_auto_stands.py --city pune [--csv PATH] [--dry-run]

Input: processed/auto_stands_<city>.csv from data_download/d11_auto_stands.py (city, name, lat, lon, source);
falls back to the seed sheet data_download/manual/auto_stands/<city>.csv. The city's rows are replaced.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts._common import (
    PROCESSED,
    TRAVELAI,
    base_parser,
    point_wkt,
    read_csv_rows,
    replace_rows,
    run,
    with_connection,
)

MANUAL = TRAVELAI / "04_notebooks" / "data_download" / "manual" / "auto_stands"


def parse(rows: list[dict[str, str]], city: str) -> list[dict[str, Any]]:
    return [
        {"city": city, "name": r.get("name") or None, "geom": point_wkt(float(r["lat"]), float(r["lon"]))}
        for r in rows
        if r.get("city", city) == city and r.get("lat") and r.get("lon")
    ]


INSERT = "INSERT INTO auto_stands (city, name, geom) VALUES (:city, :name, ST_GeomFromEWKT(:geom))"


async def write_conn(conn: Any, city: str, rows: list[dict[str, Any]]) -> None:
    await replace_rows(conn, "DELETE FROM auto_stands WHERE city = :city", {"city": city}, INSERT, rows)


async def write(city: str, rows: list[dict[str, Any]]) -> None:
    await with_connection(lambda conn: write_conn(conn, city, rows))


def main(argv: list[str] | None = None) -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--csv", type=Path)
    args = ap.parse_args(argv)
    path = next(
        (
            p
            for p in (args.csv, PROCESSED / f"auto_stands_{args.city}.csv", MANUAL / f"{args.city}.csv")
            if p and p.exists()
        ),
        None,
    )
    if not path:
        print(f"no auto stand CSV for {args.city}")
        return 1
    rows = parse(read_csv_rows(path), args.city)
    print(f"auto_stands: {len(rows)} for {args.city} from {path.name}")
    if args.dry_run:
        return 0
    run(write(args.city, rows))
    print("auto_stands written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
