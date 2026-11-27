"""Translation through the language service (TRANSLATE_URL, lang_service/translate.py, IndicTrans2) -
Backend Guide §9 Agent 2 step 2.

Used only when the parser model needs English (LLM_TRANSLATE_INPUT=true). Place names are protected: every
gazetteer name or alias found in the text is sent as `protected_terms`; the service masks them before
translation and restores them after, so "दगडूशेठजवळ" is not turned into "near Dagdu's shop". The parser still
takes place names from the original text. Any failure gives None (the original text is parsed as is).
"""

from __future__ import annotations

from collections.abc import Iterable

import httpx

from app.agents.conversation.geocode import memory_entries
from app.core.config import get_settings
from app.core.logging import get_logger
from app.data.gazetteer import GazetteerEntry

log = get_logger(__name__)

MIN_TERM_CHARS = 3


def protected_terms(text: str, entries: Iterable[GazetteerEntry] | None = None) -> list[str]:
    """Gazetteer names and aliases that occur in the text, longest first (so a long name masks whole)."""
    low = text.lower()
    found = {
        name
        for e in (entries if entries is not None else memory_entries())
        for name in e.names()
        if len(name) >= MIN_TERM_CHARS and name.lower() in low
    }
    longest_first = sorted(found, key=len, reverse=True)
    out: list[str] = []
    for term in longest_first:  # drop terms inside a longer protected term
        if not any(term.lower() in t.lower() for t in out):
            out.append(term)
    return out


async def to_english(
    text: str, source_lang: str, *, timeout_ms: int | None = None, http: httpx.AsyncClient | None = None
) -> str | None:
    if source_lang == "en":
        return text
    s = get_settings()
    timeout = (timeout_ms if timeout_ms is not None else s.TRANSLATE_TIMEOUT_MS) / 1000
    body = {
        "text": text,
        "source_lang": source_lang,
        "target_lang": "en",
        "protected_terms": protected_terms(text),
    }
    try:
        if http is None:
            async with httpx.AsyncClient(timeout=timeout) as client:
                r = await client.post(s.TRANSLATE_URL, json=body, timeout=timeout)
        else:
            r = await http.post(s.TRANSLATE_URL, json=body, timeout=timeout)
        r.raise_for_status()
        out = str(r.json().get("translated_text") or "").strip()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("translate_failed", extra={"error": type(exc).__name__})
        return None
    return out or None
