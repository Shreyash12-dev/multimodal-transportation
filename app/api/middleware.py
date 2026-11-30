"""HTTP middleware (plain ASGI, so streamed responses pass through untouched). Outermost first:

RequestContext    X-Request-ID (the caller's when it is well formed, else a new one) in every log line and the
                  response; one `http_request` log line and the Prometheus counters per request. The line has
                  the route template, never the path: paths hold booking ids and signed media tokens.
SecurityHeaders   no sniffing, no framing, no referrer, nothing may load from an API answer, no caching of
                  personal data; HSTS in staging and prod (behind HTTPS).
BodyLimit         413 for a request body over the limit of its path, from Content-Length or while reading.

CORS (app/main.py) sits between SecurityHeaders and BodyLimit, so a 413 still carries the CORS headers.
"""

from __future__ import annotations

import re
import secrets
import time
from collections.abc import Callable
from typing import Final

import orjson
from fastapi import HTTPException
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core import metrics
from app.core.config import Settings
from app.core.logging import get_logger, request_id_var

log = get_logger(__name__)

REQUEST_ID_HEADER: Final = "X-Request-ID"
_REQUEST_ID: Final = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
QUIET_ROUTES: Final = frozenset({"/health", "/metrics"})  # probed every few seconds: counted, not logged
DOC_PATHS: Final = ("/docs", "/redoc", "/openapi.json")  # off in prod; their page needs its own scripts

VOICE_PATH: Final = "/v1/voice/upload"
MULTIPART_OVERHEAD: Final = 64 * 1024


def route_template(scope: Scope) -> str:
    """The matched route's template ("/v1/bookings/{booking_id}"); "unmatched" when no route answered."""
    path = getattr(scope.get("route"), "path", None)
    return path if isinstance(path, str) else "unmatched"


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        sent = Headers(scope=scope).get(REQUEST_ID_HEADER, "")
        rid = sent if _REQUEST_ID.match(sent) else f"r_{secrets.token_hex(4)}"
        token = request_id_var.set(rid)
        status = 500
        start = time.perf_counter()

        async def with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = rid
            await send(message)

        try:
            await self.app(scope, receive, with_id)
        finally:
            seconds = time.perf_counter() - start
            route = route_template(scope)
            metrics.observe_http(scope["method"], route, status, seconds)
            if route not in QUIET_ROUTES:
                log.info(
                    "http_request",
                    extra={
                        "method": scope["method"],
                        "route": route,
                        "status": status,
                        "duration_ms": round(seconds * 1000, 1),
                    },
                )
            request_id_var.reset(token)


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, *, https: bool) -> None:
        self.app = app
        self.headers = {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        }
        if https:
            self.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope["path"]

        async def secured(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self.headers.items():
                    headers[name] = value
                if not path.startswith(DOC_PATHS):
                    headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
                if "cache-control" not in headers:
                    headers["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, secured)


def body_limit(settings: Settings) -> Callable[[str], int]:
    def limit(path: str) -> int:
        if path == VOICE_PATH:
            return settings.VOICE_MAX_BYTES + MULTIPART_OVERHEAD
        return settings.MAX_BODY_BYTES

    return limit


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, *, limit_for: Callable[[str], int]) -> None:
        self.app = app
        self.limit_for = limit_for

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope["path"]
        limit = self.limit_for(path)
        declared = Headers(scope=scope).get("content-length", "")
        if declared.isdigit() and int(declared) > limit:
            code = "file_too_large" if path == VOICE_PATH else "payload_too_large"
            await _too_large(send, code, limit)
            return
        read = 0

        async def counted() -> Message:
            nonlocal read
            message = await receive()
            if message["type"] == "http.request":
                read += len(message.get("body", b""))
                if read > limit:  # answered by the app's error handler
                    raise HTTPException(413, f"Request body must be {limit} bytes or smaller")
            return message

        await self.app(scope, counted, send)


async def _too_large(send: Send, code: str, limit: int) -> None:
    body = orjson.dumps(
        {
            "error": {"code": code, "message": f"Request body must be {limit} bytes or smaller"},
            "request_id": request_id_var.get(),
        }
    )
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": body})
