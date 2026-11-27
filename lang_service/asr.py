"""Speech-to-text with faster-whisper (Whisper on CTranslate2). Languages: Marathi, Hindi, English.

transcribe(path, language_hint) -> {"text", "language", "confidence"}
- language_hint (en / hi / mr) is passed to Whisper as the language when given (more accurate for Marathi than
  detection); otherwise Whisper detects it. A detected language outside en / hi / mr is reported as given.
- confidence = exp(mean segment avg_logprob), times the language probability when it was detected; 0-1.
- VAD filtering skips silence; beam size ASR_BEAM_SIZE (1 = greedy, fastest on CPU).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from lang_service.config import get_settings
from lang_service.engines import Lazy

LANGS = ("en", "hi", "mr")


def _load() -> Any:
    from faster_whisper import WhisperModel  # heavy import, only when the model is needed

    s = get_settings()
    return WhisperModel(s.asr_model, device=s.asr_device, compute_type=s.asr_compute_type)


MODEL: Lazy[Any] = Lazy("asr", _load)


def transcribe(path: Path, language_hint: str | None) -> dict[str, Any]:
    model = MODEL.get()
    s = get_settings()
    language = language_hint if language_hint in LANGS else None
    segments, info = model.transcribe(
        str(path),
        language=language,
        beam_size=s.asr_beam_size,
        vad_filter=True,
        condition_on_previous_text=False,
    )
    parts = list(segments)
    text = " ".join(seg.text.strip() for seg in parts).strip()
    logprobs = [seg.avg_logprob for seg in parts if seg.avg_logprob is not None]
    confidence = math.exp(sum(logprobs) / len(logprobs)) if logprobs else 0.0
    if language is None:
        confidence *= float(getattr(info, "language_probability", 1.0) or 1.0)
    return {
        "text": text,
        "language": language or getattr(info, "language", None),
        "confidence": round(max(0.0, min(1.0, confidence)), 3),
    }
