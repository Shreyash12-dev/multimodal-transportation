"""D7 holidays, festivals, events and exam periods -> processed/holidays_events.csv (Doc 1 §5 D7).

Typed sheet manual/holidays/maharashtra_<year>.csv (date, end_date, city, kind, name, event_flag, source_url,
verification) is copied untouched to raw/holidays/ (dated) and expanded to one row per date and city:
  date, city (empty = all cities), kind, name, event_flag, source_url, verification
kind: public_holiday | state_office_holiday | festival | event | exam. Only public_holiday makes is_holiday true
(app/data/holidays.py); every kind can carry an event_flag (none | festival | festival_major | exam | event).
scripts/load_holidays.py loads the file into holidays_events.

    python d7_holidays.py
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dl  # noqa: E402

FIELDS = ("date", "city", "kind", "name", "event_flag", "source_url", "verification")
KINDS = {"public_holiday", "state_office_holiday", "festival", "event", "exam"}
FLAGS = {"none", "festival", "festival_major", "exam", "event"}


def expand(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        if r["kind"] not in KINDS:
            raise ValueError(f"{r['date']} {r['name']}: kind {r['kind']!r} not in {sorted(KINDS)}")
        flag = r.get("event_flag") or "none"
        if flag not in FLAGS:
            raise ValueError(f"{r['date']} {r['name']}: event_flag {flag!r} not in {sorted(FLAGS)}")
        city = r.get("city", "")
        if city and city not in _dl.CITY_PREFIX:
            raise ValueError(f"{r['date']} {r['name']}: unknown city {city!r}")
        start = dt.date.fromisoformat(r["date"])
        end = dt.date.fromisoformat(r["end_date"]) if r.get("end_date") else start
        if end < start:
            raise ValueError(f"{r['name']}: end_date before date")
        d = start
        while d <= end:
            out.append({"date": d.isoformat(), "city": city, "kind": r["kind"], "name": r["name"],
                        "event_flag": flag, "source_url": r.get("source_url", ""),
                        "verification": r.get("verification", "provisional")})
            d += dt.timedelta(days=1)
    out.sort(key=lambda x: (x["date"], x["city"], x["kind"]))
    return out


def main(argv: list[str] | None = None) -> int:
    _dl.setup_logging()
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args(argv)
    rows: list[dict[str, Any]] = []
    for path in sorted((_dl.MANUAL / "holidays").glob("*.csv")):
        _dl.copy_manual_to_raw(path, "holidays", path.stem)
        rows += expand(_dl.read_csv(path))
    out = _dl.write_csv(_dl.PROCESSED / "holidays_events.csv", rows, FIELDS)
    hol = sum(1 for r in rows if r["kind"] == "public_holiday")
    print(f"{out}: {len(rows)} rows ({hol} public holidays)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
