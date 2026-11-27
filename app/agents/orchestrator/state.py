"""Orchestrator graph state (Backend Guide §8): request, parsed, candidates, enriched, scored, next_bus,
what_if, decision, warnings, timings, deadline, plus the bookkeeping the nodes share.

warnings and timings have reducers, so the two parallel branches (last-mile and transit scoring) can both add
to them in the same step. Every other key is written by one node only.
"""

from __future__ import annotations

import operator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Any, TypedDict

from app.agents.scoring.agent import TransitPrefetch
from app.core.timing import Deadline
from app.schemas.agents import DecisionOutput, RoutePlannerOutput
from app.schemas.common import Weights
from app.schemas.journey import Journey
from app.schemas.request import OrchestratorInput, ParsedRequest
from app.schemas.response import FinalResponse, NextBusAdvice, WhatIfItem
from app.schemas.scoring import ScoredJourney


def merge_timings(a: dict[str, int], b: dict[str, int]) -> dict[str, int]:
    return {**a, **b}


@dataclass(frozen=True)
class UserContext:
    """What the orchestrator knows about the caller (from the token and user_preferences)."""

    user_id: str | None = None
    language: str | None = None
    weights: Weights | None = None  # saved defaults
    max_walk_m: float | None = None  # saved hard walking limit (only when the user set one)
    night_mode: str = "auto"  # auto, on, off
    voice_replies: bool = False  # speak the explanation (TTS audio_url when ready within the budget)
    saved_places: dict[str, Any] = field(default_factory=dict)

    def night_override(self) -> bool | None:
        return {"on": True, "off": False}.get(self.night_mode)


class PlanState(TypedDict, total=False):
    request: OrchestratorInput
    user: UserContext
    deadline: Deadline
    partial: dict[str, Any] | None
    path: str  # conversation | plan
    parsed: ParsedRequest | None
    route: RoutePlannerOutput | None
    candidates: list[Journey]
    enriched: list[Journey]
    prefetch: TransitPrefetch | None
    scored: list[ScoredJourney]
    night_mode: bool
    next_bus: NextBusAdvice | None
    what_if: list[WhatIfItem]
    latest_safe_departure: datetime | None
    decision: DecisionOutput | None
    transcript: str | None  # voice: what ASR heard (echoed to the app)
    tts_task: Any  # asyncio.Task[str | None] speaking the explanation / question (voice_replies)
    status: str  # ok | clarify | error
    error_message: str | None
    response: FinalResponse | None
    warnings: Annotated[list[str], operator.add]
    timings: Annotated[dict[str, int], merge_timings]
