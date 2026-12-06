"""Conversation and constraint agent (Agent 2). Doc 2 §5 Agent 2, Backend Guide §9 Agent 2, §12 fallbacks.

parse(ConversationInput, context, deps) -> ConversationResult {parsed: ParsedRequest, warnings, transcript,
                                                              asr_ms, llm_failed, dropped}
run(ConversationInput) -> ParsedRequest

1. Voice: ASR (language_hint helps) gives the text and its language. ASR down -> one question asking the user
   to type (warning asr_unavailable); a transcript below ASR_MIN_CONFIDENCE -> the same question
   (asr_low_confidence). The transcript is always returned for the app's echo, so the user can correct it.
2. Hindi / Marathi text is translated to English for the parser only when LLM_TRANSLATE_INPUT is on (an
   English-only model); place names are protected and always taken from the original text.
3. LLM parse (parser.py, JSON schema, LLM_PARSE_TIMEOUT_MS). No usable answer (no key, error, timeout) ->
   the deterministic rule-based parser (rules.py: budget, deadline, walking wish, preferences, modes, "from X
   to Y" with the gazetteer and saved places) fills the same extraction, and the steps below run unchanged.
   Only when the rules recognise nothing, or the request still needs a question, is it llm_parse_failed
   (the orchestrator then uses the form / slider values when the request carries them).
4. Places (geocode.py): saved places and gazetteer exact -> trigram -> geocoder -> clarify. No origin stated:
   the user's location. A clarification answer fills what the saved partial parse left open (a bare place
   name answers the question that was asked). A place found only in another city (Known issue 83) is
   accepted when both ends of the trip agree on that city ("Andheri to BKC" asked from Pune); when the two
   ends would be in different cities, one question names the place's city and asks for one in the right city.
5. Weights: the sliders win; else the base (night profile after sunset or with night mode on, else the user's
   saved weights, else the app defaults) adjusted by the soft wishes: "high" x2.5, "low" x0.4, normalised.
6. Never invent: every limit must be in the user's own words. max_cost_inr must be a number the text mentions;
   arrive_by a clock time it mentions (digits, Devanagari digits, number words such as "नऊ", "साडे नऊ") or a
   relative "in N minutes"; max_walk_m a stated number (metres or km), else the user's saved walking limit.
   Anything else is dropped (logged). min_p_on_time comes from config and only with arrive_by.
   Walking-limit reconciliation: "don't want to walk much" only raises the walk weight; it is never a limit.
7. Missing or unresolvable origin / destination -> needs_clarification with ONE short question in the user's
   language (destination first).
8. confidence = LLM confidence x the weakest place match (x ASR confidence for voice).
"""

from __future__ import annotations

import re
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final

from app.agents.conversation import asr as asr_client
from app.agents.conversation import geocode, parser, rules
from app.agents.conversation import translate as translate_client
from app.agents.conversation.parser import Extraction
from app.clients.llm_client import LLM, get_llm_client
from app.core.config import get_settings
from app.core.logging import get_logger
from app.data.gazetteer import SavedPlace
from app.schemas.common import DEFAULT_WEIGHTS, NIGHT_WEIGHTS, WEIGHT_KEYS, Place, Weights
from app.schemas.request import DEFAULT_MODES_ALLOWED, Constraints, ConversationInput, ParsedRequest
from app.utils.geo import city_containing, city_for_point
from app.utils.i18n import lang_or_default, t
from app.utils.numbers import numbers_mentioned, times_mentioned
from app.utils.sunset import night_mode_active
from app.utils.time import to_ist

log = get_logger(__name__)

LLM_PARSE_FAILED: Final = "llm_parse_failed"
ASR_UNAVAILABLE: Final = "asr_unavailable"
ASR_LOW_CONFIDENCE: Final = "asr_low_confidence"
HIGH_FACTOR: Final = 2.5
LOW_FACTOR: Final = 0.4
PUNE_CENTRE: Final = (18.52, 73.85)
_DEVANAGARI: Final = re.compile(r"[ऀ-ॿ]")
# words only Marathi uses (vs Hindi): the script-based language guess before the LLM answers
_MARATHI_MARKERS: Final = (
    "आहे",
    "मला",
    "जायचे",
    "जायचं",
    "पाहिजे",
    "नको",
    "आणि",
    "वाजता",
    "पर्यंत",
    "कुठे",
    "इथून",
    "उद्या",
)
_ROMAN_INDIC: Final = frozenset(
    {"hai", "jaana", "jana", "se", "tak", "mujhe", "mala", "aahe", "jayche", "baje", "nahi", "chahiye"}
)

