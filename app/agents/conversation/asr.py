"""Speech-to-text through the language service (ASR_URL, lang_service/asr.py).
Backend Guide §9 Agent 2 step 1.

transcribe(audio_url, language_hint) -> Transcript {text, language, confidence} | None

A voice upload of this API (PUBLIC_BASE_URL/media/<signed token>) is read from the local media store and sent
as the file, so the language service never needs to reach the API; any other URL is passed on for the service
to fetch. Any failure (service down, model not loaded = 503, timeout, empty text) gives None: the agent then
asks the user to type instead (warning asr_unavailable).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import InvalidMediaLink, verify_media_token
from app.data import media

log = get_logger(__name__)

LANGS: Final = ("en", "hi", "mr")


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str | None
    confidence: float


def local_media_path(audio_url: str) -> Path | None:
    """The file behind one of our own signed media links, if it is still there."""
    base = get_settings().PUBLIC_BASE_URL.rstrip("/") + "/media/"
    if not audio_url.startswith(base):
        return None
    try:
        rel = verify_media_token(audio_url[len(base) :])
    except InvalidMediaLink:
        return None
    return media.resolve(rel)


async def transcribe(
    audio_url: str,
    language_hint: str | None,
    *,
    timeout_ms: int | None = None,
    http: httpx.AsyncClient | None = None,
) -> Transcript | None:
    s = get_settings()
    timeout = (timeout_ms if timeout_ms is not None else s.ASR_TIMEOUT_MS) / 1000
    data: dict[str, str] = {"language_hint": language_hint or ""}
    files: dict[str, Any] | None = None
    path = local_media_path(audio_url)
    if path is not None:
        files = {
            "file": (path.name, path.read_bytes(), "audio/wav" if path.suffix == ".wav" else "audio/mp4")
        }
    else:
        data["audio_url"] = audio_url
    try:
        if http is None:
            async with httpx.AsyncClient(timeout=timeout) as client:
                r = await client.post(s.ASR_URL, data=data, files=files, timeout=timeout)
        else:
            r = await http.post(s.ASR_URL, data=data, files=files, timeout=timeout)
        r.raise_for_status()
        body = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("asr_failed", extra={"error": type(exc).__name__, "detail": str(exc)[:200]})
        return None
    text = str(body.get("text") or "").strip()
    if not text:
        return None
    lang = body.get("language")
    return Transcript(
        text=text,
        language=lang if lang in LANGS else None,
        confidence=float(body.get("confidence") or 0.0),
    )
