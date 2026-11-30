"""Phase 16 security and observability without services: log scrubbing, headers, CORS, body limits, request
ids, hidden docs, /metrics and the voice link check. The API parts that need the database are in
tests/integration/test_security_api.py."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents.conversation import asr
from app.core.config import get_settings
from app.core.logging import JsonFormatter, request_id_var, scrub, setup_logging
from app.core.security import create_token, hash_address, sign_media_path
from app.main import create_app

APP_ORIGIN = "http://localhost:8082"


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    s = get_settings()
    monkeypatch.setattr(s, "OTP_WARMUP", False)
    monkeypatch.setattr(s, "REFERENCE_WARMUP", False)
    monkeypatch.setattr(s, "CORS_ORIGINS", [APP_ORIGIN])
    with TestClient(create_app()) as client:
        yield client


# ---------------------------------------------------------------- logs
@pytest.mark.parametrize(
    ("dirty", "clean"),
    [
        ("from 18.591312,73.738899 to COEP", "from 18.591,73.739 to COEP"),
        ("phone 9876543210 rejected", "phone [phone] rejected"),
        ("phone +91 98765 43210.", "phone [phone]."),
        ("call 09876543210", "call [phone]"),
        ("GET https://api.open-meteo.com/v1/forecast?latitude=18.5&apikey=abc123 failed",
         "GET https://api.open-meteo.com/v1/forecast?[removed] failed"),
        ("/v1/places/suggest?q=my+home&lat=18.59131&lon=73.7", "/v1/places/suggest?[removed]"),
        ("url http://x/media/dm9pY2UvdV9h.c2lnbmF0dXJlAA", "url http://x/media/[signed]"),
        ("Authorization: Bearer abcdefgh12345678", "Authorization: Bearer [token]"),
        ("postgresql://travel:s3cretpw@postgres:5432/travel", "postgresql://travel:[removed]@postgres:5432/travel"),
    ],
)  # fmt: skip
def test_scrub(dirty: str, clean: str) -> None:
    assert scrub(dirty) == clean


@pytest.mark.parametrize(
    "kept",
    [
        "r_1a2b3c4d b_9f8e7d6c u_9876543210ab",
        "trip PUN:125_0750_01 at 2026-11-10T07:40:00+05:30",
        "cost 35.5 score 0.8231 latency 1234 ms, 19.5 km",
        "epoch 1794276000000 version crowd-v0.2.0-mode-rules",
        "which route? the bus",
    ],
)
def test_scrub_keeps_ordinary_text(kept: str) -> None:
    assert scrub(kept) == kept


def test_log_lines_are_json_with_request_id_and_no_personal_data() -> None:
    token, _ = create_token("u_abc", "access")
    media = sign_media_path("voice/u_abc/" + "a" * 32 + ".wav", 2_000_000_000)
    record = logging.makeLogRecord(
        {
            "name": "app.x",
            "levelname": "WARNING",
            "msg": f"failed for 9876543210 with {token}",
            "detail": f"/media/{media}",
            "point": {"lat": 18.591312, "lon": 73.738899},
            "items": ["+919876543210", 18.591312],
            "error": ValueError("at 18.591312, 73.738899"),
        }
    )
    reset = request_id_var.set("r_logtest")
    try:
        line = JsonFormatter().format(record)
    finally:
        request_id_var.reset(reset)
    out = json.loads(line)
    assert out["request_id"] == "r_logtest" and out["level"] == "WARNING"
    for secret in ("9876543210", token, media, "18.591312", "73.738899"):
        assert secret not in line.replace("18.591312]", ""), secret
    assert out["point"] == {"lat": 18.591, "lon": 73.739}


def test_http_libraries_do_not_log_urls_and_access_log_is_off() -> None:
    setup_logging("INFO")
    assert logging.getLogger("httpx").level == logging.WARNING
    assert logging.getLogger("uvicorn.access").disabled


def test_exception_text_is_scrubbed() -> None:
    try:
        raise RuntimeError("lookup of 9876543210 at 18.591312 failed")
    except RuntimeError:
        import sys

        record = logging.makeLogRecord({"msg": "boom", "exc_info": sys.exc_info()})
    out = json.loads(JsonFormatter().format(record))
    assert "9876543210" not in out["exc"] and "18.591312 failed" not in out["exc"]


def test_client_address_is_kept_only_as_a_hash() -> None:
    assert "203.0.113.9" not in hash_address("203.0.113.9")
    assert hash_address("203.0.113.9") == hash_address("203.0.113.9") != hash_address("203.0.113.10")


# ---------------------------------------------------------------- headers, CORS, limits
def test_security_headers_on_answers_and_errors(api: TestClient) -> None:
    for response in (api.get("/v1/config"), api.get("/nope"), api.get("/v1/me/preferences")):
        h = response.headers
        assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
        assert h["referrer-policy"] == "no-referrer" and "camera=()" in h["permissions-policy"]
        assert h["content-security-policy"].startswith("default-src 'none'")
        assert h["cache-control"] == "no-store" and "strict-transport-security" not in h
    docs = api.get("/docs")
    assert docs.status_code == 200 and "content-security-policy" not in docs.headers


def test_public_server_sends_hsts_and_has_no_docs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "APP_ENV", "staging")
    client = TestClient(create_app())
    r = client.get("/nope")
    assert r.headers["strict-transport-security"].startswith("max-age=")
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404, path


def test_cors_allows_only_the_app_origins(api: TestClient) -> None:
    preflight = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    }
    ok = api.options("/v1/plan", headers={**preflight, "Origin": APP_ORIGIN})
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == APP_ORIGIN
    assert "access-control-allow-credentials" not in ok.headers
    evil = api.options("/v1/plan", headers={**preflight, "Origin": "https://evil.example"})
    assert evil.status_code == 400 and "access-control-allow-origin" not in evil.headers
    odd = api.options(
        "/v1/plan",
        headers={**preflight, "Origin": APP_ORIGIN, "Access-Control-Request-Headers": "x-service-token"},
    )
    assert odd.status_code == 400  # a browser page cannot send the service token
    simple = api.get("/v1/config", headers={"Origin": APP_ORIGIN})
    assert "Retry-After" in simple.headers["access-control-expose-headers"]


def test_large_bodies_are_refused(api: TestClient) -> None:
    limit = get_settings().MAX_BODY_BYTES
    big = {"phone": "9" * (limit + 10)}
    r = api.post("/v1/auth/otp/request", json=big, headers={"Origin": APP_ORIGIN})
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"
    assert r.headers["access-control-allow-origin"] == APP_ORIGIN  # the app can read the error

    def chunks() -> Iterator[bytes]:  # no Content-Length: counted while reading
        yield b'{"phone": "'
        for _ in range(3):
            yield b"9" * (limit // 2)
        yield b'"}'

    r = api.post("/v1/auth/otp/request", content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large", r.text


def test_request_id_is_taken_only_when_well_formed(api: TestClient) -> None:
    assert api.get("/nope", headers={"X-Request-ID": "r_abc-1.2"}).headers["x-request-id"] == "r_abc-1.2"
    for bad in ("x" * 65, "a b", "<script>", 'q"uote'):
        assert api.get("/nope", headers={"X-Request-ID": bad}).headers["x-request-id"].startswith("r_")


def test_one_access_line_per_request_with_the_route_template(
    api: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.api.middleware"):
        api.get("/v1/bookings/b_12345678?x=9876543210")
        api.get("/media/some-signed-token")
        api.get("/not/a/route/9876543210")
        api.get("/health")
    lines = [r for r in caplog.records if r.message == "http_request"]
    assert [(r.__dict__["route"], r.__dict__["status"]) for r in lines] == [
        ("/v1/bookings/{booking_id}", 401),
        ("/media/{signed}", 403),
        ("unmatched", 404),
    ]  # /health is counted in the metrics, not logged
    assert all("12345678" not in str(r.__dict__) and "9876543210" not in str(r.__dict__) for r in lines)


# ---------------------------------------------------------------- metrics
def test_metrics_in_prometheus_format(api: TestClient) -> None:
    api.get("/v1/bookings/b_12345678")
    r = api.get("/metrics")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    text = r.text
    labels = 'method="GET",route="/v1/bookings/{booking_id}"'
    assert f'travel_http_requests_total{{{labels},status="401"}}' in text
    assert "travel_http_request_duration_seconds_bucket{le=" in text
    for name in ("travel_plan_requests_total", "travel_model_calls_total", "travel_plan_node_duration"):
        assert f"# TYPE {name}" in text, name
    assert "b_12345678" not in text


@pytest.mark.parametrize("env", ["staging", "prod"])
def test_metrics_need_the_service_token_on_a_public_server(env: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "APP_ENV", env)
    client = TestClient(create_app())
    token = get_settings().SERVICE_TOKEN
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code == 403
    assert client.get("/metrics", headers={"Authorization": f"Bearer {token}"}).status_code == 200


# ---------------------------------------------------------------- voice links
@pytest.mark.parametrize(
    "url",
    [
        "http://otp:8080/otp/",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
        "http://localhost:8001/media/forged.token",
    ],
)
async def test_only_our_own_voice_uploads_reach_the_language_service(url: str) -> None:
    def never(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"called {request.url}")

    async with httpx.AsyncClient(transport=httpx.MockTransport(never)) as client:
        assert await asr.transcribe(url, "en", http=client) is None


def test_service_token_route_is_not_open(api: TestClient) -> None:
    body: dict[str, Any] = {"live_events": []}
    assert api.post("/internal/live-events", json=body).status_code == 401
    wrong = api.post("/internal/live-events", json=body, headers={"X-Service-Token": "nope"})
    assert wrong.status_code == 403