GeocodeFn = Callable[[str, str], Awaitable[list[dict[str, Any]] | None]]


@dataclass
class ConversationContext:
    """What the orchestrator knows beyond the contract input."""

    saved_places: Sequence[SavedPlace] = ()
    night_override: bool | None = None
    ui_weights: Weights | None = None  # sliders: they win for weights
    partial: dict[str, Any] | None = None  # the saved partial ParsedRequest (clarification answer)


@dataclass
class ConversationDeps:
    llm: LLM | None = None
    places: geocode.PlaceSearch | None = None
    geocode: GeocodeFn | None = None
    transcribe: Callable[..., Awaitable[asr_client.Transcript | None]] | None = None
    translate: Callable[..., Awaitable[str | None]] | None = None


@dataclass
class ConversationResult:
    parsed: ParsedRequest
    warnings: list[str] = field(default_factory=list)
    transcript: str | None = None
    asr_ms: int = 0
    llm_failed: bool = False
    dropped: list[str] = field(default_factory=list)  # never-invent removals (logs and tests)


# ---------------------------------------------------------------- language and weights
def guess_language(text: str, hint: str | None) -> str:
    """Script-based guess before the LLM answers (and when it does not)."""
    if _DEVANAGARI.search(text):
        if any(m in text for m in _MARATHI_MARKERS):
            return "mr"
        return hint if hint in ("hi", "mr") else "hi"
    if hint in ("hi", "mr") and set(re.findall(r"[a-z]+", text.lower())) & _ROMAN_INDIC:
        return hint
    return "en"


def adjust_weights(base: Weights, prefs: parser.Preferences) -> Weights:
    raw = {k: float(getattr(base, k)) for k in WEIGHT_KEYS}
    for k in WEIGHT_KEYS:
        level = getattr(prefs, k)
        if level == "high":
            raw[k] *= HIGH_FACTOR
        elif level == "low":
            raw[k] *= LOW_FACTOR
    total = sum(raw.values())
    return Weights(**{k: v / total for k, v in raw.items()})


def base_weights(user_weights: Weights | None, night: bool) -> Weights:
    if night:
        return Weights(**NIGHT_WEIGHTS)
    return user_weights or Weights(**DEFAULT_WEIGHTS)


# ---------------------------------------------------------------- times and limits (never invented)
def _at(day: datetime, hh: int, mm: int) -> datetime:
    return day.replace(hour=hh % 24, minute=mm, second=0, microsecond=0)


def depart_time(ext: Extraction, now: datetime, text: str, dropped: list[str]) -> datetime:
    local = to_ist(now).replace(second=0, microsecond=0)
    day = local + timedelta(days=ext.depart_day_offset)
    hm = parser.clock(ext.depart_time)
    if hm is None:
        return local if ext.depart_day_offset == 0 else _at(day, 8, 0)
    if (hm[0] % 12, hm[1]) not in times_mentioned(text):
        dropped.append("depart_time")
        return local
    when = _at(day, *hm)
    if when < local - timedelta(minutes=10) and hm[0] < 12 and _at(day, hm[0] + 12, hm[1]) > local:
        when = _at(day, hm[0] + 12, hm[1])
    if when < local - timedelta(minutes=10):
        when += timedelta(days=1)
    return max(when, local)


def _half_hour_said(text: str) -> bool:
    low = text.lower()
    return any(w in low for w in ("half an hour", "half hour", "आधे घंटे", "अर्ध्या तासात", "aadhe ghante"))


def arrive_by(
    ext: Extraction, depart: datetime, now: datetime, text: str, dropped: list[str]
) -> datetime | None:
    if ext.arrive_within_min is not None:
        minutes = ext.arrive_within_min
        said = numbers_mentioned(text)
        if float(minutes) in said or minutes / 60 in said or (minutes == 30 and _half_hour_said(text)):
            return depart + timedelta(minutes=minutes)
        dropped.append("arrive_within_min")
    hm = parser.clock(ext.arrive_by)
    if hm is None:
        return None
    if (hm[0] % 12, hm[1]) not in times_mentioned(text):
        dropped.append("arrive_by")
        return None
    when = _at(depart, *hm)
    if when <= depart and hm[0] < 12:
        when = _at(depart, hm[0] + 12, hm[1])
    if when <= depart:
        when += timedelta(days=1)
    return when


