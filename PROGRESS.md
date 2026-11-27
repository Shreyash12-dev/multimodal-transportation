# PROGRESS

Last updated: 2026-11-27 · Current phase: **5 done** (OpenTripPlanner and route planner) · Next: **Phase 6** (per your phase prompts)

## Phases

> **Provisional phase list.** `PROMPTS_FULL.md` is not in the repo. This list is built from the build orders in
> Backend Guide §16, Frontend Guide §11 and Doc 1 §8. Replace it with PROMPTS_FULL.md when that file is added.
> Your Phase 4 prompt was "data pipeline and loaders (Pune)", not the provisional auth phase: auth stays pending
> below, and the items Phase 4 delivered (load_gtfs, build_headways, gazetteer, holidays lookup, data download
> scripts) were removed from the later lines.

- [x] 0 — Structure, config, tooling
- [x] 1 — Contracts (models + agents JSON Schemas) and Pydantic schemas, fixtures, contract tests
- [x] 2 — ML stubs (all 7) and ML serving service on :9000, registry rules folders, approve_model.py
- [x] 3 — Database (models, migration, retention), Redis cache, ModelClient with fallback + model_call_log
  (seed/load_fares and /v1/models/status not yet scheduled)
- [x] 4 — Data pipeline and loaders (Pune): D1–D12 download scripts, Pune GTFS fallback, loaders + load_all.ps1,
  gazetteer / holidays / headways lookups, saved places + demo seed, demo data fixtures, rclone helper
- [ ] (pending) Auth (demo OTP, JWT, refresh), rate limit, /v1/config, preferences, **feedback endpoint**, frontend fixtures
- [x] 5 — Routing: OTP 2.6 graph for Pune (routing/pune), routing_client (GraphQL), Route planner agent, dedupe
- [ ] 6 — Last-mile agent (walking, accessibility, auto variants; auto_stands loaded), /v1/places/suggest (gazetteer ready)
- [ ] 7 — Scoring agent + aggregate rules, weather/traffic clients, holidays wiring, sunset / night mode
- [ ] 8 — Decision agent (filter, Pareto, ranker, reasons, template explanation), LangGraph orchestrator, /v1/plan (form), e2e demo
- [ ] 9 — Conversation agent (LLM parse, never-invent check, geocode, clarification + partial parse)
- [ ] 10 — Next-bus rule and What-If (peak hours, latest_safe_departure)
- [ ] 11 — Explanation in en/hi/mr via LLM with the number check; i18n templates
- [ ] 12 — Language service (ASR, translation, TTS), /v1/voice/upload, voice path
- [ ] 13 — Booking demo, bookings list, alerts, Monitoring agent, worker jobs, export_feedback, live events, FCM
- [ ] 14 — ML: simulated data, training pipeline, trained-model loaders in ml/serving (download scripts done in 4)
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

## Phase 3 — database, cache, model client (done 2026-11-27)

- `app/data/db.py`: async SQLAlchemy 2 (psycopg 3) with a lazy engine, `session_scope()` and a `get_session`
  FastAPI dependency. Models cover all 17 tables of Backend Guide §5 + `osm_features` (city, kind, geom, tags)
  + `device_tokens` (user_id, fcm_token). Geometries use SRID 4326, with CHECK constraints for city, crowd,
  status, stop_type, stars, hour, etc. User-owned rows cascade on user delete; `crowd_feedback` and
  `route_choices` have no user id.
- `alembic/versions/0001_initial.py`: creates the postgis and pg_trgm extensions, an IMMUTABLE
  `travel_immutable_array_to_string(text[])` (needed to trigram-index the `aliases` array) and all 19 tables.
  Indexes: GIST on every geom; GIN trigram on stop names and on gazetteer names + aliases; btree on request_id
  columns; headways PK (route_id, stop_id, hour, day_type). It ran against the compose Postgres
  (`0001_initial (head)`). A test checks that the models match the migrated schema (alembic compare_metadata,
  indexes included).
