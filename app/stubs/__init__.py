"""Rule-based stand-ins for every ML model (Doc 2 §6). Same I/O as the real models; also the fallback.

STUBS[model](items) -> outputs, one per item, same order (M1). Never delete a stub.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Final

from app.stubs import (
    crowd_stub,
    delay_stub,
    eta_stub,
    fare_stub,
    lastmile_stub,
    rank_stub,
    safety_stub,
)

StubFn = Callable[[list[dict[str, Any]]], list[dict[str, Any]]]

STUBS: Final[dict[str, StubFn]] = {
    "crowd": crowd_stub.predict,
    "delay": delay_stub.predict,
    "eta": eta_stub.predict,
    "safety": safety_stub.predict,
    "lastmile": lastmile_stub.predict,
    "fare": fare_stub.predict,
    "rank": rank_stub.predict,
}

RULES_VERSIONS: Final[dict[str, str]] = {
    "crowd": crowd_stub.MODEL_VERSION,
    "delay": delay_stub.MODEL_VERSION,
    "eta": eta_stub.MODEL_VERSION,
    "safety": safety_stub.MODEL_VERSION,
    "lastmile": lastmile_stub.MODEL_VERSION,
    "fare": fare_stub.MODEL_VERSION,
    "rank": rank_stub.MODEL_VERSION,
}
