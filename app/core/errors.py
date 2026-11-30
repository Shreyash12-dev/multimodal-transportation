"""Error hierarchy and FastAPI handlers (Backend Guide §6).

Response shape: {"error": {"code", "message"}, "request_id"}.

Upstream errors (model, LLM, language service, traffic) are normally caught inside agents and turned into a
fallback + warning code (CLAUDE.md rule 4). Only RoutingUnavailable may end a plan request with status=error.
"""

from __future__ import annotations

from typing import ClassVar

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger, request_id_var

log = get_logger(__name__)


class AppError(Exception):
    code: ClassVar[str] = "internal_error"
    status_code: ClassVar[int] = 500

    def __init__(self, message: str = "Internal error", *, headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.headers = headers


class BadRequest(AppError):
    code = "bad_request"
    status_code = 400


class ValidationFailed(AppError):
    code = "validation_error"
    status_code = 422


class ClockSkew(AppError):
    """POST /v1/plan: the request's `now` is more than 5 minutes from the server clock (not in DEMO_MODE)."""

    code = "clock_skew"
    status_code = 400


class Unauthorized(AppError):
    code = "unauthorized"
    status_code = 401


class Forbidden(AppError):
    code = "forbidden"
    status_code = 403


class NotFound(AppError):
    code = "not_found"
    status_code = 404


class Conflict(AppError):
    code = "conflict"
    status_code = 409


class PayloadTooLarge(AppError):
    code = "file_too_large"
    status_code = 413


class UnsupportedMediaType(AppError):
    code = "unsupported_media_type"
    status_code = 415


class OutsideServiceArea(AppError):
    """A point outside the Pune, Mumbai and Nashik bounding boxes (Frontend Guide §8)."""

    code = "outside_service_area"
    status_code = 400


SERVICE_AREA_MESSAGE = "We cover Pune, Mumbai and Nashik"


class RateLimited(AppError):
    code = "rate_limited"
    status_code = 429


class ServiceUnavailable(AppError):
    code = "service_unavailable"
    status_code = 503


class UpstreamError(AppError):
    """An outside dependency failed. Agents catch these and fall back; they rarely reach the client."""

    code = "upstream_error"
    status_code = 502


class ModelError(UpstreamError):
    code = "model_error"


class LLMError(UpstreamError):
    code = "llm_error"


class LanguageServiceError(UpstreamError):
    code = "language_service_error"


class TrafficError(UpstreamError):
    code = "traffic_error"


class RoutingUnavailable(UpstreamError):
    """OTP down or no candidate journeys: the only fatal case for /v1/plan."""

    code = "routing_unavailable"
    status_code = 503


def error_body(code: str, message: str) -> dict[str, object]:
    return {"error": {"code": code, "message": message}, "request_id": request_id_var.get()}


async def _app_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    if exc.status_code >= 500:
        log.error("app_error", extra={"code": exc.code, "error": exc.message})
    return JSONResponse(error_body(exc.code, exc.message), status_code=exc.status_code, headers=exc.headers)


async def _http_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code = {
        401: "unauthorized",
        403: "forbidden",
        404: "not_found",
        405: "method_not_allowed",
        413: "payload_too_large",
    }.get(exc.status_code, "http_error")
    return JSONResponse(
        error_body(code, str(exc.detail)), status_code=exc.status_code, headers=getattr(exc, "headers", None)
    )


async def _validation_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    first = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(p) for p in first.get("loc", ()))
    msg = f"{loc}: {first.get('msg', 'invalid')}" if loc else str(first.get("msg", "invalid request"))
    return JSONResponse(error_body("validation_error", msg), status_code=422)


async def _unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled_error", exc_info=exc)
    return JSONResponse(error_body("internal_error", "Internal error"), status_code=500)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(Exception, _unhandled_error_handler)
