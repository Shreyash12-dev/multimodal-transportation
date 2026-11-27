"""Load holidays, festivals, events and exam periods (D7) into holidays_events (Backend Guide §11 step 5).

    python scripts/load_holidays.py [--csv PATH] [--dry-run]

Input: processed/holidays_events.csv from data_download/d7_holidays.py (date, city (empty = all cities),
kind, name,
event_flag). Rows in the file's date range are replaced (all cities), so re-loading a year is safe.
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts._common import PROCESSED, base_parser, read_csv_rows, replace_rows, run, with_connection


def parse(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    return [
        {
            "date": dt.date.fromisoformat(r["date"]),
            "city": r.get("city") or None,
            "kind": r["kind"][:16],
            "name": r["name"],
            "event_flag": (r.get("event_flag") or "none")[:32],
        }
        for r in rows
    ]


INSERT = (
    "INSERT INTO holidays_events (date, city, kind, name, event_flag) "
    "VALUES (:date, :city, :kind, :name, :event_flag)"
)


async def write_conn(conn: Any, rows: list[dict[str, Any]]) -> None:
    lo, hi = min(r["date"] for r in rows), max(r["date"] for r in rows)
    await replace_rows(
        conn, "DELETE FROM holidays_events WHERE date BETWEEN :lo AND :hi", {"lo": lo, "hi": hi}, INSERT, rows
    )


async def write(rows: list[dict[str, Any]]) -> None:
    await with_connection(lambda conn: write_conn(conn, rows))


def main(argv: list[str] | None = None) -> int:
    ap = base_parser(__doc__)
    ap.add_argument("--csv", type=Path, default=PROCESSED / "holidays_events.csv")
    args = ap.parse_args(argv)
    if not args.csv.exists():
        print(f"missing {args.csv} (run data_download/d7_holidays.py)")
        return 1
    rows = parse(read_csv_rows(args.csv))
    print(
        f"holidays_events: {len(rows)} rows "
        f"({sum(1 for r in rows if r['kind'] == 'public_holiday')} public holidays)"
    )
    if args.dry_run or not rows:
        return 0
    run(write(rows))
    print("holidays_events written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
