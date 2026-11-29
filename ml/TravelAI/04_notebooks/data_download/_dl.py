"""Shared helpers for the data_download scripts (Doc 1 §6, §7).

Rules every script follows:
- Raw files are saved untouched as raw/<dataset>/<name>_<YYYY-MM-DD>.<ext> and are NEVER overwritten: a second run on
  the same day finds the file and reuses it (save_raw returns the existing path).
- Cleaned/derived tables go to interim/ (unzipped, parsed) or processed/ (ready for loaders and features).
- No API keys in code: keys come from the environment (.env at the repo root is read if present).
- Network requests send a generic User-Agent (no personal data).

Standard library + httpx only, so the scripts also run in Colab and on a bare collector machine.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import logging
import math
import os
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
TRAVELAI = Path(os.environ.get("TRAVELAI_DIR", HERE.parents[1]))
REPO_ROOT = TRAVELAI.parents[1] if (TRAVELAI.parents[1] / "app").exists() else TRAVELAI
DATA = TRAVELAI / "01_data"
RAW = DATA / "raw"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"
MANUAL = HERE / "manual"
LOGS = TRAVELAI / "05_logs"

USER_AGENT = "TravelAI-data-download/0.1 (research prototype)"

CITY_PREFIX = {"pune": "PUN", "mumbai": "MUM", "nashik": "NSK"}
# min_lon, min_lat, max_lon, max_lat (osmium -b order). Pune is the Doc 1 box. Same values as app/utils/cities.py
# (this folder also runs without the app, e.g. in Colab); tests/unit/test_cities.py keeps the two equal.
CITY_BBOX: dict[str, tuple[float, float, float, float]] = {
    "pune": (73.70, 18.40, 74.05, 18.70),
    "mumbai": (72.77, 18.89, 73.15, 19.32),
    "nashik": (73.68, 19.92, 73.90, 20.08),
}
CITY_CENTER: dict[str, tuple[float, float]] = {
    "pune": (18.5204, 73.8567),
    "mumbai": (19.0760, 72.8777),
    "nashik": (19.9975, 73.7898),
}
# GTFS operator folder -> city (interim/gtfs/<operator>/)
OPERATORS: dict[str, str] = {
    "pmpml": "pune",
    "punemetro": "pune",
    "pune_rail": "pune",
    "best": "mumbai",
    "mumbai_metro": "mumbai",
    "mumbai_rail": "mumbai",
    "nashik": "nashik",
}

log = logging.getLogger("data_download")


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def today() -> str:
    return dt.date.today().isoformat()


def load_env() -> None:
    """Read KEY=VALUE lines from the repo .env into os.environ (existing variables win)."""
    env = REPO_ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


# ---------------------------------------------------------------- dated, never-overwritten raw files
_DATED = re.compile(r"^(?P<name>.+)_(?P<date>\d{4}-\d{2}-\d{2})\.(?P<ext>[A-Za-z0-9.]+)$")


def dated_name(name: str, ext: str, day: str | None = None) -> str:
    return f"{name}_{day or today()}.{ext.lstrip('.')}"


def raw_path(subdir: str, name: str, ext: str, day: str | None = None) -> Path:
    return RAW / subdir / dated_name(name, ext, day)


def save_raw(path: Path, data: bytes) -> Path:
    """Write a raw file once. If it already exists it is left untouched and returned (never overwritten)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        log.info("raw file exists, not overwritten: %s", path)
        return path
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)
    log.info("saved raw %s (%d bytes)", path, len(data))
    return path


def latest_raw(subdir: str, name: str, ext: str) -> Path | None:
    """Most recent raw/<subdir>/<name>_<date>.<ext>, or None."""
    folder = RAW / subdir
    if not folder.exists():
        return None
    found: list[tuple[str, Path]] = []
    for p in folder.iterdir():
        m = _DATED.match(p.name)
        if m and m["name"] == name and m["ext"] == ext.lstrip("."):
            found.append((m["date"], p))
    return max(found)[1] if found else None


# ---------------------------------------------------------------- CSV / JSON helpers
def read_csv(path: Path) -> list[dict[str, str]]:
    """Rows of a CSV; lines whose first cell starts with '#' are comments."""
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = []
        for row in csv.DictReader(fh):
            first = next(iter(row.values()), "") or ""
            if first.startswith("#"):
                continue
            rows.append({k.strip(): (v or "").strip() for k, v in row.items() if k is not None})
        return rows


def write_csv(path: Path, rows: Iterable[Mapping[str, Any]], fields: Sequence[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(fields), extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})
    return path


def write_json(path: Path, obj: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


def copy_manual_to_raw(manual_file: Path, subdir: str, name: str | None = None) -> Path:
    """Typed sheets (manual/) are the 'download' for hand-collected data: store a dated, untouched copy in raw/."""
    stem = name or manual_file.stem
    return save_raw(raw_path(subdir, stem, manual_file.suffix.lstrip(".")), manual_file.read_bytes())


# ---------------------------------------------------------------- HTTP
def http_client(timeout: float = 60.0) -> Any:
    import httpx

    return httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT})


def stream_download(url: str, dest: Path, params: Mapping[str, str] | None = None) -> Path:
    """Stream a large file to dest (never overwrites an existing file)."""
    import httpx

    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        log.info("raw file exists, not overwritten: %s", dest)
        return dest
    tmp = dest.with_suffix(dest.suffix + ".part")
    with (
        httpx.stream("GET", url, params=params, timeout=None, follow_redirects=True,
                     headers={"User-Agent": USER_AGENT}) as r,
        tmp.open("wb") as fh,
    ):
        r.raise_for_status()
        for chunk in r.iter_bytes(1 << 20):
            fh.write(chunk)
    tmp.replace(dest)
    log.info("downloaded %s -> %s", url, dest)
    return dest


# ---------------------------------------------------------------- geometry
def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def in_bbox(lat: float, lon: float, bbox: tuple[float, float, float, float]) -> bool:
    min_lon, min_lat, max_lon, max_lat = bbox
    return min_lat <= lat <= max_lat and min_lon <= lon <= max_lon


def iter_geojson_features(path: Path) -> Iterator[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    yield from data.get("features", [])
