"""Booking ticket rules, delay-alert rules, the FCM push client and GTFS-Realtime parsing (no database)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from google.transit import gtfs_realtime_pb2
from jose import jwt

from app.agents.booking import ticket
from app.agents.monitoring import alerts
from app.clients import gtfs_rt
from app.clients.push_client import PushClient
from app.core.config import get_settings
from app.data.bookings import ActiveBooking
from app.utils.time import IST
from tests.journey_builders import bus_journey

T0 = datetime(2026, 11, 12, 8, 0, tzinfo=IST)  # bus_journey: walk 08:00, bus 08:10-08:48, walk to 08:50


# ---------------------------------------------------------------- ticket
def test_ticket_ids_and_validity() -> None:
    bid = ticket.new_booking_id()
    assert bid.startswith("b_") and len(bid) == 10 and bid != ticket.new_booking_id()
    assert ticket.qr_payload("b_5531", "j_001") == "TKT|b_5531|j_001"
    j = bus_journey()
    start, end = j.legs[0].depart, j.legs[-1].arrive
    valid_from, valid_to = ticket.validity(j)
    assert valid_from == start - timedelta(minutes=10) and valid_from.second == 0
    assert timedelta(0) <= valid_to - (end + timedelta(minutes=60)) < timedelta(minutes=1)  # margin 30 + 30
    assert valid_to.second == 0 and valid_to.microsecond == 0
    _, late = ticket.validity(j, time_min_p90=(end - start).total_seconds() / 60 + 45)
    assert timedelta(0) <= late - (end + timedelta(minutes=75)) < timedelta(minutes=1)  # 45 min late tail


def test_ticket_phase() -> None:
    a, b = T0, T0 + timedelta(hours=1)
    assert ticket.phase(a, b, a - timedelta(minutes=1)) == "upcoming"
    assert ticket.phase(a, b, a + timedelta(minutes=5)) == "active"
    assert ticket.phase(a, b, b + timedelta(seconds=1)) == "past"


# ---------------------------------------------------------------- alert rules
def booking(arrive_by: datetime | None = None, language: str | None = "en") -> ActiveBooking:
    j = bus_journey()
    return ActiveBooking(
        booking_id="b_1",
        user_id="u_1",
        language=language,
        journey=j.model_dump(mode="json"),
        route_ids=["PUN:125"],
        trip_ids=["PUN:125_0810_01"],
        arrive_by=arrive_by,
        valid_from=T0 - timedelta(minutes=10),
        valid_to=T0 + timedelta(hours=2),
    )


def test_small_delays_do_not_alert() -> None:
    assert alerts.alert_for(booking(), "PUN:125", 4, T0) is None


def test_delay_without_deadline_informs_only() -> None:
    d = alerts.alert_for(booking(), "PUN:125", 12, T0)
    assert d is not None and d.suggested_action is None and d.type == "delay"
    assert d.message == "Bus 125 is running about 15 min late."  # rounded up to 5 min


def test_delay_threatening_the_deadline_suggests_rebook() -> None:
    deadline = T0 + timedelta(minutes=60)  # scheduled arrival 08:50, +12 -> 09:02 > 09:00
    d = alerts.alert_for(booking(arrive_by=deadline), "PUN:125", 12, T0)
    assert d is not None and d.suggested_action == "rebook"
    assert "9:00 AM" in d.message and "Find another route?" in d.message
    ok = alerts.alert_for(booking(arrive_by=T0 + timedelta(minutes=75)), "PUN:125", 12, T0)
    assert ok is not None and ok.suggested_action is None  # 09:02 is before 09:15


@pytest.mark.parametrize(("lang", "start"), [("hi", "बस 125 लगभग 15 मिनट"), ("mr", "बस 125 सुमारे 15 मिनिटे")])
def test_alert_in_the_users_language(lang: str, start: str) -> None:
    d = alerts.alert_for(booking(arrive_by=T0 + timedelta(minutes=60), language=lang), "PUN:125", 12, T0)
    assert d is not None and d.message.startswith(start) and d.language == lang
    assert d.title in ("यात्रा अपडेट", "प्रवास अपडेट")


def test_no_alert_after_the_leg_is_done() -> None:
    assert alerts.alert_for(booking(), "PUN:125", 10, T0 + timedelta(hours=1, minutes=5)) is None


def test_push_data_has_no_personal_fields() -> None:
    d = alerts.alert_for(booking(arrive_by=T0), "PUN:125", 12, T0)
    assert d is not None
    assert alerts.push_data(d, "a_1") == {
        "type": "delay",
        "booking_id": "b_1",
        "alert_id": "a_1",
        "suggested_action": "rebook",
    }


# ---------------------------------------------------------------- FCM HTTP v1
@pytest.fixture
def service_account(tmp_path: Path) -> tuple[Path, Any]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    path = tmp_path / "sa.json"
    path.write_text(
        json.dumps(
            {
                "type": "service_account",
                "project_id": "travel-demo",
                "private_key": pem,
                "client_email": "push@travel-demo.iam.gserviceaccount.com",
                "token_uri": "https://oauth2.test/token",
            }
        ),
        encoding="utf-8",
    )
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return path, public


async def test_push_not_configured_is_a_no_op() -> None:
    client = PushClient(settings=get_settings().model_copy(update={"FCM_SERVICE_ACCOUNT_FILE": ""}))
    result = await client.send(["tok"], "Trip update", "Bus 125 is late")
    assert not result.configured and result.sent == 0


async def test_push_sends_with_a_signed_service_account_token(service_account: tuple[Path, Any]) -> None:
    path, public = service_account
    seen: list[httpx.Request] = []

    def google(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "oauth2.test":
            return httpx.Response(200, json={"access_token": "ya29.test", "expires_in": 3600})
        token = json.loads(request.content)["message"]["token"]
        if token == "gone":
            return httpx.Response(
                404, json={"error": {"status": "NOT_FOUND", "details": [{"errorCode": "UNREGISTERED"}]}}
            )
        return httpx.Response(200, json={"name": "projects/travel-demo/messages/1"})

    client = PushClient(
        settings=get_settings().model_copy(
            update={"FCM_SERVICE_ACCOUNT_FILE": str(path), "FCM_PROJECT_ID": ""}
        ),
        http=httpx.AsyncClient(transport=httpx.MockTransport(google)),
        clock=lambda: 1_800_000_000,
    )
    result = await client.send(
        ["tok-1", "gone"], "Trip update", "Bus 125 is late", {"booking_id": "b_1", "n": 5}
    )
    assert result.configured and result.sent == 1 and result.invalid_tokens == ["gone"]
    grant = dict(x.split("=", 1) for x in seen[0].content.decode().split("&"))
    claims = jwt.decode(
        grant["assertion"], public, algorithms=["RS256"], audience="https://oauth2.test/token"
    )
    assert claims["iss"] == "push@travel-demo.iam.gserviceaccount.com"
    assert claims["scope"] == "https://www.googleapis.com/auth/firebase.messaging"
    send = seen[1]
    assert str(send.url) == "https://fcm.googleapis.com/v1/projects/travel-demo/messages:send"
    assert send.headers["authorization"] == "Bearer ya29.test"
    msg = json.loads(send.content)["message"]
    assert msg["notification"] == {"title": "Trip update", "body": "Bus 125 is late"}
    assert msg["data"] == {"booking_id": "b_1", "n": "5"}  # FCM data values are strings
    await client.send(["tok-2"], "t", "b")
    assert sum(1 for r in seen if r.url.host == "oauth2.test") == 1  # access token cached


async def test_push_auth_failure_sends_nothing(service_account: tuple[Path, Any]) -> None:
    path, _ = service_account
    client = PushClient(
        settings=get_settings().model_copy(update={"FCM_SERVICE_ACCOUNT_FILE": str(path)}),
        http=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(401))),
    )
    result = await client.send(["a", "b"], "t", "b")
    assert result.configured and result.sent == 0 and result.failed == 2


# ---------------------------------------------------------------- GTFS-Realtime
def vehicle_feed() -> bytes:
    msg = gtfs_realtime_pb2.FeedMessage()
    msg.header.gtfs_realtime_version = "2.0"
    msg.header.timestamp = int(datetime(2026, 11, 12, 8, 0, tzinfo=IST).timestamp())
    e = msg.entity.add()
    e.id = "v1"
    e.vehicle.vehicle.id = "MH12-1234"
    e.vehicle.trip.route_id = "125"
    e.vehicle.trip.trip_id = "125_0810_01"
    e.vehicle.position.latitude = 18.5930001
    e.vehicle.position.longitude = 73.7420002
    e2 = msg.entity.add()
    e2.id = "v2"
    e2.vehicle.vehicle.id = "no-position"
    return msg.SerializeToString()


def trip_feed() -> bytes:
    msg = gtfs_realtime_pb2.FeedMessage()
    msg.header.gtfs_realtime_version = "2.0"
    e = msg.entity.add()
    e.id = "t1"
    e.trip_update.trip.trip_id = "125_0810_01"
    e.trip_update.trip.route_id = "125"
    stu = e.trip_update.stop_time_update.add()
    stu.stop_sequence = 3
    stu.arrival.delay = 720
    e2 = msg.entity.add()
    e2.id = "t2"
    e2.trip_update.trip.trip_id = "125_0825_01"
    e2.trip_update.delay = 120
    return msg.SerializeToString()


def test_gtfs_rt_parsing_prefixes_ids() -> None:
    rows = gtfs_rt.parse_vehicle_positions(vehicle_feed(), "PUN")
    assert len(rows) == 1
    r = rows[0]
    assert (r.vehicle_id, r.route_id, r.trip_id) == ("MH12-1234", "PUN:125", "PUN:125_0810_01")
    assert r.timestamp == datetime(2026, 11, 12, 8, 0, tzinfo=IST) and r.lat == 18.593
    delays = gtfs_rt.parse_trip_updates(trip_feed(), "PUN")
    assert [(d.trip_id, d.delay_min) for d in delays] == [("PUN:125_0810_01", 12.0), ("PUN:125_0825_01", 2.0)]


def test_gtfs_rt_config() -> None:
    feeds = gtfs_rt.parse_config('[{"operator": "PMPML", "city": "pune", "trip_updates_url": "https://x"}]')
    assert feeds[0].prefix == "PUN" and feeds[0].vehicle_positions_url is None
    assert gtfs_rt.parse_config("") == [] and gtfs_rt.parse_config("{not json") == []
    assert gtfs_rt.parse_config('[{"operator": "X", "city": "delhi"}]') == []


# ---------------------------------------------------------------- plan persistence race
async def test_booking_waits_for_a_plan_still_being_saved() -> None:
    import asyncio

    from app.data import plans

    plans.mark_pending("r_race1")
    waiter = asyncio.create_task(plans.wait_saved("r_race1", timeout_s=1))
    await asyncio.sleep(0.01)
    plans.mark_saved("r_race1")
    assert await waiter is True
    assert await plans.wait_saved("r_never") is False  # nothing in flight: no waiting
    plans.mark_pending("r_slow")
    assert await plans.wait_saved("r_slow", timeout_s=0.05) is False
    plans.mark_saved("r_slow")


# ---------------------------------------------------------------- passengers (Known issue 70)
def test_passengers_multiply_per_person_fares_only() -> None:
    from app.agents.booking.agent import total_cost, vehicles
    from app.schemas.journey import MileSegment
    from tests.journey_builders import cab_journey

    bus = bus_journey()
    assert (
        total_cost({"total_cost_inr": 35, "fare_per_person_inr": 35, "fare_per_vehicle_inr": 0}, bus, 3)
        == 105
    )
    # metro (Rs 30 a person) + an auto last mile (Rs 90 for the auto)
    metro_auto = bus.model_copy(
        update={"last_mile": MileSegment(mode="auto", distance_m=2500, duration_min=9, cost_inr=90)}
    )
    m = {"total_cost_inr": 120, "fare_per_person_inr": 30, "fare_per_vehicle_inr": 90}
    assert total_cost(m, metro_auto, 1) == 120
    assert total_cost(m, metro_auto, 3) == 30 * 3 + 90  # three share one auto
    assert vehicles(metro_auto, 4) == 2 and total_cost(m, metro_auto, 4) == 30 * 4 + 90 * 2  # an auto seats 3
    cab = cab_journey()
    c = {"total_cost_inr": 240, "fare_per_person_inr": 0, "fare_per_vehicle_inr": 240}
    assert vehicles(cab, 4) == 1 and total_cost(c, cab, 4) == 240  # one cab for four
    auto = cab_journey(mode="auto")
    assert total_cost({**c, "total_cost_inr": 150, "fare_per_vehicle_inr": 150}, auto, 2) == 150


def test_plans_saved_before_the_split() -> None:
    from app.agents.booking.agent import total_cost
    from tests.journey_builders import cab_journey

    assert total_cost({"total_cost_inr": 35}, bus_journey(), 2) == 70  # no auto / cab: all per person
    assert total_cost({"total_cost_inr": 200}, cab_journey(), 2) == 400  # cannot split: the old rule


def test_scoring_splits_the_fare() -> None:
    from app.agents.scoring.aggregate import LegScore, cost, cost_split

    legs = [
        LegScore("walk", 5, 6, 400),
        LegScore("metro", 20, 22, fare_inr=30),
        LegScore("auto", 9, 12, fare_inr=90, fare_is_estimate=True),
    ]
    assert cost(legs) == (120, True) and cost_split(legs) == (30, 90)
