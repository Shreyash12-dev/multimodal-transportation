"""Language service endpoints with fake models (no torch / faster-whisper / transformers needed)."""

from __future__ import annotations

import io
import os
import time
import wave
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from lang_service import asr, main, translate, tts
from lang_service.engines import Lazy, ModelUnavailable


def wav(seconds: float = 0.5) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * int(8000 * seconds))
    return buf.getvalue()


class FakeWhisper:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def transcribe(self, path: str, **kw: Any) -> Any:
        self.calls.append({"path": path, "bytes": Path(path).read_bytes()[:4], **kw})
        segs = [
            SimpleNamespace(text=" मला कॉलेजला ", avg_logprob=-0.2),
            SimpleNamespace(text="जायचे आहे", avg_logprob=-0.4),
        ]
        return iter(segs), SimpleNamespace(language="mr", language_probability=0.9)


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("LANG_PRELOAD", "false")
    monkeypatch.setenv("TTS_DIR", str(tmp_path / "tts"))
    monkeypatch.setenv("TTS_ENGINE", "espeak")
    for lazy in (asr.MODEL, translate.EN_INDIC, translate.INDIC_EN, tts.PARLER):
        lazy.reset()
    with TestClient(main.app) as c:
        yield c
    for lazy in (asr.MODEL, translate.EN_INDIC, translate.INDIC_EN, tts.PARLER):
        lazy.reset()


def test_asr_with_file(client: TestClient) -> None:
    fake = FakeWhisper()
    asr.MODEL.set(fake)
    r = client.post("/asr", files={"file": ("a.wav", wav(), "audio/wav")}, data={"language_hint": "mr"})
    assert r.status_code == 200
    body = r.json()
    assert body["text"] == "मला कॉलेजला जायचे आहे" and body["language"] == "mr"
    assert 0.7 < body["confidence"] < 0.8  # exp(mean logprob -0.3) = 0.74; hint given, no language factor
    assert fake.calls[0]["language"] == "mr" and fake.calls[0]["bytes"] == b"RIFF"


def test_asr_detects_language_without_hint(client: TestClient) -> None:
    asr.MODEL.set(FakeWhisper())
    body = client.post("/asr", files={"file": ("a.wav", wav(), "audio/wav")}).json()
    assert body["language"] == "mr" and body["confidence"] == pytest.approx(0.741 * 0.9, abs=0.002)


def test_asr_rejects_bad_requests(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    asr.MODEL.set(FakeWhisper())
    assert client.post("/asr", data={"language_hint": "mr"}).status_code == 422
    big = b"RIFF" + b"\x00" * (5 * 1024 * 1024 + 10)
    assert client.post("/asr", files={"file": ("a.wav", big, "audio/wav")}).status_code == 413


def test_model_that_cannot_load_answers_503(client: TestClient) -> None:
    def broken() -> Any:
        raise ImportError("faster_whisper not installed")

    asr.MODEL._loader = broken  # type: ignore[attr-defined]
    try:
        r = client.post("/asr", files={"file": ("a.wav", wav(), "audio/wav")})
        assert r.status_code == 503 and r.json()["error"]["code"] == "model_unavailable"
        h = client.get("/health")
        assert h.status_code == 503 and h.json()["models"]["asr"] == "failed"  # voice cannot work
    finally:
        asr.MODEL._loader = asr._load  # type: ignore[attr-defined]


def test_translate_masks_place_names(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, str, str]] = []

    def fake_run(engine: Lazy[Any], text: str, src: str, tgt: str) -> str:
        seen.append((text, src, tgt))
        return text.replace("मला", "I want to go").replace("जवळ जायचे आहे", "near")  # placeholder copied

    monkeypatch.setattr(translate, "_run", fake_run)
    r = client.post(
        "/translate",
        json={
            "text": "मला दगडूशेठजवळ जायचे आहे",
            "source_lang": "mr",
            "target_lang": "en",
            "protected_terms": ["दगडूशेठ"],
        },
    )
    assert r.status_code == 200
    assert "दगडूशेठ" not in seen[0][0] and "PLC0X" in seen[0][0]  # masked before translation
    assert r.json() == {"translated_text": "I want to go दगडूशेठnear", "protected_kept": True}


def test_translate_hi_to_mr_pivots_through_english(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    steps: list[tuple[str, str]] = []

    def fake_run(engine: Lazy[Any], text: str, src: str, tgt: str) -> str:
        steps.append((src, tgt))
        return text

    monkeypatch.setattr(translate, "_run", fake_run)
    client.post("/translate", json={"text": "नमस्ते", "source_lang": "hi", "target_lang": "mr"})
    assert steps == [("hi", "en"), ("en", "mr")]


def test_translate_unavailable(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def gated(engine: Lazy[Any], text: str, src: str, tgt: str) -> str:
        raise ModelUnavailable("gated repo")

    monkeypatch.setattr(translate, "_run", gated)
    r = client.post("/translate", json={"text": "x", "source_lang": "mr", "target_lang": "en"})
    assert r.status_code == 503


def test_unmask_reports_a_lost_placeholder() -> None:
    masked, mapping = translate.mask("Swargate to दगडूशेठ", ["दगडूशेठ", "Swargate"])
    assert "Swargate" not in masked and "दगडूशेठ" not in masked
    lost = next(t for t, term in mapping.items() if term == "Swargate")
    restored, kept = translate.unmask(masked.replace(lost, ""), mapping)
    assert not kept and "दगडूशेठ" in restored and "Swargate" not in restored


def test_tts_writes_serves_and_expires(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_espeak(text: str, language: str, out: Path) -> None:
        out.write_bytes(wav())

    monkeypatch.setattr(tts, "_espeak_to", fake_espeak)
    r = client.post("/tts", json={"text": "सर्वोत्तम: बस 125", "language": "mr"})
    assert r.status_code == 200
    url = r.json()["audio_url"]
    got = client.get(url)
    assert got.status_code == 200 and got.content.startswith(b"RIFF")
    assert client.get("/audio/../../etc/passwd").status_code == 404
    assert client.get("/audio/" + "z" * 32 + ".wav").status_code == 404
    path = tts.file_path(url.rsplit("/", 1)[1])
    assert path is not None
    old = time.time() - 25 * 3600
    os.utime(path, (old, old))
    assert tts.purge() == 1 and client.get(url).status_code == 404


def test_tts_falls_back_to_espeak_when_parler_cannot_load(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TTS_ENGINE", "parler")
    used: list[str] = []

    def no_parler(text: str, language: str, out: Path) -> None:
        raise ModelUnavailable("parler-tts not installed")

    def fake_espeak(text: str, language: str, out: Path) -> None:
        used.append(language)
        out.write_bytes(wav())

    monkeypatch.setattr(tts, "_parler", no_parler)
    monkeypatch.setattr(tts, "_espeak_to", fake_espeak)
    assert client.post("/tts", json={"text": "Best: Bus 125", "language": "en"}).status_code == 200
    assert used == ["en"]


def test_health_reports_models(client: TestClient) -> None:
    body = client.get("/health").json()
    assert body["status"] == "ok" and set(body["models"]) == {
        "asr",
        "translate_indic_en",
        "translate_en_indic",
        "tts",
    }
