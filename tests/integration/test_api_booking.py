"""Booking (Agent 8), alerts and live events (Agent 9) through the API against real Postgres + Redis
(marker needs_services). Run: .\\tasks.ps1 test-services

A plan is made first (fixed demo data, tests/demo_planner.py) and stored in the rolled-back test session, then
booked. The demo trip is on 2026-11-12 at 07:40; live-event tests pin the API clock to 07:45 that day so the
booking is active.
"""

from __future__ import annotations

import secrets
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.monitoring import agent as monitoring
from app.api import routes_admin, routes_alerts
from app.clients.push_client import PushResult
from app.core.config import get_settings
from app.data import db
from app.data.cache import Cache, live_key
from app.utils.time import IST
from tests.demo_planner import demo_form_request
from tests.integration.test_api_plan import plan_api  # noqa: F401
from tests.integration.test_api_support import api, auth, login, redis_cache  # noqa: F401

pytestmark = [pytest.mark.needs_services, pytest.mark.usefixtures("demo_fares")]

TRIP_TIME = datetime(2026, 11, 12, 7, 45, tzinfo=IST)


class FakePush:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def send(
        self, tokens: list[str], title: str, body: str, data: dict[str, Any] | None = None
    ) -> PushResult:
        self.sent.append({"tokens": tokens, "title": title, "body": body, "data": data})
        return PushResult(configured=True, sent=len(tokens))


@pytest.fixture
async def booked(plan_api: Any) -> AsyncIterator[dict[str, Any]]:  # noqa: F811
    client, _ = plan_api
    tokens = await login(client)
    request_id = f"r_{secrets.token_hex(5)}"
    plan = await client.post("/v1/plan", json=demo_form_request(request_id), headers=auth(tokens))
    assert plan.status_code == 200 and plan.json()["status"] == "ok", plan.text
    best = plan.json()["recommendations"][0]
    body = {"request_id": request_id, "journey_id": best["journey"]["journey_id"], "passengers": 2}
    r = await client.post("/v1/book", json=body, headers=auth(tokens))
    assert r.status_code == 200, r.text
    yield {
        "client": client,
        "tokens": tokens,
        "request_id": request_id,
        "best": best,
        "body": body,
        "booking": r.json(),
    }


# ---------------------------------------------------------------- booking
async def test_book_writes_the_ticket_booking_and_route_choice(
    booked: dict[str, Any], session: AsyncSession
) -> None:
    b, best = booked["booking"], booked["best"]
    assert b["booking_id"].startswith("b_") and b["status"] == "confirmed" and b["is_demo"] is True
    assert b["ticket"]["qr_payload"] == f"TKT|{b['booking_id']}|{best['journey']['journey_id']}"
    first_departure = datetime.fromisoformat(best["journey"]["legs"][0]["depart"])
    expected_from = (first_departure - timedelta(minutes=10)).replace(second=0)
    assert datetime.fromisoformat(b["ticket"]["valid_from"]) == expected_from
    arrival = datetime.fromisoformat(best["journey"]["legs"][-1]["arrive"])
    assert datetime.fromisoformat(b["ticket"]["valid_to"]) >= arrival + timedelta(minutes=60)
    assert b["total_cost_inr"] == 70.0  # Rs 35 x 2 passengers
    assert (
        b["journey"]["journey_id"] == best["journey"]["journey_id"]
        and b["phase"] == "past"
        and b["rated"] is False
    )

    row = (
        await session.execute(select(db.Booking).where(db.Booking.booking_id == b["booking_id"]))
    ).scalar_one()
    assert row.user_id == booked["tokens"]["user_id"] and row.route_ids == ["PUN:125"]
    assert row.arrive_by == datetime(2026, 11, 12, 9, 0, tzinfo=IST) and row.city == "pune"
    choice = (
        await session.execute(select(db.RouteChoice).where(db.RouteChoice.request_id == booked["request_id"]))
    ).scalar_one()
    assert choice.chosen_journey_id == best["journey"]["journey_id"] and choice.rank_position == 1
    assert choice.weights["walk"] == 0.2
    assert not hasattr(db.RouteChoice, "user_id")  # D16 rows carry no user id


async def test_rebooking_is_a_safe_retry(booked: dict[str, Any]) -> None:
    client = booked["client"]
    again = await client.post("/v1/book", json=booked["body"], headers=auth(booked["tokens"]))
    assert again.status_code == 200 and again.json()["booking_id"] == booked["booking"]["booking_id"]


