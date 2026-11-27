# Build context: lang_service/   (docker compose --profile lang build lang-service)
FROM python:3.11-slim
ARG WITH_PARLER=1
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 TTS_DIR=/data/tts
RUN apt-get update && apt-get install -y --no-install-recommends \
        libsndfile1 ffmpeg espeak-ng git build-essential \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt requirements-parler.txt ./
RUN pip install -r requirements.txt
# Parler-TTS is optional: a failed install leaves espeak-ng as the TTS engine (the service still starts)
RUN if [ "$WITH_PARLER" = "1" ]; then pip install -r requirements-parler.txt || echo "parler-tts not installed"; fi
COPY . ./lang_service
EXPOSE 9100
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:9100/health', timeout=4)" || exit 1
CMD ["uvicorn", "lang_service.main:app", "--host", "0.0.0.0", "--port", "9100"]
