"""Latency of every orchestrator node on the Pune demo and 20 varied requests (Backend Guide §12).

    in-process (per-node timings, real OTP / PostGIS / Redis / ml-serving, no HTTP layer):
        python scripts/benchmark_latency.py --repeat 10 --models stub --out report.json
        python scripts/benchmark_latency.py --repeat 10 --models remote      # every model through ml-serving
        python scripts/benchmark_latency.py --only demo --date 2026-11-12 --repeat 30   # the acceptance demo
    over HTTP (what the app sees: auth, DB, persistence; and the stream's time to the ranked list):
        python scripts/benchmark_latency.py --http http://api:8000 --repeat 3

Run it in the tests container (psycopg is blocked on the Windows host), see docs/PERFORMANCE.md.

In-process runs need a Redis database of their own (REDIS_URL ending in a number other than 0): the benchmark
empties it first. The model call log is switched off so the development database is not filled. Three results:

    first_pass   a process that has just started (OTP warm-up done, every cache empty)
    warm         a running process asked for a trip it has not searched (the route cache and the routing
                 client's CAR / nearest-station memory are emptied before each pass; weather, crowd and safety
                 caches stay, as they would between users)
    replan       the same trips asked again at once (new priorities, language or budget)

Text requests use a scripted LLM that answers at once: no LLM key is configured, so the conversation node's
time here is our code only (place lookup, checks), never a model provider's network time.

--http logs in with demo OTP as throwaway numbers and deletes those accounts (DELETE /v1/me) at the end.
Every HTTP call departs a different number of seconds after its trip's time, so the route cache of re-plans
never answers it (the API's memory of CAR paths and nearest stations does, as for any returning trip).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import platform
import secrets
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

# Backend Guide §12 budgets, in the order of the report. The fork (last-mile || transit scoring) and the
# scoring that follows it are one budget line; decision includes the explanation wording.
BUDGETS: Final[dict[str, int]] = {
    "conversation": 600,
    "route_planner": 400,
    "lastmile_scoring": 500,
    "next_bus_whatif": 200,
    "decision": 300,
    "total": 2000,
}
FALLBACK_CODES: Final = (
    "routing_partial",
    "lastmile_unavailable",
    "scoring_fallback",
    "next_bus_unavailable",
    "decision_fallback",
)


@dataclass(frozen=True)
class Trip:
    name: str
    city: str
    origin: tuple[float, float]
    destination: tuple[float, float]
    at: str  # HH:MM on BENCH_DATE
    constraints: dict[str, Any] = field(default_factory=dict)
    arrive_in_min: int | None = None
    language: str = "en"
    text: str | None = None  # set: a typed request (conversation node, scripted LLM)
    llm: dict[str, Any] = field(default_factory=dict)


BENCH_DATE = "2026-12-01"  # a working Tuesday inside the built timetables (--date changes it)
DEMO: Final = Trip(
    "demo: Hinjewadi Ph1 > COEP",
    "pune",
    (18.5913, 73.7389),
    (18.5293, 73.8568),
    "07:40",
    {"max_cost_inr": 100},
    arrive_in_min=80,
)
TRIPS: Final[tuple[Trip, ...]] = (
    DEMO,
    Trip("Swargate > PCMC", "pune", (18.5018, 73.8636), (18.6298, 73.7997), "08:30"),
    Trip("Pune Station > Aundh", "pune", (18.5286, 73.8743), (18.5590, 73.8078), "13:15", language="hi"),
    Trip(
        "Vanaz > Ramwadi",
        "pune",
        (18.5074, 73.8070),
        (18.5577, 73.9087),
        "18:30",
        {"max_walk_m": 600},
        language="mr",
    ),
    Trip("Shivajinagar > Wakad", "pune", (18.5308, 73.8475), (18.5975, 73.7650), "22:00"),
    Trip("Hadapsar > Deccan", "pune", (18.5089, 73.9260), (18.5167, 73.8414), "09:10", {"max_cost_inr": 60}),
    Trip("COEP > Dagdusheth", "pune", (18.5293, 73.8568), (18.5164, 73.8561), "11:00"),
    Trip(
        "Katraj > Civil Court",
        "pune",
        (18.4575, 73.8677),
        (18.5273, 73.8620),
        "17:45",
        arrive_in_min=60,
    ),
    Trip(
        "text: Hinjewadi > COEP",
        "pune",
        (18.5913, 73.7389),
        (18.5293, 73.8568),
        "07:40",
        text="I have Rs 100, need to reach COEP by 9 AM",
        llm={"destination": "COEP", "arrive_by": "09:00", "max_cost_inr": 100},
    ),
    Trip("Andheri > BKC", "mumbai", (19.1197, 72.8464), (19.0660, 72.8688), "09:00"),
    Trip("CSMT > Gateway", "mumbai", (18.9398, 72.8354), (18.9220, 72.8347), "12:00"),
    Trip(
        "Borivali > Churchgate",
        "mumbai",
        (19.2290, 72.8573),
        (18.9353, 72.8272),
        "08:15",
        arrive_in_min=100,
    ),
    Trip(
        "Thane > Dadar",
        "mumbai",
        (19.1860, 72.9757),
        (19.0178, 72.8478),
        "18:00",
        {"max_cost_inr": 80},
        language="mr",
    ),
    Trip("Ghatkopar > Versova", "mumbai", (19.0865, 72.9081), (19.1316, 72.8140), "10:30"),
    Trip("Bandra > Powai", "mumbai", (19.0544, 72.8405), (19.1176, 72.9060), "21:30", language="hi"),
    Trip(
        "Kurla > Vashi",
        "mumbai",
        (19.0656, 72.8796),
        (19.0771, 72.9986),
        "16:00",
        {"modes_allowed": ["train", "bus", "auto"]},
    ),
    Trip("CBS > Nashik Road", "nashik", (19.9975, 73.7898), (19.9475, 73.8421), "08:00"),
    Trip("Satpur > CBS", "nashik", (19.9930, 73.7330), (19.9975, 73.7898), "09:30", language="mr"),
    Trip(
        "Panchavati > Dwarka",
        "nashik",
        (20.0070, 73.7950),
        (19.9890, 73.8020),
        "14:00",
        {"max_walk_m": 500},
    ),
    Trip("Gangapur Rd > Nashik Rd", "nashik", (20.0110, 73.7540), (19.9475, 73.8421), "19:00"),
    Trip(
        "CBS > Satpur",
        "nashik",
        (19.9975, 73.7898),
        (19.9930, 73.7330),
        "17:00",
        {"max_cost_inr": 50},
        arrive_in_min=60,
        language="hi",
    ),
)


def body_for(trip: Trip, second: int = 0) -> dict[str, Any]:
    now = f"{BENCH_DATE}T{trip.at}:{second % 60:02d}+05:30"
    body: dict[str, Any] = {
        "request_id": f"r_bench{secrets.token_hex(5)}",
        "language_hint": trip.language,
        "user_location": {"lat": trip.origin[0], "lon": trip.origin[1]},
        "now": now,
    }
    if trip.text is not None:
        return {**body, "input_type": "text", "text": trip.text}
    constraints = dict(trip.constraints)
    if trip.arrive_in_min is not None:
        hour, minute = (int(x) for x in trip.at.split(":"))
        total = hour * 60 + minute + trip.arrive_in_min
        constraints["arrive_by"] = f"{BENCH_DATE}T{total // 60:02d}:{total % 60:02d}:00+05:30"
    return {
        **body,
        "input_type": "form",
        "form": {
            "origin": {"lat": trip.origin[0], "lon": trip.origin[1]},
            "destination": {"lat": trip.destination[0], "lon": trip.destination[1]},
            "depart_after": now,
            "constraints": constraints,
        },
    }


def percentile(values: list[float], q: float) -> float:
    """Nearest-rank percentile (no interpolation: every reported number was measured)."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q / 100 * len(ordered)) - 1)]


