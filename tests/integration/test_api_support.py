"""Phase 6 support API against real Postgres + Redis (marker needs_services).

The app runs in-process through httpx.ASGITransport on the test's event loop. get_session is overridden with
the rolled-back test session (tests leave no rows behind) and the cache with a Redis client on this loop.
Run in the api container: .\\tasks.ps1 test-services
"""

from __future__ import annotations

import io
import secrets
import struct
import wave
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from geoalchemy2.elements import WKTElement
from sqlalchemy import func, insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cache_dep, plan_rate_limit
from app.core.config import get_settings
from app.core.security import create_token, hash_phone
from app.data import cache as cache_mod
from app.data import db
from app.data.cache import Cache
from app.schemas.common import DEFAULT_WEIGHTS
from tests.conftest import load_fixture

pytestmark = pytest.mark.needs_services

COEP = (18.5293, 73.8568)


# ---------------------------------------------------------------- fixtures
@pytest.fixture
async def redis_cache() -> AsyncIterator[Cache]:
    c = Cache(url=get_settings().REDIS_URL)
    if not await c.ping():
        await c.aclose()
        pytest.skip("Redis not reachable at REDIS_URL")
    yield c
    await c.aclose()


@pytest.fixture
async def api(
    session: AsyncSession, redis_cache: Cache, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[httpx.AsyncClient]:
    from app.main import create_app

    s = get_settings()
    monkeypatch.setattr(s, "DEMO_MODE", True)
    monkeypatch.setattr(s, "MEDIA_DIR", str(tmp_path / "media"))
    monkeypatch.setattr(s, "GEOCODER_ENABLED", False)
    app = create_app()

    async def _session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[db.get_session] = _session
    app.dependency_overrides[cache_dep] = lambda: redis_cache
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        c.app = app  # type: ignore[attr-defined]
        yield c


def new_phone() -> str:
    return "9" + "".join(secrets.choice("0123456789") for _ in range(9))


async def login(api: httpx.AsyncClient, phone: str | None = None) -> dict[str, Any]:
    phone = phone or new_phone()
    r = await api.post("/v1/auth/otp/request", json={"phone": phone})
    assert r.status_code == 200, r.text
    r = await api.post("/v1/auth/otp/verify", json={"phone": phone, "otp": get_settings().DEMO_OTP})
    assert r.status_code == 200, r.text
    return {**r.json(), "phone": phone}


def auth(tokens: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def make_wav(seconds: float, rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))
    return buf.getvalue()


def make_m4a(seconds: float) -> bytes:
    def box(t: bytes, body: bytes) -> bytes:
        return struct.pack(">I4s", 8 + len(body), t) + body

    mvhd = bytes(4) + struct.pack(">IIII", 0, 0, 1000, int(seconds * 1000)) + bytes(80)
    return (
        box(b"ftyp", b"M4A \x00\x00\x02\x00M4A isom")
        + box(b"moov", box(b"mvhd", mvhd))
        + box(b"mdat", bytes(32))
    )


async def count(session: AsyncSession, sql: str, **params: Any) -> int:
    return int((await session.execute(text(sql), params)).scalar_one())


async def add_booking(session: AsyncSession, user_id: str) -> str:
    bid = f"b_{secrets.token_hex(4)}"
    now = datetime.now(UTC)
    await session.execute(
        insert(db.Booking).values(
            booking_id=bid,
            user_id=user_id,
            request_id="r_test0001",
            journey_id="j_001",
            passengers=1,
            status="confirmed",
            total_cost_inr=35.0,
            qr_payload=f"TKT|{bid}|j_001",
            valid_from=now,
            valid_to=now + timedelta(hours=2),
        )
    )
    return bid


async def add_place(session: AsyncSession, **values: Any) -> None:
    lat, lon = values.pop("lat"), values.pop("lon")
    await session.execute(
        insert(db.Gazetteer).values(city="pune", geom=WKTElement(f"POINT({lon} {lat})", srid=4326), **values)
    )


# ---------------------------------------------------------------- auth
async def test_otp_login_demo(api: httpx.AsyncClient, session: AsyncSession) -> None:
    phone = new_phone()
    r = await api.post("/v1/auth/otp/request", json={"phone": phone})
    assert r.status_code == 200
    assert r.json() == {"sent": True, "expires_in_s": 300, "demo": True}

    wrong = await api.post("/v1/auth/otp/verify", json={"phone": phone, "otp": "000000"})
    assert wrong.status_code == 401 and wrong.json()["error"]["code"] == "unauthorized"

    r = await api.post("/v1/auth/otp/verify", json={"phone": phone, "otp": "123456", "language": "mr"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["token_type"] == "bearer" and body["expires_in_s"] == 900
    assert body["is_new_user"] is True and body["demo"] is True and body["user_id"].startswith("u_")

    # only the keyed hash is stored; the account starts with default preferences
    row = (await session.execute(select(db.User).where(db.User.id == body["user_id"]))).scalar_one()
    assert row.phone_hash == hash_phone(phone) and phone not in row.phone_hash and row.language == "mr"
    prefs = await api.get("/v1/me/preferences", headers=auth(body))
    assert prefs.status_code == 200 and prefs.json()["weights"] == pytest.approx(DEFAULT_WEIGHTS)

    # the code is single use; logging in again finds the same user
    reuse = await api.post("/v1/auth/otp/verify", json={"phone": phone, "otp": "123456"})
    assert reuse.status_code == 401
    again = await login(api, f"+91 {phone[:5]} {phone[5:]}")
    assert again["user_id"] == body["user_id"] and again["is_new_user"] is False


async def test_otp_wrong_code_limit(api: httpx.AsyncClient) -> None:
    phone = new_phone()
    await api.post("/v1/auth/otp/request", json={"phone": phone})
    codes = [
        (await api.post("/v1/auth/otp/verify", json={"phone": phone, "otp": "999999"})).status_code
        for _ in range(5)
    ]
    assert codes == [401, 401, 401, 401, 429]
    # the OTP is gone: even the right code fails until a new one is requested
    r = await api.post("/v1/auth/otp/verify", json={"phone": phone, "otp": "123456"})
    assert r.status_code == 401


async def test_otp_request_validation(api: httpx.AsyncClient) -> None:
    r = await api.post("/v1/auth/otp/request", json={"phone": "12345abcde"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


async def test_refresh_rotates_and_detects_reuse(api: httpx.AsyncClient) -> None:
    tokens = await login(api)
    r = await api.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200, r.text
    new = r.json()
    assert new["user_id"] == tokens["user_id"] and new["refresh_token"] != tokens["refresh_token"]
    assert (await api.get("/v1/me/preferences", headers=auth(new))).status_code == 200

    # the old refresh token is spent; presenting it again revokes the whole set
    reused = await api.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reused.status_code == 401
    after = await api.post("/v1/auth/refresh", json={"refresh_token": new["refresh_token"]})
    assert after.status_code == 401
    # an access token is not a refresh token
    wrong = await api.post("/v1/auth/refresh", json={"refresh_token": new["access_token"]})
    assert wrong.status_code == 401


async def test_401_cases(api: httpx.AsyncClient) -> None:
    r = await api.get("/v1/me/preferences", headers={"X-Request-ID": "r_auth0001"})
    assert r.status_code == 401
    assert r.json() == {
        "error": {"code": "unauthorized", "message": "Missing bearer token"},
        "request_id": "r_auth0001",
    }
    assert r.headers["WWW-Authenticate"] == "Bearer"

    tokens = await login(api)
    expired, _ = create_token(tokens["user_id"], "access", now=datetime.now(UTC) - timedelta(minutes=16))
    refresh_as_access = {"Authorization": f"Bearer {tokens['refresh_token']}"}
    ghost, _ = create_token("u_doesnotexist", "access")
    for headers in (
        {"Authorization": "Bearer not.a.jwt"},
        {"Authorization": f"Bearer {expired}"},
        refresh_as_access,
        {"Authorization": f"Bearer {ghost}"},
    ):
        resp = await api.get("/v1/me/preferences", headers=headers)
        assert resp.status_code == 401, headers
        assert resp.json()["error"]["code"] == "unauthorized"
    assert (await api.get("/v1/me/preferences", headers={"Authorization": f"Bearer {expired}"})).json()[
        "error"
    ]["message"] == "Token expired"


async def test_rate_limit_429(
    api: httpx.AsyncClient, redis_cache: Cache, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import Depends

    app = api.app  # type: ignore[attr-defined]

    @app.post("/_test/plan", dependencies=[Depends(plan_rate_limit)])
    async def fake_plan() -> dict[str, bool]:
        return {"ok": True}

    minute = 29_000_000 + secrets.randbelow(1000)
    monkeypatch.setattr(cache_mod, "current_minute", lambda now=None: minute)
    tokens = await login(api)
    try:
        codes = [(await api.post("/_test/plan", headers=auth(tokens))).status_code for _ in range(31)]
        assert codes[:30] == [200] * 30
        assert codes[30] == 429
        r = await api.post("/_test/plan", headers=auth(tokens))
        assert r.json()["error"]["code"] == "rate_limited" and int(r.headers["Retry-After"]) >= 1
        # another user has their own budget
        other = await login(api)
        assert (await api.post("/_test/plan", headers=auth(other))).status_code == 200
    finally:
        await redis_cache.delete(cache_mod.rate_key(tokens["user_id"], minute))


async def test_service_token(api: httpx.AsyncClient) -> None:
    body = load_fixture("live_events.json")
    assert (await api.post("/internal/live-events", json=body)).status_code == 401
    bad = await api.post("/internal/live-events", json=body, headers={"X-Service-Token": "nope"})
    assert bad.status_code == 403
    ok = await api.post(
        "/internal/live-events", json=body, headers={"X-Service-Token": get_settings().SERVICE_TOKEN}
    )
    assert ok.status_code == 202  # handled by the monitoring agent since Phase 10 (no such booking: no alert)
    assert ok.json() == {"accepted": 1, "handled": True, "alerts": 0, "feedback_saved": False}


# ---------------------------------------------------------------- config and preferences
async def test_config(api: httpx.AsyncClient) -> None:
    r = await api.get("/v1/config")
    assert r.status_code == 200
    cfg = r.json()
    assert cfg["show_p_on_time"] is get_settings().CALIBRATED_P_ON_TIME
    assert isinstance(cfg["voice_enabled"], bool)
    assert cfg["default_weights"] == pytest.approx(DEFAULT_WEIGHTS)
    assert cfg["night_weights"]["safety"] == 0.4
    assert set(cfg["slider_presets"]) == {"cheapest", "fastest", "most_comfortable", "safest"}
    assert [c["city"] for c in cfg["cities"]] == ["pune", "mumbai", "nashik"]
    pune = cfg["cities"][0]
    assert pune["bbox"]["min_lat"] < COEP[0] < pune["bbox"]["max_lat"] and "lat" in pune["center"]


async def test_preferences_round_trip(api: httpx.AsyncClient) -> None:
    tokens = await login(api)
    h = auth(tokens)
    default = (await api.get("/v1/me/preferences", headers=h)).json()
    assert default["max_walk_m"] == 800 and default["night_mode"] == "auto" and default["saved_places"] == {}

    body = load_fixture("preferences.json")
    r = await api.put("/v1/me/preferences", json=body, headers=h)
    assert r.status_code == 200, r.text
    got = (await api.get("/v1/me/preferences", headers=h)).json()
    assert got["weights"] == pytest.approx(body["weights"])
    assert (got["language"], got["night_mode"], got["voice_replies"]) == ("mr", "auto", True)
    assert got["saved_places"]["college"]["name"] == "COEP (College of Engineering Pune)"
    assert got["saved_places"]["college"]["city"] == "pune" and set(got["saved_places"]) == {
        "college",
        "home",
    }

    # omitted saved_places = unchanged; max_walk_m defaults to 800
    r = await api.put("/v1/me/preferences", json={"weights": body["weights"], "night_mode": "on"}, headers=h)
    assert r.json()["max_walk_m"] == 800 and r.json()["night_mode"] == "on"
    assert set(r.json()["saved_places"]) == {"college", "home"}
    # an object replaces the set: home removed
    r = await api.put(
        "/v1/me/preferences",
        json={
            "weights": body["weights"],
            "saved_places": {"college": body["saved_places"]["college"], "home": None},
        },
        headers=h,
    )
    assert set(r.json()["saved_places"]) == {"college"}


@pytest.mark.parametrize(
    "weights",
    [
        {"time": 0.5, "cost": 0.2, "safety": 0.2, "crowd": 0.1, "walk": 0.1, "on_time": 0.1},  # sums to 1.2
        {"time": 0.3, "cost": 0.2, "safety": 0.2, "crowd": 0.1, "walk": 0.2},  # on_time missing
        {"time": 0.2, "cost": 0.2, "safety": 0.2, "crowd": 0.1, "walk": 0.1, "on_time": 0.1, "comfort": 0.1},
        {"time": 1.2, "cost": -0.2, "safety": 0, "crowd": 0, "walk": 0, "on_time": 0},  # out of range
    ],
)
async def test_preferences_invalid_weights_rejected(
    api: httpx.AsyncClient, weights: dict[str, float]
) -> None:
    tokens = await login(api)
    r = await api.put("/v1/me/preferences", json={"weights": weights}, headers=auth(tokens))
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    still = (await api.get("/v1/me/preferences", headers=auth(tokens))).json()
    assert still["weights"] == pytest.approx(DEFAULT_WEIGHTS)


async def test_preferences_saved_place_outside_cities(api: httpx.AsyncClient) -> None:
    tokens = await login(api)
    r = await api.put(
        "/v1/me/preferences",
        json={
            "weights": DEFAULT_WEIGHTS,
            "saved_places": {"home": {"name": "Delhi", "lat": 28.61, "lon": 77.21}},
        },
        headers=auth(tokens),
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "outside_service_area"
    assert "Pune, Mumbai and Nashik" in r.json()["error"]["message"]


async def test_device_token(api: httpx.AsyncClient, session: AsyncSession) -> None:
    tokens = await login(api)
    for _ in range(2):  # idempotent
        r = await api.post("/v1/me/device-token", json={"fcm_token": "fcm_" + "x" * 40}, headers=auth(tokens))
        assert r.status_code == 200 and r.json() == {"registered": True}
    n = await count(session, "SELECT count(*) FROM device_tokens WHERE user_id = :u", u=tokens["user_id"])
    assert n == 1


# ---------------------------------------------------------------- places
async def test_places_coep_college_and_marathi(api: httpx.AsyncClient, session: AsyncSession) -> None:
    await add_place(
        session,
        name_en="College of Engineering Pune",
        name_mr="कॉलेज ऑफ इंजिनिअरिंग पुणे",
        aliases=["COEP"],
        kind="college",
        lat=COEP[0],
        lon=COEP[1],
    )
    await add_place(
        session,
        name_en="Shrimant Dagdusheth Halwai Ganpati Mandir",
        name_mr="श्रीमंत दगडूशेठ हलवाई गणपती मंदिर",
        name_hi="श्रीमंत दगडूशेठ हलवाई गणपति मंदिर",
        aliases=["Dagdusheth"],
        kind="temple",
        lat=18.5164,
        lon=73.8561,
    )
    tokens = await login(api)
    h = auth(tokens)

    r = await api.get("/v1/places/suggest", params={"q": "COEP", "lang": "en"}, headers=h)
    assert r.status_code == 200, r.text
    top = r.json()["items"][0]
    assert top["kind"] == "college" and abs(top["lat"] - COEP[0]) < 0.01 and top["city"] == "pune"
    assert set(top) >= {"name", "lat", "lon", "kind"}

    # "college" -> the user's saved college, ahead of gazetteer matches
    await api.put(
        "/v1/me/preferences",
        json={
            "weights": DEFAULT_WEIGHTS,
            "saved_places": {"college": {"name": "COEP", "lat": COEP[0], "lon": COEP[1]}},
        },
        headers=h,
    )
    r = await api.get("/v1/places/suggest", params={"q": "college"}, headers=h)
    top = r.json()["items"][0]
    assert top["kind"] == "saved:college" and top["name"] == "COEP"

    # Marathi name, Marathi display
    r = await api.get(
        "/v1/places/suggest",
        params={"q": "दगडूशेठ हलवाई गणपती", "lang": "mr", "lat": 18.52, "lon": 73.85},
        headers=h,
    )
    top = r.json()["items"][0]
    assert "दगडूशेठ" in top["name"] and abs(top["lat"] - 18.5164) < 0.01


async def test_places_outside_service_area(api: httpx.AsyncClient) -> None:
    tokens = await login(api)
    r = await api.get(
        "/v1/places/suggest", params={"q": "COEP", "lat": 28.61, "lon": 77.21}, headers=auth(tokens)
    )
    assert r.status_code == 400
    assert r.json()["error"] == {
        "code": "outside_service_area",
        "message": "We cover Pune, Mumbai and Nashik",
    }
    only_lat = await api.get("/v1/places/suggest", params={"q": "COEP", "lat": 18.5}, headers=auth(tokens))
    assert only_lat.status_code == 422
    assert (await api.get("/v1/places/suggest", params={"q": "COEP"})).status_code == 401


async def test_places_geocoder_fallback(
    api: httpx.AsyncClient, redis_cache: Cache, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.clients import geocoder

    s = get_settings()
    monkeypatch.setattr(s, "GEOCODER_ENABLED", True)
    q = f"Qzx Plaza {secrets.token_hex(3)}"
    await redis_cache.delete(geocoder.LOCK_KEY)
    rows = [
        {"lat": "18.5310", "lon": "73.8446", "name": "Qzx Plaza Shivajinagar", "type": "mall"},
        {"lat": "28.6100", "lon": "77.2000", "name": "Qzx Plaza Delhi", "type": "mall"},
    ]
    tokens = await login(api)
    try:
        with respx.mock(assert_all_called=True) as mock:
            route = mock.get(s.GEOCODER_URL.rstrip("/") + "/search").mock(
                return_value=httpx.Response(200, json=rows)
            )
            r = await api.get("/v1/places/suggest", params={"q": q}, headers=auth(tokens))
            assert r.status_code == 200, r.text
            assert r.json()["items"] == [
                {
                    "name": "Qzx Plaza Shivajinagar",
                    "lat": 18.531,
                    "lon": 73.8446,
                    "kind": "landmark",
                    "city": "pune",
                }
            ]
            # second call is served from geocode:{...} (24 h), not from the geocoder
            r2 = await api.get("/v1/places/suggest", params={"q": q.upper()}, headers=auth(tokens))
            assert r2.json() == r.json() and route.call_count == 1
        assert await redis_cache.get_geocode(geocoder.cache_query(q, "en")) is not None
    finally:
        await redis_cache.delete(cache_mod.geocode_key(geocoder.cache_query(q, "en")))


# ---------------------------------------------------------------- feedback
async def test_feedback_stored_without_user_id(api: httpx.AsyncClient, session: AsyncSession) -> None:
    cols = (
        (
            await session.execute(
                text("SELECT column_name FROM information_schema.columns WHERE table_name = 'crowd_feedback'")
            )
        )
        .scalars()
        .all()
    )
    assert not any("user" in c or "phone" in c for c in cols)

    tokens = await login(api)
    route = f"PUN:T6_{secrets.token_hex(3)}"
    fb = {**load_fixture("feedback.json")["feedback"], "route_id": route}
    r = await api.post("/v1/feedback", json={"feedback": fb}, headers=auth(tokens))
    assert r.status_code == 200 and r.json() == {"feedback_saved": True}
    row = (
        await session.execute(select(db.CrowdFeedback).where(db.CrowdFeedback.route_id == route))
    ).scalar_one()
    assert (row.city, row.stop_id, row.crowd, row.could_board) == ("pune", "PUN:S_2231", "Standing", True)

    # with a rating for the caller's booking
    bid = await add_booking(session, tokens["user_id"])
    r = await api.post(
        "/v1/feedback", json={"feedback": fb, "rating": {"booking_id": bid, "stars": 4}}, headers=auth(tokens)
    )
    assert r.status_code == 200
    assert await count(session, "SELECT count(*) FROM trip_ratings WHERE booking_id = :b", b=bid) == 1


async def test_feedback_validation(api: httpx.AsyncClient, session: AsyncSession) -> None:
    tokens = await login(api)
    fb = load_fixture("feedback.json")["feedback"]
    bad_crowd = await api.post(
        "/v1/feedback", json={"feedback": {**fb, "crowd": "Full"}}, headers=auth(tokens)
    )
    assert bad_crowd.status_code == 422
    bad_city = await api.post(
        "/v1/feedback", json={"feedback": {**fb, "route_id": "DEL:1"}}, headers=auth(tokens)
    )
    assert bad_city.status_code == 422
    assert (await api.post("/v1/feedback", json={}, headers=auth(tokens))).status_code == 422
    # someone else's booking
    other = await login(api)
    bid = await add_booking(session, other["user_id"])
    r = await api.post("/v1/feedback", json={"rating": {"booking_id": bid, "stars": 5}}, headers=auth(tokens))
    assert r.status_code == 404


# ---------------------------------------------------------------- voice
async def test_voice_upload_and_signed_url(api: httpx.AsyncClient) -> None:
    tokens = await login(api)
    wav = make_wav(3.0)
    r = await api.post("/v1/voice/upload", files={"file": ("q.wav", wav, "audio/wav")}, headers=auth(tokens))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["content_type"] == "audio/wav" and body["duration_s"] == pytest.approx(3.0, abs=0.01)
    expires = datetime.fromisoformat(body["expires_at"])
    assert timedelta(hours=23, minutes=59) < expires - datetime.now(UTC) <= timedelta(hours=24)
    path = httpx.URL(body["audio_url"]).path
    assert path.startswith("/media/")

    got = await api.get(path)  # no login: the signed link is the credential
    assert got.status_code == 200 and got.content == wav and got.headers["content-type"] == "audio/wav"
    tampered = path[:-3] + ("AAA" if not path.endswith("AAA") else "BBB")
    assert (await api.get(tampered)).status_code == 403

    m4a = await api.post(
        "/v1/voice/upload", files={"file": ("q.m4a", make_m4a(12.0), "audio/m4a")}, headers=auth(tokens)
    )
    assert m4a.status_code == 200 and m4a.json()["content_type"] == "audio/mp4"


async def test_voice_upload_limits(api: httpx.AsyncClient) -> None:
    tokens = await login(api)
    h = auth(tokens)
    too_big = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * (5 * 1024 * 1024)
    r = await api.post("/v1/voice/upload", files={"file": ("big.wav", too_big, "audio/wav")}, headers=h)
    assert r.status_code == 413 and r.json()["error"]["code"] == "file_too_large"

    too_long = make_wav(31.0)  # ~0.5 MB at 8 kHz: small file, long audio
    r = await api.post("/v1/voice/upload", files={"file": ("long.wav", too_long, "audio/wav")}, headers=h)
    assert r.status_code == 422 and "30 seconds" in r.json()["error"]["message"]

    for name, data, ctype in (
        ("notes.txt", b"hello, this is not audio at all", "text/plain"),
        ("fake.wav", b"\x89PNG\r\n\x1a\n" + bytes(64), "audio/wav"),  # content type lies; bytes decide
        ("song.mp3", b"ID3\x03\x00" + bytes(64), "audio/mpeg"),
    ):
        r = await api.post("/v1/voice/upload", files={"file": (name, data, ctype)}, headers=h)
        assert r.status_code == 415, name
        assert r.json()["error"]["code"] == "unsupported_media_type"

    assert (
        await api.post("/v1/voice/upload", files={"file": ("q.wav", make_wav(1), "audio/wav")})
    ).status_code == 401


# ---------------------------------------------------------------- delete my data
async def test_delete_my_data(api: httpx.AsyncClient, session: AsyncSession) -> None:
    tokens = await login(api)
    uid, h = tokens["user_id"], auth(tokens)
    body = load_fixture("preferences.json")
    assert (await api.put("/v1/me/preferences", json=body, headers=h)).status_code == 200
    await api.post("/v1/me/device-token", json={"fcm_token": "fcm_" + "y" * 40}, headers=h)
    up = await api.post("/v1/voice/upload", files={"file": ("q.wav", make_wav(1.0), "audio/wav")}, headers=h)
    audio_path = httpx.URL(up.json()["audio_url"]).path
    bid = await add_booking(session, uid)
    route = f"PUN:T6_{secrets.token_hex(3)}"
    fb = {**load_fixture("feedback.json")["feedback"], "route_id": route}
    await api.post(
        "/v1/feedback", json={"feedback": fb, "rating": {"booking_id": bid, "stars": 5}}, headers=h
    )
    await session.execute(insert(db.RouteChoice).values(request_id="r_test0001", chosen_journey_id="j_001"))
    anon_before = (
        await count(session, "SELECT count(*) FROM crowd_feedback WHERE route_id = :r", r=route),
        await count(session, "SELECT count(*) FROM route_choices"),
    )

    r = await api.delete("/v1/me", headers=h)
    assert r.status_code == 200 and r.json() == {"deleted": True}

    for table, col in (
        ("users", "id"),
        ("user_preferences", "user_id"),
        ("saved_places", "user_id"),
        ("device_tokens", "user_id"),
        ("refresh_tokens", "user_id"),
        ("bookings", "user_id"),
        ("plan_requests", "user_id"),
    ):
        assert await count(session, f"SELECT count(*) FROM {table} WHERE {col} = :u", u=uid) == 0, table
    assert await count(session, "SELECT count(*) FROM trip_ratings WHERE booking_id = :b", b=bid) == 0
    # anonymous tables untouched
    assert anon_before == (
        await count(session, "SELECT count(*) FROM crowd_feedback WHERE route_id = :r", r=route),
        await count(session, "SELECT count(*) FROM route_choices"),
    )
    # tokens stop working at once; the voice file is gone
    assert (await api.get("/v1/me/preferences", headers=h)).status_code == 401
    assert (
        await api.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    ).status_code == 401
    assert (await api.get(audio_path)).status_code == 404
    # the same phone can sign up again as a new user
    again = await login(api, tokens["phone"])
    assert again["is_new_user"] is True and again["user_id"] != uid


# ---------------------------------------------------------------- admin
async def test_health_checks(api: httpx.AsyncClient) -> None:
    r = await api.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert set(body["checks"]) == {"db", "redis", "otp", "ml", "lang"}
    assert body["checks"]["db"]["ok"] is True and body["checks"]["redis"]["ok"] is True
    assert body["status"] == ("ok" if body["checks"]["otp"]["ok"] else "degraded")


async def test_models_status(api: httpx.AsyncClient, session: AsyncSession) -> None:
    for used_stub in (True, True, False):
        await session.execute(
            insert(db.ModelCallLog).values(
                request_id="r_status01",
                model="crowd",
                model_version="v0.1.0-rules",
                used_stub=used_stub,
                latency_ms=5,
            )
        )
    before = (await session.execute(select(func.count()).select_from(db.ModelCallLog))).scalar_one()
    assert before >= 3
    r = await api.get("/v1/models/status", params={"window_min": 5})
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body["models"]) == {"crowd", "delay", "eta", "safety", "lastmile", "fare", "rank"}
    crowd = body["models"]["crowd"]
    assert (
        crowd["use_stub"] is get_settings().USE_STUB_CROWD and crowd["rules_version"] == "crowd-v0.1.0-rules"
    )
    assert crowd["recent"]["calls"] >= 3 and 0 < crowd["recent"]["stub_rate"] < 1
    assert body["registry_source"] in ("ml-serving", "file", None)
