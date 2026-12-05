"""Explanation: facts list in code, wording, number check (Doc 2 §5 Agent 7 step 6, Backend Guide §9 Agent 7
step 7).

1. build(): every number the explanation may mention, as display strings in the user's language (rounded
   once, here): the best journey's label, cost, minutes, walk, arrival; the user's limits; the removed
   journey named for each removal reason (the one closest to passing); the next-bus wait. In the no-result
   case the closest option and the constraint it failed.
2. Template text from app/utils/i18n.py (en, hi, mr), filled only from the facts: always built, always valid.
3. word(): the LLM rewrites it as 2-3 natural sentences in the user's language from the facts only
   (prompts/explain_system.md, LLM_EXPLAIN_TIMEOUT_MS capped by the deadline). Its text is used only when
   check_numbers() passes; otherwise, or on any LLM failure, the template text is sent (choose_text()).
4. check_numbers(): every number in the text must be a number of some fact. Digits in ASCII or Devanagari
   (8:35 / 8.5 / 1,200 / ₹35 / Rs.35 forms; leading zeros and a zero decimal part ignored) and number words
   (en / hi / mr: "nine", "नौ", "नऊ", "शंभर", "दोनशे") are both checked; "one" / "एक" is left alone
   (an article).

Rules shown in the text: p_on_time appears only when CALIBRATED_P_ON_TIME is on (CLAUDE.md rule 9); auto/cab
costs carry "about" when the cost is an estimate.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Final

from app.agents.decision.filter import (
    LOW_ON_TIME_PROB,
    OVER_BUDGET,
    OVER_WALK_LIMIT,
    TOO_LATE,
    Checked,
)
from app.clients.llm_client import LLM
from app.core.logging import get_logger
from app.schemas.agents import ExplanationFact
from app.schemas.journey import Journey
from app.schemas.request import Constraints
from app.schemas.response import NextBusAdvice
from app.schemas.scoring import Metrics
from app.utils.i18n import format_clock, format_money, t
from app.utils.numbers import tokens, word_value
from app.utils.time import to_ist

log = get_logger(__name__)

MAX_REMOVED_SENTENCES: Final = 2
DEVANAGARI_DIGITS: Final = str.maketrans("०१२३४५६७८९", "0123456789")
_NUMBER: Final = re.compile(r"\d+(?:[.:]\d+)*")
_THOUSANDS: Final = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")


# ---------------------------------------------------------------- number check
def _normalise_number(token: str) -> str:
    sep = ":" if ":" in token else "."
    parts = token.split(sep)
    if sep == "." and len(parts) == 2 and set(parts[1]) <= {"0"}:
        parts = parts[:1]
    return sep.join(str(int(p)) if p.isdigit() else p for p in parts)


def numbers_in(text: str) -> list[str]:
    """Numbers in a text, normalised (Devanagari digits read as ASCII, 1,200 -> 1200, 08:35 -> 8:35)."""
    plain = _THOUSANDS.sub("", text.translate(DEVANAGARI_DIGITS))
    return [_normalise_number(m) for m in _NUMBER.findall(plain)]


def allowed_numbers(facts: Sequence[ExplanationFact]) -> set[str]:
    allowed: set[str] = set()
    for f in facts:
        for n in numbers_in(f.value):
            allowed.add(n)
            allowed.update(n.split(":"))  # a clock fact 8:35 also allows its hour and minute
    return allowed


def _number_words(text: str) -> list[float]:
    """Values of number words in a text (digits are read by numbers_in)."""
    out = []
    for tok in tokens(text):
        if tok[0].isdigit():
            continue
        value = word_value(tok)
        if value is not None and value != 1:  # "one" / "एक" / "ek" is usually an article
            out.append(value)
    return out


def check_numbers(text: str, facts: Sequence[ExplanationFact]) -> list[str]:
    """Numbers in the text that are not in the facts (empty list = the text passes)."""
    allowed = allowed_numbers(facts)
    bad = [n for n in numbers_in(text) if n not in allowed]
    allowed_values = {float(a) for a in allowed if re.fullmatch(r"\d+(?:\.\d+)?", a)}
    bad += [f"{v:g}" for v in _number_words(text) if v not in allowed_values]
    return bad


def choose_text(llm_text: str | None, template_text: str, facts: Sequence[ExplanationFact]) -> str:
    """The LLM text when it exists and passes the number check, otherwise the template text."""
    if llm_text and llm_text.strip() and not check_numbers(llm_text, facts):
        return llm_text.strip()
    return template_text


# ---------------------------------------------------------------- labels and display values
def journey_label(journey: Journey | None, lang: str) -> str:
    """Bus 125, Auto + Metro, Cab, Walk ... in the user's language (bus and train carry the route number)."""
    if journey is None:
        return t("option", lang)
    parts: list[str] = []
    for leg in journey.legs:
        if leg.mode == "walk":
            continue
        name = t(f"mode.{leg.mode}", lang)
        if leg.mode in ("bus", "train"):
            short = leg.route_short_name or (leg.route_id.split(":", 1)[1] if leg.route_id else None)
            if short:
                name = f"{name} {short}"
        if not parts or parts[-1] != name:
            parts.append(name)
    return " + ".join(parts) if parts else t("mode.walk", lang)


