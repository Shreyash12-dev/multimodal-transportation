"""LLM JSON-schema parse of a travel request (Backend Guide §9 Agent 2 step 3).

The LLM fills EXTRACTION_SCHEMA (what the user said: place texts as written, times, stated limits, soft
wishes); the agent turns it into a ParsedRequest in code (places resolved, limits checked against the text,
weights).
The system prompt is prompts/parse_system.md (static; the per-request data goes in the user message as JSON).
The schema is strict-mode compatible: every property required, no extra properties, nulls as type unions.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.clients.llm_client import LLM
from app.core.logging import get_logger
from app.utils.time import to_ist

log = get_logger(__name__)

PROMPT_DIR: Final = Path(__file__).resolve().parent / "prompts"
MODES: Final = ["bus", "metro", "train", "auto", "cab"]
LEVELS: Final = ["high", "normal", "low"]
PREFERENCE_KEYS: Final = ("time", "cost", "safety", "crowd", "walk", "on_time")
_HHMM: Final = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def _nullable(t: str) -> dict[str, Any]:
    return {"type": [t, "null"]}


EXTRACTION_SCHEMA: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "language",
        "origin",
        "origin_is_current_location",
        "destination",
        "depart_time",
        "depart_day_offset",
        "arrive_by",
        "arrive_within_min",
        "max_cost_inr",
        "max_walk_m",
        "avoid_modes",
        "only_modes",
        "preferences",
        "confidence",
    ],
    "properties": {
        "language": {"type": "string", "enum": ["en", "hi", "mr"]},
        "origin": _nullable("string"),
        "origin_is_current_location": {"type": "boolean"},
        "destination": _nullable("string"),
        "depart_time": _nullable("string"),
        "depart_day_offset": {"type": "integer", "enum": [0, 1, 2]},
        "arrive_by": _nullable("string"),
        "arrive_within_min": _nullable("integer"),
        "max_cost_inr": _nullable("number"),
        "max_walk_m": _nullable("number"),
        "avoid_modes": {"type": "array", "items": {"type": "string", "enum": MODES}},
        "only_modes": {"type": "array", "items": {"type": "string", "enum": MODES}},
        "preferences": {
            "type": "object",
            "additionalProperties": False,
            "required": list(PREFERENCE_KEYS),
            "properties": {k: {"type": "string", "enum": LEVELS} for k in PREFERENCE_KEYS},
        },
        "confidence": {"type": "number"},
    },
}

Level = Literal["high", "normal", "low"]
ModeName = Literal["bus", "metro", "train", "auto", "cab"]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    time: Level = "normal"
    cost: Level = "normal"
    safety: Level = "normal"
    crowd: Level = "normal"
    walk: Level = "normal"
    on_time: Level = "normal"


class Extraction(BaseModel):
    """What the LLM extracted. Times are "HH:MM" strings; anything malformed becomes null."""

    model_config = ConfigDict(extra="forbid")
    language: Literal["en", "hi", "mr"]
    origin: str | None = None
    origin_is_current_location: bool = False
    destination: str | None = None
    depart_time: str | None = None
    depart_day_offset: int = Field(default=0, ge=0, le=2)
    arrive_by: str | None = None
    arrive_within_min: int | None = Field(default=None, ge=1, le=24 * 60)
    max_cost_inr: float | None = Field(default=None, gt=0)
    max_walk_m: float | None = Field(default=None, gt=0)
    avoid_modes: list[ModeName] = Field(default_factory=list)
    only_modes: list[ModeName] = Field(default_factory=list)
    preferences: Preferences = Field(default_factory=Preferences)
    confidence: float = Field(default=0.5, ge=0, le=1)

    @field_validator("origin", "destination")
    @classmethod
    def _blank_is_none(cls, v: str | None) -> str | None:
        return v.strip() if v and v.strip() else None

    @field_validator("depart_time", "arrive_by")
    @classmethod
    def _clock(cls, v: str | None) -> str | None:
        return v if v is not None and _HHMM.match(v.strip()) else None

    @field_validator("confidence", mode="before")
    @classmethod
    def _clip(cls, v: Any) -> Any:
        return min(1.0, max(0.0, float(v))) if isinstance(v, int | float) else v


def clock(value: str | None) -> tuple[int, int] | None:
    if value is None:
        return None
    m = _HHMM.match(value.strip())
    return (int(m.group(1)), int(m.group(2))) if m else None


@lru_cache(maxsize=4)
def system_prompt(name: str = "parse_system.md") -> str:
    return (PROMPT_DIR / name).read_text(encoding="utf-8")


def user_message(
    text: str,
    language_hint: str | None,
    now: datetime,
    english: str | None = None,
    previous_question: str | None = None,
    known: dict[str, Any] | None = None,
) -> str:
    local = to_ist(now)
    payload: dict[str, Any] = {
        "text": text,
        "language_hint": language_hint,
        "now": f"{local:%Y-%m-%d %H:%M} ({local:%A})",
    }
    if english:
        payload["english"] = english
    if previous_question:
        payload["previous_question"] = previous_question
    if known:
        payload["known"] = known
    return json.dumps(payload, ensure_ascii=False)


async def extract(
    llm: LLM,
    text: str,
    *,
    language_hint: str | None,
    now: datetime,
    timeout_ms: int,
    english: str | None = None,
    previous_question: str | None = None,
    known: dict[str, Any] | None = None,
) -> Extraction | None:
    """One LLM call; None when the LLM is off, fails, or returns something that does not validate."""
    if not llm.enabled:
        return None
    data = await llm.json_call(
        system_prompt(),
        user_message(text, language_hint, now, english, previous_question, known),
        EXTRACTION_SCHEMA,
        timeout_ms=timeout_ms,
        name="travel_request",
    )
    if data is None:
        return None
    try:
        return Extraction.model_validate(data)
    except ValidationError as exc:
        log.warning("llm_extraction_invalid", extra={"error": str(exc)[:300]})
        return None
