"""FALLBACK D1 / D2: GTFS for Mumbai and Nashik built from published data (Doc 1 §6 D1 step 3, D2).

No operator feed is available without a Transitland key (d1_gtfs.py calls this then). Input sheets in
manual/<city>/:
  stops.csv, routes.csv          typed: curated BEST corridors; Citilinc routes from published timetables
  osm_stops.csv, osm_routes.csv  metro, suburban rail and mapped BEST routes (d2b_osm_lines.py, ODbL)
Output, one feed per operator so a real feed can replace any one of them:
  mumbai  best, mumbai_metro, mumbai_rail
  nashik  nashik
The builder is build_gtfs_pune.py's: headway-based timetables (peak / off-peak per route, service hours from the
sheet), run times = distance x detour factor / speed. Stops without a known position are placed between their
neighbours. Everything is marked is_built_from_published_data in raw/gtfs/README.md and feed_info.txt; never use
these feeds to claim schedule accuracy.

    python build_gtfs_city.py --city mumbai|nashik [--day YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dl  # noqa: E402
import gtfs_check  # noqa: E402
from build_gtfs_pune import Timetable, load_inputs, write_feed, zip_folder  # noqa: E402

SHEETS = (("stops.csv", "routes.csv"), ("osm_stops.csv", "osm_routes.csv"))
# feed (interim/gtfs/<feed>/, routing/<city>/<feed>.gtfs.zip) -> the modes it holds
CITY_FEEDS: dict[str, dict[str, tuple[str, ...]]] = {
    "mumbai": {"best": ("bus",), "mumbai_metro": ("metro",), "mumbai_rail": ("train",)},
    "nashik": {"nashik": ("bus",)},
}
TIMETABLES: dict[str, Timetable] = {
    "mumbai": Timetable(peak_hours=((7, 11), (17, 21)), min_headway=3, max_headway=60, sunday_extra=2),
    "nashik": Timetable(peak_hours=((8, 11), (17, 20)), min_headway=10, max_headway=60, sunday_extra=0),
}
AGENCIES: dict[str, tuple[str, str]] = {
    "BEST": ("Brihanmumbai Electric Supply and Transport Undertaking (BEST)", "https://www.bestundertaking.com"),
    "MMOPL": ("Mumbai Metro One (Line 1)", "https://www.reliancemumbaimetro.com"),
    "MMMOCL": ("Maha Mumbai Metro Operation Corporation", "https://www.mmmocl.co.in"),
    "MMRC": ("Mumbai Metro Rail Corporation (Line 3)", "https://www.mmrcl.com"),
    "WR": ("Indian Railways - Western Railway (suburban)", "https://wr.indianrailways.gov.in"),
    "CR": ("Indian Railways - Central Railway (suburban)", "https://cr.indianrailways.gov.in"),
    "CITILINC": ("Nashik Mahanagar Parivahan Mahamandal (Citilinc)", "https://citilinc.nmc.gov.in"),
}


def build(
    city: str, manual_dir: Path | None = None, interim_root: Path = _dl.INTERIM / "gtfs",
    raw_dir: Path = _dl.RAW / "gtfs", day: str | None = None, readme: bool = True,
) -> dict[str, dict[str, Any]]:
    manual_dir = manual_dir or _dl.MANUAL / city
    stops, routes = load_inputs(manual_dir, SHEETS)
    day = day or _dl.today()
    out: dict[str, dict[str, Any]] = {}
    for feed, modes in CITY_FEEDS[city].items():
        chosen = [r for r in routes if r.mode in modes]
        if not chosen:
            continue
        folder = interim_root / feed
        counts = write_feed(folder, stops, chosen, version=day, agency_names=AGENCIES, timetable=TIMETABLES[city],
                            source=f"manual/{city}/*.csv (build_gtfs_city.py)")
        zip_path = _dl.save_raw(raw_dir / _dl.dated_name(f"{feed}_built", "zip", day), zip_folder(folder))
        problems, stats = gtfs_check.validate(folder)
        used = {s for r in chosen for s in r.stops}
        interpolated = sum(1 for s in used if stops[s].interpolated)
        if readme:
            gtfs_check.write_readme_section(
                raw_dir / "README.md", feed, zip_path.name, problems, stats, built_from_published_data=True,
                notes=f"fallback feed from manual/{city} (headway-based timetable; {interpolated} of {len(used)} "
                      "stop positions interpolated)")
        out[feed] = {"folder": str(folder), "zip": str(zip_path), "problems": problems,
                     "interpolated": interpolated, **counts}
    return out


def main(argv: list[str] | None = None) -> int:
    _dl.setup_logging()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city", required=True, choices=list(CITY_FEEDS))
    ap.add_argument("--day", help="date for file names (default today)")
    args = ap.parse_args(argv)
    bad = False
    for feed, info in build(args.city, day=args.day).items():
        status = "OK" if not info["problems"] else "PROBLEMS: " + "; ".join(info["problems"])
        bad |= bool(info["problems"])
        print(f"{feed}: {info['routes']} routes, {info['stops']} stops ({info['interpolated']} interpolated), "
              f"{info['trips']} trips, {info['stop_times']} stop_times -> {info['folder']} ({status})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
