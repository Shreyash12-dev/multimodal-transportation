"""Send the acceptance demo request to the running API and pretty-print the answer.

    python scripts/run_demo.py                       (.\\tasks.ps1 demo / make demo)
    python scripts/run_demo.py --lang mr --text "..."    # text input (clarifies until Phase 9)
    python scripts/run_demo.py --live                # use the current time instead of the fixed demo time

1. Demo login: POST /v1/auth/otp/request + /v1/auth/otp/verify with DEMO_OTP (DEMO_MODE=true on the API).
2. POST /v1/plan with the CLAUDE.md demo as input_type form: Hinjewadi Phase 1 -> COEP, Rs 100, by 9 AM,
   now 2026-11-12T07:40:00+05:30 (DEMO_MODE skips the 5-minute clock check). Low walking is a soft wish: the
   walk weight is high, there is no hard walking limit.
3. Prints the ranked options, removed ones, next-bus advice, what-if, explanation, warnings and latency.

The live API plans on the real Pune data (OTP + PostGIS + real D4 fares), so its numbers differ from the fixed
test data (bus Rs 40 instead of Rs 35; see tests/fixtures/demo_gtfs/README.md). Uses only httpx.
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

IST = timezone(timedelta(hours=5, minutes=30))
DEMO_NOW = "2026-11-12T07:40:00+05:30"
ORIGIN = {"name": "Hinjewadi Phase 1", "lat": 18.5913, "lon": 73.7389}
DESTINATION = {"name": "COEP", "lat": 18.5293, "lon": 73.8568}
DEMO_TEXT = "I have Rs 100, need to reach college by 9 AM, and don't want to walk much"
DEMO_WEIGHTS = {"time": 0.2, "cost": 0.25, "safety": 0.1, "crowd": 0.15, "walk": 0.2, "on_time": 0.1}


def default_base_url() -> str:
    return os.environ.get("API_URL") or f"http://localhost:{os.environ.get('API_PORT', '8001')}"


def login(client: httpx.Client, phone: str, otp: str) -> str:
    r = client.post("/v1/auth/otp/request", json={"phone": phone})
    r.raise_for_status()
    if not r.json().get("demo"):
        raise SystemExit("The API is not in DEMO_MODE: demo login is not possible.")
    r = client.post("/v1/auth/otp/verify", json={"phone": phone, "otp": otp})
    r.raise_for_status()
    token: str = r.json()["access_token"]
    return token


def plan_body(args: argparse.Namespace) -> dict[str, Any]:
    now = datetime.now(IST).replace(microsecond=0).isoformat() if args.live else DEMO_NOW
    deadline = (
        (datetime.fromisoformat(now) + timedelta(minutes=80)).isoformat()
        if args.live
        else ("2026-11-12T09:00:00+05:30")
    )
    body: dict[str, Any] = {
        "request_id": f"r_{secrets.token_hex(5)}",
        "language_hint": args.lang,
        "user_location": {"lat": ORIGIN["lat"], "lon": ORIGIN["lon"]},
        "now": now,
    }
    if args.text is not None:
        body.update(input_type="text", text=args.text or DEMO_TEXT)
        return body
    body.update(
        input_type="form",
        ui_overrides={"weights": DEMO_WEIGHTS, "night_mode": None},
        form={
            "origin": ORIGIN,
            "destination": DESTINATION,
            "depart_after": now,
            "constraints": {"max_cost_inr": args.budget, "arrive_by": deadline},
        },
    )
    return body


def hm(iso: str | None) -> str:
    return iso[11:16] if iso else "--:--"


def leg_text(leg: dict[str, Any]) -> str:
    mode = leg["mode"]
    name = (
        f" {leg['route_short_name']}"
        if leg.get("route_short_name") and mode in ("bus", "metro", "train")
        else ""
    )
    if mode == "walk":
        return f"walk {round(leg['distance_m'])} m"
    return f"{mode}{name} {hm(leg['depart'])}-{hm(leg['arrive'])}"


def show(data: dict[str, Any]) -> None:
    print(f"\nstatus {data['status']}   language {data['language']}   latency {data['latency_ms']} ms")
    if data["status"] == "clarify":
        print(f"question: {data['clarification_question']}")
    for rec in data.get("recommendations", []):
        m = rec["metrics"]
        approx = "~" if m["cost_is_estimate"] else ""
        print(
            f"\n#{rec['rank']}  score {rec['score']:.3f}  {rec['journey']['journey_id']}: "
            + " -> ".join(leg_text(leg) for leg in rec["journey"]["legs"])
        )
        print(
            f"    {approx}Rs {m['total_cost_inr']:.0f} | {m['time_min_p50']:.0f} min"
            f" (p90 {m['time_min_p90']:.0f})"
            f" | walk {m['walk_m']:.0f} m | crowd {m['crowd_level']} (est.) | seat {m['seat_chance']:.0%}"
            f" | safety {m['safety_score']:.2f} (est.) | on time {m['p_on_time']:.0%}"
        )
        print(f"    reasons: {', '.join(rec['reasons']) or '-'}")
    if data.get("removed"):
        print("\nremoved: " + ", ".join(f"{x['journey_id']} ({x['reason']})" for x in data["removed"]))
    nb = data.get("next_bus_advice")
    if nb:
        print(f"\nnext bus: {nb['decision']} (+{nb['extra_wait_min']:.0f} min, {nb['reason_code']})")
        for b in nb["buses"]:
            print(
                f"    {b['trip_id']:<22} in {b['arrives_in_min']:>4.0f} min"
                f"  {b['crowd_level']:<6} seat {b['seat_chance']:.0%}"
            )
    if data.get("what_if"):
        print("\nwhat-if:")
        for w in data["what_if"]:
            p = f"{w['p_on_time']:.0%}" if w.get("p_on_time") is not None else "-"
            print(
                f"    {w['label']:<16} {hm(w['depart'])}  {w['time_min']:>5.0f} min  Rs {w['cost_inr']:.0f}"
                f"  {w['crowd_level']:<6} on time {p}"
            )
    if data.get("latest_safe_departure"):
        print(f"latest safe departure: {hm(data['latest_safe_departure'])}")
    print(f"\n{data.get('explanation_text', '')}")
    print(f"\nwarnings: {', '.join(data.get('warnings', [])) or '-'}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base-url", default=default_base_url())
    ap.add_argument("--phone", default="9999999999", help="demo user (seed_db.py)")
    ap.add_argument("--otp", default=os.environ.get("DEMO_OTP", "123456"))
    ap.add_argument("--lang", choices=["en", "hi", "mr"], default="en")
    ap.add_argument("--budget", type=float, default=100)
    ap.add_argument("--text", nargs="?", const="", default=None, help="send text instead of the form")
    ap.add_argument("--live", action="store_true", help="current time instead of the fixed demo time")
    ap.add_argument("--json", action="store_true", help="print the raw response")
    args = ap.parse_args()
    try:
        with httpx.Client(base_url=args.base_url, timeout=15) as client:
            token = login(client, args.phone, args.otp)
            r = client.post("/v1/plan", json=plan_body(args), headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError as exc:
        print(f"API not reachable at {args.base_url}: {exc}", file=sys.stderr)
        return 1
    if r.status_code != 200:
        print(f"HTTP {r.status_code}: {r.text}", file=sys.stderr)
        return 1
    if args.json:
        print(r.text)
    else:
        show(r.json())
    return 0


if __name__ == "__main__":
    sys.exit(main())
