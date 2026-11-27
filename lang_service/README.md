# Language service (ASR, translation, TTS) - host port 9100

`docker compose --profile lang up -d lang-service` · health: `curl localhost:9100/health`

| Endpoint | Model | Licence |
|---|---|---|
| `POST /asr` (file or audio_url, language_hint) | faster-whisper, size `ASR_MODEL_SIZE` (default `small`) | MIT (Whisper weights: MIT) |
| `POST /translate` (text, source_lang, target_lang, protected_terms) | IndicTrans2 distilled 200M, en->indic and indic->en (AI4Bharat) | MIT |
| `POST /tts` (text, language) -> `/audio/<id>.wav`, kept 24 h | Indic Parler-TTS (AI4Bharat), fallback espeak-ng | Apache-2.0 / GPL-3 (separate program) |

A model that cannot load returns **503 `model_unavailable`**; the API then falls back (voice: "please type";
translation: the original text is parsed; TTS: `audio_url` null). `/health` is 503 only when ASR failed.

## Download the models first

```
docker compose --profile lang build lang-service
docker compose --profile lang run --rm lang-service python -m lang_service.download_models   # add --skip-tts
```
Models go to the `hfcache` volume. The AI4Bharat repositories may require accepting their terms on
huggingface.co; put a read token in `.env` as `HF_TOKEN`.

## CPU and GPU

| | CPU only (default) | GPU (CUDA, 8 GB+) |
|---|---|---|
| ASR | `small`, int8: ~0.5 GB RAM, about 1-3 s for a 10 s clip on 4 cores | `ASR_DEVICE=cuda ASR_COMPUTE_TYPE=float16 ASR_MODEL_SIZE=medium` |
| Translation | 2 x 200M: ~2 GB RAM, 0.3-1 s per sentence | `TRANSLATE_DEVICE=cuda` |
| TTS | Parler-TTS ~4 GB RAM and 5-20 s per sentence: use `TTS_ENGINE=espeak` on small machines | `TTS_DEVICE=cuda`, about 1-2 s |
| Total RAM | about 6-7 GB with Parler-TTS, about 3 GB without | |

The API never waits for TTS beyond its 2 s budget (audio_url is null when it is not ready) and does not count
ASR time in that budget. The image installs CPU-only torch; for a GPU build use the CUDA torch wheels and the
`nvidia` device in compose.

## Tests

`tests/unit/test_lang_service.py` runs the endpoints with fake models (no torch needed).