def walk_display(walk_m: float) -> str:
    return f"{round(walk_m / 10) * 10:d}"


def pct(p: float) -> str:
    return f"{round(p * 100):d}"


@dataclass
class FactList:
    """Ordered facts; `add` returns the display value so templates are filled from facts only."""

    items: list[ExplanationFact] = field(default_factory=list)

    def add(self, key: str, value: str) -> str:
        self.items.append(ExplanationFact(key=key, value=value))
        return value


@dataclass(frozen=True)
class Option:
    """A journey as the explanation sees it."""

    checked: Checked
    journey: Journey | None

    @property
    def metrics(self) -> Metrics:
        return self.checked.journey.metrics


def _describe(facts: FactList, key: str, o: Option, lang: str) -> dict[str, str]:
    m = o.metrics
    values = {
        "label": facts.add(f"{key}.label", journey_label(o.journey, lang)),
        "cost": facts.add(f"{key}.cost", format_money(m.total_cost_inr, lang, m.cost_is_estimate)),
        "minutes": facts.add(f"{key}.time_min", f"{round(m.time_min_p50):d}"),
        "walk": facts.add(f"{key}.walk_m", walk_display(m.walk_m)),
    }
    if o.checked.arrival_p50 is not None:
        values["arrive"] = facts.add(f"{key}.arrive", format_clock(to_ist(o.checked.arrival_p50), lang))
    return values


def _limits(facts: FactList, c: Constraints, lang: str) -> dict[str, str]:
    out: dict[str, str] = {}
    if c.max_cost_inr is not None:
        out["budget"] = facts.add("limit.budget", format_money(c.max_cost_inr, lang))
    if c.arrive_by is not None:
        out["deadline"] = facts.add("limit.deadline", format_clock(to_ist(c.arrive_by), lang))
    if c.max_walk_m is not None:
        out["max_walk"] = facts.add("limit.max_walk_m", walk_display(c.max_walk_m))
    if c.arrive_by is not None and c.min_p_on_time is not None:
        out["min_pct"] = facts.add("limit.min_on_time_pct", pct(c.min_p_on_time))
    return out


def _violation_sentence(
    prefix: str, code: str, v: dict[str, str], limits: dict[str, str], lang: str, calibrated: bool
) -> str | None:
    if code == OVER_BUDGET and "budget" in limits:
        return t(f"{prefix}.over_budget", lang, label=v["label"], cost=v["cost"], limit=limits["budget"])
    if code == TOO_LATE and "deadline" in limits and "arrive" in v:
        return t(
            f"{prefix}.too_late", lang, label=v["label"], arrive=v["arrive"], deadline=limits["deadline"]
        )
    if code == OVER_WALK_LIMIT and "max_walk" in limits:
        return t(
            f"{prefix}.over_walk_limit", lang, label=v["label"], walk=v["walk"], limit=limits["max_walk"]
        )
    if code == LOW_ON_TIME_PROB:
        if calibrated and "pct" in v and "min_pct" in limits:
            return t(
                f"{prefix}.low_on_time_prob", lang, label=v["label"], pct=v["pct"], min_pct=limits["min_pct"]
            )
        return t(f"{prefix}.low_on_time_prob_soft", lang, label=v["label"])
    return None


