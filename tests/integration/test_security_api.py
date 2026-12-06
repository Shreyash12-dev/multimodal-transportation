"""Phase 16 security against real Postgres + Redis (marker needs_services): rate limits, parallel code
guesses, refresh rotation and logout, push tokens, the streamed plan and Delete my data end to end.

Most tests use the rolled-back session of test_api_support. The two end-to-end ones use the app's own
database sessions, which commit (that is what they check), and remove every row they leave behind.
"""

from __future__ import annotations

import asyncio
import json
import secrets
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.agents.orchestrator.agent import Orchestrator, OrchestratorDeps
from app.api import routes_chat
from app.api.deps import cache_dep
from app.clients.model_client import ModelClient
from app.core.config import get_settings
from app.core.security import hash_phone
from app.data import db, plans, users
from app.data.cache import Cache, otp_key
from tests.demo_planner import demo_form_request, demo_planner, demo_reference, no_weather
from tests.integration.test_api_plan import plan_api, rid  # noqa: F401
from tests.integration.test_api_support import api, auth, login, make_wav, new_phone, redis_cache  # noqa: F401
from tests.journey_builders import offline_http

pytestmark = [pytest.mark.needs_services, pytest.mark.usefixtures("demo_fares")]


# ---------------------------------------------------------------- rate limits
def fresh_address() -> str:
    return "203.0.113." + str(secrets.randbelow(250)) + f":{secrets.token_hex(4)}"


async def test_login_calls_are_limited_per_address(
    api: httpx.AsyncClient,  # noqa: F811
    redis_cache: Cache,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "OTP_REQUEST_IP_LIMIT_15_MIN", 3)
    address = fresh_address()
    app = api.app  # type: ignore[attr-defined]
    transport = httpx.ASGITransport(app=app, client=(address, 50000))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        codes = [
            (await client.post("/v1/auth/otp/request", json={"phone": new_phone()})).status_code
            for _ in range(4)
        ]
        last = await client.post("/v1/auth/otp/request", json={"phone": new_phone()})
    assert codes == [200, 200, 200, 429] and last.headers["Retry-After"] == "900"
    keys = [k.decode() async for k in redis_cache._client.scan_iter("rate_addr:*")]
    assert keys and all("203.0.113" not in k for k in keys)  # only a hash of the address
    for key in keys:
        await redis_cache.delete(key)