async def test_book_404s(booked: dict[str, Any], session: AsyncSession) -> None:
    client, tokens = booked["client"], booked["tokens"]
    wrong = {**booked["body"], "journey_id": "j_999"}
    assert (await client.post("/v1/book", json=wrong, headers=auth(tokens))).status_code == 404
    other = await login(client)
    r = await client.post("/v1/book", json=booked["body"], headers=auth(other))
    assert r.status_code == 404  # another user's plan
    await session.execute(
        update(db.PlanResult)
        .where(db.PlanResult.request_id == booked["request_id"])
        .values(expires_at=datetime.now(IST) - timedelta(minutes=1))
    )
    second = {**booked["body"], "journey_id": booked["best"]["journey"]["journey_id"], "passengers": 1}
    await session.execute(update(db.Booking).values(status="cancelled"))  # so the retry path does not answer
    expired = await client.post("/v1/book", json=second, headers=auth(tokens))
    assert expired.status_code == 404 and "expired" in expired.json()["error"]["message"]
    bad = {**booked["body"], "payment_mode": "card"}
    assert (await client.post("/v1/book", json=bad, headers=auth(tokens))).status_code == 422


async def test_bookings_list_and_get(booked: dict[str, Any]) -> None:
    client, tokens, bid = booked["client"], booked["tokens"], booked["booking"]["booking_id"]
    past = (await client.get("/v1/bookings?when=past", headers=auth(tokens))).json()["bookings"]
    assert [b["booking_id"] for b in past] == [bid] and past[0]["journey"] is not None
    assert (await client.get("/v1/bookings?when=upcoming", headers=auth(tokens))).json()["bookings"] == []
    assert len((await client.get("/v1/bookings", headers=auth(tokens))).json()["bookings"]) == 1
    one = await client.get(f"/v1/bookings/{bid}", headers=auth(tokens))
    assert one.status_code == 200 and one.json()["ticket"]["qr_payload"].endswith(
        booked["best"]["journey"]["journey_id"]
    )
    other = await login(client)
    assert (await client.get(f"/v1/bookings/{bid}", headers=auth(other))).status_code == 404
    assert (await client.get("/v1/bookings?when=soon", headers=auth(tokens))).status_code == 422


async def test_rating_marks_the_booking_rated(booked: dict[str, Any]) -> None:
    client, tokens, bid = booked["client"], booked["tokens"], booked["booking"]["booking_id"]
    r = await client.post(
        "/v1/feedback", json={"rating": {"booking_id": bid, "stars": 4}}, headers=auth(tokens)
    )
    assert r.status_code == 200
    assert (await client.get(f"/v1/bookings/{bid}", headers=auth(tokens))).json()["rated"] is True


# ---------------------------------------------------------------- live events -> alerts -> push
@pytest.fixture
def at_trip_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routes_admin, "now_ist", lambda: TRIP_TIME)


def service() -> dict[str, str]:
    return {"X-Service-Token": get_settings().SERVICE_TOKEN}


async def test_live_event_creates_alerts_and_pushes(booked: dict[str, Any], at_trip_time: None) -> None:
    client, tokens, bid = booked["client"], booked["tokens"], booked["booking"]["booking_id"]
    push = FakePush()
    client.app.dependency_overrides[routes_alerts.push_dep] = lambda: push  # type: ignore[attr-defined]
    r = await client.post(
        "/v1/me/device-token",
        json={"fcm_token": "device-token-123456", "platform": "android"},
        headers=auth(tokens),
    )
    assert r.status_code in (200, 204)

    event = {"live_events": [{"type": "delay", "route_id": "PUN:125", "delay_min": 12}]}
    # other demo bookings in a developer's DB may ride the same route that morning: check this booking's own
    r = await client.post("/internal/live-events", json=event, headers=service())
    assert r.status_code == 202 and r.json()["alerts"] >= 1 and r.json()["handled"] is True
    assert (await client.post("/internal/live-events", json=event, headers=service())).json()[
        "alerts"
    ] == 0  # no repeat

    prefs = (await client.get("/v1/me/preferences", headers=auth(tokens))).json()
    prefs.pop("saved_places", None)
    await client.put("/v1/me/preferences", json={**prefs, "language": "mr"}, headers=auth(tokens))
    late = {"live_events": [{"type": "delay", "route_id": "PUN:125", "delay_min": 35}]}
    assert (await client.post("/internal/live-events", json=late, headers=service())).json()["alerts"] >= 1
    other_route = {"live_events": [{"type": "delay", "route_id": "PUN:999", "delay_min": 40}]}
    assert (await client.post("/internal/live-events", json=other_route, headers=service())).json()[
        "alerts"
    ] == 0

    mine = [p for p in push.sent if p["data"]["booking_id"] == bid]
    assert [p["tokens"] for p in mine] == [["device-token-123456"], ["device-token-123456"]]
    assert mine[1]["data"]["suggested_action"] == "rebook" and mine[1]["title"] == "प्रवास अपडेट"

    got = (await client.get(f"/v1/alerts?booking_id={bid}", headers=auth(tokens))).json()["alerts"]
    assert [a["suggested_action"] for a in got] == [None, "rebook"]
    assert got[0]["message"] == "Bus 125 is running about 15 min late."
    assert got[1]["message"].startswith("बस 125 सुमारे 35 मिनिटे") and "सकाळी 9:00" in got[1]["message"]
    # Known issue 72: reading changes nothing; the app acknowledges what it kept
    again = (await client.get(f"/v1/alerts?booking_id={bid}", headers=auth(tokens))).json()["alerts"]
    assert [a["id"] for a in again] == [a["id"] for a in got] and all(a["read"] is False for a in again)
    other = await login(client)
    assert (await client.post(f"/v1/alerts/{got[0]['id']}/read", headers=auth(other))).status_code == 404
    r = await client.post(f"/v1/alerts/{got[0]['id']}/read", headers=auth(tokens))
    assert r.status_code == 200 and r.json() == {"id": got[0]["id"], "read": True}
    assert (await client.post(f"/v1/alerts/{got[0]['id']}/read", headers=auth(tokens))).status_code == 200
    left = (await client.get(f"/v1/alerts?booking_id={bid}", headers=auth(tokens))).json()["alerts"]
    assert [a["id"] for a in left] == [got[1]["id"]]
    every = (await client.get(f"/v1/alerts?booking_id={bid}&include_read=true", headers=auth(tokens))).json()
    # (both alerts share created_at inside this test's one transaction: compare by id, not by position)
    assert {a["id"]: a["read"] for a in every["alerts"]} == {got[0]["id"]: True, got[1]["id"]: False}
    assert (await client.post("/v1/alerts/a_000000000000/read", headers=auth(tokens))).status_code == 404
    assert (await client.get(f"/v1/alerts?booking_id={bid}", headers=auth(other))).status_code == 404