- `app/data/cache.py`: Redis async helpers with the exact keys and TTLs. Failures behave as cache misses, then
  Redis is skipped for a 5 s cool-down; rate counters fail open (0).
- `app/clients/model_client.py`, as in §10.1:
  - per-model USE_STUB flags; httpx with MODEL_TIMEOUT_MS per batch (`asyncio.wait_for`)
  - jsonschema validation of the response plus an item-count check; fallback to the stub on any error
  - warnings mapping as specified; `ModelResult {model, items, warnings, used_stub, model_version, latency_ms,
    error, is_rules}`
  - `predict_many` via `asyncio.gather`; model_call_log written as a background task that never breaks a call
- `app/data/retention.py`: `purge_old_plan_requests` (> 90 days, plan_results cascade),
  `purge_expired_plan_results`, `run_retention()` for the worker.
- Tests: 323 passed in the api container (`.\tasks.ps1 test-services`).
  - Integration tests: tables/extensions/revision, every declared index, models == schema, PostGIS distance +
    KNN + ST_DWithin, trigram on English/Marathi names, aliases and stop names, CHECK constraints,
    Delete-my-data cascade, retention, model_call_log insert, real Redis round trip/TTL/rate counter.
  - Unit tests: model client (flag→stub without HTTP, success, timeout/connect/500/non-JSON/bad
    schema/wrong count → stub + warning, 300 ms budget enforced, concurrency, logger failure) and the cache.
  - The Windows venv runs everything except the DB tests (they skip with the reason).
- CI now runs Postgres (PostGIS) + Redis service containers and `alembic upgrade head` before pytest.

## Phase 4 — data pipeline and loaders, Pune (done 2026-11-27)

Sources followed: Doc 1 §5–7, Backend Guide §11. No Transitland key and no osmium CLI on this PC, so the
documented fallbacks were built and marked.

**Download scripts.** All live in `ml/TravelAI/04_notebooks/data_download/`, use stdlib + httpx, and have a
README. Raw files are saved as `<name>_<YYYY-MM-DD>.<ext>` and never overwritten (`_dl.save_raw`). Typed sheets
are committed in `manual/`.

| Script | What it did on 2026-11-27 |
|---|---|
| `d1_gtfs.py` | Transitland REST v2 search plus download, unzip and validate. No key, so it ran the fallback `build_gtfs_pune.py`. |
| `build_gtfs_pune.py` | Built two valid feeds from `manual/pune/{stops,routes}.csv`. **pmpml**: 17 corridors, 60 stops, incl. **125** Hinjewadi Ph3 → Ph1 → Wakad → Aundh → University → Shivajinagar → **COEP** → Pune Station. **punemetro**: Purple PCMC–Swargate (14 stations) and Aqua Vanaz–Ramwadi (16 stations), sharing the Civil Court interchange. Headways 8–20 min, service 06:00–23:00, `shape_dist_traveled`, mr/hi names in `translations.txt`. Marked `is_built_from_published_data` in `raw/gtfs/README.md`, `feed_info.txt` and a marker file. |
| `d2_metro_rail.py` | Writes CSV templates (line, trip_no, station, sequence, departure_time, day_type) and converts a typed timetable into a GTFS feed. Pune–Lonavala station list typed; no timetable typed yet. |
| `d3_osm.py` | Found the Western Zone link on the Geofabrik India page and downloaded it (223 MB). Clipped Pune to `raw/osm/pune_2026-11-27.osm.pbf` (17.3 MB; osmium-tool in a Debian container). Overpass was at capacity, so a pyosmium engine was added and run in the official python:3.11-slim container: **9,158 Pune features** (lamps, police, hospitals, shops, lit ways, footways, kerbs, wheelchair, auto stands, colleges, stations, temples, malls, IT parks). |
| `d4_fares.py` | Fares typed from notices, then validated, into `processed/fare_rules.csv` (committed). |
| `d5_gazetteer.py` | 38 manual Pune landmarks (en/mr/hi plus aliases) and 1,487 OSM landmarks: 1,525 places. |
| `d6_weather.py` | Open-Meteo hourly precipitation + temperature_2m, Pune, Nov 2025–Oct 2026 (12 monthly files); `--daily` mode for a scheduled job. |
| `d7_holidays.py` | Maharashtra 2026: 22 public holidays, Bhaubeej (state offices only), Ganeshotsav, Palkhi and exam windows: 106 rows. |
| `d11_auto_stands.py` | 15 seed stands at transit hubs + 21 from OSM = 36; survey templates written. |
| `d12_safety.py` | Safety GeoJSON (7,906 features) + 500 m grid counts. |

