"""D4 fare tables -> raw/fares/ (dated copies) and processed/fare_rules.csv (Doc 1 §6 D4).

Fare cards and RTO tariff notices are PDFs/images, so fares are TYPED into manual/fares/<city>.csv with the Doc 1
columns (mode, base_fare, per_km, night_pct, min_fare, effective_date) plus city, kind (slab|meter), max_km, base_km,
source_url, verification (official | news | provisional) and notes. This script
 1. copies each typed sheet untouched to raw/fares/<city>_fares_<YYYY-MM-DD>.csv (never overwritten);
 2. validates every row (numbers, dates, slab order, required source_url);
 3. writes processed/fare_rules.csv - the table the fare stub reads and scripts/load_fares.py loads into fare_rules.

    python d4_fares.py [--check]     # --check validates only
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dl  # noqa: E402

FIELDS = ("city", "mode", "kind", "max_km", "base_fare", "base_km", "per_km", "night_pct", "min_fare",
          "effective_date", "source_url", "verification", "source")
MODES = {"bus", "metro", "train", "auto", "taxi", "cab"}
VERIFICATION = {"official", "news", "provisional"}
HEADER_COMMENT = (
    "# Built by 04_notebooks/data_download/d4_fares.py from manual/fares/*.csv - do not edit here. "
    "kind=slab: base_fare up to max_km (last slab covers longer trips); kind=meter: base_fare for base_km then "
    "per_km; night_pct 00:00-05:00. verification: official | news (press reports of the notice) | provisional."
)


def _num(row: dict[str, str], key: str, required: bool) -> float | None:
    v = row.get(key, "")
    if v == "":
        if required:
            raise ValueError(f"{key} is required")
        return None
    return float(v)


def validate_rows(rows: list[dict[str, str]]) -> list[str]:
    problems: list[str] = []
    last_slab: dict[tuple[str, str], float] = {}
    for i, r in enumerate(rows, start=1):
        where = f"row {i} ({r.get('city')},{r.get('mode')})"
        try:
            if r.get("city") not in _dl.CITY_PREFIX:
                raise ValueError(f"unknown city {r.get('city')!r}")
            if r.get("mode") not in MODES:
                raise ValueError(f"unknown mode {r.get('mode')!r}")
            if r.get("verification") not in VERIFICATION:
                raise ValueError(f"verification must be one of {sorted(VERIFICATION)}")
            if not r.get("source_url", "").startswith("http"):
                raise ValueError("source_url is required")
            dt.date.fromisoformat(r.get("effective_date", ""))
            base = _num(r, "base_fare", True)
            assert base is not None
            if base <= 0:
                raise ValueError("base_fare must be > 0")
            night = _num(r, "night_pct", False) or 0.0
            if not 0 <= night <= 100:
                raise ValueError("night_pct must be 0-100")
            if r.get("kind") == "slab":
                max_km = _num(r, "max_km", True)
                assert max_km is not None
                key = (r["city"], r["mode"])
                if key in last_slab and max_km <= last_slab[key]:
                    raise ValueError("slabs must be in increasing max_km order")
                last_slab[key] = max_km
            elif r.get("kind") == "meter":
                if (_num(r, "per_km", True) or 0) <= 0:
                    raise ValueError("meter needs per_km > 0")
                _num(r, "base_km", True)
            else:
                raise ValueError("kind must be slab or meter")
        except ValueError as exc:
            problems.append(f"{where}: {exc}")
    return problems


def build_rows(manual_dir: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for path in sorted(manual_dir.glob("*.csv")):
        for r in _dl.read_csv(path):
            r["source"] = f"{r['source_url']} ({r['verification']})"
            rows.append(r)
    return rows


def write_processed(rows: list[dict[str, str]], out: Path) -> Path:
    _dl.write_csv(out, rows, FIELDS)
    text = out.read_text(encoding="utf-8").splitlines()
    comment = HEADER_COMMENT.replace(",", ";") + "," * (len(FIELDS) - 1)
    out.write_text("\n".join([text[0], comment, *text[1:]]) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    _dl.setup_logging()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    manual = _dl.MANUAL / "fares"
    rows = build_rows(manual)
    problems = validate_rows(rows)
    for p in problems:
        print(f"PROBLEM {p}")
    if problems:
        return 1
    if args.check:
        print(f"{len(rows)} fare rows OK")
        return 0
    for path in sorted(manual.glob("*.csv")):
        _dl.copy_manual_to_raw(path, "fares", f"{path.stem}_fares")
    out = write_processed(rows, _dl.PROCESSED / "fare_rules.csv")
    by_ver: dict[str, int] = {}
    for r in rows:
        by_ver[r["verification"]] = by_ver.get(r["verification"], 0) + 1
    print(f"{out}: {len(rows)} rules ({', '.join(f'{k} {v}' for k, v in sorted(by_ver.items()))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
