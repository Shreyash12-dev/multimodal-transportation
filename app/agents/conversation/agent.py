"""Conversation agent (Agent 2). Doc 2 §5, Backend Guide §9.

PLACEHOLDER until Phase 9 (LLM parse, never-invent check, geocode, clarification). Today every text or voice
request is "not understood": the agent returns needs_clarification with one simple question in the user's
language and the warning llm_parse_failed (Backend Guide §12: "LLM parse fails -> one simple clarifying
question, or use slider values"). Forms skip this agent (input_type form, O1). What it already knows is kept:
the user's location as the origin and the saved weights, so the partial parse stored for the answer is useful.
Single entry point: run(input) -> output.
"""

from __future__ import annotations

from typing import Final

from app.schemas.common import DEFAULT_WEIGHTS, Place, Weights
from app.schemas.request import ConversationInput, ParsedRequest
from app.utils.i18n import lang_or_default, t

LLM_PARSE_FAILED: Final = "llm_parse_failed"


async def parse(input: ConversationInput) -> tuple[ParsedRequest, list[str]]:
    """(ParsedRequest, warnings). Phase 8: always a clarification with llm_parse_failed."""
    lang = lang_or_default(input.language_hint)
    origin = Place(lat=input.user_location.lat, lon=input.user_location.lon) if input.user_location else None
    parsed = ParsedRequest(
        request_id=input.request_id,
        language=lang,
        origin=origin,
        destination=None,
        depart_after=input.now,
        weights=input.user_defaults.weights or Weights(**DEFAULT_WEIGHTS),
        needs_clarification=True,
        clarification_question=t("clarify.route", lang),
        confidence=0.0,
    )
    return parsed, [LLM_PARSE_FAILED]


async def run(input: ConversationInput) -> ParsedRequest:
    """Run the conversation agent."""
    parsed, _ = await parse(input)
    return parsed
