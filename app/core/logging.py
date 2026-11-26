"""JSON logging with request_id from a contextvar.

Coordinates in log extras are rounded to 3 decimals (DPDP, CLAUDE.md rule 10).
"""

from __future__ import annotations

import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

import orjson

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

COORD_KEYS = frozenset({"lat", "lon"})
COORD_DECIMALS = 3

# Attributes every LogRecord has; anything else came from `extra=`.
_STD_ATTRS = frozenset(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName", "color_message"}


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


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": getattr(record, "request_id", None) or request_id_var.get(),
        }
        extras = {k: v for k, v in vars(record).items() if k not in _STD_ATTRS and k != "request_id"}
        payload.update(round_coords(extras))
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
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


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
