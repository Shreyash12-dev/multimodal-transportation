"""Record / replay OpenTripPlanner responses for unit tests (no OTP needed in CI).

Each request is keyed by its GraphQL operationName + canonical variables (GET /otp/ -> "server_info").
Recorded files live in tests/fixtures/otp/<operation>_<hash>.json as {"request": ..., "response": ...}.
Re-record with `python scripts/record_otp_fixtures.py` (needs the otp compose service) whenever the queries
change.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "otp"


def request_key(request: httpx.Request) -> str:
    if request.method == "GET":
        return "server_info"
    payload = json.loads(request.content or b"{}")
    canon = json.dumps({"op": payload.get("operationName"), "vars": payload.get("variables")}, sort_keys=True)
    return f"{payload.get('operationName', 'query')}_{hashlib.sha1(canon.encode()).hexdigest()[:12]}"


def load_fixtures(folder: Path = FIXTURE_DIR) -> dict[str, Any]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8"))["response"] for p in folder.glob("*.json")}


class ReplayTransport(httpx.MockTransport):
    """Answers from recorded fixtures; unknown requests fail loudly (the queries changed: re-record)."""

    def __init__(
        self,
        folder: Path = FIXTURE_DIR,
        *,
        override: Callable[[httpx.Request], httpx.Response | None] | None = None,
    ) -> None:
        self.fixtures = load_fixtures(folder)
        self.seen: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            if override is not None:
                forced = override(request)
                if forced is not None:
                    return forced
            key = request_key(request)
            self.seen.append(key)
            if key not in self.fixtures:
                raise AssertionError(
                    f"no recorded OTP response for {key}; run scripts/record_otp_fixtures.py"
                )
            return httpx.Response(200, json=self.fixtures[key])

        super().__init__(handler)


class RecordingTransport(httpx.AsyncBaseTransport):
    """Forwards to the real OTP and writes every response to the fixture folder."""

    def __init__(self, folder: Path = FIXTURE_DIR) -> None:
        self.folder = folder
        self.inner = httpx.AsyncHTTPTransport()
        folder.mkdir(parents=True, exist_ok=True)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body = request.content if request.method == "POST" else b""
        response = await self.inner.handle_async_request(request)
        raw = await response.aread()
        key = request_key(request)
        parsed = json.loads(raw)
        if request.method == "GET":  # server info: keep only what the client reads (no host details)
            parsed = {k: parsed[k] for k in ("version", "config") if k in parsed}
        record = {
            "request": json.loads(body) if body else {"method": "GET", "path": request.url.path},
            "response": parsed,
        }
        (self.folder / f"{key}.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
        headers = {
            k: v
            for k, v in response.headers.items()
            if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")
        }
        return httpx.Response(response.status_code, headers=headers, content=raw)

    async def aclose(self) -> None:
        await self.inner.aclose()
