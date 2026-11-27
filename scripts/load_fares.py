"""Load D4 fare CSVs into fare_rules (Backend Guide §11 step 4).

    python scripts/load_fares.py [--city pune|--all] [--csv PATH] [--dry-run]

Input: processed/fare_rules.csv built by data_download/d4_fares.py (mode, base_fare, per_km, night_pct,
min_fare,
effective_date + city, kind, max_km, base_km, source_url/verification). The provenance goes into
fare_rules.source.
Rows of the loaded cities are replaced. The fare stub keeps reading the same CSV until the app swaps in DB
rows with
app.stubs.fare_stub.set_fare_rules().
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts._common import PROCESSED, base_parser, read_csv_rows, replace_rows, run, with_connection

MODES = {"bus", "metro", "train", "auto", "taxi", "cab"}


def _f(v: str | None) -> float | None:
    return float(v) if v else None


def parse(rows: list[dict[str, str]], cities: set[str]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        if r["city"] not in cities:
            continue
        if r["mode"] not in MODES or r.get("kind", "meter") not in ("slab", "meter"):
            raise ValueError(f"bad fare row {r}")
        source = (
            r.get("source") or " ".join(x for x in (r.get("source_url"), r.get("verification")) if x) or None
        )
        out.append(
            {
                "city": r["city"],
                "mode": r["mode"],
                "kind": r.get("kind") or "meter",
                "base_fare": float(r["base_fare"]),
                "per_km": _f(r.get("per_km")),
                "night_pct": _f(r.get("night_pct")) or 0.0,
                "min_fare": _f(r.get("min_fare")),
                "effective_date": dt.date.fromisoformat(r["effective_date"]),
                "max_km": _f(r.get("max_km")),
                "base_km": _f(r.get("base_km")),
                "source": source,
            }
        )
    return out


INSERT = (
    "INSERT INTO fare_rules (city, mode, base_fare, per_km, night_pct, min_fare, effective_date, kind,"
    " max_km, base_km, source) VALUES (:city, :mode, :base_fare, :per_km, :night_pct, :min_fare,"
    " :effective_date, :kind, :max_km, :base_km, :source)"
)


async def write_conn(conn: Any, cities: set[str], rows: list[dict[str, Any]]) -> None:
    await replace_rows(
        conn, "DELETE FROM fare_rules WHERE city = ANY(:cities)", {"cities": sorted(cities)}, INSERT, rows
    )


async def write(cities: set[str], rows: list[dict[str, Any]]) -> None:
    await with_connection(lambda conn: write_conn(conn, cities, rows))


def main(argv: list[str] | None = None) -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--all", action="store_true", help="load every city in the CSV")
    ap.add_argument("--csv", type=Path, default=PROCESSED / "fare_rules.csv")
    args = ap.parse_args(argv)
    raw = read_csv_rows(args.csv)
    cities = {r["city"] for r in raw} if args.all else {args.city}
    rows = parse(raw, cities)
    print(f"fare_rules: {len(rows)} rows for {sorted(cities)} from {args.csv.name}")
    if args.dry_run:
        return 0
    run(write(cities, rows))
    print("fare_rules written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
