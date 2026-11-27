"""Language service on :9100 (host port LANG_PORT): ASR, translation and TTS for en / hi / mr.

POST /asr        multipart: file (WAV / M4A, <= 5 MB) or audio_url, and language_hint
                 -> {"text", "language", "confidence"}                                 (faster-whisper)
POST /translate  {"text", "source_lang", "target_lang", "protected_terms"?}
                 -> {"translated_text", "protected_kept"}                              (IndicTrans2 200M)
POST /tts        {"text", "language"} -> {"audio_url": "/audio/<id>.wav", "expires_at", "engine"}
GET  /audio/{id}.wav   the WAV (deleted after 24 h)
GET  /health     200 {"status": "ok", models...}; 503 when the ASR model failed to load (voice cannot work)

A model that cannot load answers 503 {"error": {"code": "model_unavailable"}}; the API falls back (asks
the user
to type, keeps the original text, returns audio_url null). Models load in the background at startup
(LANG_PRELOAD) or on first use. Inference runs in a thread so the event loop stays responsive.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import tempfile
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from lang_service import asr, translate, tts
from lang_service.config import get_settings
from lang_service.engines import ModelUnavailable

log = logging.getLogger("lang_service")
Lang = Literal["en", "hi", "mr"]
PURGE_EVERY_S = 3600


class TranslateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    source_lang: Lang
    target_lang: Lang
    protected_terms: list[str] = Field(default_factory=list, max_length=50)


class TtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    language: Lang


def unavailable(exc: Exception) -> JSONResponse:
    return JSONResponse({"error": {"code": "model_unavailable", "message": str(exc)[:300]}}, status_code=503)


async def _preload() -> None:
    s = get_settings()
    loaders: list[Any] = [asr.MODEL.get, translate.INDIC_EN.get, translate.EN_INDIC.get]
    if s.tts_engine == "parler":
        loaders.append(tts.PARLER.get)
    for load in loaders:
        with contextlib.suppress(ModelUnavailable):
            await asyncio.to_thread(load)


async def _purge_loop() -> None:
    while True:
        with contextlib.suppress(OSError):
            await asyncio.to_thread(tts.purge)
        await asyncio.sleep(PURGE_EVERY_S)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    tasks = [asyncio.create_task(_purge_loop())]
    if get_settings().preload:
        tasks.append(asyncio.create_task(_preload()))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="TravelAI language service", version="0.2.0", lifespan=lifespan)


@app.get("/health")
async def health() -> JSONResponse:
    models = {
        "asr": asr.MODEL.state,
        "translate_indic_en": translate.INDIC_EN.state,
        "translate_en_indic": translate.EN_INDIC.state,
        "tts": tts.engine_state(),
    }
    ok = models["asr"] != "failed"
    body = {"status": "ok" if ok else "degraded", "models": models}
    return JSONResponse(body, status_code=200 if ok else 503)


async def _download(url: str, limit: int) -> bytes:
    async with (
        httpx.AsyncClient(timeout=get_settings().fetch_timeout_s) as client,
        client.stream("GET", url) as r,
    ):
        r.raise_for_status()
        data = bytearray()
        async for chunk in r.aiter_bytes():
            data.extend(chunk)
            if len(data) > limit:
                raise HTTPException(413, "audio too large")
        return bytes(data)


@app.post("/asr", response_model=None)
async def post_asr(
    file: Annotated[UploadFile | None, File()] = None,
    audio_url: Annotated[str | None, Form()] = None,
    language_hint: Annotated[str | None, Form()] = None,
) -> dict[str, Any] | JSONResponse:
    limit = get_settings().max_audio_bytes
    if file is not None:
        data = await file.read(limit + 1)
    elif audio_url:
        try:
            data = await _download(audio_url, limit)
        except httpx.HTTPError as exc:
            raise HTTPException(400, f"could not fetch audio_url: {type(exc).__name__}") from exc
    else:
        raise HTTPException(422, "send file or audio_url")
    if len(data) > limit:
        raise HTTPException(413, "audio too large")
    suffix = ".wav" if data[:4] == b"RIFF" else ".m4a"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"audio{suffix}"
        path.write_bytes(data)
        try:
            return await asyncio.to_thread(asr.transcribe, path, language_hint or None)
        except ModelUnavailable as exc:
            return unavailable(exc)


@app.post("/translate", response_model=None)
async def post_translate(body: TranslateRequest) -> dict[str, Any] | JSONResponse:
    try:
        return await asyncio.to_thread(
            translate.translate, body.text, body.source_lang, body.target_lang, body.protected_terms
        )
    except ModelUnavailable as exc:
        return unavailable(exc)


@app.post("/tts", response_model=None)
async def post_tts(body: TtsRequest) -> dict[str, Any] | JSONResponse:
    s = get_settings()
    try:
        path = await asyncio.to_thread(tts.synthesize, body.text, body.language)
    except ModelUnavailable as exc:
        return unavailable(exc)
    expires = datetime.now(UTC) + timedelta(seconds=s.tts_ttl_s)
    return {
        "audio_url": f"/audio/{path.name}",
        "expires_at": expires.isoformat(),
        "engine": tts.engine_state(),
    }


@app.get("/audio/{name}")
async def get_audio(name: str) -> FileResponse:
    path = tts.file_path(name)
    if path is None:
        raise HTTPException(404, "audio not found or expired")
    return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "private, no-store"})
