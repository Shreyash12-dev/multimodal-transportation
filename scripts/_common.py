"""Shared helpers for the data loading scripts (Backend Guide §11).

Every loader is split into a pure parse step (testable without a database, `--dry-run` prints what would be
written)
and a write step that replaces the rows of one city in a single transaction, so re-running a loader is safe.
DB writes need psycopg/libpq: on this Windows checkout run them in the api container (scripts/load_all.ps1
does).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import io
import json
import sys
import zipfile
from collections.abc import Awaitable, Callable, Coroutine, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

ROOT: Final = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TRAVELAI: Final = ROOT / "ml" / "TravelAI"
PROCESSED: Final = TRAVELAI / "01_data" / "processed"
INTERIM_GTFS: Final = TRAVELAI / "01_data" / "interim" / "gtfs"
CITY_PREFIX: Final = {"pune": "PUN", "mumbai": "MUM", "nashik": "NSK"}
# interim/gtfs/<operator>/ -> city (same mapping as data_download/_dl.py OPERATORS)
OPERATORS: Final = {
    "pmpml": "pune",
    "punemetro": "pune",
    "pune_rail": "pune",
    "best": "mumbai",
    "mumbai_metro": "mumbai",
    "mumbai_rail": "mumbai",
    "nashik": "nashik",
}
CHUNK: Final = 1000


def base_parser(description: str | None) -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description=description, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--city", default="pune", choices=list(CITY_PREFIX))
    ap.add_argument("--dry-run", action="store_true", help="parse and report only; no database needed")
    return ap


def prefixed(city: str, raw_id: str) -> str:
    """'S_2231' -> 'PUN:S_2231' (IDs that already carry a city prefix are kept)."""
    p = CITY_PREFIX[city]
    raw_id = raw_id.strip()
    return raw_id if raw_id.split(":", 1)[0] in CITY_PREFIX.values() else f"{p}:{raw_id}"


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = []
        for r in csv.DictReader(fh):
            first = next(iter(r.values()), "") or ""
            if first.startswith("#"):
                continue
            rows.append({(k or "").strip(): (v or "").strip() for k, v in r.items() if k})
        return rows


def default_feeds(city: str) -> list[Path]:
    return [INTERIM_GTFS / op for op, c in OPERATORS.items() if c == city and (INTERIM_GTFS / op).is_dir()]


# ---------------------------------------------------------------- GTFS reading
@dataclass
class Feed:
    name: str
    tables: dict[str, list[dict[str, str]]] = field(default_factory=dict)

    def table(self, name: str) -> list[dict[str, str]]:
        return self.tables.get(name, [])


def read_feed(path: Path) -> Feed:
    """GTFS folder or zip -> Feed (all *.txt tables as lists of dicts)."""
    feed = Feed(name=path.stem if path.suffix == ".zip" else path.name)
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as zf:
            for member in zf.namelist():
                if member.endswith(".txt"):
                    text = zf.read(member).decode("utf-8-sig")
                    feed.tables[Path(member).stem] = _rows(text)
    else:
        for p in sorted(path.glob("*.txt")):
            feed.tables[p.stem] = _rows(p.read_text(encoding="utf-8-sig"))
    return feed


def _rows(text: str) -> list[dict[str, str]]:
    return [
        {(k or "").strip(): (v or "").strip() for k, v in r.items() if k}
        for r in csv.DictReader(io.StringIO(text))
    ]


def gtfs_time_min(value: str) -> float | None:
    try:
        h, m, s = (int(x) for x in value.strip().split(":"))
    except ValueError:
        return None
    return h * 60 + m + s / 60


# ---------------------------------------------------------------- DB writes
def point_wkt(lat: float, lon: float) -> str:
    return f"SRID=4326;POINT({lon:.7f} {lat:.7f})"


async def replace_rows(
    conn: Any,
    delete_sql: str,
    delete_params: Mapping[str, Any],
    insert_sql: str,
    rows: Sequence[Mapping[str, Any]],
) -> int:
    """DELETE the old rows then INSERT the new ones in chunks (caller owns the transaction)."""
    from sqlalchemy import text

    await conn.execute(text(delete_sql), dict(delete_params))
    stmt = text(insert_sql)
    for i in range(0, len(rows), CHUNK):
        chunk = [dict(r) for r in rows[i : i + CHUNK]]
        if chunk:
            await conn.execute(stmt, chunk)
    return len(rows)


async def with_connection(work: Callable[[Any], Awaitable[Any]]) -> Any:
    """Run work(conn) in one transaction on DATABASE_URL."""
    from app.data.db import create_engine

    engine = create_engine()
    try:
        async with engine.begin() as conn:
            return await work(conn)
    finally:
        await engine.dispose()


def run(coro: Coroutine[Any, Any, Any]) -> Any:
    policy = getattr(asyncio, "WindowsSelectorEventLoopPolicy", None)
    if policy is not None:  # psycopg async needs the selector loop on Windows
        asyncio.set_event_loop_policy(policy())
    return asyncio.run(coro)


def to_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def summarise(label: str, rows: Iterable[Any]) -> str:
    return f"{label}: {sum(1 for _ in rows)}"
