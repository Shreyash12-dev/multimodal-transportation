"""Text-to-speech for en / hi / mr. Files are WAV, kept TTS_TTL_S (24 h) and then deleted.

Engines, in order:
  parler   Indic Parler-TTS (ai4bharat/indic-parler-tts, Apache-2.0): natural Indian voices for Hindi,
           Marathi and Indian English. About 0.9 B parameters: a GPU is recommended; on CPU a sentence takes
           several seconds (the API never waits for it beyond its 2 s budget).
  espeak   espeak-ng (the `espeak-ng` program, GPL-3, run as a separate process): tiny and instant on CPU,
           robotic. Used when TTS_ENGINE=espeak or when Parler-TTS cannot load.
synthesize(text, language) -> path of the written WAV. Raises ModelUnavailable when no engine works.
"""

from __future__ import annotations

import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from lang_service.config import get_settings
from lang_service.engines import Lazy, ModelUnavailable

# speaker descriptions from the Indic Parler-TTS model card (recommended speakers per language)
DESCRIPTIONS = {
    "en": "Thoma speaks at a moderate pace with a clear, close-sounding recording and no background noise.",
    "hi": "Divya speaks at a moderate pace with a clear, close-sounding recording and no background noise.",
    "mr": "Sanjay speaks at a moderate pace with a clear, close-sounding recording and no background noise.",
}
ESPEAK_VOICES = {"en": "en-gb-x-rp", "hi": "hi", "mr": "mr"}
NAME_SUFFIX = ".wav"


def _load_parler() -> Any:
    import soundfile  # noqa: F401  (needed to write the audio)
    import torch
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer

    s = get_settings()
    model = ParlerTTSForConditionalGeneration.from_pretrained(s.tts_model).to(s.tts_device).eval()
    tokenizer = AutoTokenizer.from_pretrained(s.tts_model)
    description_tokenizer = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
    return {
        "model": model,
        "tokenizer": tokenizer,
        "description_tokenizer": description_tokenizer,
        "torch": torch,
    }


PARLER: Lazy[Any] = Lazy("tts_parler", _load_parler)


def _espeak() -> str:
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    if exe is None:
        raise ModelUnavailable("tts_espeak: espeak-ng is not installed")
    return exe


def engine_state() -> str:
    if get_settings().tts_engine == "parler" and PARLER.state != "failed":
        return f"parler:{PARLER.state}"
    try:
        _espeak()
        return "espeak:ready"
    except ModelUnavailable:
        return "failed"


def _parler(text: str, language: str, out: Path) -> None:
    import soundfile as sf

    m = PARLER.get()
    s = get_settings()
    desc = m["description_tokenizer"](DESCRIPTIONS[language], return_tensors="pt").to(s.tts_device)
    prompt = m["tokenizer"](text, return_tensors="pt").to(s.tts_device)
    with m["torch"].no_grad():
        audio = m["model"].generate(
            input_ids=desc.input_ids,
            attention_mask=desc.attention_mask,
            prompt_input_ids=prompt.input_ids,
            prompt_attention_mask=prompt.attention_mask,
        )
    sf.write(str(out), audio.cpu().numpy().squeeze(), m["model"].config.sampling_rate)


def _espeak_to(text: str, language: str, out: Path) -> None:
    subprocess.run(
        [_espeak(), "-v", ESPEAK_VOICES[language], "-s", "150", "-w", str(out), text],
        check=True,
        capture_output=True,
        timeout=30,
    )


def synthesize(text: str, language: str) -> Path:
    s = get_settings()
    s.tts_dir.mkdir(parents=True, exist_ok=True)
    out = s.tts_dir / f"{uuid.uuid4().hex}{NAME_SUFFIX}"
    lang = language if language in DESCRIPTIONS else "en"
    clipped = text[: s.tts_max_chars]
    if s.tts_engine == "parler":
        try:
            _parler(clipped, lang, out)
            return out
        except ModelUnavailable:
            pass  # lightweight fallback below
    _espeak_to(clipped, lang, out)
    return out


def file_path(name: str) -> Path | None:
    """A stored TTS file by name (uuid hex + .wav only: no path tricks)."""
    if len(name) != 32 + len(NAME_SUFFIX) or not name.endswith(NAME_SUFFIX):
        return None
    stem = name[: -len(NAME_SUFFIX)]
    if any(c not in "0123456789abcdef" for c in stem):
        return None
    path = get_settings().tts_dir / name
    return path if path.is_file() else None


def purge(now: float | None = None) -> int:
    """Delete TTS files older than TTS_TTL_S (24 h)."""
    s = get_settings()
    if not s.tts_dir.is_dir():
        return 0
    cutoff = (time.time() if now is None else now) - s.tts_ttl_s
    removed = 0
    for f in s.tts_dir.glob(f"*{NAME_SUFFIX}"):
        if f.stat().st_mtime < cutoff:
            f.unlink(missing_ok=True)
            removed += 1
    return removed
