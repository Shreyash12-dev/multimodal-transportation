# Linux / CI task runner. Windows: use tasks.ps1 with the same target names.
PY ?= .venv/bin/python

.PHONY: run test lint schemas seed demo up down migrate test-services load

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

migrate:
	$(PY) -m alembic upgrade head

# Full suite inside the api container against the compose postgres/redis
test-services:
	docker compose up -d --wait postgres redis
	docker compose run --rm --build --no-deps -v "$(CURDIR):/srv" api python -m pytest -q -p no:cacheprovider

# Reference data for one city in Backend Guide §11 order (CITY=pune by default)
CITY ?= pune
load: migrate
	$(PY) scripts/load_gtfs.py --city $(CITY)
	$(PY) scripts/build_headways.py --city $(CITY)
	$(PY) scripts/load_fares.py --city $(CITY)
	$(PY) scripts/load_gazetteer.py --city $(CITY)
	$(PY) scripts/load_auto_stands.py --city $(CITY)
	$(PY) scripts/load_holidays.py
	$(PY) scripts/load_osm_features.py --city $(CITY)
	$(PY) scripts/seed_db.py
