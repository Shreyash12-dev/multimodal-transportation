# API and worker image (same image, different command in docker-compose.yml).
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY worker ./worker
COPY contracts ./contracts
COPY alembic ./alembic
COPY alembic.ini ./
COPY scripts ./scripts
# Fare stub seed table until fare_rules is loaded into Postgres
COPY ml/TravelAI/01_data/processed/fare_rules.csv ./ml/TravelAI/01_data/processed/fare_rules.csv

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