**Fares.** The Phase 2 table was outdated, so the values were updated from press reports of the notices:

| Fare | New value |
|---|---|
| Pune auto | Rs 30 for 1.5 km + Rs 20/km from 1 Sep 2026 |
| Mumbai auto | Rs 27 + Rs 18.22/km |
| Mumbai taxi | Rs 33 + Rs 21.90/km |
| Pune Metro | slabs Rs 10–35 |
| PMPML | 5 km stages from Jun 2025 (Rs 10 per stage; reports conflict) |

Every row carries `verification` (`news` / `provisional`) and a `source_url`. The old table is now the
fixture-only demo table.

**Loaders.** In `scripts/`, each with `--dry-run` and a `write_conn(conn, …)` used by the integration tests:
- `load_gtfs.py`: PUN:/MUM:/NSK: prefixes, collision namespacing, stop_type (served mode / name / nearest OSM
  POI), hi/mr names from translations.txt, then the gazetteer.
- `build_headways.py`: median gap per route, stop, hour and day type; holiday rows copy Sunday.
- `load_fares.py`, `load_gazetteer.py`, `load_auto_stands.py`, `load_holidays.py`, `load_osm_features.py`.
- `seed_db.py`: u_demo, HMAC phone hash of 9999999999, default preferences, `college` = COEP saved place.
- `scripts/load_all.ps1` runs them in §11 order through the api container (`.\tasks.ps1 load`).

Loaded into the compose Postgres:

| Table | Rows |
|---|---|
| stops | 89 |
| routes | 19 |
| headways | 12,436 |
| fare_rules | 23 |
| gazetteer | 1,525 |
| auto_stands | 36 |
| holidays_events | 106 |
| osm_features | 9,158 |
| demo user | seeded |

