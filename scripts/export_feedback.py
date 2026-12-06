"""Nightly crowd_feedback export for the ML person (Backend Guide §10.5, dataset D10). No user id.

Writes the rows received on one IST day (by created_at, so every row is exported exactly once) to
    ml/TravelAI/01_data/raw/crowd_feedback/crowd_feedback_YYYY-MM-DD.csv
with columns city, route_id, stop_id, time, crowd, could_board, then
    rclone copy <file> gdrive:TravelAI/01_data/raw/crowd_feedback/
The upload is skipped (exit 0) when rclone or the remote is missing, like ml/scripts/sync_drive.ps1. The ML
person maps Empty and Seats to Low, Standing to Medium and Packed to High.

Also (Backend Guide §10.5, dataset D16) the anonymised route choices of the same day:
    ml/TravelAI/01_data/raw/app_usage/route_choices_YYYY-MM-DD.csv
with columns hour, weekday, chosen_journey_id, rank_position and the six weights (w_time ... w_on_time). No
request id, user id or exact time: a row cannot be linked back to a plan or a person.

An existing file for the day is kept (raw files are never overwritten) unless --force is given.

    python scripts/export_feedback.py                    # yesterday (IST)
    python scripts/export_feedback.py --date 2026-11-12 --no-upload
DB access needs psycopg/libpq: on this Windows checkout run it in the api container.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import shutil
import subprocess
import sys
from collections.abc import Iterable, Mapping
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Final

ROOT: Final = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.utils.time import IST, now_ist  # noqa: E402

COLUMNS: Final = ("city", "route_id", "stop_id", "time", "crowd", "could_board")
OUT_DIR: Final = ROOT / "ml" / "TravelAI" / "01_data" / "raw" / "crowd_feedback"
DRIVE_DIR: Final = "TravelAI/01_data/raw/crowd_feedback/"
WEIGHT_KEYS: Final = ("time", "cost", "safety", "crowd", "walk", "on_time")
CHOICE_COLUMNS: Final = (
    "hour",
    "weekday",
    "chosen_journey_id",
    "rank_position",
    *(f"w_{k}" for k in WEIGHT_KEYS),
)
CHOICES_DIR: Final = ROOT / "ml" / "TravelAI" / "01_data" / "raw" / "app_usage"
CHOICES_DRIVE_DIR: Final = "TravelAI/01_data/raw/app_usage/"
CHOICES_SQL: Final = """
SELECT chosen_journey_id, rank_position, weights, created_at
FROM route_choices
WHERE created_at >= :start AND created_at < :end
ORDER BY created_at, id
"""

SQL: Final = """
SELECT city, route_id, stop_id, time, crowd, could_board
FROM crowd_feedback
WHERE created_at >= :start AND created_at < :end
ORDER BY created_at, id
"""


def day_window(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time(0, 0), IST)
    return start, start + timedelta(days=1)


def out_path(day: date, out_dir: Path = OUT_DIR) -> Path:
    return out_dir / f"crowd_feedback_{day.isoformat()}.csv"


def to_csv_row(r: Mapping[str, Any]) -> dict[str, str]:
    t = r["time"]
    t_str = t.astimezone(IST).isoformat(timespec="seconds") if isinstance(t, datetime) else str(t)
    return {
        "city": str(r["city"]),
        "route_id": str(r["route_id"]),
        "stop_id": str(r["stop_id"]),
        "time": t_str,
        "crowd": str(r["crowd"]),
        "could_board": "true" if r["could_board"] else "false",
    }


def write_csv(rows: Iterable[Mapping[str, Any]], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".csv.part")
    n = 0
    with tmp.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow(to_csv_row(r))
            n += 1
    tmp.replace(path)
    return n


def choices_path(day: date, out_dir: Path = CHOICES_DIR) -> Path:
    return out_dir / f"route_choices_{day.isoformat()}.csv"


def to_choice_row(r: Mapping[str, Any]) -> dict[str, str]:
    """Anonymised: local hour and weekday only (no request id, no timestamp)."""
    created = r["created_at"]
    local = created.astimezone(IST) if isinstance(created, datetime) else datetime.fromisoformat(str(created))
    weights = r.get("weights") or {}
    row = {
        "hour": str(local.hour),
        "weekday": str(local.weekday()),
        "chosen_journey_id": str(r["chosen_journey_id"]),
        "rank_position": "" if r.get("rank_position") is None else str(r["rank_position"]),
    }
    row.update({f"w_{k}": "" if weights.get(k) is None else f"{float(weights[k]):.4f}" for k in WEIGHT_KEYS})
    return row


def write_choices_csv(rows: Iterable[Mapping[str, Any]], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".csv.part")
    n = 0
    with tmp.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CHOICE_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow(to_choice_row(r))
            n += 1
    tmp.replace(path)
    return n


async def fetch_choice_rows(conn: Any, day: date) -> list[dict[str, Any]]:
    from sqlalchemy import text

    start, end = day_window(day)
    result = await conn.execute(text(CHOICES_SQL), {"start": start, "end": end})
    return [dict(m) for m in result.mappings()]


async def fetch_rows(conn: Any, day: date) -> list[dict[str, Any]]:
    """Rows of crowd_feedback received on `day` (IST). `conn` is an SQLAlchemy AsyncConnection."""
    from sqlalchemy import text

    start, end = day_window(day)
    result = await conn.execute(text(SQL), {"start": start, "end": end})
    return [dict(m) for m in result.mappings()]


async def _fetch(day: date) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    from app.data.db import create_engine

    engine = create_engine()
    try:
        async with engine.connect() as conn:
            return await fetch_rows(conn, day), await fetch_choice_rows(conn, day)
    finally:
        await engine.dispose()


async def export_day(
    conn: Any, day: date, out_dir: Path = OUT_DIR, choices_dir: Path = CHOICES_DIR, force: bool = False
) -> dict[str, Any]:
    """Both exports for one IST day on an open connection (the worker's nightly job). Existing files are kept
    unless force."""
    out: dict[str, Any] = {}
    for name, path, fetcher, writer in (
        ("crowd_feedback", out_path(day, out_dir), fetch_rows, write_csv),
        ("route_choices", choices_path(day, choices_dir), fetch_choice_rows, write_choices_csv),
    ):
        if path.exists() and not force:
            out[name] = {"path": str(path), "rows": None, "kept": True}
            continue
        out[name] = {"path": str(path), "rows": writer(await fetcher(conn, day), path), "kept": False}
    return out


def rclone_copy(path: Path, remote: str, drive_dir: str = DRIVE_DIR) -> str:
    """'uploaded', or 'skipped: <why>' when rclone / the remote is not set up."""
    exe = shutil.which("rclone")
    if not exe:
        return "skipped: rclone not installed"
    listed = subprocess.run([exe, "listremotes"], capture_output=True, text=True, check=False)
    if listed.returncode != 0 or f"{remote}:" not in listed.stdout.split():
        return f"skipped: rclone remote {remote!r} not configured"
    subprocess.run([exe, "copy", str(path), f"{remote}:{drive_dir}"], check=True)
    return "uploaded"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", type=date.fromisoformat, help="IST day to export (default: yesterday)")
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    ap.add_argument("--remote", default="gdrive")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--force", action="store_true", help="rewrite the day's file if it exists")
    args = ap.parse_args(argv)

    day: date = args.date or (now_ist().date() - timedelta(days=1))
    path = out_path(day, args.out_dir)
    cpath = choices_path(day)
    if path.exists() and cpath.exists() and not args.force:
        print(f"{path} and {cpath} exist (use --force to rewrite)")
    else:
        feedback, choices = asyncio.run(_fetch(day))
        if args.force or not path.exists():
            print(f"wrote {write_csv(feedback, path)} rows to {path}")
        if args.force or not cpath.exists():
            print(f"wrote {write_choices_csv(choices, cpath)} rows to {cpath}")
    if not args.no_upload:
        print(f"rclone: {rclone_copy(path, args.remote)}")
        print(f"rclone: {rclone_copy(cpath, args.remote, CHOICES_DRIVE_DIR)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