def checked_cost(ext: Extraction, text: str, dropped: list[str]) -> float | None:
    if ext.max_cost_inr is None:
        return None
    if float(ext.max_cost_inr) in numbers_mentioned(text):
        return float(ext.max_cost_inr)
    dropped.append("max_cost_inr")
    return None


def checked_walk(ext: Extraction, text: str, saved: float | None, dropped: list[str]) -> float | None:
    if ext.max_walk_m is not None:
        said = numbers_mentioned(text)
        if float(ext.max_walk_m) in said or ext.max_walk_m / 1000 in said:
            return float(ext.max_walk_m)
        dropped.append("max_walk_m")
    return saved  # the user's saved hard limit (preferences), never a guessed one


def modes(ext: Extraction) -> list[str]:
    avoid = set(ext.avoid_modes)
    allowed: list[str] = list(ext.only_modes) or [m for m in DEFAULT_MODES_ALLOWED if m not in avoid]
    return allowed or list(DEFAULT_MODES_ALLOWED)


# ---------------------------------------------------------------- parsed-request builders
def _clarify(
    inp: ConversationInput,
    lang: str,
    question: str,
    weights: Weights,
    *,
    origin: Place | None = None,
    destination: Place | None = None,
    constraints: Constraints | None = None,
    depart: datetime | None = None,
    confidence: float = 0.0,
) -> ParsedRequest:
    return ParsedRequest(
        request_id=inp.request_id,
        language=lang,
        origin=origin,
        destination=destination,
        depart_after=depart or inp.now,
        constraints=constraints or Constraints(),
        weights=weights,
        needs_clarification=True,
        clarification_question=question,
        confidence=confidence,
    )


def _current_location(inp: ConversationInput, lang: str) -> Place | None:
    if inp.user_location is None:
        return None
    return Place(name=t("place.current_location", lang), lat=inp.user_location.lat, lon=inp.user_location.lon)


def _pending_slot(partial: ParsedRequest | None) -> str | None:
    if partial is None or not partial.needs_clarification:
        return None
    if partial.destination is None:
        return "destination"
    if partial.origin is None:
        return "origin"
    return None


def known_for_llm(partial: ParsedRequest | None) -> dict[str, Any] | None:
    """What the first message established, for the LLM reading the answer: place NAMES only (never
    coordinates or the user's location), the stated limits and the departure time."""
    if partial is None:
        return None
    c = partial.constraints
    return {
        "origin": partial.origin.name if partial.origin else None,
        "destination": partial.destination.name if partial.destination else None,
        "depart_after": partial.depart_after.isoformat(),
        "constraints": {
            "max_cost_inr": c.max_cost_inr,
            "arrive_by": c.arrive_by.isoformat() if c.arrive_by else None,
            "max_walk_m": c.max_walk_m,
        },
    }


def _other_city_question(
    resolutions: dict[str, geocode.Resolved], user_city: str | None, lang: str
) -> str | None:
    """The trip's two ends in different cities because a name was found only elsewhere: ask about it."""
    o, d = resolutions.get("origin"), resolutions.get("destination")
    if d is None or not d.ok or d.other_city is None:
        return None  # an origin elsewhere alone is fine: the destination is resolved near it
    if o is not None and o.ok and o.other_city is not None and user_city is not None and d.city == user_city:
        slot, local = o, user_city  # the named origin is the odd one out
    else:
        slot, local = d, (o.city if o is not None and o.ok and o.city else user_city or d.other_city)
    return t(
        "clarify.other_city",
        lang,
        place=slot.place.name if slot.place else slot.query,
        city=t(f"city.{slot.city}", lang),
        local=t(f"city.{local}", lang),
    )