**App data layer.**
- `app/data/gazetteer.py`: exact / alias / prefix / pg_trgm-style trigram search over name_en/hi/mr/aliases,
  transliteration (space-less compare, abbreviations, Devanagari digits, nukta), saved places ("college",
  "कॉलेज" → user's college), "near X" in en/hi/mr. One scorer is shared by the in-memory index and
  `search_db` (Postgres `%`/`<%` candidates, then re-ranked).
- `app/data/holidays.py`: is_holiday / event_flag / day_type.
- `app/data/headways.py`: prev/next gap, falling back to nearby hour, then route median, then none.
- `app/utils/geo.py`: haversine + GridIndex.
- `app/core/security.py`: hash_phone.

**Schema.** Migration **0002_saved_places** (additive; cascades on user delete) and `DEFAULT_WEIGHTS`.

**Demo check** (`scripts/check_demo_data.py` on the loaded DB):
- Bus leg confirmed: board PUN:125 at Hinjewadi Phase 1 (Shivaji Chowk) **229 m** from the origin, headway
  15 min, first trip after the walk **PUN:125_0750_01**, **38 min** to COEP Hostel (163 m from COEP).
- "college" → COEP; "दगडूशेठ" → Dagdusheth temple.
- Real fares differ from the demo: bus **Rs 40** (PMPML 2025 stages); Metro + auto **Rs 236** (auto 10 km to
  PCMC + Purple Line).

So `tests/fixtures/demo_gtfs/` holds the fixture-only dataset, which the e2e test uses. It contains route 125
trips from the built feed, a fixture-only Line 3 metro (Balewadi Stadium → Civil Court), the old fare table and
`expected.json`. With it: bus Rs 35 / 38 min / board 229 m, Metro + auto Rs 122 (over the Rs 100 budget).

**Tests: 438 passed in the api container** (1 skipped: the Phase 8 orchestrator demo). The Windows venv runs
423 and skips 12 DB/Redis tests.

| Test file | Covers |
|---|---|
| `test_data_download.py` | raw-file rules; built GTFS validity, routes, metro ends, headways, window and demo 125; validator; fare sheets + committed table = d4 build; holidays; OSM classification; rail timetable to GTFS; gazetteer merge |
| `test_loaders.py` | mini_gtfs: prefixes, modes, stop types, translations, POI stop types, collisions; headway medians and holiday copy; fares, gazetteer, holidays, OSM and seed parsing |
| `test_headways.py` | prev/next gaps and the fallback chain |
| `test_gazetteer.py` | COEP, college (saved and alias), 17 Dagdusheth variants incl. दगडूशेठ, landmarks in 3 languages, near-X parsing, language display, suggestion schema |
| `test_holidays.py` | is_holiday, event_flag, day_type |
| `e2e/test_demo_data.py` | the demo numbers on the fixture dataset, plus the bus leg on the real built feed |
| `integration/test_loaders_db.py` | loads + PostGIS / pg_trgm search + seed + reference tables, rolled back |

ruff, ruff format and mypy (strict) are clean.

## Phase 5 — OpenTripPlanner and route planner (done 2026-11-27)

Sources: Doc 2 §5 Agent 3, Backend Guide §9 Agent 3 and §12.

**OTP setup.**
- `routing/pune/build-config.json` declares feeds `PMPML` and `PUNEMETRO` (fixed feed ids, so ids map to
  `PUN:`), `pune.osm.pbf`, timezone Asia/Kolkata and a transit service window of -1 y / +2 y.
- `routing/pune/router-config.json` sets walk 1.33 m/s (= `WALK_SPEED_M_PER_MIN` 80), 5 itineraries, a 1 h search
  window, 2 min transfer slack, a 1 s street-routing timeout and a 3 s API timeout. OTP refuses to start if the
  street timeout is not shorter than the API timeout.
- `scripts/build_otp_graph.ps1` (`.\tasks.ps1 otp`):
  1. Copies the newest GTFS zip per feed (an operator feed wins over the built one) and the clipped OSM into
     `routing/pune/`.
  2. Runs the official `opentripplanner/opentripplanner:2.6.0` with `--build --save`: `graph.obj` is 24.5 MB
     and takes about 40 s.
  3. Starts the compose `otp` service (`--load --serve`, `-Xmx2g`, `mem_limit 3g`, TCP healthcheck, host port
     `OTP_HOST_PORT`).
  The script ran end to end on this PC. RAM figures are in `routing/README.md`: about 2.5 GB heap to build and
  1.5–2 GB to serve; Docker needs at least 4 GB.
- `.gitignore` now covers `routing/**` data. Makefile target `otp`.

**`app/clients/routing_client.py`.** An OTP GTFS GraphQL client (`/otp/gtfs/v1`) on one keep-alive httpx
client:

| Method | What it does |
|---|---|
| `plan()` | mode set, depart-after / arrive-by, numItineraries, searchWindow. Legs carry stops, intermediate stops, trip stop times, route / trip ids and the legGeometry polyline. |
| `departures()` | next N trips of a route at a stop, ascending, filtered to trips that reach the alighting stop (OTP returns newest first, and a route serves a stop in both directions). |
| `nearest_stations()` | nearest metro / rail stations. |
| `server_version()` | from `GET /otp/` (2.6 has no `serverInfo` in GraphQL). |
| `warm_up()` | run in the background at API startup (`app/main.py` lifespan, `OTP_WARMUP`). |

Failure handling: connection errors raise `OTPUnavailable`; timeouts and GraphQL errors raise `OTPQueryError`.
New settings: `OTP_TIMEOUT_MS` (400), `OTP_NUM_ITINERARIES` (5), `OTP_WARMUP`.

**Route planner (`app/agents/route_planner/`, async `run()`).**

Round 1 runs in parallel:
- walk, bus, rail (SUBWAY / RAIL as allowed), mixed transit (only when more than one transit mode is allowed)
  and CAR;
- the nearest stations to the origin and the destination.

The CAR result gives a direct **auto** and a direct **cab** journey.

Round 2 runs in the remaining budget:
- **auto + metro**: when the nearest station is beyond 1.2 km, a CAR leg to or from it is joined with a metro +
  walk plan from or to it. OTP drops these itself (worse than direct car), so the agent builds them. Metro
  departures the auto cannot catch are discarded.
- **next departures** for the top 3 transit options that have fewer than 3.

Conversion (`otp_client.py`):
- ids: `PMPML:S_2231` becomes `PUN:S_2231` (feed → city map);
- modes: SUBWAY → metro, RAIL → train, CAR → auto/cab;
- `stop_sequence` / `stops_total` from the trip stop times;
- O3 display fields: stop_name, lat, lon, route_short_name, one thinned polyline;
- intermediate stops on transit legs.

`dedupe.py`: same ordered non-walk legs (mode, route, boarding stop, alighting stop) count as duplicates. Other
runs of the same route become `alternatives` (own trip first, ascending). Results are sorted by arrival, given
ids `j_001`.., and capped at max_results (30). No LLM is used.

**Schema additions (optional fields, contracts re-exported).**
- `Leg.intermediate_stops`;
- `Leg.alternatives: [LegDeparture{trip_id, depart, arrive}]`, the "next 3 departures" for Agent 6;
- `RoutePlannerOutput.status / error_code / message / warnings`.

**Fallback.** OTP unreachable, or no journey at all, gives `status="error"` with code `routing_unavailable` or
`no_routes` and a retry message; the orchestrator (Phase 8) maps it to FinalResponse status=error. A single
mode-set timeout only adds a warning (`routing_partial:<set>`).

**Demo pair on the live Pune graph**, 191–255 ms warm with the real 400 ms budget:

| Journey | Legs |
|---|---|
| j_001 | auto 07:40–07:59 |
| j_002 | cab 07:40–07:59 |
| j_003 | walk 680 m → **PUN:125** 07:50–08:28 (Hinjewadi Ph1 → COEP Hostel) → walk; alternatives 07:50 / 08:05 / 08:20 / 08:35 |
| j_004 | auto to PCMC Metro 07:40–07:52 → **Purple Line** 08:00–08:28 → walk 133 m to COEP |

The 680 m is the street walk to the stop, which is 229 m in a straight line.

**Tests.**
- `tests/unit/test_route_planner.py`: 26 tests on recorded OTP responses in `tests/fixtures/otp/` (16 files,
  289 KB, recorded by `scripts/record_otp_fixtures.py`; replay helper `tests/otp_replay.py`). Covers conversion,
  display fields, PUN: prefixing, dedupe, next departures (merged and queried), direct auto / cab, auto + metro
  feasibility, mode sets, the cap, OTP down (fatal), one mode set timing out (not fatal), no routes and GraphQL
  errors.
- `tests/integration/test_otp_routing.py` (needs_services; skipped when OTP is down): the demo pair on the
  live graph and a warm call within budget.
- Totals: **467 passed in the api container** (1 skipped: Phase 8 demo); venv 454 passed, 14 skipped
  (DB/Redis). ruff, ruff format and mypy are clean.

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
- Phase 3 choices:
  - Additive columns: `bookings.created_at`; surrogate `id` keys on route_choices, crowd_feedback,
    trip_ratings, model_call_log, gazetteer, auto_stands, fare_rules, holidays_events, osm_features;
    `fare_rules.kind/max_km/base_km/source` (slab fares, provenance); `osm_features.tags`;
    `holidays_events.city` NULL = all cities.
  - Money columns are float (double precision), not numeric, so JSON stays plain numbers.
  - The `weather:{city}:{hour}` key uses the local date + hour (`weather:pune:2026-11-10T08`), because weather
    is date-specific; crowd/safety keys use hour 0–23 + day type (weekday/saturday/sunday/holiday).
  - `ModelResult.is_rules` is true when a rules version answered, either the local stub or ml-serving's own
    rules version. Estimate warnings key off it, so stub output served by ml-serving is still labelled.
  - The migration was rendered from the models with Alembic's renderer and then edited. Later schema changes get
    new revisions; `test_models_match_migrated_schema` fails on drift.
  - DB work in this Windows checkout runs in the api container (`.\tasks.ps1 migrate`, `.\tasks.ps1 test-services`,
    which mounts the repo at /srv). `sqlalchemy[asyncio]` adds greenlet, which Smart App Control allows.

- Phase 4 choices:
  - Typed sheets (`data_download/manual/`) are committed. `d*.py` copies each one into `raw/` with a date, so
    raw stays untouched. Processed outputs stay out of Git except `processed/fare_rules.csv`, which the stub and
    the ml-serving image read.
  - Demo numbers come only from fixtures. `processed/fare_rules.csv` now holds the D4 values; the Phase 2 fare
    tests and the demo use `tests/fixtures/demo_gtfs/fare_rules.csv` through the `demo_fares` fixture.
  - GTFS feeds are split by operator (`interim/gtfs/pmpml`, `punemetro`, later `pune_rail`), so a real feed or
    a typed timetable can replace one feed without touching the others.
  - The 125 trip IDs (`125_HHMM_01`) are keyed by the Phase 1 demo boarding stop, so the GTFS reproduces
    `PUN:125_0750_01`. Ph1 → COEP takes 38 min (your prompt). The Phase 1 demo fixture shows 46 min; it is
    illustrative and the e2e checks do not assert it.
  - New table `saved_places` (migration 0002) is needed for "college = COEP". `PHONE_HASH_SECRET` is a new
    setting: the phone hash is an HMAC, not a bare SHA-256.
  - Stop names are checked before OSM POIs when classifying stop_type: a stop named "COEP Hostel" is a college
    stop even if an IT office is closer.
  - Holiday rows in headways copy Sunday. Only `public_holiday` makes `is_holiday` true; Bhaubeej
    (`state_office_holiday`) does not.
  - `seed` and `load` in tasks.ps1 run in the api container (libpq is blocked in the venv). One integration
    test now scopes its stop search to its own rows, because real stops are loaded.

- Phase 5 choices:
  - `route_planner.run()` is `async` (the routing client is async); the other agents are still placeholders.
  - Auto + metro candidates are built by the planner, not OTP. OTP's car-pickup access returned only the direct car
    (the legacy `plan` API cannot set access mode separately, and OTP removes transit worse than car).
  - Next departures live on the leg (`Leg.alternatives`) rather than as separate journeys, so Agent 6 reads them
    where it needs them; duplicates from OTP feed them for free, and a departures query fills the rest.
  - The walk-only set is always queried. OTP returns nothing beyond its 2 h direct-walk cap (the demo pair is
    15 km), which is correct.
  - Bus distances are straight lines between stops, because the built GTFS has no shapes.txt (16.6 km for the
    125 ride vs 18.3 km of `shape_dist_traveled`). Fares use the leg's `distance_m` from OTP.
  - This PC's `.env` sets `OTP_HOST_PORT=8081` / `OTP_URL=http://localhost:8081` (the other stack holds 8080).

## Known issues

0. **(Phase 4) The demo date 2026-11-10 is Diwali Balipratipada, a Maharashtra public holiday**
   (officeholidays.com; GAD list). With holidays_events loaded, `day_type` for the demo is `holiday` and the stubs'
   hour band is off-peak. Phase 4 changes no behaviour (holidays are wired in Phase 7, and the e2e demo uses fixed
   stub data), but a decision is needed (see Needs from user).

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
   Workaround since Phase 3: host ports are configurable (`POSTGRES_HOST_PORT`, `REDIS_HOST_PORT`,
   `API_HOST_PORT`). This PC's local `.env` uses 5433 / 6380 / 8001, and this repo's own containers
   `multimodal-transportation-postgres-1` / `-redis-1` (fresh volumes) run there. The old-name containers on
   5432/6379 are untouched and still need removing (Needs from user).
5. (Phase 4) The Pune GTFS is **built from published data**, not an official feed:
   - stop coordinates are approximate (~100–300 m);
   - timetables are headway-based;
   - corridors C02–C17 use corridor codes because the PMPML route numbers were not verified (125 is from the
     spec);
   - Range Hill metro station is included; its opening status should be checked.
   Replace it with the PMPML GTFS when available (`d1_gtfs.py` does this automatically once
   `TRANSITLAND_API_KEY` is set and a feed exists).
6. (Phase 4) Overpass API servers were at capacity on 2026-11-27, and the osmium CLI is not installed on
   Windows. OSM features were extracted with pyosmium from the local Western Zone PBF in the official
   python:3.11-slim container. The Pune clip for OTP is made by `d3_osm.py --clip`, which runs osmium-tool in an
   official debian:bookworm-slim container when the CLI is missing. Output:
   `raw/osm/pune_2026-11-27.osm.pbf`, 17.3 MB, 2.19 M nodes. The "smart" strategy keeps ways that cross the box
   edge complete, so the data box is larger than the clip box.
7. (Phase 4) Fares:
   - PMPML stage values are disputed in press reports (Rs 10 vs Rs 5 steps).
   - Pune taxi, Nashik, BEST, Mumbai metro and suburban fares are still provisional.
   - The real Hinjewadi → COEP 125 fare is Rs 40 and the real Metro + auto is Rs 236. The demo's Rs 35 / Rs 120
     live only in `tests/fixtures/demo_gtfs/`.
8. (Phase 4) The 2026 holiday sheet has 22 public holidays; reports say the GAD list has 24. Lunar-calendar dates
   and exam windows are `provisional`.
9. (Phase 4) The safety stub still uses its 0.6 defaults. `processed/safety_features.csv` (the factors) is the ML
   person's step; Phase 4 delivers the raw OSM signals (osm_features, safety_grid).
10. (Phase 5) `test_predict_many_runs_concurrently` and the OTP latency test are timing-based. Their bounds
    leave room for a loaded Docker host, but very slow machines can still flake.
11. (Phase 5) OTP's first query after start takes about 1.5 s. The API warms OTP in the background at startup,
    so a request arriving in the first seconds can exceed the 400 ms budget. The planner then drops the slow
    mode sets with `routing_partial` warnings; the request still succeeds if any set answered.
12. (Phase 5) The built Pune GTFS has no shapes, so bus polylines are straight lines between stops and leg
    distances are shorter than road distances. A real PMPML feed with shapes.txt fixes both.

## Needs from user

- [ ] `PROMPTS_FULL.md` (phase list above is provisional).
- [ ] **Decide the demo-date holiday** (Known issue 0). 2026-11-10 is a public holiday (Diwali). Either the
      acceptance demo ignores holidays in DEMO_MODE (recommended: keeps the "weekday morning peak" story), or the
      demo date moves to a working Tuesday such as 2026-11-17.
- [ ] `TRANSITLAND_API_KEY` in `.env` (https://www.transit.land/documentation#signing-up-for-an-api-key), or a
      PMPML GTFS from the operator / data.gov.in. Same for BEST and Nashik before those phases.
- [ ] D4 fares: check `ml/TravelAI/04_notebooks/data_download/manual/fares/*.csv` against the official notices.
      Most important: the PMPML 2025 stage chart, the Pune Metro chart and the Pune taxi tariff. Then set
      `verification` to `official` and run `d4_fares.py`.
- [ ] D7: check the 2026 GAD holiday notification (24 days reported; 22 typed) and the lunar dates in
      `manual/holidays/maharashtra_2026.csv`.
- [ ] D2: type the Pune Metro timetable and the Pune–Lonavala suburban timetable into `manual/pune/` (templates in
      `raw/railways/`), or confirm that headway-based metro is enough.
- [ ] Real PMPML route numbers for corridors C02–C17 (`manual/pune/routes.csv`, column `number_verified`).
- [ ] Optional: an rclone remote named `gdrive` (`rclone config`) for `ml/scripts/sync_drive.ps1`
      (`.\tasks.ps1 sync-drive`). It skips silently until then.
- [ ] Contract sign-off: ML person reviews `contracts/models/` (especially the rank model shape and the
      `footpath_quality` enum); frontend reviews `contracts/agents/` and the `model_versions` placement.
- [ ] Stop/remove this repo's colliding containers, then start the renamed stack:
      `docker rm -f travel-agent-postgres-1 travel-agent-redis-1` then `.\tasks.ps1 up`.
- [ ] Optional: libpq for psycopg on Windows (PostgreSQL client via the EDB installer, `bin` on PATH) to run the DB
      tests in the venv. Not blocking: DB work runs in the api container (`.\tasks.ps1 test-services`) and in CI.
- [ ] Later phases: LLM provider + key, traffic API key, FCM key; Mumbai/Nashik GTFS, fares and gazetteer sheets.

## Doc checklists ticked

- Doc 2 §12 / Backend Guide §18: [x] Repo, folders and .env.example created.
- Contracts written (models + agents). "Signed off by both people" is still open: needs the ML person and the
  frontend developer to review `contracts/` (see Needs from user).
- Doc 1 §9: [x] Stub endpoints for all models working. Tooling for "registry.json and 06_serving_bundle updated
  after each approval" exists (`approve_model.py`).
- Doc 1 §9 (Phase 4): [~] D1, D3, D4 downloaded and validated.
  - D1: Pune fallback feed built and validated; the official feed needs the Transitland key.
  - D3: Western Zone PBF downloaded; Pune features extracted.
  - D4: typed and validated; 13 rows `news`, 37 `provisional`.
- Doc 1 §9 (Phase 4): [x] Licences recorded for every source used so far (`01_data/LICENCES.md`).
- Doc 1 §9: [ ] Drive folders created and shared. The rclone helper exists; it needs your `gdrive` remote.
- Doc 2 §12 / Backend Guide §18: [x] All stubs return the correct format and pass contract tests.
- Doc 2 §12: [x] Model client with fallback to stubs. Backend Guide §18: [x] Model client with fallback and
  model_call_log; [x] Database migrations, seed and GTFS load working (Phase 4: `scripts/load_all.ps1`, Pune).
- Frontend Guide §14 prerequisite: contracts/agents/*.json and fixtures are ready for type generation and the mock
  server.

## Phase 4 verification (2026-11-27, before Phase 5)

| Check | Result |
|---|---|
| 1. Pune GTFS | `raw/gtfs/pmpml_built_2026-11-27.zip`: stops 60, routes 17, trips 6,099, stop_times 51,435, calendar 3, all coordinates present, valid. `raw/gtfs/punemetro_built_2026-11-27.zip`: stops 29, routes 2, trips 992, stop_times 14,880, calendar 3, valid. Both built from published data. The validator now also rejects an empty calendar. |
| 2. Clipped Pune OSM | Was **missing**; fixed: `raw/osm/pune_2026-11-27.osm.pbf`, 17,347,516 bytes. |
| 3. DB (Pune) | stops 89, routes 19, headways 12,436, fare_rules 23, gazetteer 1,525, auto_stands 36, holidays_events 106, osm_features 9,158. |
| 4. Demo pair | Board PUN:125 at PUN:S_2231, 229 m from the origin; trip 125_0750_01, 38 min to COEP Hostel. Metro + auto possible: auto 10.3 km to PCMC Metro, Purple Line (PUN:PL) to Civil Court, walk 133 m to COEP (Rs 236 real; demo Rs 120 from fixtures). `check_demo_data.py` now proves the metro link from headways. |
| 5. pytest | api container: 439 passed, 1 skipped (Phase 8 orchestrator demo). Windows venv: 426 passed, 14 skipped (DB/Redis). A timing-flaky Phase 3 test (`test_predict_many_runs_concurrently`, 0.3 s → 0.45 s bound) was fixed. |
