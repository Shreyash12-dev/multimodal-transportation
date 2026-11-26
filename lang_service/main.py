"""Language service on :9100: POST /asr, /translate, /tts (Doc 1 §3 pre-trained models).

Placeholder: built in Phase 12. Models load lazily on first call so the container starts fast.
"""

from __future__ import annotations

from fastapi import FastAPI

app = FastAPI(title="TravelAI language service", version="0.1.0")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
