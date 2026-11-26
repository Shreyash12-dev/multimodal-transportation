# ML serving image. Build context: repo root (the rules versions are the backend stub code in app/stubs).
#   docker compose --profile ml up -d ml-serving
#   docker build -f ml/serving/Dockerfile -t travelai-ml-serving .
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv

COPY ml/serving/requirements.txt ml/serving/requirements.txt
RUN pip install -r ml/serving/requirements.txt

# Stub code shared with the backend (standard library + app.utils only)
COPY app/__init__.py app/__init__.py
COPY app/stubs app/stubs
COPY app/utils app/utils
# Serving code, contracts, registry, approved bundle and the fare seed table
COPY ml/__init__.py ml/__init__.py
COPY ml/serving ml/serving
COPY contracts/models contracts/models
COPY ml/TravelAI/03_models ml/TravelAI/03_models
COPY ml/TravelAI/06_serving_bundle ml/TravelAI/06_serving_bundle
COPY ml/TravelAI/01_data/processed/fare_rules.csv ml/TravelAI/01_data/processed/fare_rules.csv

RUN useradd --create-home --uid 10001 serving
USER serving

EXPOSE 9000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9000/health', timeout=2)"
CMD ["uvicorn", "ml.serving.main:app", "--host", "0.0.0.0", "--port", "9000"]
