"""Show the "wait for the next bus" advice with a SIMULATED live delay (docs/DEMO_SCRIPT.md).

No operator publishes live bus positions here, so on its own the advice is based on the timetable. This
writes what the GTFS-Realtime poller would write (Redis live:{trip_id}) for the first bus, plans the trip,
prints the advice and removes the entry again. It needs the running stack in DEMO_MODE and runs inside the
api container:

    .\\tasks.ps1 demo-wait        (docker compose exec api python scripts/demo_next_bus.py)

The date is its own: Tuesday 17 Nov 2026, inside the SPPU exam window of the holidays data (an event that
raises crowds). On the acceptance demo's normal weekday (12 Nov) the stub crowd only rises through the morning
peak, so a later bus is never less crowded and the advice stays "take this bus"; --now tries other moments.
"""

from __future__ import annotations

import argparse
import asyncio
import secrets
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.cache import get_cache, live_key
from scripts.run_demo import DEMO_WEIGHTS, DESTINATION, ORIGIN, login

NOW = "2026-11-17T07:20:00+05:30"
DEADLINE_AFTER_MIN = 130  # arrive_by = now + this (09:30 for the default)
INSIDE_API_CONTAINER = "http://localhost:8000"


def plan(client: httpx.Client, token: str, now: str = NOW) -> dict[str, Any]:
    arrive_by = (datetime.fromisoformat(now) + timedelta(minutes=DEADLINE_AFTER_MIN)).isoformat()
    body = {
        "request_id": f"r_{secrets.token_hex(5)}",
        "input_type": "form",
        "language_hint": "en",
        "user_location": {"lat": ORIGIN["lat"], "lon": ORIGIN["lon"]},
        "now": now,
        "ui_overrides": {"weights": DEMO_WEIGHTS, "night_mode": None},
        "form": {
            "origin": ORIGIN,
            "destination": DESTINATION,
            "depart_after": now,
            "constraints": {"max_cost_inr": 100, "arrive_by": arrive_by},
        },
    }
    r = client.post("/v1/plan", json=body, headers={"Authorization": f"Bearer {token}"})
    r.raise_for_status()
    data: dict[str, Any] = r.json()
    return data


def show(title: str, advice: dict[str, Any]) -> None:
    print(f"\n{title}")
    print(f"  advice: {advice['decision']} (+{advice['extra_wait_min']:.0f} min, {advice['reason_code']})")
    for bus in advice["buses"]:
        print(
            f"    {bus['trip_id']:<22} in {bus['arrives_in_min']:>3.0f} min  {bus['crowd_level']:<6}"
            f" seat {bus['seat_chance']:.0%} (estimates)"
        )


async def run(base_url: str, delay_min: float, now: str = NOW) -> int:
    cache = get_cache()
    with httpx.Client(base_url=base_url, timeout=15) as client:
        token = login(client, "9999999999", "123456")
        advice = plan(client, token, now).get("next_bus_advice")
        if not advice:
            print("No next-bus advice: the best route has no bus. Is the Pune data loaded?")
            return 1
        show("Timetable only", advice)
        trip = advice["buses"][0]["trip_id"]
        if not await cache.set_json(live_key(trip), {"delay_min": delay_min}, 120):
            print("Redis did not take the entry.")
            return 1
        try:
            advice = plan(client, token, now)["next_bus_advice"]
            show(f"With a SIMULATED live delay of {delay_min:.0f} min on {trip}", advice)
        finally:
            await cache.delete(live_key(trip))
            await cache.aclose()
    return 0 if advice["decision"] == "wait" else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--base-url", default=INSIDE_API_CONTAINER)
    ap.add_argument("--delay", type=float, default=8.0, help="simulated delay of the first bus, minutes")
    ap.add_argument("--now", default=NOW, help="planning time, ISO 8601 with +05:30")
    args = ap.parse_args()
    return asyncio.run(run(args.base_url, args.delay, args.now))


if __name__ == "__main__":
    raise SystemExit(main())