@pytest.mark.parametrize(
    ("setting", "method", "path", "body"),
    [
        ("FEEDBACK_RATE_LIMIT_PER_MIN", "POST", "/v1/feedback",
         {"rating": {"booking_id": "b_00000000", "stars": 5}}),
        ("PLACES_RATE_LIMIT_PER_MIN", "GET", "/v1/places/suggest?q=coep", None),
        ("BOOK_RATE_LIMIT_PER_MIN", "POST", "/v1/book",
         {"request_id": "r_none0001", "journey_id": "j_001", "passengers": 1, "payment_mode": "demo"}),
        ("VOICE_RATE_LIMIT_PER_MIN", "POST", "/v1/voice/upload", None),
    ],
)  # fmt: skip
async def test_user_limits(
    api: httpx.AsyncClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    setting: str,
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> None:
    monkeypatch.setattr(get_settings(), setting, 2)
    tokens = await login(api)
    files = {"file": ("a.wav", make_wav(1), "audio/wav")} if "voice" in path else None
    statuses = []
    for _ in range(4):
        r = await api.request(method, path, json=body, files=files, headers=auth(tokens))
        statuses.append(r.status_code)
    assert 429 not in statuses[:2], statuses
    assert statuses[-1] == 429 and r.json()["error"]["code"] == "rate_limited" and "Retry-After" in r.headers
    other = await login(api)  # per user, not for everyone
    r = await api.request(method, path, json=body, files=files, headers=auth(other))
    assert r.status_code != 429


async def test_parallel_code_guesses_get_no_extra_tries(
    api: httpx.AsyncClient,  # noqa: F811
) -> None:
    phone = new_phone()
    await api.post("/v1/auth/otp/request", json={"phone": phone})
    guesses = [f"{n:06d}" for n in range(100000, 100030)]
    answers = await asyncio.gather(
        *(api.post("/v1/auth/otp/verify", json={"phone": phone, "otp": g}) for g in guesses)
    )
    assert sorted({a.status_code for a in answers}) in ([401, 429], [429])
    assert sum(a.status_code == 401 for a in answers) <= get_settings().OTP_MAX_ATTEMPTS
    # the right code is refused too: the limit is used up and the code is gone
    r = await api.post("/v1/auth/otp/verify", json={"phone": phone, "otp": get_settings().DEMO_OTP})
    assert r.status_code in (401, 429)


# ---------------------------------------------------------------- tokens
async def test_logout_revokes_the_refresh_token(api: httpx.AsyncClient) -> None:  # noqa: F811
    first, second = await login(api), await login(api)
    body = {"refresh_token": first["refresh_token"]}
    r = await api.post("/v1/auth/logout", json=body)
    assert r.status_code == 200 and r.json() == {"logged_out": True}
    assert (await api.post("/v1/auth/logout", json=body)).status_code == 200  # again: same answer
    junk = await api.post("/v1/auth/logout", json={"refresh_token": "x" * 40})
    assert junk.status_code == 200 and junk.json() == {"logged_out": True}
    r = await api.post("/v1/auth/refresh", json=body)
    assert r.status_code == 401
    r = await api.post("/v1/auth/refresh", json={"refresh_token": second["refresh_token"]})
    assert r.status_code == 200  # another account is not touched


async def test_a_refresh_token_can_be_revoked_only_once(
    api: httpx.AsyncClient,  # noqa: F811
    session: AsyncSession,
) -> None:
    tokens = await login(api)
    jti = (
        await session.execute(select(db.RefreshToken.jti).where(db.RefreshToken.user_id == tokens["user_id"]))
    ).scalar_one()
    assert await users.revoke_refresh_token(session, tokens["user_id"], jti) is True
    assert await users.revoke_refresh_token(session, tokens["user_id"], jti) is False


async def test_a_phone_receives_pushes_for_one_account_only(
    api: httpx.AsyncClient,  # noqa: F811
    session: AsyncSession,
) -> None:
    first, second = await login(api), await login(api)
    token = {"fcm_token": f"fcm-{secrets.token_hex(12)}", "platform": "android"}
    for tokens in (first, second, second):
        assert (await api.post("/v1/me/device-token", json=token, headers=auth(tokens))).status_code == 200
    owners = (
        await session.execute(
            select(db.DeviceToken.user_id).where(db.DeviceToken.fcm_token == token["fcm_token"])
        )
    ).scalars()
    assert list(owners) == [second["user_id"]]


# ---------------------------------------------------------------- /v1/plan/stream
def events(body: str) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for block in body.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        out.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return out


async def finished(request_id: str) -> None:
    await plans.wait_saved(request_id, timeout_s=3.0)
    await asyncio.gather(*list(routes_chat._running))


async def test_stream_sends_ranked_then_explanation_then_done_and_saves(
    plan_api: Any,  # noqa: F811
    session: AsyncSession,
) -> None:
    client, _ = plan_api
    tokens = await login(client)
    body = demo_form_request(rid())
    r = await client.post("/v1/plan/stream", json=body, headers=auth(tokens))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    got = events(r.text)
    assert [name for name, _ in got] == ["ranked", "explanation", "done"]
    ranked, explanation, done = (data for _, data in got)
    assert ranked["status"] == "ok" and ranked["explanation_text"] == ""
    assert (
        ranked["recommendations"] == done["recommendations"]
        and "from" in done["recommendations"][0]["journey"]["legs"][0]
    )
    assert explanation == {
        "request_id": body["request_id"],
        "explanation_text": done["explanation_text"],
        "audio_url": None,
    }
    await finished(body["request_id"])
    row = (
        await session.execute(select(db.PlanRequest).where(db.PlanRequest.request_id == body["request_id"]))
    ).scalar_one()
    assert row.status == "ok" and row.user_id == tokens["user_id"]

    # the same request_id again: the stored answer, in the same events; /v1/plan agrees
    again = events((await client.post("/v1/plan/stream", json=body, headers=auth(tokens))).text)
    assert [name for name, _ in again] == ["ranked", "explanation", "done"]
    plain = (await client.post("/v1/plan", json=body, headers=auth(tokens))).json()
    for answer in (plain, again[-1][1], done):
        answer.pop("latency_ms")
    assert plain == again[-1][1] == done

    other = await login(client)
    r = await client.post("/v1/plan/stream", json=body, headers=auth(other))
    assert r.status_code == 409 and r.json()["error"]["code"] == "conflict"  # JSON, before any event


async def test_stream_clarification_error_and_login(plan_api: Any) -> None:  # noqa: F811
    client, orch = plan_api
    assert (await client.post("/v1/plan/stream", json=demo_form_request(rid()))).status_code == 401
    tokens = await login(client)
    text_body = {
        "request_id": rid(),
        "input_type": "text",
        "text": "somewhere nice",
        "language_hint": "en",
        "now": "2026-11-12T07:40:00+05:30",
    }
    got = events((await client.post("/v1/plan/stream", json=text_body, headers=auth(tokens))).text)
    assert [name for name, _ in got] == ["done"] and got[0][1]["status"] == "clarify"
    await finished(text_body["request_id"])

    async def broken(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("planner broke at 18.591312")
        yield  # pragma: no cover

    orch.stream = broken
    body = demo_form_request(rid())
    got = events((await client.post("/v1/plan/stream", json=body, headers=auth(tokens))).text)
    assert [name for name, _ in got] == ["error"] and got[0][1]["error"]["code"] == "internal_error"
    assert "18.5" not in json.dumps(got)
    await finished(body["request_id"])


# ---------------------------------------------------------------- end to end, with the app's own sessions
@pytest.fixture
async def committed(
    engine: AsyncEngine,
    redis_cache: Cache,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[tuple[httpx.AsyncClient, str]]:
    """(client, phone): the app as it runs, committing to the database. Cleans up afterwards."""
    from app.main import create_app

    s = get_settings()
    monkeypatch.setattr(s, "DEMO_MODE", True)
    monkeypatch.setattr(s, "MEDIA_DIR", str(tmp_path / "media"))
    monkeypatch.setattr(s, "GEOCODER_ENABLED", False)
    await db.dispose_engine()  # the app's engine must belong to this test's event loop
    models = ModelClient(call_logger=None, http=offline_http())
    orch = Orchestrator(
        OrchestratorDeps(
            route_planner=demo_planner,
            models=models,
            reference=demo_reference(),
            cache=redis_cache,
            weather=no_weather,
            next_bus_otp=False,
        )
    )
    app = create_app()
    app.dependency_overrides[cache_dep] = lambda: redis_cache
    app.dependency_overrides[routes_chat.orchestrator_dep] = lambda: orch
    phone = new_phone()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        try:
            yield c, phone
        finally:
            async with engine.begin() as conn:
                await conn.execute(text("DELETE FROM users WHERE phone_hash = :h"), {"h": hash_phone(phone)})
            await redis_cache.delete(otp_key(hash_phone(phone)))


async def test_a_new_account_works_at_once(committed: tuple[httpx.AsyncClient, str]) -> None:
    """The user row and the refresh token are committed before the answer (they were not always)."""
    client, phone = committed
    for _ in range(5):
        tokens = await login(client, phone)
        r = await client.get("/v1/me/preferences", headers=auth(tokens))
        assert r.status_code == 200, r.text
        r = await client.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
        assert r.status_code == 200, r.text
        await client.delete("/v1/me", headers=auth(r.json()))
        from app.data.cache import otp_send_key

        cache = client._transport.app.dependency_overrides[cache_dep]()  # type: ignore[attr-defined]
        await cache.delete(otp_send_key(hash_phone(phone)))


async def test_new_users_first_requests_never_answer_401(
    committed: tuple[httpx.AsyncClient, str],
    engine: AsyncEngine,
) -> None:
    """Known issue 78: sign-ups at the same moment, each firing its first calls (a plan among them) the
    instant the tokens arrive, in parallel. None of them may answer 401."""
    client, _ = committed
    phones = [new_phone() for _ in range(8)]

    async def sign_up_and_use(phone: str) -> list[int]:
        tokens = await login(client, phone)
        headers = auth(tokens)
        calls = await asyncio.gather(
            client.post("/v1/plan", json=demo_form_request(rid()), headers=headers),
            client.get("/v1/me/preferences", headers=headers),
            client.get("/v1/bookings", headers=headers),
            client.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}),
        )
        return [c.status_code for c in calls]

    try:
        results = await asyncio.gather(*(sign_up_and_use(p) for p in phones))
    finally:
        async with engine.begin() as conn:
            for phone in phones:
                await conn.execute(text("DELETE FROM users WHERE phone_hash = :h"), {"h": hash_phone(phone)})
    assert all(401 not in codes for codes in results), results
    assert all(codes == [200, 200, 200, 200] for codes in results), results


async def test_delete_my_data_end_to_end(
    committed: tuple[httpx.AsyncClient, str],
    engine: AsyncEngine,
    redis_cache: Cache,  # noqa: F811
    tmp_path: Path,
) -> None:
    client, phone = committed
    tokens = await login(client, phone)
    user = tokens["user_id"]
    head = auth(tokens)
    coep = {"name": "COEP", "lat": 18.5293, "lon": 73.8568}
    prefs = {
        "weights": {"time": 0.2, "cost": 0.2, "safety": 0.2, "crowd": 0.2, "walk": 0.1, "on_time": 0.1},
        "max_walk_m": 700,
        "language": "mr",
        "saved_places": {"college": coep},
    }
    assert (await client.put("/v1/me/preferences", json=prefs, headers=head)).status_code == 200
    assert (
        await client.post(
            "/v1/me/device-token", json={"fcm_token": f"fcm-{secrets.token_hex(9)}"}, headers=head
        )
    ).status_code == 200
    upload = await client.post(
        "/v1/voice/upload", files={"file": ("a.wav", make_wav(1), "audio/wav")}, headers=head
    )
    assert upload.status_code == 200 and list((tmp_path / "media" / "voice" / user).iterdir())
    trip = demo_form_request(rid())
    assert (await client.post("/v1/plan", json=trip, headers=head)).json()["status"] == "ok"
    best = (await client.post("/v1/plan", json=trip, headers=head)).json()["recommendations"][0]
    booked = await client.post(
        "/v1/book",
        json={
            "request_id": trip["request_id"],
            "journey_id": best["journey"]["journey_id"],
            "passengers": 1,
            "payment_mode": "demo",
        },
        headers=head,
    )
    assert booked.status_code == 200, booked.text
    booking = booked.json()["booking_id"]
    stop = f"PUN:T_{secrets.token_hex(4)}"
    crowd = {
        "route_id": "PUN:125",
        "stop_id": stop,
        "time": "2026-11-12T07:50:00+05:30",
        "crowd": "Packed",
        "could_board": False,
    }
    r = await client.post(
        "/v1/feedback",
        json={"feedback": crowd, "rating": {"booking_id": booking, "stars": 4}},
        headers=head,
    )
    assert r.status_code == 200, r.text
    await client.post(
        "/internal/live-events",
        json={"live_events": [{"type": "delay", "route_id": "PUN:125", "delay_min": 30}]},
        headers={"X-Service-Token": get_settings().SERVICE_TOKEN},
    )
    assert await redis_cache.get_journeys(trip["request_id"])

    async def counts() -> dict[str, int]:
        """Rows of this user in every table that has a user_id, plus the tables that hang off those."""
        async with engine.connect() as conn:
            tables = (
                await conn.execute(
                    text(
                        "SELECT table_name FROM information_schema.columns "
                        "WHERE table_schema = 'public' AND column_name = 'user_id'"
                    )
                )
            ).scalars()
            found = {}
            for table in sorted(tables):
                sql = f'SELECT count(*) FROM "{table}" WHERE user_id = :u'
                found[table] = (await conn.execute(text(sql), {"u": user})).scalar_one()
            found["users"] = (
                await conn.execute(text("SELECT count(*) FROM users WHERE id = :u"), {"u": user})
            ).scalar_one()
            for table, column, value in (
                ("plan_results", "request_id", trip["request_id"]),
                ("trip_ratings", "booking_id", booking),
                ("alerts", "booking_id", booking),
            ):
                sql = f"SELECT count(*) FROM {table} WHERE {column} = :v"
                found[table] = (await conn.execute(text(sql), {"v": value})).scalar_one()
            return found

    before = await counts()
    for table in (
        "users", "user_preferences", "saved_places", "device_tokens", "refresh_tokens",
        "plan_requests", "plan_results", "bookings", "trip_ratings",
    ):  # fmt: skip
        assert before[table] >= 1, (table, before)

    r = await client.delete("/v1/me", headers=head)
    assert r.status_code == 200 and r.json() == {"deleted": True}
    after = await counts()
    assert set(after) == set(before) and all(n == 0 for n in after.values()), after
    assert await redis_cache.get_journeys(trip["request_id"]) is None
    assert await redis_cache.get_partial(trip["request_id"]) is None
    assert not (tmp_path / "media" / "voice" / user).exists()
    assert (await client.get("/v1/me/preferences", headers=head)).status_code == 401
    again = await client.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert again.status_code == 401

    # the anonymous rows stay, without any link to the person; this test removes its own
    async with engine.begin() as conn:
        kept = (
            await conn.execute(text("SELECT count(*) FROM crowd_feedback WHERE stop_id = :s"), {"s": stop})
        ).scalar_one()
        assert kept == 1
        await conn.execute(text("DELETE FROM crowd_feedback WHERE stop_id = :s"), {"s": stop})
        removed = await conn.execute(
            text("DELETE FROM route_choices WHERE request_id = :r"), {"r": trip["request_id"]}
        )
        assert removed.rowcount == 1


async def test_model_status_reports_rates_and_latency(
    api: httpx.AsyncClient,  # noqa: F811
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for i, (stub, error) in enumerate([(False, None), (True, "TimeoutError"), (True, None), (False, None)]):
        session.add(
            db.ModelCallLog(
                request_id="r_status",
                model="rank",
                model_version="rank-test",
                used_stub=stub,
                latency_ms=10 * (i + 1),
                error=error,
            )
        )
    await session.flush()
    r = await api.get("/v1/models/status", params={"window_min": 1})
    recent = r.json()["models"]["rank"]["recent"]
    assert recent["calls"] >= 4 and 0 < recent["stub_rate"] <= 1 and 0 < recent["error_rate"] <= 1
    assert recent["p50_latency_ms"] <= recent["p95_latency_ms"] and recent["avg_latency_ms"] > 0
    monkeypatch.setattr(get_settings(), "APP_ENV", "prod")
    assert (await api.get("/v1/models/status")).json()["model_base_url"] is None
    health = (await api.get("/health")).json()
    assert all("error" not in check for check in health["checks"].values())
