"""LLM doubles for agent tests (no network)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

NEUTRAL = {
    "time": "normal",
    "cost": "normal",
    "safety": "normal",
    "crowd": "normal",
    "walk": "normal",
    "on_time": "normal",
}


def extraction(**kw: Any) -> dict[str, Any]:
    """A valid parser answer; keyword arguments override fields (preferences merge)."""
    out: dict[str, Any] = {
        "language": "en",
        "origin": None,
        "origin_is_current_location": False,
        "destination": None,
        "depart_time": None,
        "depart_day_offset": 0,
        "arrive_by": None,
        "arrive_within_min": None,
        "max_cost_inr": None,
        "max_walk_m": None,
        "avoid_modes": [],
        "only_modes": [],
        "preferences": dict(NEUTRAL),
        "confidence": 0.9,
    }
    for k, v in kw.items():
        out[k] = {**NEUTRAL, **v} if k == "preferences" else v
    return out


@dataclass
class FakeLLM:
    """json_call returns `parse` (a dict, or a function of the user message); text_call returns `text`."""

    parse: dict[str, Any] | Callable[[str], dict[str, Any] | None] | None = None
    text: str | Callable[[str], str | None] | None = None
    enabled: bool = True
    calls: list[tuple[str, str]] = field(default_factory=list)

    async def json_call(
        self, system: str, user: str, schema: Any, *, timeout_ms: int, name: str = "result"
    ) -> dict[str, Any] | None:
        self.calls.append(("json", user))
        return self.parse(user) if callable(self.parse) else self.parse

    async def text_call(self, system: str, user: str, *, timeout_ms: int) -> str | None:
        self.calls.append(("text", user))
        return self.text(user) if callable(self.text) else self.text
