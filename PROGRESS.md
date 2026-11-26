# PROGRESS

Last updated: 2026-11-27 · Current phase: **2 done** · Next: **Phase 3** (per your phase prompts)

## Phases

> **Provisional phase list.** `PROMPTS_FULL.md` is not in the repo. This list is built from the build orders in
> Backend Guide §16, Frontend Guide §11 and Doc 1 §8. Replace it with PROMPTS_FULL.md when that file is added.

- [x] 0 — Structure, config, tooling
- [x] 1 — Contracts (models + agents JSON Schemas) and Pydantic schemas, fixtures, contract tests
- [x] 2 — ML stubs (all 7) and ML serving service on :9000, registry rules folders, approve_model.py
  (the ModelClient + /v1/models/status, which this provisional list had here, are not yet scheduled)
- [ ] 3 — Database: table models, Alembic migrations (postgis, pg_trgm), Redis helpers, seed, load_fares
- [ ] 4 — Auth (demo OTP, JWT, refresh), rate limit, /v1/config, preferences, **feedback endpoint**, frontend fixtures
- [ ] 5 — Routing: OTP service + config, routing_client, Route planner agent, dedupe, load_gtfs, build_headways
- [ ] 6 — Last-mile agent (walking, accessibility, auto variants), gazetteer, /v1/places/suggest
- [ ] 7 — Scoring agent + aggregate rules, weather/traffic clients, holidays, sunset / night mode
- [ ] 8 — Decision agent (filter, Pareto, ranker, reasons, template explanation), LangGraph orchestrator, /v1/plan (form), e2e demo
- [ ] 9 — Conversation agent (LLM parse, never-invent check, geocode, clarification + partial parse)
- [ ] 10 — Next-bus rule and What-If (peak hours, latest_safe_departure)
- [ ] 11 — Explanation in en/hi/mr via LLM with the number check; i18n templates
- [ ] 12 — Language service (ASR, translation, TTS), /v1/voice/upload, voice path
- [ ] 13 — Booking demo, bookings list, alerts, Monitoring agent, worker jobs, export_feedback, live events, FCM
- [ ] 14 — ML: data download scripts, simulated data, training pipeline, trained-model loaders in ml/serving
- [ ] 15 — Frontend I: Expo scaffold, generated types, mock server, i18n, S01–S08, S14
- [ ] 16 — Frontend II: S09–S13, S15–S16, voice, Maestro e2e
- [ ] 17 — Hardening: latency + caching, privacy (Delete my data, retention), deploy, Mumbai and Nashik

## Phase 0 — GAP table (audit 2026-11-27)

Repo held only `CLAUDE.md` and `docs/` (no commits). Nothing to move; no existing code.

| Component | Exists | Matches docs | Action |
|---|---|---|---|
| CLAUDE.md, docs/01–04 | yes | yes | keep |
| README, PROGRESS, requirements, .env.example, .gitignore, docker-compose, Makefile, tasks.ps1 | no | – | built |
| contracts/models, contracts/agents | no | – | folders built; JSON in Phase 1 |
| app/ (api incl. all (+) routes, core, schemas, 9 agents, clients, stubs incl. rank, data incl. holidays/headways, utils incl. sunset) | no | – | built; core + /health working, rest typed placeholders |
| alembic/ | no | – | built (env.py reads DATABASE_URL from settings) |
| routing/, models_cache/ | no | – | built (data not in Git) |
| ml/serving, ml/training, ml/TravelAI (Doc 1 §7 tree, registry.json, LICENCES.md) | no | – | built |
| lang_service/, worker/ | no | – | built (skeleton apps) |
| deploy/ (Dockerfile, ci.yml), .github/workflows/ci.yml | no | – | built |
| tests/{unit,contract,integration,e2e,fixtures} | no | – | built; smoke tests, e2e demo skipped until Phase 8 |
| scripts/ | no | – | placeholders print "not implemented until Phase N" |
| frontend/ | no | – | README placeholder (Phase 15) |