def summarise(samples: dict[str, list[float]]) -> dict[str, dict[str, Any]]:
    return {
        node: {
            "n": len(values),
            "p50": round(percentile(values, 50)),
            "p95": round(percentile(values, 95)),
            "max": round(max(values)),
            "budget": BUDGETS.get(node),
        }
        for node, values in samples.items()
        if values
    }


def budget_lines(timings: dict[str, int]) -> dict[str, float]:
    out: dict[str, float] = {}
    for node in ("conversation", "route_planner", "next_bus_whatif"):
        if node in timings:
            out[node] = timings[node]
    if "finish_scoring" in timings:
        fork = max(timings.get("last_mile", 0), timings.get("transit_scoring", 0))
        out["lastmile_scoring"] = fork + timings["finish_scoring"]
    if "decision" in timings:
        out["decision"] = timings["decision"] + timings.get("explain", 0)
    return out


@dataclass
class Collected:
    samples: dict[str, list[float]] = field(default_factory=dict)
    raw: dict[str, list[float]] = field(default_factory=dict)
    statuses: Counter[str] = field(default_factory=Counter)
    fallbacks: Counter[str] = field(default_factory=Counter)
    per_trip: dict[str, list[float]] = field(default_factory=dict)

    def add(self, trip: Trip, status: str, warnings: list[str], total_ms: float) -> None:
        self.statuses[status] += 1
        self.fallbacks.update(w.split(":")[0] for w in warnings if w.split(":")[0] in FALLBACK_CODES)
        self.samples.setdefault("total", []).append(total_ms)
        self.per_trip.setdefault(trip.name, []).append(total_ms)

    def report(self) -> dict[str, Any]:
        return {
            "budget_lines": summarise(self.samples),
            "nodes": summarise(self.raw),
            "statuses": dict(self.statuses),
            "fallback_warnings": dict(self.fallbacks),
            "per_trip_total_ms": {
                k: {"p50": round(percentile(v, 50)), "max": round(max(v))} for k, v in self.per_trip.items()
            },
        }


