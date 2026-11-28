"""Shared helpers for the cleaning scripts (Doc 1 §8 weeks 3-4).

Every script reads raw/<dataset>/*.csv (never modifies raw/), writes processed/<name>_clean_<YYYY-MM-DD>.parquet
and prints a one-line summary. With no real rows it writes nothing and says so: training then uses the simulated
data (ml/training/simulate.py, is_simulated = true).

Run from the repo root, e.g.  python ml/TravelAI/04_notebooks/cleaning/clean_crowd_feedback.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.training.paths import PROCESSED, RAW, today  # noqa: E402

IST = "Asia/Kolkata"
PUNE_BOX = (18.35, 18.75, 73.60, 74.10)
MUMBAI_BOX = (18.85, 19.35, 72.75, 73.20)
NASHIK_BOX = (19.90, 20.10, 73.65, 73.90)


def read_raw(folder: str, pattern: str = "*.csv", raw: Path | None = None) -> pd.DataFrame:
    """All CSVs of a raw folder, with a source_file column. '#' lines (template examples) are skipped."""
    base = (raw or RAW) / folder
    frames = []
    for f in sorted(base.glob(pattern)):
        df = pd.read_csv(f, comment="#", dtype=str, skip_blank_lines=True)
        if not df.empty:
            df["source_file"] = f.name
            frames.append(df)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def to_ist(values: pd.Series) -> pd.Series:
    """ISO strings (any offset; naive = IST) -> tz-aware IST timestamps; unparsable -> NaT."""
    out = []
    for raw in values:
        try:
            v = pd.Timestamp(str(raw).strip())
        except (ValueError, TypeError):
            v = pd.NaT
        if pd.isna(v):
            out.append(pd.NaT)
        elif v.tzinfo is None:
            out.append(v.tz_localize(IST))
        else:
            out.append(v.tz_convert(IST))
    return pd.Series(pd.DatetimeIndex(out, tz=IST), index=values.index)


def yes_no(values: pd.Series) -> pd.Series:
    m = {"yes": True, "y": True, "true": True, "1": True, "no": False, "n": False, "false": False, "0": False}
    return values.astype(str).str.strip().str.lower().map(m)


def city_of(lat: float, lon: float) -> str | None:
    for name, (a, b, c, d) in (("pune", PUNE_BOX), ("mumbai", MUMBAI_BOX), ("nashik", NASHIK_BOX)):
        if a <= lat <= b and c <= lon <= d:
            return name
    return None


def prefixed(city: str, value: str) -> str:
    prefix = {"pune": "PUN:", "mumbai": "MUM:", "nashik": "NSK:"}.get(city, "")
    value = str(value).strip()
    return value if value[:4] in ("PUN:", "MUM:", "NSK:") else prefix + value


def save(df: pd.DataFrame, name: str, processed: Path | None = None) -> Path | None:
    if df.empty:
        print(f"{name}: no real rows yet -> nothing written (training uses simulated data)")
        return None
    out_dir = processed or PROCESSED
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{name}_clean_{today()}.parquet"
    df.to_parquet(out, index=False)
    print(f"{name}: {len(df)} clean rows -> {out}")
    return out
