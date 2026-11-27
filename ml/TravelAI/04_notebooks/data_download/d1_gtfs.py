"""D1 bus GTFS: Transitland search + download for PMPML / BEST / Nashik (Doc 1 §6 D1).

Steps per operator:
 1. Transitland REST v2 (needs TRANSITLAND_API_KEY): search feeds for the operator, pick the first GTFS feed.
 2. Download the latest feed version untouched to raw/gtfs/<operator>_<YYYY-MM-DD>.zip (never overwritten).
 3. Unzip into interim/gtfs/<operator>/ and validate (non-empty stops/routes/stop_times, coordinates present).
 4. Record the result in raw/gtfs/README.md.
FALLBACK when there is no key or no feed: for Pune, build_gtfs_pune.py builds a GTFS from curated published data
(clearly marked is_built_from_published_data). For Mumbai/Nashik the script reports what is missing.

    python d1_gtfs.py [--operator pmpml|best|nashik|all] [--no-fallback]
"""

from __future__ import annotations

import argparse
import io
import os
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dl  # noqa: E402
import gtfs_check  # noqa: E402

API = "https://transit.land/api/v2/rest"
OPERATORS: dict[str, dict[str, Any]] = {
    "pmpml": {"city": "pune", "queries": ["PMPML", "Pune Mahanagar Parivahan"]},
    "best": {"city": "mumbai", "queries": ["BEST", "Brihanmumbai Electric Supply"]},
    "nashik": {"city": "nashik", "queries": ["Nashik", "Citilinc"]},
}
RAW_DIR = _dl.RAW / "gtfs"
INTERIM_DIR = _dl.INTERIM / "gtfs"


def search_feed(client: Any, key: str, queries: list[str]) -> dict[str, Any] | None:
    """First GTFS feed whose name/onestop id matches one of the queries (search by operator, then by feed)."""
    for q in queries:
        for endpoint, field in (("operators", "operators"), ("feeds", "feeds")):
            r = client.get(f"{API}/{endpoint}", params={"search": q, "apikey": key, "limit": 20})
            if r.status_code == 401:
                raise PermissionError("Transitland rejected TRANSITLAND_API_KEY (401)")
            r.raise_for_status()
            for item in r.json().get(field, []):
                feeds = [item] if endpoint == "feeds" else item.get("feeds", [])
                for f in feeds:
                    spec = (f.get("spec") or "gtfs").lower()
                    if spec == "gtfs" and f.get("onestop_id"):
                        return f
    return None


def download_latest(client: Any, key: str, onestop_id: str) -> bytes:
    r = client.get(f"{API}/feeds/{onestop_id}/download_latest_feed_version", params={"apikey": key})
    if r.status_code in (401, 403):
        raise PermissionError(f"feed {onestop_id}: download not allowed ({r.status_code}; licence may forbid "
                              "redistribution - download from the operator instead)")
    r.raise_for_status()
    return bytes(r.content)


def unzip_to(zip_path: Path, folder: Path) -> None:
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(zip_path.read_bytes())) as zf:
        for member in zf.infolist():
            name = Path(member.filename).name  # flatten; refuse paths outside the folder
            if not name.endswith(".txt") or member.is_dir():
                continue
            (folder / name).write_bytes(zf.read(member))


def fetch_operator(operator: str, key: str | None) -> dict[str, Any]:
    if not key:
        return {"operator": operator, "status": "no_key"}
    import httpx

    with _dl.http_client() as client:
        try:
            feed = search_feed(client, key, OPERATORS[operator]["queries"])
        except (PermissionError, httpx.HTTPError) as exc:
            return {"operator": operator, "status": "error", "error": str(exc)}
        if not feed:
            return {"operator": operator, "status": "no_feed"}
        try:
            data = download_latest(client, key, feed["onestop_id"])
        except (PermissionError, httpx.HTTPError) as exc:
            return {"operator": operator, "status": "error", "error": str(exc), "feed": feed["onestop_id"]}
    zip_path = _dl.save_raw(_dl.raw_path("gtfs", operator, "zip"), data)
    folder = INTERIM_DIR / operator
    unzip_to(zip_path, folder)
    problems, stats = gtfs_check.validate(folder)
    gtfs_check.write_readme_section(RAW_DIR / "README.md", operator, zip_path.name, problems, stats,
                                    built_from_published_data=False,
                                    notes=f"Transitland feed {feed['onestop_id']}")
    return {"operator": operator, "status": "ok", "feed": feed["onestop_id"], "zip": str(zip_path),
            "problems": problems, **stats}


def main(argv: list[str] | None = None) -> int:
    _dl.setup_logging()
    _dl.load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--operator", default="pmpml", choices=[*OPERATORS, "all"])
    ap.add_argument("--no-fallback", action="store_true")
    args = ap.parse_args(argv)
    key = os.environ.get("TRANSITLAND_API_KEY") or None
    operators = list(OPERATORS) if args.operator == "all" else [args.operator]
    rc = 0
    for op in operators:
        res = fetch_operator(op, key)
        print(f"{op}: {res['status']}" + (f" ({res.get('error')})" if res.get("error") else ""))
        if res["status"] == "ok":
            if res["problems"]:
                print("  validation problems: " + "; ".join(res["problems"]))
                rc = 1
            continue
        if args.no_fallback:
            rc = 1
            continue
        if OPERATORS[op]["city"] == "pune":
            import build_gtfs_pune

            print("  FALLBACK: building Pune GTFS from curated published data (build_gtfs_pune.py)")
            built = build_gtfs_pune.build()
            for feed, info in built.items():
                print(f"  {feed}: {info['routes']} routes, {info['trips']} trips "
                      f"({'OK' if not info['problems'] else info['problems']})")
        else:
            print(f"  no feed for {op}: set TRANSITLAND_API_KEY, check the operator site / data.gov.in, or build "
                  f"manual/{OPERATORS[op]['city']}/ sheets like manual/pune/ (see PROGRESS.md Needs from user)")
    return rc


if __name__ == "__main__":
    sys.exit(main())