# ---------------------------------------------------------------- in process
class ScriptedLLM:
    """Answers the parse for the benchmark's own text requests at once (no provider, no network)."""

    enabled = True

    async def json_call(
        self, system: str, user: str, schema: Any, *, timeout_ms: int, name: str = "result"
    ) -> dict[str, Any] | None:
        text = json.loads(user)["text"]
        trip = next(t for t in TRIPS if t.text == text)
        answer: dict[str, Any] = {
            "language": trip.language,
            "origin": None,
            "origin_is_current_location": True,
            "destination": None,
            "depart_time": None,
            "depart_day_offset": 0,
            "arrive_by": None,
            "arrive_within_min": None,
            "max_cost_inr": None,
            "max_walk_m": None,
            "avoid_modes": [],
            "only_modes": [],
            "preferences": {k: "normal" for k in ("time", "cost", "safety", "crowd", "walk", "on_time")},
            "confidence": 0.9,
        }
        return {**answer, **trip.llm}

    async def text_call(self, system: str, user: str, *, timeout_ms: int) -> str | None:
        return None  # the template explanation


async def run_in_process(repeat: int, models: str, trips: tuple[Trip, ...] = TRIPS) -> dict[str, Any]:
    if models == "remote":
        for name in ("CROWD", "DELAY", "ETA", "SAFETY", "LASTMILE", "FARE", "RANK"):
            os.environ[f"USE_STUB_{name}"] = "false"
    from app.agents.orchestrator.agent import Orchestrator, OrchestratorDeps
    from app.agents.orchestrator.state import UserContext
    from app.clients.model_client import ModelClient
    from app.clients.routing_client import get_routing_client
    from app.core.config import get_settings
    from app.data.cache import get_cache
    from app.data.reference import get_reference_data
    from app.schemas.request import OrchestratorInput

    settings = get_settings()
    redis_db = settings.REDIS_URL.rstrip("/").rsplit("/", 1)[-1]
    if not redis_db.isdigit() or redis_db == "0":
        raise SystemExit("Set REDIS_URL to a spare Redis database (…/5): the benchmark empties it.")
    cache = get_cache()
    await cache._client.flushdb()

    client = ModelClient(settings=settings, call_logger=None)
    orchestrator = Orchestrator(OrchestratorDeps(models=client, llm=ScriptedLLM()))
    t0 = time.perf_counter()
    otp_ok = await get_routing_client().warm_up()
    await get_reference_data().warm_up()
    warm_ms = round((time.perf_counter() - t0) * 1000)

    async def forget_routes() -> None:
        keys = [k async for k in cache._client.scan_iter("routes:*")]
        if keys:
            await cache._client.delete(*keys)
        getattr(get_routing_client(), "_static", {}).clear()

    cold, warm, replan = Collected(), Collected(), Collected()
    # pass 0 fills the caches; then `repeat` passes of unseen trips; then one pass of repeats
    for i in range(repeat + 2):
        target = cold if i == 0 else replan if i == repeat + 1 else warm
        if target is warm:
            await forget_routes()
        for trip in trips:
            request = OrchestratorInput.model_validate(body_for(trip))
            start = time.perf_counter()
            outcome = await orchestrator.run(request, UserContext(user_id="u_bench"))
            total = (time.perf_counter() - start) * 1000
            target.add(trip, outcome.response.status, outcome.response.warnings, total)
            for node, ms in outcome.timings.items():
                target.raw.setdefault(node, []).append(ms)
            for node, value in budget_lines(outcome.timings).items():
                target.samples.setdefault(node, []).append(value)
    await client.aclose()
    return {
        "mode": "in-process",
        "models": models,
        "requests_per_pass": len(trips),
        "date": BENCH_DATE,
        "warm_passes": repeat,
        "warm_up_ms": warm_ms,
        "otp_warm": otp_ok,
        "first_pass": cold.report(),
        "warm": warm.report(),
        "replan": replan.report(),
    }