def _question(
    resolutions: dict[str, geocode.Resolved], origin: Place | None, destination: Place | None, lang: str
) -> str | None:
    for slot in ("destination", "origin"):
        r = resolutions.get(slot)
        if r is not None and r.status == "ambiguous":
            return t("clarify.ambiguous", lang, a=r.alternatives[0], b=r.alternatives[1])
        if r is not None and r.status == "not_found":
            return t("clarify.not_found", lang, place=r.query)
        if slot == "destination" and destination is None:
            return t("clarify.destination", lang)
        if slot == "origin" and origin is None:
            return t("clarify.origin", lang)
    return None


def _keep_partial_limits(
    constraints: Constraints, partial: ParsedRequest | None, min_p: float
) -> Constraints:
    """A clarification answer keeps the limits stated in the first message."""
    if partial is None:
        return constraints
    fill = {
        k: getattr(partial.constraints, k)
        for k in ("max_cost_inr", "arrive_by", "max_walk_m")
        if getattr(constraints, k) is None and getattr(partial.constraints, k) is not None
    }
    if not fill:
        return constraints
    out = constraints.model_copy(update=fill)
    if out.arrive_by is not None and out.min_p_on_time is None:
        out = out.model_copy(update={"min_p_on_time": min_p})
    return out


def not_understood(
    input: ConversationInput, context: ConversationContext | None = None, lang: str | None = None
) -> ConversationResult:
    """LLM off, failed or too slow: one simple question (llm_parse_failed); what the partial knew is kept."""
    ctx = context or ConversationContext()
    partial = ParsedRequest.model_validate(ctx.partial) if ctx.partial else None
    language = lang or guess_language(input.text or "", input.language_hint)
    weights = ctx.ui_weights or input.user_defaults.weights or Weights(**DEFAULT_WEIGHTS)
    parsed = _clarify(
        input,
        language,
        t("clarify.route", language),
        weights,
        origin=partial.origin if partial else _current_location(input, language),
        destination=partial.destination if partial else None,
        constraints=partial.constraints if partial else None,
    )
    return ConversationResult(parsed, [LLM_PARSE_FAILED], llm_failed=True)


