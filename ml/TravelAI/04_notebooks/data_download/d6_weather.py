"""D6 weather: Open-Meteo hourly precipitation + temperature_2m per city per month (Doc 1 §6 D6).

  python d6_weather.py --city pune [--start 2025-11 --end 2026-10]   # one CSV per city per month
  python d6_weather.py --city pune --daily                           # last 24 h (schedule daily)

Monthly files: raw/weather/<city>_<YYYY-MM>_<download-date>.csv from the historical archive API
(archive-api.open-meteo.com, ERA5 based, ~5 day delay). Daily files: raw/weather/<city>_last24h_<date>.csv from the
forecast API with past_days=1. Columns: time (ISO 8601 +05:30), precipitation_mm, temperature_2m_c, city, lat, lon.
No key needed for light, non-commercial use; data CC BY 4.0 (attribution: Open-Meteo.com). Never overwritten.
"""

from __future__ import annotations

import argparse
import calendar
import csv
import datetime as dt
import io
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dl  # noqa: E402

ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
FORECAST = "https://api.open-meteo.com/v1/forecast"
FIELDS = ("time", "precipitation_mm", "temperature_2m_c", "city", "lat", "lon")


def month_range(start: str, end: str) -> list[tuple[int, int]]:
    y, m = (int(x) for x in start.split("-"))
    ey, em = (int(x) for x in end.split("-"))
    out = []
    while (y, m) <= (ey, em):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def default_months(today: dt.date | None = None) -> tuple[str, str]:
    """Last 12 complete months (the archive lags a few days, so the current month is skipped)."""
    t = today or dt.date.today()
    end = (t.replace(day=1) - dt.timedelta(days=1))
    start_y, start_m = (end.year - 1, end.month + 1) if end.month < 12 else (end.year, 1)
    return f"{start_y:04d}-{start_m:02d}", f"{end.year:04d}-{end.month:02d}"


def to_rows(payload: dict[str, Any], city: str, lat: float, lon: float) -> list[dict[str, Any]]:
    h = payload.get("hourly", {})
    rows = []
    for t, p, temp in zip(h.get("time", []), h.get("precipitation", []), h.get("temperature_2m", []), strict=False):
        rows.append({"time": f"{t}:00+05:30" if len(t) == 16 else t, "precipitation_mm": p,
                     "temperature_2m_c": temp, "city": city, "lat": lat, "lon": lon})
    return rows


def rows_to_csv(rows: list[dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def fetch(url: str, params: dict[str, Any]) -> dict[str, Any]:
    with _dl.http_client() as client:
        r = client.get(url, params=params)
        r.raise_for_status()
        data: dict[str, Any] = r.json()
        return data


def monthly(city: str, start: str, end: str) -> list[Path]:
    lat, lon = _dl.CITY_CENTER[city]
    out = []
    for y, m in month_range(start, end):
        path = _dl.raw_path("weather", f"{city}_{y:04d}-{m:02d}", "csv")
        if path.exists():
            out.append(path)
            continue
        last = calendar.monthrange(y, m)[1]
        payload = fetch(ARCHIVE, {"latitude": lat, "longitude": lon, "start_date": f"{y:04d}-{m:02d}-01",
                                  "end_date": f"{y:04d}-{m:02d}-{last:02d}",
                                  "hourly": "precipitation,temperature_2m", "timezone": "Asia/Kolkata"})
        rows = to_rows(payload, city, lat, lon)
        out.append(_dl.save_raw(path, rows_to_csv(rows)))
        print(f"{path.name}: {len(rows)} hours")
    return out


def daily(city: str) -> Path:
    lat, lon = _dl.CITY_CENTER[city]
    payload = fetch(FORECAST, {"latitude": lat, "longitude": lon, "past_days": 1, "forecast_days": 1,
                               "hourly": "precipitation,temperature_2m", "timezone": "Asia/Kolkata"})
    now = dt.datetime.now().replace(minute=0, second=0, microsecond=0)
    since = now - dt.timedelta(hours=24)
    rows = [r for r in to_rows(payload, city, lat, lon)
            if since <= dt.datetime.fromisoformat(r["time"][:16]) < now]
    return _dl.save_raw(_dl.raw_path("weather", f"{city}_last24h", "csv"), rows_to_csv(rows))


def main(argv: list[str] | None = None) -> int:
    _dl.setup_logging()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city", default="pune", choices=list(_dl.CITY_CENTER))
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--daily", action="store_true")
    args = ap.parse_args(argv)
    if args.daily:
        print(daily(args.city))
        return 0
    start, end = default_months()
    files = monthly(args.city, args.start or start, args.end or end)
    print(f"{len(files)} monthly files in {_dl.RAW / 'weather'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