## Phase 1 — contracts and schemas (done 2026-11-27)

- `contracts/models/<model>.{input,output}.json` for crowd, delay, eta, safety, lastmile, fare, rank: draft 2020-12,
  batch envelope `{"items": [...]}` (M1), `$id` `https://contracts.travel-agent.dev/models/v1/...`. Inputs reject
  unknown fields; outputs allow extra optional fields. Mirrored by `app/schemas/models.py` (`MODEL_IO`).
- `app/schemas/`: common, request, journey, scoring, response, models, plus `agents.py` (Agent 3–9 I/O objects).
  Agent placeholders now use these types in `run(input) -> output`.
- `scripts/export_schemas.py` → 14 files in `contracts/agents/` (`.\tasks.ps1 schemas` / `make schemas`).
- `tests/fixtures/`: 23 agent/app fixtures (every Doc 2 example, plus O1 form input, clarify response, demo
  final response, preferences, config, places, alerts, bookings) and 14 model fixtures (Doc 1 examples).
- Tests: 193 passed. The contract tests check: fixtures against JSON Schema + Pydantic; lossless round-trip;
  committed agent contracts match the export; model contracts match Pydantic field by field; 17 bad items rejected
  by both. A manual check showed the drift tests fail when a committed contract is edited.

## Phase 2 — ML stubs and serving service (done 2026-11-27)

- `app/stubs/*_stub.py`: pure `predict(items) -> outputs` for crowd, delay, eta, safety, lastmile, fare and rank,
  plus `STUBS` / `RULES_VERSIONS` in `app/stubs/__init__.py`. They use only the standard library and
  `app.utils.{time,sunset}`, so ml-serving runs the same code. Shared helpers in `app/stubs/_common.py`:
  per-city peak windows, hour bands, optional processed CSVs. 30 items take < 1 ms per stub.
- Rules implemented as specified in Phase 2 (details in each module docstring). Versions: crowd-v0.1.0-rules,
  delay-v0.1.0-buffer, eta-v0.1.0-passthrough, safety-v0.1.0-osm-weights, lastmile-v0.1.0-rules, fare-v1-rto,
  rank-v0-passthrough.
- `app/utils/sunset.py` (NOAA approximation; Pune 10 Nov: 06:38 / 17:58) drives safety night mode.
- `ml/TravelAI/01_data/processed/fare_rules.csv`: **provisional** fare table (approximate published tariffs, every
  row marked "verify"). `fare_stub.set_fare_rules(rows)` swaps in DB rows once `fare_rules` is loaded.
  Demo check: Pune bus 18.6 km = Rs 35.
- `ml/serving/`: FastAPI on :9000. Has POST /predict/{model} (input validated against contracts/models),
  GET /health and GET /registry. It loads models from `registry.json`, taking the version folder from
  `06_serving_bundle`, else `03_models`. The rules version is `RulesPredictor`, which wraps `app.stubs`.
  It falls back to the rules version on an exception, a timeout (150 ms), a wrong item count or a
  contract-breaking output. The response header `X-Model-Fallback` shows when that happened.
- Registry: `03_models/registry.json` unchanged from Doc 1 §7. There is one rules folder per registry model
  (metadata, empty metrics, feature list, schema copies), copied with `registry.json` into `06_serving_bundle/`.
  `ml/scripts/build_rules_folders.py` regenerates the folders; `ml/scripts/approve_model.py <model> <version>`
  sets current/previous and copies the folder into the bundle.
- Docker: `ml/serving/Dockerfile` (repo-root context + `Dockerfile.dockerignore`), compose profile `ml` mounts the
  registry, bundle and processed data read-only. Image built and smoke-tested (health, registry with no load
  errors, 30-item predict in 7–11 ms).
- Tests: 291 passed. They cover:
  - 50 seeded random inputs per stub (schema-valid, deterministic, batch-independent, < 5 ms for 30 items)
  - the documented rules
  - serving: order preserved, fallback on raise/slow/short/bad output, 422 validation, 30 items < 200 ms,
    registry-driven loading
  - `approve_model.py`

