"""JSON logging with request_id from a contextvar.

Privacy (CLAUDE.md rule 10, Backend Guide §13): every string that reaches the log passes scrub():
    coordinates      rounded to 3 decimals (also floats under lat / lon keys in extras)
    phone numbers    "[phone]"
    tokens           JWTs, Bearer values and signed /media/ links are replaced
    URL queries      "?..." is dropped: it carries searched places, coordinates and API keys
The HTTP libraries' own request lines are switched off (they print full URLs), and so is uvicorn's access log:
app/api/middleware.py writes one `http_request` line per request with the route template instead of the path.
This is a safety net: code still must not put personal data into a log call.
"""

from __future__ import annotations

import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any, Final

import orjson

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

COORD_KEYS = frozenset({"lat", "lon"})
COORD_DECIMALS = 3

# Attributes every LogRecord has; anything else came from `extra=`.
_STD_ATTRS = frozenset(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName", "color_message"}

_JWT: Final = re.compile(r"eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_BEARER: Final = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}")
_MEDIA: Final = re.compile(r"/media/[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
_QUERY: Final = re.compile(r"(?<=[A-Za-z0-9_/}.-])\?[^\s'\"<>]*=[^\s'\"<>]*")
_PASSWORD_IN_URL: Final = re.compile(r"(://[^\s:/@]+:)[^\s/@]+@")
# Indian mobile numbers, bare or with +91 / 91 / 0 in front; not part of a longer word or number
_PHONE: Final = re.compile(r"(?<![\w.])(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?![\w]|\.\d)")
# a coordinate-like decimal: 2 or 3 integer digits (India: 8-37 N, 68-97 E) and 4 or more decimals
_COORD: Final = re.compile(r"(?<![\w.])-?\d{2,3}\.\d{4,}(?![\w])")


def _round_match(match: re.Match[str]) -> str:
    return f"{float(match.group()):.{COORD_DECIMALS}f}"


def scrub(text: str) -> str:
    """The text without tokens, URL queries, passwords, phone numbers and precise coordinates."""
    text = _JWT.sub("[token]", text)
    text = _BEARER.sub("Bearer [token]", text)
    text = _MEDIA.sub("/media/[signed]", text)
    text = _QUERY.sub("?[removed]", text)
    text = _PASSWORD_IN_URL.sub(r"\1[removed]@", text)
    text = _PHONE.sub("[phone]", text)
    return _COORD.sub(_round_match, text)


def round_coords(value: Any) -> Any:
    """Return a copy of value with every float under a lat/lon key rounded to 3 decimals."""
    if isinstance(value, dict):
        return {
            k: round(v, COORD_DECIMALS) if k in COORD_KEYS and isinstance(v, float) else round_coords(v)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [round_coords(v) for v in value]
    return value


def _clean(value: Any) -> Any:
    if isinstance(value, str):
        return scrub(value)
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value]
    if value is None or isinstance(value, bool | int | float):
        return value
    return scrub(str(value))


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": scrub(record.getMessage()),
            "request_id": getattr(record, "request_id", None) or request_id_var.get(),
        }
        extras = {k: v for k, v in vars(record).items() if k not in _STD_ATTRS and k != "request_id"}
        payload.update(_clean(round_coords(extras)))
        if record.exc_info:
            payload["exc"] = scrub(self.formatException(record.exc_info))
        return orjson.dumps(payload, default=str).decode()


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(name)
        lg.handlers[:] = []
        lg.propagate = True
    logging.getLogger("uvicorn.access").disabled = True  # replaced by the middleware's http_request line
    for name in ("httpx", "httpcore"):  # their INFO lines are full request URLs
        logging.getLogger(name).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
