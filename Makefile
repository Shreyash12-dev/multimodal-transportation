# Linux / CI task runner. Windows: use tasks.ps1 with the same target names.
PY ?= .venv/bin/python
API_PORT ?= 8001  # fixed host ports: see Ports in CLAUDE.md

.PHONY: run test lint schemas seed demo demo-wait up down migrate test-services load otp ml-train

run:
	$(PY) -m uvicorn app.main:app --reload --port $(API_PORT)

test:
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .
	$(PY) -m mypy app scripts worker ml/serving ml/scripts ml/training

schemas:
	$(PY) scripts/export_schemas.py

seed:
	$(PY) scripts/seed_db.py

demo:
	$(PY) scripts/run_demo.py

# next-bus "wait" advice with a SIMULATED live delay, in the running api container
demo-wait:
	docker compose exec -T api python scripts/demo_next_bus.py

up:
	docker compose up -d postgres redis

down:
	docker compose down

migrate:
	$(PY) -m alembic upgrade head

# Full suite inside the test container (API + ML runtime) against compose postgres, redis and ml-serving
test-services:
	docker compose --profile ml up -d --build --wait postgres redis ml-serving
	docker compose --profile test run --rm --build --no-deps -v "$(CURDIR):/srv" -e ML_SERVING_URL=http://ml-serving:9000 tests python -m pytest -q -p no:cacheprovider

# Reference data in Backend Guide §11 order (CITIES="mumbai" for one city; default all three)
CITIES ?= pune mumbai nashik
load: migrate
	for c in $(CITIES); do \
	  $(PY) scripts/load_gtfs.py --city $$c && \
	  $(PY) scripts/build_headways.py --city $$c && \
	  $(PY) scripts/load_fares.py --city $$c && \
	  $(PY) scripts/load_gazetteer.py --city $$c && \
	  $(PY) scripts/load_auto_stands.py --city $$c && \
	  $(PY) scripts/load_osm_features.py --city $$c || exit 1; \
	done
	$(PY) scripts/load_holidays.py
	$(PY) scripts/seed_db.py

# OpenTripPlanner: build routing/$(GRAPH)/graph.obj (data copied by scripts/build_otp_graph.ps1 on Windows; on
# Linux copy the GTFS zips and <city>.osm.pbf files named in its build-config.json there first), then serve it.
# GRAPH=all is the three-city graph; for one city also set OTP_HEALTH_FEEDS to its feeds.
OTP_IMAGE ?= opentripplanner/opentripplanner:2.6.0
GRAPH ?= all
otp:
	docker run --rm -v "$(CURDIR)/routing/$(GRAPH):/var/opentripplanner" -e JAVA_TOOL_OPTIONS=-Xmx2g $(OTP_IMAGE) --build --save
	OTP_GRAPH=$(GRAPH) docker compose --profile routing up -d --wait otp

# ML pipeline (Phase 11): clean -> simulate -> features -> train -> compare; approval stays manual
ml-train:
	$(PY) -m ml.training.pipeline
