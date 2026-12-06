"""Record OpenTripPlanner responses for the tests that replay them (tests/fixtures/otp*/).

    docker compose --profile routing up -d otp        (graph from scripts/build_otp_graph.ps1)
    python scripts/record_otp_fixtures.py [--city pune|mumbai|nashik] [--otp-url http://localhost:8081]

Runs the real route planner against the live OTP with a generous budget (so every query finishes) and stores
each request/response pair. Re-run whenever the OTP queries or that city's data change, then commit the
fixtures (they hold OpenStreetMap-derived geometry, ODbL). --city pune (default) writes tests/fixtures/otp/:
  demo        Hinjewadi Phase 1 -> COEP, 2026-11-12 07:40, arrive by 09:00, all modes (acceptance demo)
  bus_only    same trip, bus only
  bus_one     same trip, bus only, OTP_NUM_ITINERARIES=1: one itinerary, so the next departures are fetched
  departures  RoutingClient.departures() for PUN:125 at Hinjewadi Phase 1 from 07:49 towards COEP Hostel
--city mumbai / nashik writes tests/fixtures/otp_<city>/ with the trips of tests/fixtures/city_samples.json.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from app.agents.route_planner import agent  # noqa: E402
from app.clients.routing_client import RoutingClient  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.schemas.agents import RoutePlannerInput  # noqa: E402
from tests.otp_replay import FIXTURE_DIR, RecordingTransport  # noqa: E402

DEMO = json.loads((ROOT / "tests" / "fixtures" / "route_planner_input.json").read_text(encoding="utf-8"))
SCENARIOS = {
    "demo": (DEMO, 5),
    "bus_only": ({**DEMO, "modes_allowed": ["bus"], "max_results": 5}, 5),
    "bus_one": ({**DEMO, "modes_allowed": ["bus"], "max_results": 5}, 1),
}
DEPARTURES: dict[str, Any] = {
    "stop": "PMPML:S_2231",
    "route": "PMPML:125",
    "after": "2026-11-12T07:49:00+05:30",
    "n": 4,
    "towards": "PMPML:S_3302",
}


CITY_SAMPLES = ROOT / "tests" / "fixtures" / "city_samples.json"


async def record_city(otp_url: str, city: str) -> None:
    """The sample trips of one city into tests/fixtures/otp_<city>/."""
    out = FIXTURE_DIR.with_name(f"otp_{city}")
    if out.exists():
        shutil.rmtree(out)
    warm = RoutingClient(otp_url, timeout_ms=10_000)
    await warm.warm_up([city])
    await warm.aclose()
    http = httpx.AsyncClient(transport=RecordingTransport(out), base_url=otp_url)
    client = RoutingClient(otp_url, timeout_ms=10_000, http=http)
    for name, trip in json.loads(CITY_SAMPLES.read_text(encoding="utf-8"))[city].items():
        inp = RoutePlannerInput.model_validate(
            {
                "origin": {k: trip["origin"][k] for k in ("lat", "lon")},
                "destination": {k: trip["destination"][k] for k in ("lat", "lon")},
                "depart_after": trip["depart_after"],
                "arrive_by": trip["arrive_by"],
            }
        )
        result = await agent.run(inp, client=client, budget_ms=10_000)
        modes = sorted({leg.mode for j in result.candidates for leg in j.legs})
        print(f"{city} {name}: status={result.status} candidates={len(result.candidates)} modes={modes}")
    await http.aclose()
    print(f"{len(list(out.glob('*.json')))} fixtures in {out}")


async def record(otp_url: str, out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    transport = RecordingTransport(out)
    http = httpx.AsyncClient(transport=transport, base_url=otp_url)
    client = RoutingClient(otp_url, timeout_ms=10_000, http=http)
    await client.warm_up(["pune"])  # warm-up responses are recorded too (harmless)
    settings = get_settings()
    for name, (payload, n_itineraries) in SCENARIOS.items():
        settings.OTP_NUM_ITINERARIES = n_itineraries
        result = await agent.run(RoutePlannerInput.model_validate(payload), client=client, budget_ms=10_000)
        print(
            f"{name}: status={result.status} candidates={len(result.candidates)} warnings={result.warnings}"
        )
    settings.OTP_NUM_ITINERARIES = 5
    deps = await client.departures(
        DEPARTURES["stop"],
        DEPARTURES["route"],
        datetime.fromisoformat(DEPARTURES["after"]),
        n=DEPARTURES["n"],
        towards_stop=DEPARTURES["towards"],
    )
    print(f"departures: {[d.trip_id for d in deps]}")
    await http.aclose()
    print(f"{len(list(out.glob('*.json')))} fixtures in {out}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--otp-url", default=get_settings().OTP_URL)
    ap.add_argument("--city", default="pune", choices=["pune", "mumbai", "nashik"])
    args = ap.parse_args()
    if args.city == "pune":
        asyncio.run(record(args.otp_url, FIXTURE_DIR))
    else:
        asyncio.run(record_city(args.otp_url, args.city))
    return 0


if __name__ == "__main__":
    sys.exit(main())