# ---------------------------------------------------------------- over HTTP
async def _login(client: httpx.AsyncClient, phone: str, otp: str) -> dict[str, str]:
    (await client.post("/v1/auth/otp/request", json={"phone": phone})).raise_for_status()
    r = await client.post("/v1/auth/otp/verify", json={"phone": phone, "otp": otp})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _stream(
    client: httpx.AsyncClient, trip: Trip, headers: dict[str, str], second: int
) -> dict[str, float] | None:
    """{ranked, done}: ms from sending the request to each event of /v1/plan/stream."""
    start = time.perf_counter()
    seen: dict[str, float] = {}
    body = body_for(trip, second)
    async with client.stream("POST", "/v1/plan/stream", json=body, headers=headers) as r:
        if r.status_code == 404:
            return None
        r.raise_for_status()
        async for line in r.aiter_lines():
            if line.startswith("event: "):
                seen[line[7:]] = (time.perf_counter() - start) * 1000
    return seen


async def run_http(base: str, repeat: int, otp: str) -> dict[str, Any]:
    plan, ranked, done = Collected(), Collected(), Collected()
    per_user = 25  # under the 30 plans per minute of one user
    calls = len(TRIPS) * repeat * 2
    users: list[dict[str, str]] = []
    async with httpx.AsyncClient(base_url=base, timeout=15) as client:
        try:
            for _ in range(math.ceil(calls / per_user)):
                users.append(await _login(client, f"90000{secrets.randbelow(90000) + 10000:05d}", otp))
            used = 0
            offset = secrets.randbelow(
                30
            )  # so a second run inside two minutes is not answered from the cache
            for attempt in range(repeat):
                for trip in TRIPS:
                    if trip.text is not None:
                        continue  # no LLM key on the server: a typed request only asks a question
                    headers = users[used // per_user]
                    used += 1
                    start = time.perf_counter()
                    second = offset + 2 * attempt
                    r = await client.post("/v1/plan", json=body_for(trip, second), headers=headers)
                    total = (time.perf_counter() - start) * 1000
                    r.raise_for_status()
                    body = r.json()
                    plan.add(trip, body["status"], body["warnings"], total)
                    plan.raw.setdefault("server_latency_ms", []).append(body["latency_ms"])
                    headers = users[used // per_user]
                    used += 1
                    seen = await _stream(client, trip, headers, second + 1)
                    if seen and "ranked" in seen:
                        ranked.add(trip, "ok", [], seen["ranked"])
                    if seen and "done" in seen:
                        done.add(trip, "done", [], seen["done"])
        finally:
            for headers in users:
                await client.delete("/v1/me", headers=headers)
    return {
        "mode": "http",
        "base": base,
        "passes": repeat,
        "plan": plan.report(),
        "stream_first_ranked": ranked.report()["budget_lines"],
        "stream_done": done.report()["budget_lines"],
    }


def table(lines: dict[str, dict[str, Any]]) -> str:
    rows = ["| Step | n | p50 ms | p95 ms | max ms | budget ms |", "|---|---|---|---|---|---|"]
    order = [*BUDGETS, *sorted(set(lines) - set(BUDGETS))]
    for node in order:
        if node in lines:
            v = lines[node]
            budget = v["budget"] if v["budget"] is not None else "-"
            rows.append(f"| {node} | {v['n']} | {v['p50']} | {v['p95']} | {v['max']} | {budget} |")
    return "\n".join(rows)


def main() -> int:
    global BENCH_DATE
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--repeat", type=int, default=10, help="warm passes over the 21 requests")
    parser.add_argument("--models", choices=("stub", "remote"), default="stub")
    parser.add_argument("--http", help="measure a running API instead, for example http://api:8000")
    parser.add_argument("--otp", default=os.environ.get("DEMO_OTP", "123456"))
    parser.add_argument(
        "--only", help="in-process: only the trips whose name contains this, for example demo"
    )
    parser.add_argument("--date", help=f"in-process: travel date, default {BENCH_DATE}")
    parser.add_argument("--out", help="write the full report as JSON")
    args = parser.parse_args()
    BENCH_DATE = args.date or BENCH_DATE
    trips = tuple(t for t in TRIPS if args.only is None or args.only in t.name)
    if not trips:
        parser.error(f"no trip name contains {args.only!r}")
    if args.http:
        report = asyncio.run(run_http(args.http, args.repeat, args.otp))
        print("POST /v1/plan (client time)\n" + table(report["plan"]["budget_lines"]))
        print("\nserver latency_ms\n" + table(report["plan"]["nodes"]))
        print("\n/v1/plan/stream: first ranked list\n" + table(report["stream_first_ranked"]))
        print("\n/v1/plan/stream: done\n" + table(report["stream_done"]))
        print(report["plan"]["statuses"], report["plan"]["fallback_warnings"])
    else:
        report = asyncio.run(run_in_process(args.repeat, args.models, trips))
        for part in ("first_pass", "warm", "replan"):
            print(f"\n== {part} (models: {args.models})")
            print(table(report[part]["budget_lines"]))
            print(table(report[part]["nodes"]))
            print(report[part]["statuses"], report[part]["fallback_warnings"])
    report["python"] = platform.python_version()
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
