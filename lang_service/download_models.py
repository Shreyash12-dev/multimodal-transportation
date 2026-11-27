"""Download every language-service model into the Hugging Face cache ahead of time.

    docker compose --profile lang run --rm lang-service python -m lang_service.download_models
    (or on a host with the requirements: python -m lang_service.download_models [--skip-tts])

Models (sizes approximate):
  faster-whisper "small" (Systran/faster-whisper-small)       ~0.5 GB   ASR_MODEL_SIZE
  ai4bharat/indictrans2-indic-en-dist-200M                    ~0.9 GB   TRANSLATE_INDIC_EN_MODEL
  ai4bharat/indictrans2-en-indic-dist-200M                    ~0.9 GB   TRANSLATE_EN_INDIC_MODEL
  ai4bharat/indic-parler-tts                                  ~3.8 GB   TTS_MODEL (skip with --skip-tts)
The AI4Bharat repositories may ask you to accept their terms on huggingface.co first; then set HF_TOKEN.
"""

from __future__ import annotations

import argparse
import sys

from lang_service.config import get_settings


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--skip-tts", action="store_true", help="do not download Indic Parler-TTS (~3.8 GB)")
    args = ap.parse_args()
    s = get_settings()
    from huggingface_hub import snapshot_download

    failed = []
    repos = [s.mt_indic_en, s.mt_en_indic] + ([] if args.skip_tts else [s.tts_model])
    try:
        from faster_whisper.utils import download_model

        print(f"faster-whisper {s.asr_model}: {download_model(s.asr_model)}")
    except Exception as exc:
        failed.append(f"asr {s.asr_model}: {exc}")
    for repo in repos:
        try:
            print(f"{repo}: {snapshot_download(repo)}")
        except Exception as exc:  # gated repo, network, disk
            failed.append(f"{repo}: {exc}")
    for line in failed:
        print(f"FAILED {line}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