# ---------------------------------------------------------------- agent
async def parse(
    input: ConversationInput,
    context: ConversationContext | None = None,
    deps: ConversationDeps | None = None,
) -> ConversationResult:
    ctx = context or ConversationContext()
    d = deps or ConversationDeps()
    s = get_settings()
    hint: str | None = input.language_hint
    partial = ParsedRequest.model_validate(ctx.partial) if ctx.partial else None
    fallback_weights = ctx.ui_weights or input.user_defaults.weights or Weights(**DEFAULT_WEIGHTS)

    # 1. voice -> text
    text = (input.text or "").strip()
    transcript: str | None = None
    asr_ms = 0
    asr_conf = 1.0
    if input.input_type == "voice":
        t0 = time.perf_counter()
        got = await (d.transcribe or asr_client.transcribe)(input.audio_url or "", hint)
        asr_ms = int((time.perf_counter() - t0) * 1000)
        if got is None:
            lang = lang_or_default(hint)
            parsed = _clarify(input, lang, t("clarify.asr_failed", lang), fallback_weights)
            return ConversationResult(parsed, [ASR_UNAVAILABLE], None, asr_ms)
        text, transcript = got.text, got.text
        if 0 < got.confidence < s.ASR_MIN_CONFIDENCE:  # do not plan on a transcript the model doubts
            lang = lang_or_default(got.language or hint)
            parsed = _clarify(input, lang, t("clarify.asr_failed", lang), fallback_weights)
            return ConversationResult(parsed, [ASR_LOW_CONFIDENCE], transcript, asr_ms)
        hint = got.language or hint
        asr_conf = got.confidence if got.confidence > 0 else 1.0
    lang = guess_language(text, hint)

    # 2. translation for an English-only parser model (place names stay in `text`)
    english = None
    if s.LLM_TRANSLATE_INPUT and lang != "en":
        english = await (d.translate or translate_client.to_english)(text, lang)

    # 3. LLM parse
    ext = await parser.extract(
        d.llm or get_llm_client(),
        text,
        language_hint=hint,
        now=input.now,
        timeout_ms=s.LLM_PARSE_TIMEOUT_MS,
        english=english,
        previous_question=partial.clarification_question if partial else None,
        known=known_for_llm(partial),
    )
    rule_based = False
    if ext is None:  # LLM off, failed or too slow: the rule-based parser first, the question last
        ext = rules.extract(text, lang, ctx.saved_places)
        rule_based = ext is not None
        if rule_based:
            log.info("rule_based_parse", extra={"request_id": input.request_id})
    if ext is None:
        result = not_understood(input, ctx, lang)
        result.transcript, result.asr_ms = transcript, asr_ms
        return result
    if not (_DEVANAGARI.search(text) and ext.language == "en"):  # Devanagari text is never English
        lang = ext.language

    # a bare place answering "where to?" fills the slot that was asked
    if (
        _pending_slot(partial) == "destination"
        and ext.destination is None
        and ext.origin
        and not ext.origin_is_current_location
    ):
        ext = ext.model_copy(update={"destination": ext.origin, "origin": None})

    # 4. places
    search = d.places or geocode.DbPlaceSearch()
    user_xy = (input.user_location.lat, input.user_location.lon) if input.user_location else None
    resolutions: dict[str, geocode.Resolved] = {}
    # The origin first: its city decides which of two equally named destinations is meant.
    near = user_xy
    if partial is not None and partial.origin is not None:
        near = (partial.origin.lat, partial.origin.lon)
    for slot in ("origin", "destination"):
        raw = getattr(ext, slot)
        if raw:
            found = await geocode.resolve(
                raw,
                lang=lang,
                search=search,
                saved_places=ctx.saved_places,
                user_location=near,
                geocode=d.geocode,
            )
            resolutions[slot] = found
            if slot == "origin" and found.place is not None:
                near = (found.place.lat, found.place.lon)
    destination = resolutions["destination"].place if "destination" in resolutions else None
    if "destination" not in resolutions and partial is not None:
        destination = partial.destination
    origin = resolutions["origin"].place if "origin" in resolutions else None
    if "origin" not in resolutions:
        origin = partial.origin if partial is not None and partial.origin is not None else None
        origin = origin or _current_location(input, lang)

    # 5. weights (sliders win)
    dropped: list[str] = []
    depart = depart_time(ext, input.now, text, dropped)
    city = city_for_point(*((origin.lat, origin.lon) if origin else (user_xy or PUNE_CENTRE)))
    night = night_mode_active(city, depart, ctx.night_override)
    weights = ctx.ui_weights or adjust_weights(
        base_weights(input.user_defaults.weights, night), ext.preferences
    )

    # 6. constraints, never invented
    deadline = arrive_by(ext, depart, input.now, text, dropped)
    constraints = Constraints(
        max_cost_inr=checked_cost(ext, text, dropped),
        arrive_by=deadline,
        max_walk_m=checked_walk(ext, text, input.user_defaults.max_walk_m, dropped),
        min_p_on_time=s.MIN_P_ON_TIME if deadline is not None else None,
        modes_allowed=modes(ext),
    )
    constraints = _keep_partial_limits(constraints, partial, s.MIN_P_ON_TIME)
    if dropped:
        log.info("never_invent_dropped", extra={"fields": dropped, "request_id": input.request_id})

    # 7 + 8. one question when a place is missing; confidence
    question = _question(resolutions, origin, destination, lang) or _other_city_question(
        resolutions, city_containing(*user_xy) if user_xy else None, lang
    )
    place_conf = min([r.confidence for r in resolutions.values() if r.ok] or [1.0])
    confidence = round(min(1.0, ext.confidence * place_conf * asr_conf), 3)
    if question:
        parsed = _clarify(
            input,
            lang,
            question,
            weights,
            origin=origin,
            destination=destination,
            constraints=constraints,
            depart=depart,
            confidence=confidence,
        )
    else:
        parsed = ParsedRequest(
            request_id=input.request_id,
            language=lang,
            origin=origin,
            destination=destination,
            depart_after=depart,
            constraints=constraints,
            weights=weights,
            needs_clarification=False,
            confidence=confidence,
        )
    if rule_based and question:  # the rules could not finish the request: same signal as an LLM failure
        return ConversationResult(parsed, [LLM_PARSE_FAILED], transcript, asr_ms, True, dropped)
    return ConversationResult(parsed, [], transcript, asr_ms, dropped=dropped)


async def run(input: ConversationInput) -> ParsedRequest:
    """Run the conversation agent."""
    return (await parse(input)).parsed
