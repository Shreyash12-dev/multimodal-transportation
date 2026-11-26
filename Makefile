# Linux / CI task runner. Windows: use tasks.ps1 with the same target names.
PY ?= .venv/bin/python

.PHONY: run test lint schemas seed demo up down

run:
	$(PY) -m uvicorn app.main:app --reload --port 8000

test:
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .
	$(PY) -m mypy app scripts ml/serving ml/scripts

schemas:
	$(PY) scripts/export_schemas.py

seed:
	$(PY) scripts/seed_db.py

demo:
	$(PY) scripts/run_demo.py

up:
	docker compose up -d postgres redis

down:
	docker compose down