## Decisions and deviations

- `USE_STUB_FARE=true` in `.env.example` (docs say false) until ml-serving is up — per Phase 0 instruction.
- `DATABASE_URL` uses `postgresql+psycopg://` (SQLAlchemy 2 + psycopg 3).
- Orchestrator folder has `agent.py` in addition to `graph.py`/`state.py` (every agent has `run(input) -> output`).
- OTP compose service is under profile `routing` until Phase 5 (no graph yet; it would crash-loop).
- Compose project name is `multimodal-transportation` (see Known issues: name collision).
- FastAPI 0.165 deprecates `ORJSONResponse`; default JSON responses used. orjson is used for JSON logs.
- Extra `tasks.ps1 setup` target (venv + install + Windows workaround below).
- Phase 1 contract choices (all additive / optional, Doc 1 and Doc 2 examples stay valid):
  - Doc 2 placeholders filled in fixtures: `final_response.json` `{}` journey/metrics/next_bus_advice come from the
    Doc 2 §4/§5 examples; `"..."` times/URLs replaced with concrete values; `booking_request.json` adds `request_id` (O2).
  - `Recommendation.model_versions` (optional): Frontend Guide §6 says `metrics.model_versions`, but Doc 2 puts
    `model_versions` beside `metrics` (ScoredJourney). Doc 2 wins → the app reads `recommendation.model_versions`.
  - `FinalResponse.latest_safe_departure` (optional): S10 shows it; Doc 2 has it only in the Agent 6 output.
  - O3 display fields: `stop_name`/`lat`/`lon` live on the leg endpoint (`from`/`to`), `route_short_name` on the
    leg and on next-bus `Bus`; `Journey.polyline` is a list of `{lat, lon}` (same shape as the safety model input).
  - `Accessibility.footpath_quality` enum `good|fair|poor` (ordered; null = unknown). The docs only show "good".
  - Rank model (no JSON example in Doc 1): item = `{user_id, candidates[{journey_id, time_min, cost_inr,
    crowd_score, safety_score, walk_m, p_on_time}], context{hour 0–23, day 0–6 Mon=0}}` →
    `{ranked[{journey_id, personal_score}], model_version}`.
  - `BookingResponse.status` is `confirmed|cancelled`; passengers 1–4 (S11); stars 1–5.
  - Weights: normalised when |sum−1| ≤ 1e-6, but pure float noise (≤ 1e-12, e.g. the Doc 2 example sums to
    1.0000000000000002) is left as is.
  - Times: anything other than an explicit `+05:30` offset is rejected (naive, `Z`, `+00:00`, unix timestamps).
  - Request/booking/journey IDs must match `r_…`, `b_…`, `j_…`; GTFS IDs must match `^(PUN|MUM|NSK):\S+$`.
- Phase 2 choices:
  - One stub code base: ml/serving's rules versions import `app/stubs` (packaged as `ml/serving/models`
    RulesPredictor) instead of a copy, so stub and rules model cannot drift. The ml-serving image copies
    `app/stubs` + `app/utils`.
  - Rank contract: optional `weights` added to the rank input item (additive, contract stays v1). Without
    weights, the passthrough uses equal weights; ties keep the input order.
  - Rules folders are named after the registry version (`delay/v0.1.0-buffer`, `eta/v0.1.0-passthrough`,
    `safety/v0.1.0-osm-weights`), not all `v0.1.0-rules`, so that registry.json resolves them.
  - Fare and rank are not in Doc 1's registry, so ml-serving always answers them with fare-v1-rto /
    rank-v0-passthrough.
  - Inputs the stubs need but the contracts do not carry come from optional processed CSVs. Until the ML person
    fills them, defaults apply: `stop_types.csv` (crowd popularity; default "other"), `safety_features.csv`
    (default 0.6 per factor) and `area_types.csv` (last-mile area; default "residential").
  - Auto and cab fares are `is_estimate=true`. Transit is false unless the city/mode has no rule (e.g. Nashik
    metro falls back to Pune slabs, flagged as an estimate). Cab = taxi meter × surge 1.0–1.3 (peak band +0.15,
    shoulder +0.08, +0.01 per pickup-wait minute), shown as `breakdown.surge`.
  - Trained kinds (lightgbm, sklearn) have no loader yet. An approved trained version is reported in GET /registry
    with `load_error` and the rules version serves (Phase 14 adds loaders).