def _best_sentences(
    facts: FactList, best: Option, c: Constraints, limits: dict[str, str], lang: str, calibrated: bool
) -> list[str]:
    v = _describe(facts, "best", best, lang)
    v["cost"] = v["cost"][:1].upper() + v["cost"][1:]  # it starts a sentence: "About Rs 313"
    out: list[str] = []
    if "arrive" not in v:
        out.append(t("explain.best_short", lang, **v))
    elif best.metrics.walk_m >= 10:
        out.append(t("explain.best", lang, **v))
    else:
        out.append(t("explain.best_no_walk", lang, **v))
    arrival = best.checked.arrival_p50
    if c.arrive_by is not None and arrival is not None and arrival <= c.arrive_by:
        out.append(t("explain.deadline_ok", lang, deadline=limits["deadline"]))
    if calibrated and c.arrive_by is not None:
        out.append(t("explain.on_time", lang, pct=facts.add("best.on_time_pct", pct(best.metrics.p_on_time))))
    return out


def _next_bus_sentence(facts: FactList, advice: NextBusAdvice | None, lang: str) -> str | None:
    if advice is None or advice.decision != "wait" or advice.extra_wait_min <= 0:
        return None
    wait = facts.add("next_bus.extra_wait_min", f"{round(advice.extra_wait_min):d}")
    soft = advice.reason_code == "estimate_from_schedule"
    return t("explain.next_bus.wait_schedule" if soft else "explain.next_bus.wait", lang, wait=wait)


def build(
    *,
    lang: str,
    constraints: Constraints,
    best: Option | None,
    removed: Sequence[Option],
    next_bus: NextBusAdvice | None,
    calibrated: bool,
    no_result: bool = False,
) -> tuple[str, list[ExplanationFact]]:
    """(template text, facts). best is the rank-1 journey (the closest option when no_result)."""
    facts = FactList()
    limits = _limits(facts, constraints, lang)
    sentences: list[str] = []
    if best is not None and no_result:
        v = _describe(facts, "closest", best, lang)
        if calibrated:
            v["pct"] = facts.add("closest.on_time_pct", pct(best.metrics.p_on_time))
        code = best.checked.reason
        sentence = (
            _violation_sentence("explain.none", code, v, limits, lang, calibrated)
            if code is not None
            else None
        )
        if sentence:
            sentences.append(sentence)
        sentences.append(t("explain.closest", lang, label=v["label"]))
    elif best is not None:
        sentences.extend(_best_sentences(facts, best, constraints, limits, lang, calibrated))
        nb = _next_bus_sentence(facts, next_bus, lang)
        if nb:
            sentences.append(nb)
        named = 0
        for code in (OVER_BUDGET, TOO_LATE, OVER_WALK_LIMIT, LOW_ON_TIME_PROB):
            group = [o for o in removed if o.checked.reason == code]
            if not group or named >= MAX_REMOVED_SENTENCES:
                continue
            o = min(group, key=lambda x: x.checked.total_violation)
            v = _describe(facts, f"removed.{code}", o, lang)
            if calibrated:
                v["pct"] = facts.add(f"removed.{code}.on_time_pct", pct(o.metrics.p_on_time))
            sentence = _violation_sentence("explain.removed", code, v, limits, lang, calibrated)
            if sentence:
                sentences.append(sentence)
                named += 1
    return " ".join(sentences), facts.items


# ---------------------------------------------------------------- LLM wording (Phase 9)
PROMPT_DIR: Final = Path(__file__).resolve().parent / "prompts"


@lru_cache(maxsize=1)
def explain_prompt() -> str:
    return (PROMPT_DIR / "explain_system.md").read_text(encoding="utf-8")


async def word(
    template_text: str,
    facts: Sequence[ExplanationFact],
    lang: str,
    llm: LLM,
    timeout_ms: int,
) -> tuple[str, bool]:
    """(text, used_llm). The LLM's sentences when they pass the number check, else the template text."""
    if not template_text or not llm.enabled or timeout_ms <= 0:
        return template_text, False
    payload = {
        "language": lang,
        "facts": [{"key": f.key, "value": f.value} for f in facts],
        "draft": template_text,
    }
    llm_text = await llm.text_call(
        explain_prompt(), json.dumps(payload, ensure_ascii=False), timeout_ms=timeout_ms
    )
    if llm_text is not None and check_numbers(llm_text, facts):
        log.info("explanation_number_mismatch", extra={"numbers": check_numbers(llm_text, facts)})
    text = choose_text(llm_text, template_text, facts)
    return text, text != template_text