async def test_live_events_need_the_service_token(booked: dict[str, Any]) -> None:
    r = await booked["client"].post("/internal/live-events", json={"live_events": []})
    assert r.status_code == 401


async def test_live_events_carry_crowd_feedback(booked: dict[str, Any], session: AsyncSession) -> None:
    fb = {
        "route_id": "PUN:125",
        "stop_id": "PUN:S_2231",
        "time": "2026-11-12T07:52:00+05:30",
        "crowd": "Packed",
        "could_board": False,
    }
    r = await booked["client"].post("/internal/live-events", json={"feedback": fb}, headers=service())
    assert r.status_code == 202 and r.json()["feedback_saved"] is True
    # the row this test wrote: the development database may hold real taps for the same stop
    mine = (
        select(db.CrowdFeedback)
        .where(db.CrowdFeedback.stop_id == "PUN:S_2231")
        .where(db.CrowdFeedback.time == datetime.fromisoformat(fb["time"]))
        .order_by(db.CrowdFeedback.id.desc())
    )
    row = (await session.execute(mine)).scalars().first()
    assert row is not None and row.crowd == "Packed"


async def test_monitoring_sweep_reads_live_trip_delays(
    booked: dict[str, Any],
    session: AsyncSession,
    redis_cache: Cache,  # noqa: F811
) -> None:
    trip = next(leg["trip_id"] for leg in booked["best"]["journey"]["legs"] if leg.get("trip_id"))
    await redis_cache.set_json(live_key(trip), {"delay_min": 22}, 60)
    try:
        result = await monitoring.sweep(session, redis_cache, TRIP_TIME)
        mine = [a for a in result.output.alerts if a.booking_id == booked["booking"]["booking_id"]]
        assert len(mine) == 1 and "25 min" in mine[0].message
        again = await monitoring.sweep(session, redis_cache, TRIP_TIME)
        assert [a for a in again.output.alerts if a.booking_id == booked["booking"]["booking_id"]] == []
    finally:
        await redis_cache.delete(live_key(trip))


async def test_delete_my_data_removes_bookings_and_alerts(
    booked: dict[str, Any], session: AsyncSession, at_trip_time: None
) -> None:
    client, tokens, bid = booked["client"], booked["tokens"], booked["booking"]["booking_id"]
    client.app.dependency_overrides[routes_alerts.push_dep] = lambda: FakePush()  # type: ignore[attr-defined]
    event = {"live_events": [{"type": "delay", "route_id": "PUN:125", "delay_min": 30}]}
    await client.post("/internal/live-events", json=event, headers=service())
    assert (await client.delete("/v1/me", headers=auth(tokens))).status_code in (200, 204)
    for model in (db.Booking, db.Alert):
        left = (await session.execute(select(model).where(model.booking_id == bid))).scalars().all()
        assert left == []
    kept = (
        (
            await session.execute(
                select(db.RouteChoice).where(db.RouteChoice.request_id == booked["request_id"])
            )
        )
        .scalars()
        .all()
    )
    assert len(kept) == 1  # anonymous choices stay