## Known issues

1. **Windows Smart App Control blocks unsigned compiled wheels** in `.venv`:
   - SQLAlchemy Cython extensions and mypyc-compiled mypy → fixed by reinstalling both as pure Python
     (`tasks.ps1 setup` does this; CI/Docker on Linux are unaffected).
   - **psycopg binary (libpq) is blocked** → the API in `.venv` cannot reach Postgres yet. Needed from Phase 3.
     Options: install PostgreSQL client from the signed EDB installer and add its `bin` to PATH (psycopg pure-Python
     uses that libpq), or run the API in Docker for DB work. See "Needs from user".
2. **Compose project name collision.** Another local stack at `C:\projects\travel-agent` uses project name
   `travel-agent` (containers api, worker, ml-serving, otp; volume `travel-agent_pgdata`). Phase 0 first started
   postgres/redis under that name, which attached them to that stack's network and its existing `pgdata` volume
   (no queries were run). The project is renamed to `multimodal-transportation`; the two containers
   `travel-agent-postgres-1` and `travel-agent-redis-1` created by this repo still need to be stopped/removed by you
   (see "Needs from user"). Volume `travel-agent_redisdata` was created by this repo on 2026-11-27 and can be deleted.
3. Node v26 is installed; CLAUDE.md specifies Node 20 LTS (matters from Phase 15).
4. The other stack (`C:\projects\travel-agent`) also publishes ports 8000, 8080 and 9000, so `.\tasks.ps1 run` (8000)
   and the OTP/ml-serving services here clash with it while it runs. Stop that stack while working on this repo.

## Needs from user

- [ ] `PROMPTS_FULL.md` (phase list above is provisional).
- [ ] D4 fare cards: replace the provisional `fare_rules.csv` values (PMPML/BEST/Nashik stages, Pune/Mumbai metro,
      rail second class, RTO auto/taxi for all three cities) and record sources in LICENCES.md.
- [ ] Contract sign-off: ML person reviews `contracts/models/` (especially the rank model shape and the
      `footpath_quality` enum); frontend reviews `contracts/agents/` and the `model_versions` placement.
- [ ] Stop/remove this repo's colliding containers, then start the renamed stack:
      `docker rm -f travel-agent-postgres-1 travel-agent-redis-1` then `.\tasks.ps1 up`.
- [ ] Before Phase 3: libpq for psycopg on Windows (PostgreSQL client via EDB installer, `bin` on PATH) — or agree to run DB work in Docker.
- [ ] Later phases: GTFS feeds (D1/D2), OSM extract (D3), fare tables (D4), LLM provider + key, traffic API key, Transitland key, FCM key.

## Doc checklists ticked

- Doc 2 §12 / Backend Guide §18: [x] Repo, folders and .env.example created.
- Contracts written (models + agents). "Signed off by both people" is still open: needs the ML person and the
  frontend developer to review `contracts/` (see Needs from user).
- Doc 1 §9: [x] Stub endpoints for all models working. Tooling for "registry.json and 06_serving_bundle updated
  after each approval" exists (`approve_model.py`); [ ] D4 downloaded (provisional table only).
- Doc 2 §12 / Backend Guide §18: [x] All stubs return the correct format and pass contract tests.
- Frontend Guide §14 prerequisite: contracts/agents/*.json and fixtures are ready for type generation and the mock
  server.
