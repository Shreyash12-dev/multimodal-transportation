"""Hand-built Journey objects for agent tests (Pune, Thursday 2026-11-12, not a holiday)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import httpx

from app.clients.model_client import ModelClient, ModelResult
from app.data.reference import StaticReferenceData
from app.schemas.journey import Journey, Leg
from app.utils.time import IST

T0 = datetime(2026, 11, 12, 8, 0, tzinfo=IST)
HOME = (18.5913, 73.7389)  # Hinjewadi Phase 1
STOP_A = (18.5930, 73.7420)  # boarding stop
STOP_B = (18.5300, 73.8540)  # alighting stop
COEP = (18.5293, 73.8568)


def at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def pt(p: tuple[float, float], name: str | None = None, stop_id: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"lat": p[0], "lon": p[1]}
    if stop_id:
        out["stop_id"] = stop_id
    elif name:
        out["name"] = name
    return out


def walk(
    leg_id: str, a: dict[str, Any], b: dict[str, Any], start: float, end: float, dist: float
) -> dict[str, Any]:
    return {
        "leg_id": leg_id,
        "mode": "walk",
        "from": a,
        "to": b,
        "depart": at(start),
        "arrive": at(end),
        "distance_m": dist,
    }


def road(
    leg_id: str, mode: str, a: dict[str, Any], b: dict[str, Any], start: float, end: float, dist: float
) -> dict[str, Any]:
    return {
        "leg_id": leg_id,
        "mode": mode,
        "from": a,
        "to": b,
        "depart": at(start),
        "arrive": at(end),
        "distance_m": dist,
    }


def transit(
    leg_id: str,
    mode: str,
    route: str,
    trip: str,
    a: dict[str, Any],
    b: dict[str, Any],
    start: float,
    end: float,
    dist: float,
) -> dict[str, Any]:
    return {
        "leg_id": leg_id,
        "mode": mode,
        "route_id": route,
        "trip_id": trip,
        "from": a,
        "to": b,
        "depart": at(start),
        "arrive": at(end),
        "distance_m": dist,
        "stop_sequence": 3,
        "stops_total": 30,
    }


def journey(jid: str, legs: list[dict[str, Any]]) -> Journey:
    parsed = [Leg.model_validate(leg) for leg in legs]
    transit_n = sum(1 for leg in parsed if leg.mode in ("bus", "metro", "train"))
    total = (parsed[-1].arrive - parsed[0].depart).total_seconds() / 60
    return Journey(
        journey_id=jid, city="pune", legs=parsed, transfers=max(0, transit_n - 1), scheduled_total_min=total
    )


def bus_journey(jid: str = "j_001", first_walk_m: float = 350, last_walk_m: float = 150) -> Journey:
    """walk -> PUN:125 -> walk."""
    return journey(
        jid,
        [
            walk("l1", pt(HOME, "Origin"), pt(STOP_A, stop_id="PUN:S_1"), 0, first_walk_m / 80, first_walk_m),
            transit(
                "l2",
                "bus",
                "PUN:125",
                "PUN:125_0810_01",
                pt(STOP_A, stop_id="PUN:S_1"),
                pt(STOP_B, stop_id="PUN:S_2"),
                10,
                48,
                15200,
            ),
            walk(
                "l3",
                pt(STOP_B, stop_id="PUN:S_2"),
                pt(COEP, "Destination"),
                48,
                48 + last_walk_m / 80,
                last_walk_m,
            ),
        ],
    )


def metro_journey(jid: str = "j_002") -> Journey:
    """auto -> metro -> walk (Agent 3's auto + metro option)."""
    return journey(
        jid,
        [
            road("l1", "auto", pt(HOME, "Origin"), pt(STOP_A, stop_id="PUN:M_1"), 0, 12, 4000),
            transit(
                "l2",
                "metro",
                "PUN:PURPLE",
                "PUN:PURPLE_0815",
                pt(STOP_A, stop_id="PUN:M_1"),
                pt(STOP_B, stop_id="PUN:M_2"),
                15,
                43,
                13000,
            ),
            walk("l3", pt(STOP_B, stop_id="PUN:M_2"), pt(COEP, "Destination"), 43, 45, 130),
        ],
    )


def cab_journey(jid: str = "j_003", mode: str = "cab") -> Journey:
    return journey(jid, [road("l1", mode, pt(HOME, "Origin"), pt(COEP, "Destination"), 0, 25, 15600)])


def walk_journey(jid: str = "j_004", dist: float = 1800) -> Journey:
    return journey(jid, [walk("l1", pt(HOME, "Origin"), pt(COEP, "Destination"), 0, dist / 80, dist)])


def offline_http(status: int = 503) -> httpx.AsyncClient:
    """An ml-serving client that never touches the network (and skips the slow SSL context setup)."""
    return httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(status)), base_url="http://ml.test"
    )


def spy(**kw: Any) -> SpyModelClient:
    return SpyModelClient(call_logger=None, http=offline_http(), **kw)


def broken(*models: str) -> BrokenModelClient:
    return BrokenModelClient(call_logger=None, http=offline_http(), broken=models)


async def no_weather(pairs: Any, cache: Any) -> dict[Any, Any]:
    return {}


def reference(**kw: Any) -> StaticReferenceData:
    return StaticReferenceData(**kw)


@dataclass
class SpyModelClient(ModelClient):
    """ModelClient that records every predict call (model, number of items)."""

    calls: list[tuple[str, int]] = field(default_factory=list)
    seen: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    async def predict(self, model: Any, items: Any, request_id: str | None = None) -> ModelResult:
        self.calls.append((model, len(items)))
        self.seen[model] = [dict(i) for i in items]
        return await super().predict(model, items, request_id)

    def count(self, model: str) -> int:
        return sum(1 for m, _ in self.calls if m == model)


@dataclass
class BrokenModelClient(ModelClient):
    """predict raises for the listed models (a programming error path, not a model error)."""

    broken: tuple[str, ...] = ()

    async def predict(self, model: Any, items: Any, request_id: str | None = None) -> ModelResult:
        if model in self.broken:
            raise RuntimeError(f"{model} exploded")
        return await super().predict(model, items, request_id)
