"""Text-to-speech through the language service (TTS_URL, lang_service/tts.py) - Backend Guide §9 Agent 7,
Frontend Guide §9 (speaker button, never autoplay).

speak(text, language, user_id) -> signed audio_url | None

The service answers {audio_url} (a WAV it keeps 24 h); the API downloads it into its own media store
(MEDIA_DIR/tts/<user>/, purged after 24 h, removed by Delete my data) and returns a signed /media link, so the
app talks only to the API. Any failure gives None (the response then has audio_url null).
"""

from __future__ import annotations

import asyncio
from urllib.parse import urljoin

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.data import media

log = get_logger(__name__)


async def speak(
    text: str,
    language: str,
    user_id: str,
    *,
    timeout_ms: int | None = None,
    http: httpx.AsyncClient | None = None,
) -> str | None:
    s = get_settings()
    if not text.strip():
        return None
    timeout = (timeout_ms if timeout_ms is not None else s.TTS_TIMEOUT_MS) / 1000

    async def run(client: httpx.AsyncClient) -> bytes:
        r = await client.post(s.TTS_URL, json={"text": text, "language": language}, timeout=timeout)
        r.raise_for_status()
        audio = urljoin(s.TTS_URL, str(r.json()["audio_url"]))
        got = await client.get(audio, timeout=timeout)
        got.raise_for_status()
        if not got.content.startswith(b"RIFF"):
            raise ValueError("TTS did not return a WAV file")
        return got.content

    try:
        if http is None:
            async with httpx.AsyncClient(timeout=timeout) as client:
                data = await run(client)
        else:
            data = await run(http)
        rel = await asyncio.to_thread(media.save_tts, user_id, data)
    except (httpx.HTTPError, ValueError, KeyError, OSError) as exc:
        log.warning("tts_failed", extra={"error": type(exc).__name__, "detail": str(exc)[:200]})
        return None
    url, _ = media.signed_url(rel)
    return url
