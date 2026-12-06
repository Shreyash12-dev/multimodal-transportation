# PROGRESS

Last updated: 2026-12-06 · **Final status: v1.0.0, Phase 17 done**, plus the post-release fixes below
("Fixes after v1.0.0").
A demo-ready project on one PC, not a launched service.

- **Works:** door-to-door planning in three cities on rule-based models, ranking and explanation in en / hi / mr,
  next-bus and what-if, demo booking, delay alerts, crowd feedback, Delete my data; backend and app tests green;
  the Maestro chain passes on the web driver, on mocks and on the real backend.
- **Not done:** real trained models (all are simulated, none in production), a server, SMS logins, an LLM key,
  live bus / traffic feeds, anything on a physical phone, voice fast enough on this PC today, 60 fps with 30 cards,
  contract sign-off, native-speaker and legal review. See "Not done, and why".
- **CI on GitHub:** the run for this push has **not been seen** (private repository; `gh` is installed but not logged
  in). Every job was reproduced on this PC from a clean export and passed.

**Ports are fixed** (CLAUDE.md "Ports"): api 8001, postgres 5433, redis 6380, otp 8081, ml-serving 9001,
lang-service 9100, Expo 8082. Compose project `multimodal-transportation`. Do not change them.

## Phases

> **Provisional phase list.** `PROMPTS_FULL.md` is not in the repo. This list is built from the build orders in
> Backend Guide §16, Frontend Guide §11 and Doc 1 §8. Replace it with PROMPTS_FULL.md when that file is added.
> Your Phase 4 prompt was "data pipeline and loaders (Pune)", not the provisional auth phase: auth stays pending
> below, and the items Phase 4 delivered (load_gtfs, build_headways, gazetteer, holidays lookup, data download
> scripts) were removed from the later lines.
> Your Phase 6 prompt was the support API (auth, config, preferences, places, voice upload, feedback, admin,
> export_feedback). It closes the pending auth line; the last-mile agent moves to the next phase, and the items
> Phase 6 delivered were removed from the later lines.
> Your Phase 8 prompt also covered the Next-bus and What-If agent (provisional Phase 10) and the deterministic
> explanation templates in en/hi/mr with the number check (part of provisional Phase 11). Those items were
> removed from the later lines.
> Your Phase 9 prompt also covered the language service and voice path (provisional Phase 12) and the LLM
> explanation wording (provisional Phase 11).
> Your Phase 10 prompt was the booking demo, monitoring, alerts, push and the worker jobs (provisional Phase 13).
> Your Phase 11 prompt was the ML person's weeks 3-7 as code (provisional Phase 14).
> Your Phase 12 prompt was the frontend foundation and S01-S06 (first part of provisional Phase 15). Your plan
> puts the full Results screen in Phase 13 and Trips / Profile in Phase 14.
> Your Phase 15 prompt was Mumbai and Nashik (part of provisional item 17); your Phase 16 prompt was the rest.

- [x] 0 — Structure, config, tooling
- [x] 1 — Contracts (models + agents JSON Schemas) and Pydantic schemas, fixtures, contract tests
- [x] 2 — ML stubs (all 7) and ML serving service on :9000, registry rules folders, approve_model.py
- [x] 3 — Database (models, migration, retention), Redis cache, ModelClient with fallback + model_call_log
  (/v1/models/status built in Phase 6)
- [x] 4 — Data pipeline and loaders (Pune): D1–D12 download scripts, Pune GTFS fallback, loaders + load_all.ps1,
  gazetteer / holidays / headways lookups, saved places + demo seed, demo data fixtures, rclone helper
- [x] 5 — Routing: OTP 2.6 graph for Pune (routing/pune), routing_client (GraphQL), Route planner agent, dedupe
- [x] 6 — Support API: auth (demo OTP, JWT access + refresh), rate limiter, /v1/config, preferences + saved places,
  Delete my data, device token, /v1/places/suggest, voice upload + signed media, **feedback endpoint**, /health,
  /v1/models/status, /internal/live-events intake, export_feedback.py, frontend fixtures
- [x] 7 — Last-mile agent (walking, accessibility, auto variants) and Scoring agent (aggregate rules,
  weather / traffic clients, holidays wiring, sunset / night mode)
- [x] 8 — Decision agent (filter, Pareto, ranker, reasons, template explanation in en/hi/mr + number check),
  Next-bus and What-If agent (rule, peak hours, latest_safe_departure), LangGraph orchestrator, /v1/plan, e2e demo
- [x] 9 — Conversation agent (LLM parse, never-invent check, places, clarification), provider-agnostic LLM client,
  language service (ASR, translation, TTS), voice path, LLM explanation wording, language eval set
- [x] 10 — (delivered in Phase 8)
- [x] 11 — (delivered in Phase 9)
- [x] 12 — (delivered in Phase 9)
- [x] 13 — (delivered in Phase 10: booking demo, bookings list, alerts, Monitoring agent, live-events handler,
  FCM push, worker jobs incl. the nightly export schedule)
- [x] 14 — (delivered as your Phase 11: cleaning, features, simulated data, training, trained-model loaders,
  compare / approve, model swap)
- [x] 15 — Frontend I: Expo scaffold, generated types, mock server, i18n, S01–S06 (your Phase 12), S07–S08 (your
  Phase 13), S14 (your Phase 14)
- [~] 16 — Frontend II: S09–S10 (your Phase 13), S11–S13, S15–S16, push, offline, voice, i18n (your Phase 14);
  Maestro flows run on the web driver only (Phase 17), **never on a device**
- [~] 17 — Hardening: latency + caching, privacy review, observability, CI, deployment files (your Phase 16;
  Mumbai and Nashik were your Phase 15). Open: a real VM, a phone, an SMS provider
- [x] 18 — Final integration, checklists, README, demo script, tag v1.0.0 (your Phase 17)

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
     `OTP_PORT`, 8081).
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

## Phase 6 — support API (done 2026-11-27)

Sources: Backend Guide §6, §13; Frontend Guide §7 (and §5 S03/S04/S06/S14/S16, §8).

**Routers (all JSON, Bearer auth, error format `{error: {code, message}, request_id}`).**

| Endpoint | What it does |
|---|---|
| `POST /v1/auth/otp/request` | Validates and normalises the phone number. Stores only a keyed hash of the OTP in Redis (`otp:{phone_hash}`, 5 min). DEMO_MODE uses DEMO_OTP and returns `demo: true`. Max 5 sends per number per 15 min. Outside demo mode with `SMS_PROVIDER=none` it returns 503 instead of pretending to send. |
| `POST /v1/auth/otp/verify` | Max 5 wrong codes, then the OTP is discarded (429). Creates the user with `phone_hash` only (ON CONFLICT safe) plus default preferences. Returns an access JWT (15 min, HS256) and a refresh JWT (30 days). If Redis is down in DEMO_MODE, DEMO_OTP is still accepted. |
| `POST /v1/auth/refresh` | Rotation: the old refresh token is revoked. Presenting a revoked token revokes all of the user's tokens. New table `refresh_tokens` (migration **0003**). |
| `GET /v1/config` | No login. `show_p_on_time` = CALIBRATED_P_ON_TIME; `voice_enabled` = language service `/health` (cached 30 s); default weights; night profile; the 4 slider presets of Frontend §7; 3 cities with bounding boxes and map centres (from `app/utils/geo.py`). |
| `GET/PUT /v1/me/preferences` | Weights validated by `Weights` (6 keys, sum 1, else 422), `max_walk_m` default 800, language (stored on users), night_mode auto/on/off, voice_replies, optional `saved_places` {home, college, work}. Omitted = unchanged; an object replaces the set; points outside the three cities give 400 `outside_service_area`. |
| `DELETE /v1/me` | Delete my data: removes the users row. Cascades cover preferences, saved places, device and refresh tokens, plan requests/results, bookings, trip ratings and alerts; the user's voice files are deleted too. crowd_feedback and route_choices are untouched. Old tokens stop working at once, because get_current_user checks that the user row still exists. |
| `POST /v1/me/device-token` | FCM token, idempotent. |
| `GET /v1/places/suggest` | Gazetteer trigram search (`search_db`) together with saved places ("college", "कॉलेज" → saved college first). Only when both are empty does the Nominatim-compatible geocoder run (`app/clients/geocoder.py`). Results outside the boxes are dropped; a user lat/lon outside them gives 400 "We cover Pune, Mumbai and Nashik"; lat without lon gives 422. |
| `POST /v1/voice/upload` | Multipart `file`. The type comes from the bytes (RIFF/WAVE or ftyp M4A), not the client's content type (else 415). Max 5 MB (413, checked while streaming) and 30 s (422; WAV byte rate / M4A mvhd, moov may be at the end). Saved to `MEDIA_DIR/voice/<user_id>/<hex>.<ext>`. Returns `{audio_url, expires_at, duration_s, content_type}`. |
| `GET /media/{signed}` | HMAC-signed path + expiry (24 h). Bad or expired link gives 403; a deleted file gives 404. No login: the link is the credential, so the language service can fetch it. |
| `POST /v1/feedback` | Crowd Empty/Seats/Standing/Packed (else 422), city from the route_id prefix, inserted **without user id** (`app/agents/monitoring/feedback_store.py`). Optional rating, accepted only for the caller's own booking (else 404), goes to trip_ratings. Returns `{feedback_saved: true}`. |
| `GET /health` | db, redis, otp, ml and lang probed in parallel (500 ms each). Always HTTP 200; `status` is `ok` when db, redis and otp are up, else `degraded` (ml and lang have fallbacks). |
| `GET /v1/models/status` | Registry (ml-serving `/registry`, else local `registry.json`), USE_STUB flags, rules versions and, per model, the recent calls / stub rate / errors / avg latency / last version from model_call_log (`window_min`, default 60). |
| `POST /internal/live-events` | Service token (`X-Service-Token` or Bearer, constant-time compare). Validates `MonitoringInput` and returns 202 `{accepted, handled: false}`; the alert handler is wired later. |

**deps.py.**
- `get_current_user`: Bearer access JWT, type checked, user must exist; 401 with `WWW-Authenticate: Bearer`.
- `plan_rate_limit`: 30 per minute per user, `rate:{user}:{minute}`, 429 with `Retry-After`; fails open when
  Redis is down. Attached to `/v1/plan` in Phase 8.
- `require_service_token`.
- `cache_dep`, which tests override.

**Other pieces.**
- `app/core/security.py`: JWT create/decode (python-jose); OTP hash (HMAC keyed per purpose, bound to the
  phone hash); signed media links.
- Settings: production refuses dev or short secrets.
- `app/utils/audio.py`: format and duration checks (stdlib).
- `app/data/media.py`: save, resolve (path-traversal safe), delete per user, purge after 24 h.
- `app/data/users.py`.
- `app/clients/service_health.py`, `app/clients/sms_client.py` (placeholder that refuses).
- Errors: 413 `file_too_large`, 415 `unsupported_media_type`, 400 `outside_service_area`, 503
  `service_unavailable`; AppError can carry headers.
- Worker: `purge_voice_media_job` hourly (arq cron, also at startup). Compose: `mediadata` volume shared by api
  and worker.
- `scripts/export_feedback.py`: the rows *received* on one IST day (by created_at, so each row is exported
  once) go to `01_data/raw/crowd_feedback/crowd_feedback_YYYY-MM-DD.csv` with columns city, route_id, stop_id,
  time, crowd, could_board. Then `rclone copy` to `gdrive:TravelAI/01_data/raw/crowd_feedback/`. Skips the upload
  when rclone or the remote is missing; keeps an existing day file unless `--force`. Ran in the api container
  against the compose DB (0 rows today, header only; upload skipped: rclone not installed).
- Schemas (additive): `Preferences.saved_places`, `ConfigResponse.slider_presets`, `TokenResponse`,
  `VoiceUploadResponse` (+ auth/device request models); `NIGHT_WEIGHTS`, `SLIDER_PRESETS`. Contracts
  re-exported (`auth_tokens.json`, `voice_upload.json` new); fixtures `config.json` (now from the real response
  shape), `preferences.json` (+ saved places), `auth_tokens.json`, `voice_upload.json`.

**Tests.**
- `tests/integration/test_api_support.py` (needs_services) runs through httpx.ASGITransport, with the
  rolled-back DB session and real Redis. Covered:
  - OTP demo login: hash-only storage, single use, same user on re-login
  - wrong-code limit; phone validation
  - refresh rotation + reuse detection
  - 401 cases: missing, garbage, expired, refresh-as-access, deleted user
  - rate limit: 30 OK, 31st 429 + Retry-After, per user
  - service token
  - config
  - preferences round trip, saved-place replace/keep, 4 kinds of invalid weights rejected, saved place outside
    the cities
  - device token
  - places: COEP, "college" → saved college, Marathi name with Marathi display, outside area / lat-only / no
    auth, geocoder fallback (respx) with 24 h cache and the Delhi result dropped
  - feedback: stored without user id (column check), rating for own booking, bad crowd/city/empty, other
    user's booking
  - voice: WAV/M4A upload, signed URL fetch, tamper, 413 / 30 s / 415 (lying content type, MP3, text)
  - Delete my data: every user table empty, anonymous tables unchanged, tokens dead, voice file gone,
    re-signup is a new user
  - /health, /v1/models/status stub rate
- `tests/unit/test_support_utils.py` (runs in the venv): JWT, OTP hash, media links, WAV/M4A parsing, media
  store + purge, service area, presets, geocoder parse/policy/cache/throttle/errors, export CSV.
- Totals: **531 passed in the api container** (1 skipped: the Phase 8 demo). The venv: 493 passed, 39 skipped
  (DB). ruff, ruff format and mypy (strict) are clean. Migration 0003 is applied to the compose DB.

## Phase 7 — last-mile and scoring (done 2026-11-27)

Sources: Doc 2 §5 Agents 4–5; Backend Guide §9 Agents 4–5, §10.2, §10.3 (and §5 cache keys, §12 budgets and
fallbacks).

**Clients.**
- `app/clients/weather_client.py`: Open-Meteo hourly forecast per city centre (never a user location).
  - One call per city and day (`start_date` = `end_date`); all 24 hours go to Redis `weather:{city}:{hour}` (1 h).
  - Any failure gives the default, dry and 27 °C, which is not cached; a real error pauses the API for 60 s.
  - A request waits at most `WEATHER_TIMEOUT_MS` (300 ms). A slower fetch (a cold TLS connection takes 1–3 s)
    returns the default now and finishes in the background to fill the cache (one in-flight fetch per city-day).
  - Worker job `warm_weather_job` refreshes today and tomorrow for all cities every 30 min (and at startup), so
    plan requests normally read Redis.
  - Checked live in the container: the cold request got the default after 358 ms, the background fetch finished
    3.1 s later and the next request read 21.3 °C from Redis in 1 ms.
- `app/clients/traffic_client.py`: TomTom (`calculateRoute`, traffic=true) or HERE (routes v8) with
  `TRAFFIC_API_KEY`.
  - Cache `traffic:{from}:{to}:{slot}`: corridor ends rounded to 3 decimals, 15-minute slot, 15 min TTL.
  - Coordinates are sent rounded to 4 decimals; a future departure is sent as departAt / departureTime.
  - No key, provider `none`, timeout or a bad answer: distance / typical speed for the vehicle and hour band (the
    eta stub's `FALLBACK_SPEED`, one table for both) and the warning `traffic_unavailable`.
  - All corridors are queried concurrently within `TRAFFIC_TIMEOUT_MS` (300 ms).
- `app/clients/_tls.py`: one TLS context per process (building one costs about 0.5 s on Windows).
- `get_model_client()`: process-wide ModelClient, closed on API shutdown.

**utils.**
- `time.py`: `minutes_between`, `add_minutes`, `floor_to_minutes`, `local_hour`.
- `geo.py`: `encode_polyline` (Google's reference example passes both ways), `polyline_length_m`, PostGIS EWKT
  literals (`ewkt_point`, `ewkt_linestring`, lon before lat).
- `sunset.py`: `sunset(city, day)`, `night_mode_active(city, when, override)` (NOAA formula, already there).
- `i18n.py` skeleton: `t(key, lang)` with English fallback; every warning code, "estimate", "Demo ticket" and the
  night-mode banner in en/hi/mr. The explanation templates come in Phase 11.

**Reference data (`app/data/reference.py`, new).** One interface for what the agents read from Postgres/PostGIS:
holidays calendar, headways, `routes.bus_type`, nearest auto stand distance (KNN `<->` + geography distance),
OSM features within 25 m of a walk path (`&&` bbox prefilter + `ST_DWithin` geography), stop coordinates.
- One SQL statement per call for the whole batch (`unnest ... WITH ORDINALITY`).
- Never raises: an error gives empty results and a 10 s pause; a timeout (0.4 s) gives empty results without
  the pause.
- Holidays, bus types and headways stay in memory for 1 h.
- `warm_up()` runs at API startup (`REFERENCE_WARMUP`): the first connection of a process took 670–830 ms in the
  container, more than the request budget; warm queries take 5–9 ms.
- `StaticReferenceData` gives the same answers from memory (tests, fixed demo data in Phase 8).

**Last-mile agent (`app/agents/last_mile/`, async `run(LastMileInput) -> LastMileOutput`).**
- `walking.py`: walk distance = OTP's street distance of the walk leg, else the straight line x 1.3 (stop-only
  ends located from `stops`); time = distance / `WALK_SPEED_M_PER_MIN`.
- `accessibility.py`: per leg, from `osm_features` kinds footway, kerb, wheelchair, steps near the path.
  - step_free: False for steps, a raised kerb or wheelchair=no. True for a lowered / flush / rolled kerb or
    wheelchair=yes/limited with no blocker. Otherwise unknown (None), never guessed.
  - footpath_quality: worst of surface, smoothness and the wheelchair tag.
  - Metro legs are step-free (stations); bus, train, auto and cab legs are unknown.
- Auto variants. A first or last walk of a transit journey over the limit gets a copy `<id>_a` that takes an auto
  for it. The limit is the user's `max_walk_m`, else `AUTO_VARIANT_WALK_M` (1000 m): low walking as a soft wish
  only raises the walk weight.
  - Both journeys are kept, carry the same `variants` list (`walk_first_mile`/`auto_first_mile` and/or
    `walk_last_mile`/`auto_last_mile`), and the copy has `variant_of` = the original id.
  - If no single end walk is too long but the total walk is, the longer end walk is replaced. Walks under 300 m
    are never replaced, and no variant is made when auto is not in `modes_allowed`.
  - Auto leg times: the last mile leaves when the previous leg arrives; the first mile arrives when the walk did,
    so the same bus is caught. The ride comes from the traffic table; the pickup wait sits in
    first_mile / last_mile, not in the leg times.
- Every auto/cab first or last mile (variants, auto + metro, direct auto/cab) goes into **one lastmile batch**
  (pickup point, `nearest_auto_stand_m` from PostGIS (400 m when no stand is known), weather, is_holiday), then
  **one fare batch** (wait_min = the lastmile wait_p50).
- `first_mile` / `last_mile` describe the first and last leg when it is a walk, auto or cab leg, exactly as Doc 2.
  A single-leg journey has only first_mile. `is_estimate` is true when the fare is an estimate or the wait came
  from the rules version.
- If a batch fails, the journey is kept with a conservative generic fare and the `fare_is_estimate` warning.

**Scoring agent (`app/agents/scoring/`, async `run(ScoringInput) -> ScoringOutput`).**
- Context gathered concurrently: holidays (is_holiday, event_flag, day type), headways (prev/next bus gap,
  default 15 min), bus_type (default `standard`), weather per city and hour, live delay `live:{trip_id}` from
  Redis (else 0), traffic ETA per road leg.
- Model inputs exactly as §10.2, each built through the contract's Pydantic input model:
  - crowd: bus boarding stops;
  - delay: every transit leg, with the journey's slack_min;
  - eta: auto/cab legs with api_eta_min;
  - fare: every paid leg incl. the last mile, with the pickup wait for auto/cab;
  - safety: boarding and alighting stops at that leg's time, and each walk / road leg as a polyline.
- **One batch call per model**, all five concurrently. Identical items are sent once (a journey and its auto
  variant share the bus leg).
- Metro and train crowd: rule table by mode and hour band (O6), Mumbai suburban trains heavier, version
  `crowd-v0.1.0-mode-rules`, always `crowd_is_estimate`.
- Cache: crowd (`crowd:{route}:{stop}:{hour}:{daytype}`, 1 h) and safety (`safety:{entity}:{hour}`, 6 h; a walk or
  road segment's entity is a hash of its path) answers **from a real model** are cached, and hits are left out of
  the batch. Stub answers are not cached: the stub is faster than Redis, and a cached stub answer would hide a
  model switched on later.
- Never drops a journey. ModelClient already falls back to the stub; if a batch still cannot be used (an
  unexpected error, a wrong length, a leg the contract cannot express such as a bus leg without stop ids), the
  affected legs get conservative defaults and the matching estimate warning, with version `<model>-v0-default`.
- `aggregate.py`: the §10.3 rules, documented in its docstring (time p50/p90 with scheduled boarding and transfer
  gaps plus pickup waits, slack, p_on_time, worst-leg crowd, cab-only Low/0/1, min safety plus its factors (O4),
  walk sum, accessibility, cost sum + cost_is_estimate).
- `model_versions` per journey: only the models that journey used (crowd = the version of the worst leg).
- Night mode: `ScoringInput.night_mode` (ui override), else after sunset in the city of the first departure. The
  safety model always gets the real time; the night weights are applied by the decision step (Phase 8).

**Route planner change.** Walk, auto and cab legs now carry their own thinned polyline (`Leg.polyline`, O3, at
most 100 points) for segment safety and accessibility.

**Schema additions (optional fields, contracts re-exported: journey.json, final_response.json).**
`Leg.polyline`, `Leg.accessibility`, `MileSegment.wait_p90_min`, `Journey.variant_of`; agent I/O
`LastMileInput.max_walk_m / modes_allowed`, `LastMileOutput`, `ScoringInput.night_mode`, `ScoringOutput`.

**Live check (api container, live OTP + PostGIS + Redis, demo pair at 07:40 on a Thursday).** Last-mile + scoring
took 15 + 11 ms warm. Results:
- the 680 m walk to the PUN:125 stop got an auto first-mile variant (Rs 30, wait 6.4 min from the real stand
  distance of 146 m);
- every journey was scored, with no journey dropped;
- the warnings were the stub ones plus `traffic_unavailable` (no traffic key).

**Tests.**
- `tests/unit/test_aggregate.py`: 61 table-driven cases, every §10.3 rule with edge cases. Covers waits,
  negative slack, the curve at and beyond p50/p90 and p90 == p50, walk-only, mixed road + transit, cab-only and
  walk-only crowd, empty safety, unknown versus blocking accessibility.
- `tests/unit/test_last_mile.py`: variant creation (last, first, both, total-walk rule, 300 m floor, default
  limit, auto not allowed, walk-only and cab never), mile segments, **exactly one lastmile and one fare call**
  (spy), stand distance into the model, model errors keep every journey, accessibility rules and the OSM lookup,
  walking fallbacks.
- `tests/unit/test_scoring.py`:
  - **exactly one call per model** for a mixed candidate list (spy), and none for a model without items;
  - ml-serving down falls back to the stubs with the warnings; unusable batches get defaults and nothing is
    dropped;
  - §10.2 inputs: headways, bus_type, live delay, exam event, rain, holiday, slack with the last-mile wait,
    traffic ETA, pickup wait into the fare, stops and segments for safety;
  - metro rule table; cab-only metrics; contract validation of every ScoredJourney;
  - crowd/safety cache reuse for a real model and no caching of stub answers;
  - night mode (sunset, override both ways, real time to the safety model).
- `tests/unit/test_weather_traffic.py`: Open-Meteo parsing, one call per city-day with 24 cached hours, default +
  cool-down, timeout, disabled, API key, background fill after a slow fetch, warm_weather, the worker cron;
  TomTom / HERE parsing, the corridor/slot cache, departAt only for future times, fallbacks with
  traffic_unavailable.
- `tests/unit/test_reference_static.py`, `tests/unit/test_utils_phase7.py`, and
  `tests/integration/test_reference_db.py` (needs_services: KNN stand distance, ST_DWithin features, bus types,
  headways, stops, calendar, error handling).
- Totals: **701 passed in the api container** (1 skipped: the Phase 8 demo; 170 new). The venv: 660 passed, 42 skipped (DB). ruff, ruff format and mypy (strict) are clean.

## Phase 8 — decision, next-bus, what-if, orchestrator, /v1/plan (done 2026-11-27)

Sources: Doc 2 §5 Agents 1, 6, 7 and §8; Backend Guide §6 (POST /v1/plan), §8, §9 Agents 1, 6, 7, §12.

**Decision agent (`app/agents/decision/`, async `run(DecisionInput) -> DecisionOutput`).** Deterministic.

| Module | What it does |
|---|---|
| `filter.py` | In order: `over_budget` (cost > max_cost_inr), `too_late` (p50 arrival = first leg's departure + time_min_p50, after arrive_by), `over_walk_limit` (only when max_walk_m is in the constraints, i.e. stated or on the form), `low_on_time_prob` (p_on_time < min_p_on_time, only when arrive_by exists). The first violated check is the reason; every violation keeps its relative size for the no-result path. |
| `pareto.py` | Drops a journey another one beats on time p50, cost, crowd_score, safety, walk_m and p_on_time (at least as good everywhere, better somewhere). Removals are logged, not listed in `removed`. |
| `ranker.py` | Min-max normalisation (all equal -> 0), the exact score formula, rank by score (stable), then one `rank` item through ModelClient reorders. The answer is used only when it names the same journeys; shown scores stay the formula scores. |
| `reasons.py` (+) | cheapest / fastest / safest / least_crowded against all scored candidates (needs two or more), low_walk (<= 400 m), step_free (known true only), NNpct_on_time (>= 0.8). |
| `explain.py` | Facts list in code (display strings, rounded once), template text from `utils/i18n.py` in en/hi/mr filled only from the facts, `check_numbers()` (ASCII or Devanagari digits, 8:35 / 1,200 / 35.0 forms) and `choose_text()` for the Phase 9 LLM wording. p_on_time appears in the text only when CALIBRATED_P_ON_TIME. Removed journeys: the one closest to passing for each reason (at most two sentences). |
| `agent.py` | `select()` (filter, Pareto, formula; pure), `decide()` (no rank model: the node fallback), `run()`. No result: `ranked` = the 3 closest options (smallest total violation), every removed journey stays in `removed`, `no_result=true`, text "No route fits all your limits. Cheapest route is Rs 35, over your Rs 20 limit. Closest option: Bus 125." |

**Next-bus and What-If agent (`app/agents/next_bus_whatif/`).**
- `next_bus_rule.py`: the exact rule. High -> at least one level lower, extra wait <= MAX_EXTRA_WAIT_MIN, p_on_time_if_wait >= min_p_on_time, p50 arrival with the later bus <= arrive_by, cost <= budget, weights.crowd >= CROWD_WEIGHT_THRESHOLD (both from config). The first failing check gives a rule code (logged).
- `agent.py`: the top journey's first transit leg, when it is a bus. Trips: the leg's own trip plus `Leg.alternatives` (filled from OTP departures by the planner); OTP departures are queried here only when fewer than 3 are known. The first 4 trips get ONE crowd batch and ONE delay batch (scoring's §10.2 item builders; each trip has its own slack to the deadline). Live delay from `live:{trip_id}` shifts a bus; without any live data reason_code is `estimate_from_schedule` and the warning `live_bus_missing`. O3 fields on every bus.
- `whatif.py` + `peak_hours.py`: offsets 0, +20, peak (start of the current or next peak window of the city, the stub windows), after_peak (its end). The top journey is shifted and scored again together with the latest-safe-departure candidates in ONE Scoring-agent call. latest_safe_departure: candidates from (arrive_by - time_p50) back to now in 5-minute steps (wider for long windows, at most 24); the latest whose p_on_time meets min_p_on_time.
- Next-bus and what-if run concurrently; a failure leaves that part out.

**Orchestrator (`app/agents/orchestrator/`).** LangGraph StateGraph (langgraph 1.2):
`start -> (conversation -> clarify -> response) | route_planner -> (last_mile || transit_scoring) -> finish_scoring -> next_bus_whatif -> decision -> enrich -> response`.
- `state.py`: request, parsed, candidates, enriched, prefetch, scored, next_bus, what_if, decision, warnings and timings (reducers, so the parallel branches can both write), deadline, user context.
- `parse.py` (+): form -> ParsedRequest in code. Weights: sliders, else the night profile when night mode is on, else saved, else app defaults. min_p_on_time from config only when arrive_by exists. Clarification answers merge the partial parse (origin, destination, constraints the new input leaves open; never weights).
- Conversation node: placeholder until Phase 9. Text / voice -> `llm_parse_failed` + one clarification question in the user's language; the partial parse (user location as origin) goes to `partial:{request_id}` (10 min).
- Fork: `scoring.score_transit()` sends the crowd and delay batches for the planner's transit legs beside the last-mile agent; `scoring.run()` reuses every identical item (`ScoringDeps.prefetch`), so finish_scoring sends only lastmile-dependent work (fare, eta, safety and changed items).
- Node wrapper: per-node timeout (`core/timing.NODE_TIMEOUT_MS`, capped by the global 1.8 s deadline), any exception or timeout -> fallback + warning code (`routing_unavailable`, `lastmile_unavailable`, `scoring_fallback` = local stubs without DB/Redis/weather, `next_bus_unavailable`, `decision_fallback` = `decide()`), time in `timings`. What-if runs only with 500 ms of the deadline left. status=error only from the route planner (OTP down / no journeys).
- `enrich`: O3 stop coordinates, route_short_name, bus stop fields, one journey polyline.

**POST /v1/plan (`app/api/routes_chat.py`).** Rate limited (30/min). user_id from the token (body value ignored). `now` within 5 minutes of the server clock unless DEMO_MODE (400 `clock_skew`). Idempotent: a request_id that finished with status ok returns the stored response (`plans.load_plan`); another user's request_id is 409; a clarify or error row re-runs (the clarification answer / a retry). After the response: plan_requests + plan_results (24 h) upserted (`app/data/plans.py`, new) and `journeys:{request_id}` in Redis (2 h). model_call_log rows come from ModelClient with the request_id. `latency_ms` is the handler's time.

**Route planner fix.** When every OTP query timed out (OTP still warming up after an API restart), the planner said `no_routes`; it now answers `routing_unavailable` with the retry message.

**scripts/run_demo.py.** Demo login (DEMO_OTP), POST /v1/plan with the demo form (or `--text`, `--lang`, `--live`, `--json`), pretty print. Live run on the rebuilt api container (real OTP + PostGIS + D4 fares), warm:

| | |
|---|---|
| rank 1 | walk 680 m -> **Bus 125** 07:50-08:28 -> walk 112 m, **Rs 40**, 51 min, 98% on time |
| removed | Auto + Metro (about Rs 237), direct auto, direct cab: all `over_budget` |
| next bus | take_now, estimate_from_schedule, 4 trips |
| latency | 252 ms (first call after the restart: see Known issue 21) |
| explanation | "Best: Bus 125, 790 m walk. Rs 40, about 51 min, arriving around 8:31 AM. That is before your 9:00 AM deadline. Auto + Metro was removed: about Rs 237 is over your Rs 100 limit." |

**Tests (88 new).**
- `tests/unit/test_decision.py`: each filter code and boundary, reason order and violation size, Pareto per criterion and ties, normalisation incl. all-equal, the exact formula, rank model reorder / mismatch / failure / stub, reason codes, number parsing and check, template numbers subset of facts in en/hi/mr with and without calibration, schedule wording, no-result (budget and deadline) in 3 languages.
- `tests/unit/test_next_bus.py`: the rule (wait, two levels lower, all 8 take_now branches, inclusive boundaries, no deadline/budget), peak windows for 3 cities and the next day, offsets and labels, safe-departure candidates and pick, shifting, one crowd + one delay batch for 4 trips, per-trip slack, live delay, OTP departures fill, no bus leg, ONE scoring call for what-if + safe departure, failures leave parts out.
- `tests/integration/test_orchestrator_chain.py`: the chain on the **recorded OTP fixtures** with stub models and real fares, OTP down, the fork's prefetch (finish_scoring sends no crowd/delay), text -> clarify -> form answer with the same request_id, partial constraints merged (no-result message), weights from sliders / saved / night profile, scoring exception -> stub fallback, slow last mile -> timeout, deadline nearly spent (what-if skipped) and passed (every fallback, still a ranked answer), planner exception, no_routes in Hindi.
- `tests/e2e/test_demo_request.py` (un-skipped): the acceptance demo as input_type form on `tests/fixtures/demo_gtfs` (`tests/demo_planner.py`): status ok, **Metro + auto Rs 122 removed as over_budget**, **Bus PUN:125 + walk Rs 35 rank 1**, explanation numbers in the facts (en, hi, mr), next bus and what-if, latency < 2 s (about 30 ms), no-result message.
- `tests/integration/test_api_plan.py` (needs_services): the demo through the API with rows in plan_requests / plan_results / model_call_log and Redis journeys, body user_id ignored, idempotent retry (one orchestrator run) and 409 for another user, clock check, clarification answer reusing the request_id, 401 / 422.
- `tests/unit/test_route_planner.py`: every query timing out -> routing_unavailable.
- Totals: **789 passed in the api container** (0 skipped); the venv: 743 passed, 46 skipped (DB/Redis). ruff, ruff format and mypy (strict) are clean.

## Phase 9 — conversation agent, language service, explanations (done 2026-11-27)

Sources: Doc 2 §5 Agent 2; Backend Guide §9 Agents 2 and 7 (explain), §12 fallbacks; Frontend Guide §9.

**LLM client (`app/clients/llm_client.py`).** Provider-agnostic (`LLM_PROVIDER` none | anthropic | openai,
`LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`).
- `json_call(system, user, schema)` (structured output validated with jsonschema) and `text_call`.
- Never raises and never retries: any failure (off, timeout, HTTP / network, refusal, `max_tokens`, invalid
  JSON, schema mismatch) returns None and the caller falls back.
- anthropic: the official SDK (`AsyncAnthropic`, `max_retries=0`), `output_config.format` json_schema,
  `output_config.effort` = `LLM_EFFORT` (low); default model `claude-opus-5-5`.
- openai: any OpenAI-compatible `/chat/completions` endpoint over httpx (`response_format` json_schema, strict);
  `LLM_MODEL` is required.
- Budgets: `LLM_PARSE_TIMEOUT_MS` 600 and `LLM_EXPLAIN_TIMEOUT_MS` 900, with a hard `asyncio.wait_for` cap
  over the whole call.

**Conversation agent (`app/agents/conversation/`).** All 8 steps of Backend Guide §9 Agent 2:

| Module | What it does |
|---|---|
| `asr.py` | Our own signed voice link is read from the media store and sent as the file (the language service never needs to reach the API); any other URL is passed on. Failure gives None, then "please type" plus `asr_unavailable`. A transcript below `ASR_MIN_CONFIDENCE` (0.3) gets the same question plus `asr_low_confidence`, and the transcript is still echoed. |
| `translate.py` | Only with `LLM_TRANSLATE_INPUT` (an English-only parser model). Gazetteer names found in the text are sent as `protected_terms`; place names always come from the original text. |
| `prompts/parse_system.md` + `parser.py` | Strict JSON extraction schema: place text as written, `HH:MM` times, stated limits, avoid / only modes, soft wishes per weight key, confidence. Rules: hard limits go to constraints, soft wishes to weights, never invent, keep original place names. Examples in en, hi, mr, Hinglish and Marathi, incl. "near Dagdusheth", "college" / "कॉलेजला" and a non-request. |
| `geocode.py` | Saved label or gazetteer exact (any script, "near X" / "X जवळ" / "X ke paas" stripped), then prefix / trigram, then the geocoder (400 ms, city boxes), then one clarifying question. Two close candidates far apart: "Did you mean A or B?". Glued Marathi / Hindi case endings ("कॉलेजला", "स्वारगेटहून", "Swargate se") are retried without the ending. Back end: Postgres `search_db` (300 ms), else the in-memory gazetteer. |
| `agent.py` | Places: no origin stated means the user's location; one question per missing or unknown place, destination first, in the user's language. Weights: sliders win, else night profile / saved / defaults scaled by the soft wishes (high x2.5, low x0.4). Never-invent, then `min_p_on_time` from config only with `arrive_by`. Confidence = LLM x weakest place match x ASR. A clarification answer fills the asked slot (a bare place answers "where to?") and keeps the earlier limits; the LLM gets `previous_question` and `known` (place names only, never coordinates). `not_understood()` = LLM failed: `llm_parse_failed` plus one question. |

Never-invent (`app/utils/numbers.py`, new):
- Every limit the LLM returns must be in the user's own words, else it is dropped (logged).
- Numbers read: ASCII and Devanagari digits, number words in en / hi / mr and Latin spellings, multiplied forms
  (सौ, दो सौ, शंभर, दोनशे, दीडशे, do sau, donshe, 1.5k).
- Times read: साडे / सवा / पावणे, साढ़े / सवा / पौने, half past / quarter past / to, "in N minutes".
- An hour that belongs to a fraction word is not also a whole hour: "साडे नऊ" allows 9:30, never 9:00.
- English words that look like numbers ("no", "do", "sat") never count.
- Walking: "don't want to walk much" only raises the walk weight. `max_walk_m` is hard only when the user said
  a number (metres or km) or has a saved limit.

**Orchestrator.**
- The conversation node runs the real agent. Its timeout is 900 ms, plus `ASR_TIMEOUT_MS` for voice. The ASR
  time is added to the 1.8 s deadline, so voice is not penalised.
- LLM failure with a `form` in the request: the form / slider values are used (+ `llm_parse_failed`).
- New `explain` node after decision: `explain.word()` asks the LLM for 2-3 sentences in the user's language
  from the facts list (`prompts/explain_system.md`), capped by the deadline's remaining time minus 100 ms.
  - The text is used only when `check_numbers()` passes. The check covers digits in both scripts, Rs / ₹ forms
    and number words ("पस्तीस", "चाळीस").
  - Otherwise, or past the deadline, the en/hi/mr template stays.
- TTS when the user's `voice_replies` is on, for the explanation and for a clarification question. It starts as
  soon as the text is final, and the response waits only for what is left of the deadline: `audio_url` if
  ready, else null and the task is cancelled. Audio goes to `MEDIA_DIR/tts/<user>/` (signed link, purged after
  24 h, removed by Delete my data).
- `FinalResponse.transcript` (+) echoes the voice transcript (contract re-exported).

**Language service (`lang_service/`, compose profile `lang`, host port 9100).** Image built (4.7 GB, CPU torch).

| Endpoint | Engine |
|---|---|
| `POST /asr` (file or audio_url, language_hint) | faster-whisper, `ASR_MODEL_SIZE` small, int8 on CPU; the hint is passed as the language; confidence from segment log-probs |
| `POST /translate` (protected_terms) | IndicTrans2 distilled 200M en->indic and indic->en with IndicTransToolkit; hi <-> mr through English; placeholders mask place names and are restored even when the model glues them to a word |
| `POST /tts` -> `/audio/<id>.wav` | Indic Parler-TTS (installed in the image, `TTS_ENGINE=parler`), fallback espeak-ng; files expire after 24 h (hourly purge) |
| `GET /health` | 503 only when ASR failed to load |

- Lazy model loading with background preload (`LANG_PRELOAD`). A model that cannot load answers 503
  `model_unavailable`, and the API falls back.
- `download_models.py` and `README.md` cover the CPU / GPU requirements (about 3 GB RAM without Parler-TTS,
  6-7 GB with it).
- Live check of the container (TTS_ENGINE=espeak):
  - TTS en / mr gave WAVs; a path-traversal request got 404.
  - Whisper small loaded and transcribed the English TTS clip in 2.4 s ("Best. Plus 125. R.S. 35. About 56
    minutes.", confidence 0.59). The robotic espeak Marathi clip came back as noise (confidence 0.06), which led
    to the confidence floor above.
  - IndicTrans2 answered 503: the repositories are gated (Needs from user).
- Live check through the rebuilt API with the language service up (no LLM key):
  - voice upload -> plan -> the transcript is echoed, a clarification is asked, and the question is spoken
    (signed WAV served);
  - Marathi text -> a clarification in Marathi;
  - Marathi form -> ok in 417-1088 ms, with the Marathi template explanation and its TTS `audio_url` ready
    within the budget.

**Language evaluation (Doc 1 D15 step 3).**
- `scripts/build_language_eval.py` writes `tests/fixtures/language_eval.json`: **345 queries** (en 71, hi 70, mr
  70, Hinglish 67, Marathi-English 67, incl. 25 fully hand-written). They are built from hand-written patterns
  and Pune landmarks in each script, with budgets / deadlines in spoken forms. Each has the expected origin,
  destination, budget, deadline and whether a question is expected.
- `tests/fixtures/llm_recorded/parse_responses.json` holds **synthetic** parser answers (what a correct LLM
  returns), clearly marked, because no LLM key is configured. CI replays them, so the eval measures the code
  after the LLM:
  - result: **100 % on every field and language**;
  - this says nothing about a real LLM yet.
- `scripts/record_llm_responses.py` records real answers, and `LANG_EVAL_LIVE=1` runs the eval live.
- `tests/unit/test_conversation_eval.py` prints accuracy per language and per field, writes the report to the
  pytest cache and asserts >= 0.95 (0.9 live). It uses the committed manual gazetteer, so local runs and CI
  measure the same thing.
- Gazetteer `normalise` / `compact` / `trigrams` are now memoised. That cut the eval from 32 s to about 4 s; the
  1,525-row memory fallback now resolves in 80-220 ms.

**Tests (213 new).**
- `test_numbers.py`: digits, words, multipliers, clock words in 3 languages, fraction hours, English
  look-alikes.
- `test_llm_client.py`: Anthropic request shape (schema, effort, no retries, timeout), refusal / max_tokens /
  invalid JSON / schema mismatch / error / timeout -> None, the OpenAI-compatible request and failures,
  disabled.
- `test_conversation.py`:
  - the demo text;
  - never-invent (11 cases incl. Devanagari digits, नऊ, साडे नऊ, पौने दस, do sau, an invented 150), relative
    deadline, walk km / saved limit, depart time, modes;
  - places in 3 scripts, clarification in en / hi / mr, unknown place, no location, geocoder as last resort;
  - a clarification answer filling the asked slot (no coordinates sent), LLM failure / off, Devanagari never
    English;
  - weights (wishes, sliders win, night);
  - voice with a real WAV through the ASR client (the file is sent, the transcript echoed, "नऊ" read), ASR down,
    low confidence (the LLM not asked);
  - translation with protected terms.
- `test_lang_service.py`: the endpoints with fake models (ASR with and without a hint, 413 / 422, 503 +
  health, masking incl. a glued placeholder, hi -> mr pivot, TTS write / serve / traversal / 24 h purge,
  espeak fallback).
- `test_orchestrator_language.py`:
  - the demo as text end to end, Marathi clarification;
  - LLM failure with form (form used) and without (clarify);
  - voice with a 2 s ASR (deadline moved, what-if still ran, transcript echoed);
  - LLM wording accepted in en / hi / mr, wrong numbers or number words -> template, deadline spent -> no LLM
    call;
  - TTS ready -> audio_url, slow -> null + cancelled, off without voice_replies, a clarification question
    spoken.
- `test_conversation_eval.py`, plus a TTS media test (signed, purged, Delete my data).
- `conftest.py` keeps every test offline from a real LLM whatever `.env` says.
- Totals: **914 passed in the api container** (0 skipped); the venv: 868 passed, 46 skipped (DB/Redis). ruff,
  ruff format and mypy (strict) are clean.

## Phase 10 — booking, monitoring, worker, push (done 2026-11-27)

Sources: Doc 2 §5 Agents 8-9; Backend Guide §9 Agents 8-9, §10.5, §11 step 7, §13; Doc 1 §6 D6, D8, D9.

**Booking (Agent 8, `app/agents/booking/`, `app/api/routes_booking.py`).**
- `POST /v1/book`:
  - The plan comes from plan_results by request_id + journey_id. 404 when the plan is missing, expired (24 h),
    another user's, or the journey is not one of its recommendations.
  - A confirmed booking of the same plan option is returned again (safe retry).
  - booking_id is `b_` + 8 hex; qr_payload `TKT|booking_id|journey_id`.
  - valid_from = first departure - 10 min; valid_to = arrival + max(30, p90 late tail) + 30 min. Both are
    rounded outwards to whole minutes.
  - total = cost x passengers. `is_demo` is always true (no payment or operator integration; tickets always say
    Demo).
  - Writes bookings (with the journey snapshot) and route_choices (request_id, chosen journey, rank, weights; no
    user id).
- `GET /v1/bookings?when=upcoming|past|all` and `GET /v1/bookings/{id}` (own only, else 404). Each booking
  carries `journey`, `phase` (upcoming / active / past) and `rated` (S15 "Rate this ride"); these are optional
  contract fields (re-exported).
- Migration **0004_booking_journey** (additive) adds `journey` JSONB, `route_ids` / `trip_ids` (GIN-indexed),
  `arrive_by` and `city` to bookings, plus an index on valid_to. Applied to the compose DB.
- Booking immediately after planning works: `/v1/plan` persists after the response, so `/v1/book` waits up to
  3 s for an in-flight save of that request_id in this process (`app/data/plans.py`). The live check found this
  race.

**Monitoring (Agent 9, `app/agents/monitoring/`, `app/api/routes_alerts.py`, `/internal/live-events`).**
- `alerts.py`:
  - A delay of 5 min or more on a leg the user has not finished alerts every **active** booking on that route.
    Active = confirmed, from 60 min before valid_from until valid_to.
  - The message is in the user's language (en / hi / mr), with the route as the app shows it ("Bus 125",
    "बस 125"); the delay is rounded up to 5 min. The same message is never stored twice for a booking.
  - `suggested_action: rebook` when scheduled arrival + delay is after the user's `arrive_by`; otherwise none.
- `agent.py`:
  - `run()` handles live events, plus crowd feedback in the same input.
  - `sweep()` reads Redis `live:{trip_id}` (GTFS-Realtime) on the trips of every active booking.
  - `deliver()` pushes **after** the alerts are committed and deletes tokens FCM rejects.
- `/internal/live-events` (service token): runs the agent, commits, pushes in the background. Answers
  `{accepted, handled: true, alerts, feedback_saved}`.
- `GET /v1/alerts?booking_id=`: the unread alerts of one of the caller's bookings, oldest first, then marked
  read (S13 polls every 30 s). Another user's booking -> 404.

**Push (`app/clients/push_client.py`).** FCM HTTP v1 with a Firebase service account.
- The client signs an RS256 JWT with the account's key, exchanges it for an OAuth2 token (scope
  firebase.messaging, cached about 1 h) and sends one message per device token. The data values are strings
  (type, booking_id, alert_id, suggested_action).
- `FCM_SERVICE_ACCOUNT_FILE` empty -> logged no-op. Unregistered tokens are reported back and deleted.
- The legacy `FCM_SERVER_KEY` stays only so old .env files load.

**Worker (`worker/`, arq, timezone IST, compose service `worker` with Postgres + Redis and a bind mount of
`ml/TravelAI/01_data/raw`).**

| Job | When | What |
|---|---|---|
| `warm_weather_job` | hourly | weather cache for today + tomorrow, all cities |
| `weather_archive_job` | 00:20 | D6: yesterday's 24 h per city -> `raw/weather/weather_<city>_<date>.csv` (same columns as d6_weather.py) |
| `traffic_poll_job` | every 15 min | D9: `worker/corridors.json` (Pune 15 from the gazetteer, Mumbai 12, Nashik 10 approximate) -> rows timestamp, corridor_id, api_eta_min, distance_km in `raw/traffic/traffic_<city>_<date>.csv`. **Only real TomTom / HERE answers**: no key -> skipped |
| `live_bus_poll_job` | every minute | D8: GTFS-Realtime per operator (`GTFS_RT_FEEDS`, `app/clients/gtfs_rt.py`) -> vehicle rows (timestamp, vehicle_id, route_id, trip_id, lat, lon) in `raw/live_bus/`; trip delays -> Redis `live:{trip_id}` (10 min). No feed -> skipped |
| `monitoring_sweep_job` | every 2 min | live trip delays on active bookings -> alerts -> pushes |
| `nightly_export_job` | 02:10 | yesterday's crowd_feedback (D10) and **anonymised route_choices** (D16: hour, weekday, chosen journey, rank, six weights; no request id, user id or timestamp) -> raw files -> `rclone copy` (skipped when rclone / the remote is missing) |
| `retention_job` | 03:00 | plan_results past expiry, plan_requests older than 90 days |
| `cache_warmup_job` | 04:30 | §11 step 7: crowd per (bus route, stop, hour) from headways and safety per (stop, hour) for today, 500 items per batch, cached until the end of each hour; only for models not on their stub (scoring never reads cached stub answers), never caching a stub fallback |
| `purge_voice_media_job` | hourly | voice uploads and TTS files older than 24 h |

`scripts/export_feedback.py` gained the route_choices export (`export_day()` is shared with the worker). The
traffic client now also returns the route distance (`corridor_route`).

**Live checks.**
- The worker on the rebuilt image ran the startup jobs (weather for 3 cities), skipped the live-bus poller (no
  feed) and ran the monitoring sweep against Postgres (0 alerts).
- Running the daily jobs once by hand in the worker container:
  - nightly export: both files written to the host raw folder; uploads skipped because rclone is not in the
    image;
  - weather archive: 24 rows per city;
  - traffic: skipped (no key);
  - retention ran; cache warm-up skipped (models on stubs).
- API, with the demo user on the demo pair:
  - plan -> book at once: 200, `b_6b792744`, Rs 40, valid 07:30-09:29 (before rounding), phase past;
  - retries return the same booking;
  - the bookings list and lookup work, and an unknown plan is 404.
- Two demo bookings now exist in the compose DB from this check.

**Tests (57 new).**
- `test_booking_monitoring.py`:
  - ticket ids and window, phases;
  - alert rules (threshold, rounding, rebook vs informative, hi / mr messages, a finished leg, push data);
  - FCM: no-op, a real RS256 signature verified against the public key, send URL / headers / string data, an
    unregistered token reported, token cache, auth failure;
  - GTFS-Realtime parsing and config;
  - the plan-save wait.
- `test_worker_jobs.py`:
  - traffic rows (one failing corridor skipped, appended, no rows without a key) and the corridor config (10-20
    per city);
  - live bus rows + `live:` cache with TTL, one operator failing, off without feeds;
  - weather archive (never rewritten, one city failing);
  - nightly export columns (route_choices anonymised) and the upload calls, files kept on a re-run;
  - cache warm-up: skipped on stubs, TTL until the end of each hour, past hours skipped, a stub fallback never
    cached;
  - retention, the schedule, append_csv.
- `tests/integration/test_api_booking.py` (needs_services):
  - booking rows and the route_choice (no user id), safe retry;
  - 404 for an unknown journey, another user's plan and an expired plan; 422 payment mode;
  - lists and lookup, rating -> rated;
  - live events -> alerts (no repeat, rebook in Marathi), pushes with the device token, `/v1/alerts` then empty,
    other users 404, the service token;
  - feedback through live events; the sweep from Redis `live:`;
  - Delete my data removes bookings and alerts while route_choices stay.
- Updated: the Phase 6 service-token test (real handler answer), the DB revision pin (0004), the weather cron
  (hourly).
- Totals: **952 passed in the api container** (0 skipped); the venv: 896 passed, 56 skipped (DB / Redis). ruff, ruff format and mypy (strict,
  now including `worker/`) are clean.

## Phase 11 — ML training pipeline (done 2026-11-28)

Sources: Doc 1 §3, §4, §7, §8; Backend Guide §10.4. `PROMPTS_FULL.md` is not in the repo, so the phase was
checked against your Phase 11 prompt and those doc sections.

> **All trained models are trained on SIMULATED data (`is_simulated=true`, versions `v0.2.0-sim`).** Their
> metrics show that the pipeline works. They say nothing about real-world accuracy. `registry.json`
> (production) still points at the rules versions.

**Cleaning (`ml/TravelAI/04_notebooks/cleaning/`).** `clean_crowd_feedback.py` (Empty / Seats -> Low,
Standing -> Medium, Packed -> High), `clean_traffic.py` (corridor polls + sample trips),
`clean_live_feed.py` (actual - scheduled arrival within 80 m of a stop), `clean_lastmile_survey.py`,
`build_safety_labels.py` (survey ratings, else the OSM proxy; assumptions A1-A7 in
`00_docs/safety_label_assumptions.md`). No real rows exist yet except the proxy labels.

**Features and data (`ml/training/`).**
- `features/` turns one contract input item into one row; training and ml-serving use the same code.
  `build.py` writes `02_features/<model>_features_<date>.parquet` and `<model>_feature_list.json`.
- `simulate.py` (seeded) builds contract-shaped items from the real Pune GTFS, gazetteer, auto stands, OSM
  grid, D6 weather and D7 holidays. Labels come from the stub rules plus effects the rules miss, plus noise.
- `datasets.py` uses real rows only when there are at least MIN_REAL (crowd 500, delay 2,000, eta 1,000,
  lastmile 300, safety 200, ranker 1,000); never a silent mix.

**Training (`train_<model>.py` + `04_notebooks/training/*.ipynb`; `.\tasks.ps1 ml-train` runs everything).**
Results on the same 1,000 held-out **simulated** cases (reports in `05_logs/compare/`):

| Model | Algorithm | Primary metric: stub -> trained | Better |
|---|---|---|---|
| crowd | LightGBM classifier + load_pct regressor | macro F1 0.739 -> 0.816 | yes |
| delay | LightGBM quantile p50 / p90, p_on_time from them | mean pinball 0.854 -> 0.844 | yes (barely) |
| eta | LightGBM on actual / API ratio | MAE 5.18 -> 4.06 min | yes |
| lastmile | LightGBM wait p50 / p90 + availability | wait MAE 4.79 -> 4.27 min | yes |
| safety | LightGBM on OSM aggregates | Spearman 0.22 -> 0.97 (against our own proxy) | yes |
| ranker | LightGBM LambdaRank | top-1 0.648 -> 0.622 | no |

Latency for a batch of 30 is under 11 ms per trained model in-process (limit 200 ms).

Version folders hold the model files, `metadata.json`, `metrics.json`, `feature_list.json`, input / output
schemas, `encoders.json`, `test_cases.jsonl` and `comparison.json`. Model files, encoders, test cases and
plots are **not in Git**; a fresh clone rebuilds them with `.\tasks.ps1 ml-train`.

**Serving.** `ml/serving/models/trained.py` loads LightGBM versions from the registry. A missing or corrupt
file, an exception, a timeout (150 ms) or a contract-breaking output falls back to the rules version. The
ml-serving image now includes LightGBM and `ml/training/features`.

**Approval (`approve_model.py`).** A trained version needs a `comparison.json` saying it is better. Simulated
models are refused for production; `--stage staging` writes `registry_staging.json`
(`ML_REGISTRY_FILE` selects it). Staging holds crowd, delay, eta, lastmile and safety `v0.2.0-sim`; the
ranker is not staged and the rank stub stays live.

**Backend changes.**
- A `-sim` model version keeps the `*_is_estimate` warning (`ModelResult.is_estimate`).
- The next-bus node budget went from 300 to 450 ms: with ml-serving down it equalled the model timeout, so
  the node gave up before the stub fallback.
- Swap procedure: `docs/MODEL_SWAP.md` and `deploy/compose.model-swap.yml`. Checked live with
  `USE_STUB_CROWD=false`: trained crowd served (14-22 ms, 0 errors), stub fallback with ml-serving stopped,
  and rollback.

**Review fixes before commit.** A "Medium" crowd answer could return load_pct 80 (the High band) because of
rounding; real safety survey rows produced a one-point route, which the contract rejects; a run-time cache was
saved into `encoders.json`. All fixed, the first two with tests.

**Tests.** `.\tasks.ps1 test-services` now runs in a `tests` container (`deploy/Dockerfile.test`: API + ML
runtime) with ml-serving up, so the ML, model-swap and live serving tests run in Linux.
- Totals: **1025 passed in the Docker test container (0 skipped)**, two full runs in a row; the venv: 969
  passed, 56 skipped (DB / Redis). ruff, ruff format and mypy (strict, now including `ml/training`) are clean.
- New: `tests/unit/test_ml_training.py`, `tests/contract/test_model_swap.py` (Backend Guide §10.4 steps 2-5),
  `tests/integration/test_ml_serving_live.py`. CI installs `ml/requirements-train.txt`.

## Phase 12 — frontend foundation and S01–S06 (done 2026-11-29)

Sources: Frontend Guide (all of it); your Phase 12 prompt. Details: `frontend/README.md`.

**Stack.** Expo SDK 58 (`expo` 58.1, React Native 0.88, React 19.3) with TypeScript 6, expo-router,
TanStack Query, Zustand, i18next (en / hi / mr), Noto Sans + Noto Sans Devanagari, expo-audio,
expo-secure-store, expo-location, expo-notifications, MMKV with an AsyncStorage fallback.

**Map choice.** No Android SDK on this PC, so no MapLibre development build: `react-native-maps` with an
OpenStreetMap `UrlTile` on phones (runs in Expo Go) and Leaflet on web, both behind `src/maps/MapPicker`.

**Built.**

| Part | Contents |
|---|---|
| `src/types/generated` | 16 contracts -> TypeScript (`npm run types`; a test fails when they are stale). Auth request bodies are typed by hand (no contract file) |
| `mocks/` | copies of the 18 backend API fixtures (`npm run fixtures`) and simple handlers for every endpoint; `npm run mock` or `USE_MOCKS=true` |
| `src/api` | base URL from the Expo host (port 8001), `localhost` on web, `API_BASE_URL` override; Bearer token; one shared silent refresh on 401, then login; 429; 6 s timeout (voice upload 15 s); offline / unreachable / timeout told apart; plan, booking, feedback, places, auth, voice, alerts, user |
| `src/store` | session (secure store), prefs, plan (last routes and recent places cached) |
| `src/utils` | weights, format (₹, ~, Devanagari digits, IST per language), time (+05:30, `r_` ids), model labels, request builder, sunset |
| Components | WeightsSheet, ConstraintChips, ClarifyBubble, WarningsBanner, EmptyOrErrorState, PermissionDialogs, EstimateTag, CrowdBadge, VoiceButton, LoadingStages, MapPicker |
| Screens | S01-S06; Results shows a summary of the raw response; Trips and Profile are placeholders (Profile has Log out) |

**Verification (2026-11-29).**
- `npm test`: **140 passed** (9 suites: weights, format and time, model labels and codes, request building incl.
  the backend's demo form fixture, S05 on the mock handlers, ClarifyBubble, client 401 refresh, contract test,
  translations / contrast / stores). `npm run lint`, `tsc --noEmit` and `expo-doctor` (20/20) are clean.
- `.\tasks.ps1 test-services`: **1025 passed** in Docker. No backend code changed.
- Web in headless Edge, mocks (English light, Marathi dark): onboarding to log out; the demo sentence gives the
  fixture result (Bus 125 Rs 35 first; Metro + auto Rs 120 over budget).
- Web against `http://localhost:8001`:
  - demo login `9999999999` / `123456`, preferences saved (saved place "college" kept);
  - search "college" -> COEP Technological University first (the saved place); "COEP" -> the same;
  - demo sentence -> `clarify` + `llm_parse_failed` (no LLM key) -> "Use the form instead" -> same request_id ->
    `ok`: **Bus 125 + walk Rs 40 first**, about 51 min, arriving 8:31; Auto + Metro (about Rs 237) over budget.
    With a 500 m walk limit the plain bus is removed too and Auto + Bus 125 (about Rs 70) ranks first;
  - Voice tab with a fake browser microphone and the language service up: WAV upload -> Whisper heard
    "I need to reach college by 9am." -> clarifying question;
  - the first plan right after an API restart answered `no_routes` (known issue 21); the app showed the error
    state;
  - second login skips setup; offline banner with Send disabled; a refused refresh returns to login; the 6th
    code request in 15 minutes shows "Please wait".
- CORS preflight from `http://localhost:8082` passes (already configured), and `/health` answers on the PC's
  network IP.
- Android: the Expo manifest served on the network IP carries `hostUri <PC-IP>:8082`, and the Android bundle
  builds with the native map / recorder files. **Not run on a phone** (known issue 45).

### Open the app on an Android phone (Expo Go)

1. On the phone, install Expo Go for **SDK 58** from https://expo.dev/go.
2. Phone and PC on the same Wi-Fi, or the PC connected to the phone's hotspot.
3. On the PC, from the repo root:
   `docker compose --profile routing up -d --wait postgres redis otp api` then `.\tasks.ps1 seed`
4. `cd frontend; npm start` (port 8082). Scan the QR code with Expo Go. No IP is typed anywhere: the app uses
   the PC address it was loaded from, port 8001. Without a backend: `npm run mock`.
5. Log in with any mobile number and `123456` (`9999999999` has the saved "college"). Switch on **Demo time**
   at the bottom of Plan, pick the destination, and use the Form tab (until there is an LLM key).
6. If the app opens but cannot reach the server, try `http://<PC-IP>:8001/health` in the phone's browser
   (`ipconfig` shows the IP). If it does not answer, run in an **administrator** PowerShell:

```powershell
New-NetFirewallRule -DisplayName "Travel API 8001" -Direction Inbound -Protocol TCP -LocalPort 8001 -Action Allow -Profile Private,Public
New-NetFirewallRule -DisplayName "Expo dev server 8082" -Direction Inbound -Protocol TCP -LocalPort 8082 -Action Allow -Profile Private,Public
```

Windows already has "allow" rules for Docker Desktop Backend and Node.js on public networks on this PC, so the
two rules may not be needed. `Public` is listed because this PC's Wi-Fi is marked public.

### Adding the LLM key later

In `.env` set `LLM_PROVIDER=anthropic` and `LLM_API_KEY=...` (or the openai-compatible settings), then
`docker compose up -d api`. The app needs no change: text and voice requests are then parsed instead of always
ending in a question.

## Phase 12.5 — design system and visual polish (done 2026-11-29)

Source: your Phase 12.5 prompt. Rules for later phases: CLAUDE.md "Design rules". No API call, contract, port or
backend file changed.

**Built.**

| Part | Contents |
|---|---|
| `src/theme` | Pune Street palette (light / dark), badge pairs, metro line colours, sizes, radius, type scale, motion, one shadow level; Mukta 400 / 500 / 600 (replaced Noto Sans) |
| `src/components/ui` | Button (primary, cta, secondary, ghost, danger; loading), IconButton, Card, Chip, Badge, Tag, ModeBadge, SegmentedTabs, BottomSheet, Input, SearchBar, OtpInput, SliderRow, ListItem, SwitchRow, Stepper, Header, Screen, EmptyState, Illustration, Skeleton, Toast, PageDots, AppText, Icon |
| Icons | Material Design Icons only; walk, bus, metro, train, auto (rickshaw), cab |
| Screens | S01 illustrated cards with page dots; S02 three large choices; S03 six-box code entry; S04 preset chips and sliders, skeleton, saved toast; S05 "Where to?" hero, start / destination card with swap, example chips, yellow main button, animated loading stages; S06 search bar, skeleton, empty state; Results / Trips / Profile restyled |
| Motion | screen transitions, press scale, sheet slide, stage and dot animation (react-native-reanimated); off with "reduce motion" |
| Illustrations | own flat SVG drawings (react-native-svg) |

**Verification (2026-11-29).**
- `npm test`: **150 passed**; `tsc --noEmit`, lint and `expo-doctor` clean; `.\tasks.ps1 test-services`: 1025
  passed.
- `design.test.ts`: the specified colours, AA contrast of every text / fill pair in both modes, 3:1 control
  edges, touch sizes, and no colour or size literal outside `src/theme`.
- Browser tour of 30 screen states on mock data in **en, hi, mr x light, dark** (390 px), Marathi at 320 px,
  with reduced motion, and with enlarged text (Marathi 320 px x1.5, Hindi 360 px x2, capped as the app caps it).
  An automatic check per screen (off-screen or clipped or spilling text, targets under 44 px, unnamed controls,
  non-Mukta text) reports nothing; it was tested against planted faults. Fixed on the way: clipped tab labels at
  large text, SVG props breaking on web, a double focus ring, off-centre segment labels, a toast over the main
  button, a press animation that undid disabled dimming. The tour script is a scratch tool, not in the repo.
- Real backend through the dev server on 8082: login to results to log out, Bus 125 Rs 40 first. The first plan
  after an idle spell timed out in the route engine (Retry worked, and that answer lacked the metro option:
  `routing_partial`).
- Android bundle builds from that server with the new fonts, drawings and components.
- **Phone (Expo Go): not checked.** No Android tooling here.

### Phone check (yours)

Restart the dev server first (`cd frontend; npm start -- --clear`): new packages were added. In light and dark
mode, in all three languages, check: fonts (Devanagari marks not cut), the drawings, the six code boxes, sliders,
bottom sheets, the swap button, the map, loading stages, the toast; then the phone's largest font size, "remove
animations", and TalkBack on Plan.

## Phase 13 — frontend decide flow: S07–S10 (done on web 2026-11-29)

Sources: your Phase 13 prompt; Frontend Guide §4–§8. Display only: the app ranks, filters, scores and prices
nothing. No backend code, port, contract or field name changed.

| Screen / part | Contents |
|---|---|
| S07 `results.tsx` | FlashList of `JourneyCard`s with pull-to-refresh and a Refresh button; language switch; summary chips; priorities sheet; explanation card (speaker only with `audio_url`); warnings banner; Ranked / Removed / What-if tabs; next-bus strip on option 1; no-route state with Raise budget and Edit weights |
| `JourneyCard` | rank, score, mode strip with durations, p50 and "up to p90", cost (`~` when estimated), crowd, seat chance, walk, safety, on-time chance or "Leave by", reason chips |
| S08 `route/[journeyId].tsx` | map (Leaflet on web, react-native-maps on a phone), leg timeline, details with safety factors and accessibility ("Unknown" if missing), first / last-mile cards, "How we estimated this", Compare variants, Book |
| S09 `nextbus.tsx` | sheet route: up to 4 buses, Wait / Take banner with the reason, "Schedule based" tag and softer wording, Take this bus / Wait for next |
| S10 `whatif.tsx` | sheet route: a tab per departure, latest safe departure, "Use this time" -> form request -> fresh Results |
| `booking/[journeyId].tsx` | placeholder with the Demo label (S11 is not built) |
| Logic | `utils/replan.ts` (request builder), `utils/results.ts`, `utils/route_geometry.ts`, `hooks/useReplan.ts` |
| UI kit | new `CardList`, `DataRow`, `SheetScreen`; map line tokens in `theme/` |
| i18n | all new strings, next-bus reason codes and model names in en / hi / mr |

**Verification (2026-11-29).**
- `npm test`: **241 passed** (91 new); `tsc --noEmit`, lint and `expo-doctor` clean; `.\tasks.ps1 test-services`:
  **1025 passed**.
- Web (headless Edge) against the real backend on 8001 with Demo time on, in en (390 px), hi (390 px) and mr
  (320 px, dark): chat sentence -> clarifying question (no LLM key) -> Form -> Results: **walk > Bus PUN:125 >
  walk, Rs 40, rank 1**; three routes under Removed as **"Over budget"**; the explanation names Auto + Metro
  (Rs 237) -> route detail with the map -> next-bus sheet from the route and from Results -> What-if -> "Use this
  time" (+20 min) -> new results. Also: the no-route state (budget Rs 20) and Raise budget, new priorities,
  language switch, deep links to `/nextbus` and `/whatif`. The automatic screen check (off-screen or clipped
  text, targets under 44 px, unnamed controls, non-Mukta text) reported nothing; no console errors or warnings.
  The tour script is a scratch tool, not in the repo.
- Android bundle builds from the dev server.
- **Phone (Expo Go): not checked.**

### Phase 13 phone check (yours)

Restart the dev server (`cd frontend; npm start -- --clear`; new package `@shopify/flash-list`). Plan the demo
with the Form tab, then check: scrolling and pull-to-refresh on Results, the route map (tiles, lines, stop dots,
the two pins), both sheets (open, close, back button, their place above the tab bar), the language switch, the
largest font size and TalkBack on a card.

## Phase 14 — frontend complete: S11–S16, push, offline, voice, i18n (done on web 2026-11-29)

Sources: your Phase 14 prompt; Frontend Guide §5, §8, §9, §12. No backend code, port, contract or field name
changed. New package: `react-native-qrcode-svg`.

| Screen / part | Contents |
|---|---|
| S11 `booking/[journeyId]` | journey summary, passengers 1–4, per-person and total cost, payment "Demo", permanent red "Demo only: no real payment", Confirm → `POST /v1/book`; 404 → "This plan has expired" + Plan again; disabled offline |
| S12 `ticket/[bookingId]` | QR of `ticket.qr_payload` (error level H), booking id, validity, passengers, total; diagonal "DEMO TICKET" watermark with no way to switch it off; saved on the phone, opens offline |
| S13 `trip/[bookingId]` | timeline with the leg under way (or next) marked by words, icon and fill; alerts polled every 30 s while the screen is open and kept on the phone; "Find another route" re-plans from the current location to the trip's end with the booked limits |
| S14 `feedback/[bookingId]` | one card per bus leg, four large answers, then Yes / No (two taps send); optional stars, with the answer or alone; sends only `route_id`, `stop_id`, `time`, `crowd`, `could_board` (+ rating) |
| S15 `trips` | upcoming and past bookings with status, route, "Rate this ride" where missing; saved copies without internet |
| S16 `profile` | language, saved priorities, walking limit, night mode, voice replies, distance units, notifications, About (estimates, demo tickets, consent text and date, data credits), Log out, Delete my data with confirmation |
| S05 | "Rate your last ride" opens the feedback screen; night profile shown after sunset; Voice tab opens with its own message when voice is off; offline state links to saved tickets |
| Voice | transcript shown as editable text (question state and Results), speech-recognition warnings in words, recording deleted from the phone after upload; speaker button only, never autoplay |
| Push | permission on request, FCM token → `POST /v1/me/device-token` in an Android development / store build; tapping a notification opens the trip; otherwise logged and polling continues |
| Offline | cached results, trips, tickets and alerts; actions that need the server are disabled with a reason; queries resume by themselves |
| Other | model sheet explains each number; all new strings in en / hi / mr; one minute / hour is singular in hi and mr; version 0.14.0 |

**Verification (2026-11-29).**
- `npm test`: **342 passed** (101 new); `tsc --noEmit`, lint and `expo-doctor` (20/20) clean.
  New tests cover the booking request, the watermark in every ticket state and language, the offline ticket, the
  two-tap feedback and its exact payload (nothing personal), the 30 s poll and rebooking, trip history, settings,
  Delete my data confirmation, voice states, night priorities, push registration, offline states, that every
  translation key used in code exists, and that new controls have screen-reader names.
- `.\tasks.ps1 test-services`: **1025 passed**. A first run had 1 failure,
  `test_live_events_carry_crowd_feedback`, because the browser checks' crowd rows were still in the database
  (known issue 77); it passed once they were removed.
- Browser tour of S11–S16 on mock data at **360 px**: en light, hi light, mr dark, mr light with text ×1.5, hi
  dark with text ×2. The automatic check (off-screen, clipped or spilling text, targets under 44 px, unnamed
  controls, non-Mukta text) reported nothing; no console errors or warnings. The QR code of each ticket was
  decoded from the screenshot, through the watermark.
- Web against the real backend (dev server 8082, API 8001), with a throwaway user, departing now:
  - booking for 2 passengers: Rs 80, `is_demo`, QR decoded to the backend's payload;
  - `POST /internal/live-events` (service token, Bus 125, 45 min) → 202, 1 alert; **on S13 28 s later** by the
    poll, with the backend's message and "Find another route" (arrive-by threatened); the re-plan from the
    browser's location answered `ok`. A first run without an arrive-by showed the alert without the button;
  - saved ticket shown offline, and after a reload with the API blocked;
  - feedback saved (crowd row without a user id), preferences saved (saved places untouched);
  - Delete my data: nothing sent before confirming; then the user, bookings, plan requests, tokens, rating and
    alerts were gone from the database, the anonymous crowd row stayed, and the phone kept nothing.
- Voice on web with the language service up (espeak TTS) and a synthetic spoken clip as the microphone: upload
  (4.9 s WAV) → `clarify` with the transcript and question audio → no playback until the speaker button →
  corrected text sent as a new request. With the service down the Voice tab showed its message.
- `e2e/full_demo.yaml` replayed on web by a scratch interpreter (same test ids and steps): **mock 68 steps and
  real backend 80 steps passed**. This is not a Maestro run.
- Android bundle builds (export and dev server). **Phone (Expo Go): not checked.**
- The test rows written to the dev database (3 test users, 2 crowd taps, 3 route choices, 1 demo booking) were
  removed, so nightly exports carry none of them. The language service was stopped again.

### Phase 14 phone check (yours)

Restart the dev server (`cd frontend; npm start -- --clear`; new package) and use Expo Go on the same Wi-Fi or
hotspot. With **Demo time off**, between about 06:00 and 22:00:

1. Plan to "college" with the Form tab and an **Arrive by** about 75 minutes ahead; book a bus route for 2.
2. Ticket: QR readable by another phone's camera, watermark visible. Open the trip.
3. Send the delay event (command in `frontend/README.md`); the alert appears within 30 s; try Find another route
   (allow location).
4. Airplane mode with the app open: Trips → ticket still shows; Plan says offline; turn it off and it recovers.
5. Feedback: two taps, then stars. Profile: change settings, units, language.
6. Voice (start the language service): record, correct the transcript, press the speaker.
7. Delete my data with a **test number** (not 9999999999, the seeded demo user).
8. Largest font size, TalkBack on the ticket, trip and feedback screens.

## Phase 15 — Mumbai and Nashik (done 2026-11-29)

Sources: your Phase 15 prompt (plan agreed with its three recommendations); Backend Guide §11; Doc 1 §5–§7.
No contract, field name or port changed.

### Routing: one graph for all three cities

| Graph | graph.obj | Build peak (container) | Serving |
|---|---|---|---|
| **all (used)** | 62 MB | 1.74 GiB with a 3 GB heap, 1.45 GiB with 2 GB | 1.09 GiB after a short load, **1.27 GiB after two hours**, `-Xmx1536m`, limit 2 GiB |
| pune | 25 MB | 1.10 GiB | 0.78 GiB seen in Phase 5 |
| mumbai | 32 MB | 1.20 GiB | not measured |
| nashik | 5 MB | 0.54 GiB | not measured |

- Docker here has 7.6 GiB, about 2 GiB of it in use when planning started. The combined graph fits well inside
  that, uses one JVM and stays on port 8081, so it was chosen over three servers.
- `routing/{all,pune,mumbai,nashik}/`; `.\tasks.ps1 otp [city]`; the build script prints the container's peak.
- The routing client picks the router by the origin's city box; `OTP_URL_PUNE / _MUMBAI / _NASHIK` move a city
  to its own server (empty = `OTP_URL`).
- Healthchecks: compose passes only when every expected feed is loaded; `/health` reports
  `checks.otp.cities.<city>`.

### Built

| Part | Contents |
|---|---|
| City settings | `app/utils/cities.py`: boxes, centres, peaks, feeds, metro / train crowd tables, places autos may not run, planner budget. Fares, corridors, gazetteer, stands and holidays stay data. Sunset is computed per city |
| Data scripts | `d2b_osm_lines.py` (stop order from OSM relations), `build_gtfs_city.py` (feeds `best`, `mumbai_metro`, `mumbai_rail`, `nashik`); `build_gtfs_pune.py` takes per-route service hours and places unlocated stops (Pune feeds are identical apart from the version date); typed sheets for both cities; `load_all.ps1` (all cities, downloads in Docker) |
| Route planner | trips must start and end in one city (`cross_city`, `outside_service_area`, message in en / hi / mr); Mumbai searches trains and metro separately with an 800 ms budget (node timeout 600 → 1000 ms) |
| Autos | none offered inside Mumbai's island city (planner and last-mile variants) |
| Fares | a slab still `provisional` in D4 now sets `is_estimate` (so `fare_is_estimate` and `~`) |
| Places | a match in the user's city sorts first; the destination is looked up near the chosen origin; the offline gazetteer holds all three cities |
| Worker | weather and traffic already covered all three; now tested. Nashik CBS, Satpur and Dwarka corridor ends were up to 900 m off and were moved (no rows had been collected) |
| App | city from the chosen start, else the phone, else the destination; map centre, search bias, fallback start and en / hi / mr examples per city; "We cover Pune, Mumbai and Nashik" outside; a form trip between cities is stopped with a message |

### Loaded into the compose Postgres

| Table | Pune | Mumbai | Nashik |
|---|---|---|---|
| stops | 89 | 336 | 132 |
| routes | 19 | 35 (23 bus, 6 metro, 6 train) | 8 (bus) |
| headways | 12,436 | 31,799 | 17,116 |
| fare_rules | 23 | 23 | 9 |
| gazetteer | 1,525 | 2,505 | 370 |
| auto_stands | 36 | 105 | 11 |
| osm_features | 9,158 | 16,667 | 721 |

holidays_events: 120 rows (state-wide plus Pune exams, Mumbai and Nashik events).

### Data quality per city

**Pune** — unchanged from Phase 4. The demo pair gives the same candidates on the combined graph.

**Mumbai** (box widened to 72.77–73.15, 18.89–19.32)
- Metro: lines 1, 2A, 2B (open section), 3, 7, 9 (open section), 77 stops. Order and positions from OSM.
- Suburban: Western slow and fast (Churchgate–Bhayandar), Central slow and fast (CSMT–Kalyan), Harbour
  (CSMT–Panvel and CSMT–Goregaon), 74 stops. **Not included:** beyond Bhayandar (Virar) and Kalyan, Trans-Harbour,
  Nerul–Uran, Vasai–Diva, AC and first-class fares.
- Bus: **only 23 routes** of BEST's hundreds: 8 numbered routes mapped in OSM and 15 corridors (M01–M15) that I
  compiled from general knowledge; 11 typed stop positions are approximate. No NMMT, TMT or MBMT buses.
- **Every timetable is an assumption:** headways, speeds and service hours were not read from any timetable.
- Fares: auto and taxi from reports of the 1 Sep 2026 tariff; BEST up to 10 km from two outlets, longer slabs
  from one (`provisional`); metro one provisional table for all lines; suburban provisional.
- Marathi stop names on 215 of 336 stops, Hindi on 209. Gazetteer: 43 typed places, the rest OSM.

**Nashik** — the thinnest data
- 8 Citilinc routes (201I, 203I, 151T, 251, 207A, 107, 104, and 145 cut at the city box) of the 84 listed by
  **a third-party timetable app (BusKosh)**; its terms were not checked. Frequencies and first / last buses are
  from those pages; running times are assumed.
- Stops: 51 from OSM, 13 typed approximately, **68 of 132 interpolated** between their neighbours (they can be
  several hundred metres off, so walks to them are unreliable).
- No metro and no local rail. Trimbakeshwar is outside the box.
- OSM is thin: 721 features, no street lamps, 2 lit ways.
- Fares: auto from a report of the 6 Jul 2026 tariff (night surcharge assumed); bus and cab provisional.
- More estimate warnings than elsewhere, as expected.

**All cities:** the safety stub still shows its default 0.60 everywhere (known issue 9); road times use typical
speeds (no traffic key); crowd on metro and trains is a rule of thumb, not a measurement.

### Verification (2026-11-29)

- `.\tasks.ps1 test-services`: **1110 passed** (0 skipped; the live OTP tests ran against the combined graph).
  ruff, ruff format and mypy (strict) in the test container: clean.
- Frontend: `npm test` **350 passed** (8 new), `tsc --noEmit` and lint clean, `expo-doctor` 20/20.
- New tests: `test_cities.py`, `test_city_routing.py`, `e2e/test_city_samples.py` (recorded OTP answers of the
  combined graph, full metrics for every candidate), live city samples in `test_otp_routing.py`, worker coverage,
  `frontend/__tests__/cities.test.tsx`. The Pune acceptance demo passes unchanged.
- Live API on the combined graph, form requests, 25 Nov 2026 08:00:

| Trip | Options | Time |
|---|---|---|
| Andheri → Bandra Kurla Complex | auto; bus M01; train + bus M02; metro 1 + 3 (+ auto); cab | 0.5–1.0 s |
| Nashik CBS → Nashik Road station | auto; cab; bus 203I (the planner also finds 201I and 107 + 151T) | 0.3–1.0 s |
| CSMT → Gateway of India | bus M07; cab; walk (**no auto**) | 0.2 s |
| Andheri → COEP | error with the one-city message | 0.05 s |

  24 Nov 2026 is Guru Nanak Jayanti, so trips on that day are scored as a holiday.
- Weather job: cached today and tomorrow for all three cities. Traffic job: skipped (no key).
- `load_all.ps1 -City nashik -Download` run end to end.
- **Not checked:** the app in a browser or on a phone.

## Phase 16 — performance, security, observability, CI, deployment (done 2026-11-30)

Sources: your Phase 16 prompt (`PROMPTS_FULL.md` is still not in the repo); Backend Guide §12–§15; Frontend
Guide §12. No port, contract file or field name
changed; new endpoints and response fields are additions.

Reports: [docs/PERFORMANCE.md](docs/PERFORMANCE.md), [docs/SECURITY.md](docs/SECURITY.md),
[docs/DEPLOY.md](docs/DEPLOY.md).

### Latency

**Acceptance demo on the live stack** (2026-11-10 07:40, Rs 100, by 9 AM; two runs of 30 new searches, p50 / p95 ms):

| Step | Budget | Run 1 | Run 2 |
|---|---|---|---|
| route planner | 400 | 193 / 268 | 176 / 281 |
| last-mile + scoring | 500 | 14 / 21 | 13 / 28 |
| next-bus + what-if | 200 | 9 / 14 | 8 / 15 |
| decision + explanation | 300 | 0 / 1 | 0 / 0 |
| **total** | 2000 | **225 / 303** | **216 / 326** |

The first request after a start takes about 1.0–1.1 s. A run under heavy load (image build, PC short of memory)
missed the budget: p95 1.5 s, one request 2.2 s. Conversation is skipped for the form request.

**21 varied trips in the three cities**, before and after:

| p50 / p95 ms (stub models) | Before | After |
|---|---|---|
| New trips, total | 297 / 551 | 258 / 484 |
| Same trip planned again | 293 / 495 | 56 / 143 |
| Typed request, conversation node (scripted LLM) | 107 / 132 | 19 / 35 |
| Route engine limited to 1.5 CPUs: answered ok | 0 of 105 | 104 of 105 (p95 1.2 s) |

- Causes found: a place search that could not use its indexes; every route search cut at 400 ms, so a slow engine
  answered "unavailable"; repeated searches for things that never change. With all models over HTTP, new trips
  did not improve.
- Built: soft / hard planner limits, 2 min route cache for re-plans, 1 h memory of car paths and nearest stations,
  no useless walking search, wider OTP warm-up, shared keep-alive clients, `POST /v1/plan/stream`,
  `scripts/benchmark_latency.py`. Crowd / safety caching and the parallel fork were already there.

### Security

- Fixed: server-side request forgery through `audio_url`; parallel guessing of one-time codes; new users and new
  refresh tokens visible only after the answer (known issue 78); two refreshes with one token could both succeed;
  coordinates, search words, tokens and API keys could reach the logs; Delete my data left cached trips in Redis;
  a phone could receive another account's alerts.
- Added: security headers, body limits, tighter CORS, per-user and per-address limits, `POST /v1/auth/logout`
  (the app calls it), production settings checks, longer consent text (en / hi / mr), history scan (clean apart
  from fixture tokens, allow-listed), Delete my data end-to-end test.

### Observability

JSON log line per request with `request_id` and route template; `/metrics` (Prometheus; service token on a public
server); `/v1/models/status` adds error rate and p50 / p95 latency.

### CI and deployment

- `.github/workflows/ci.yml`: secret scan, ruff, mypy, pytest (unit, contract, ML serving, integration, e2e with
  Postgres and Redis), app lint / types / jest, four image builds, production compose and nginx check.
- `deploy/`: production compose (nginx + Let's Encrypt, api, worker, migrate, postgres, redis, otp, ml-serving,
  lang-service), env template, certificate, data-loading and nginx-test scripts. `frontend/eas.json` (development,
  preview APK, production); release builds refuse a missing or non-https API address.
- The production smoke test on this PC found and led to fixes for: the database reported healthy before it
  accepted connections (first start failed); lookups of an absent language service starving Redis connections.

### App performance (web emulation, not a phone)

| Measure | Unthrottled | "Low-end" (CPU 4x) | "Very low-end" (CPU 6x) |
|---|---|---|---|
| "Find routes" to first card, median | 0.5 s | 1.5–1.9 s | 2.0–2.8 s |
| Flinging 30 cards | 60 fps | 18–47 fps | 13–21 fps |

Two list changes made no measurable difference and were not kept. The only app changes are log-out revocation,
the consent text, `eas.json`, release checks, `expo-dev-client` and `--go` in the start scripts.

### Verification (2026-11-30)

- `.\tasks.ps1 test-services`: **1182 passed** (0 skipped) in Docker. ruff, ruff format and mypy (strict) clean.
- App: `npm test` **357 passed** (7 new), `npx tsc --noEmit`, lint and `expo-doctor` (20/20) clean.
- Secrets: gitleaks 8.21.2 on the committed tree and on the history (19 earlier commits): no leaks. The env
  templates hold only development placeholders; no `.env` file is tracked.
- CI reproduced from a clean export (before the last small changes): backend job in `python:3.11-slim` with fresh PostGIS and Redis (998 + 121
  passed, 63 skipped for data / services CI lacks), frontend job in `node:24-slim` (357 passed), compose and nginx
  checks, builds of all four images (the language service without Parler-TTS). **The GitHub Actions run itself was not checked.**
- Production stack under project `mmt-prodtest` on ports 18080 / 18443 with a self-signed certificate: migrate,
  load of all three cities, HTTPS checks, plans and stream, limits, metrics; then removed.

## Phase 17 — final integration, checklists, README and demo (done 2026-12-05)

Sources: your Phase 17 prompt; all four guides. No port, contract file or field name changed.

### Verification (2026-12-04 and 05)

| Check | Result |
|---|---|
| Stack | postgres, redis, otp, ml-serving, api, worker up with `--profile routing --profile ml`; data of all three cities already loaded (89 / 336 / 132 stops); Expo on 8082 |
| Backend, `.\tasks.ps1 test-services` (Docker) | **1186 passed**, 0 skipped (2026-12-04, after the last backend change) |
| ruff, ruff format, mypy (strict) in Docker | clean |
| App: `npm test` · `npx tsc --noEmit` · `npm run lint` | **358 passed** (29 suites) · clean · clean (2026-12-05). `expo-doctor` 19/20: six Expo packages have newer patch releases, not upgraded |
| Maestro `full_demo.yaml` on mocks | **passed**, all three sub-flows, with the final `demo_request.yaml` |
| Maestro `full_demo.yaml` on the real backend | **passed**: login, typed sentence, question, form, results, next bus, what-if, route, booking, ticket, trip, crowd tap |
| GitHub Actions | **not seen** (`gh` not logged in). Reproduced 2026-12-05 from a clean export: gitleaks on the history, no leaks; backend job in `python:3.11-slim` with fresh PostGIS and Redis and a fresh install (ruff, format, mypy; 1002 passed + 43 skipped, 121 passed + 20 skipped, skips for data and services CI lacks); app job in `node:24-slim` (`npm ci`, lint, types, 358 passed); all four image builds; production compose and nginx check |

**How Maestro was run.** Maestro 2.13 on its **web** driver in headless Chrome (800 x 2000), against the Expo web
build. There is no Android SDK, adb or phone here. The driver takes `aria-label` as an element's id before
`data-testid`, so a **patched copy of Maestro** (in a temporary folder) was used; flows differ from the committed
ones only in `appId` → `url` (`frontend/scripts/maestro-web-flows.js`, `frontend/README.md`). It has **not** run on a
phone or emulator.

### Manual demo run (live stack, stub models, about 22:00–22:40 IST)

| Scenario | How | Result |
|---|---|---|
| English acceptance, typed | API and app | one question (`llm_parse_failed`, no LLM key), 17 ms |
| — form answer, same `request_id` | API and app | **walk 680 m → Bus PUN:125 07:50–08:28 → walk 112 m, Rs 40, 51 min: rank 1**; three options removed `over_budget`, Auto + Metro about Rs 237 named in the explanation; 857 ms the first time, 79–118 ms on five repeats (**< 2 s**) |
| Acceptance demo on fixed data | `tests/e2e/test_demo_request.py` | passes: Bus 125 Rs 35 rank 1, Metro + auto Rs 122 `over_budget`, numbers in facts, < 2 s |
| Hindi typed request | API | question in Hindi; form answer ok, Hindi explanation, 103 ms |
| Marathi typed request | API | question in Marathi; form answer ok, Marathi explanation, 74 ms |
| Marathi (and English) voice | language service up, espeak-spoken test clips | upload and plan work, but **Whisper small took 20–35 s per clip** with the whole stack running, over the API's 6 s limit: `clarify` + `asr_unavailable`, "please type" in the user's language. Called directly it heard the English clip as "I need to reach college by NINORM." (0.58); the robotic Marathi clip was not usable (0.04–0.39). **No transcript was produced through a plan in this phase** (known issue 94) |
| Sliders / form | API | Cheapest preset: Bus 125 (Rs 40) first; Fastest: cab (about Rs 453) first, bus second |
| Clarification question | API and app | "I want to go somewhere" → question; form answer with the same `request_id` → ok |
| Next-bus **wait** | `.\tasks.ps1 demo-wait`, 17 Nov 07:20, **simulated** 8 min delay on the first bus | timetable only: take now; with the delay: **wait +7 min, `next_bus_less_crowded`** (High → Medium) |
| What-if "Use this time" | API and app | +20 min → the 08:20 bus, arriving 9:01: with arrive-by 9:00 the no-route state, with 9:30 ok. Found and fixed: see below |
| Booking + offline ticket | app, departing at once | 2 passengers, Rs 80, `is_demo`, watermark; with the API blocked and the page reloaded the saved ticket still showed |
| Simulated delay alert | `POST /internal/live-events`, Bus 125, 45 min | 202, 1 alert; on the app's trip screen 28 s later by the poll; with a threatened arrive-by it offers rebooking; returned only once |
| Crowd feedback | app, two taps (Standing, Yes) | stored; `crowd_feedback` has no user column |
| Mumbai | API, 25 Nov 08:00 | Andheri → BKC: train Western Slow + bus M02 (Rs 15, 53 min) first, then bus M01, metro 1 + 3 + auto, auto; 859 ms. CSMT → Gateway of India: bus M07, cab, walk, **no auto**; 338 ms |
| Nashik | API, 25 Nov 08:00 | CBS → Nashik Road station: auto (about Rs 238) first, cab, bus 203I (Rs 20), 107 + 151T; 477 ms |
| Delete my data, test user | API and app | every table with a `user_id` empty for the user, `route_choices` unchanged, old access and refresh tokens 401; in the app: confirmation, then back to onboarding |

The throwaway users, crowd taps and demo bookings made by these runs were removed from the dev database afterwards.

### Found and fixed in this phase

| Problem | Fix |
|---|---|
| **"Latest safe departure" could name a time that misses the bus** (said 8:05; leaving at 8:00 already arrived 9:01). What-if showed 51 min for it | what-if and the latest safe departure now move to a real later trip that can still be caught (`next_bus_whatif/whatif.py`): 7:55, and +20 min shows 61 min. `test_moving_a_journey_takes_the_next_trip_that_can_be_caught`, `test_latest_safe_departure_does_not_outlast_the_bus_it_needs` |
| After `npm run mock`, `npm start` **kept answering from mocks** in the browser (Metro cached the app config) | `frontend/metro.config.js` keys the cache on those settings; `release.test.ts` |
| The API image left out the gazetteer sheets: the offline place search was empty in Docker | `deploy/Dockerfile`, `.dockerignore`; `tests/unit/test_docker_image.py` |
| English explanation: "Best: Auto. about Rs 238" | capital letter; `test_estimated_best_fare_starts_its_sentence_with_a_capital` |
| `test_live_events_carry_crowd_feedback` failed whenever the database held a real tap (known issue 77) | the test reads its own row |
| The Maestro demo flow assumed the device was in Hinjewadi | `demo_request.yaml` picks the start; the mock search knows it |

Added: grievance contact in the consent text (`GRIEVANCE_CONTACT`, placeholder `contact@example.com`),
`scripts/demo_next_bus.py` (`.\tasks.ps1 demo-wait`), portfolio [README.md](README.md), screenshots and GIF in
`docs/screenshots/` (web build against the local backend), [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).

## Web demo on GitHub Pages (2026-12-05, after v1.0.0)

- **Done:** `WEB_DEMO` web build (static export, base path `/multimodal-transportation`, `404.html`), recorded sample
  answers for Pune (en / hi / mr), Mumbai and Nashik (`tests/web_demo_samples.py`), `mocks/webDemo.ts`, a banner on
  every screen, "Available in the full version" for voice, live alerts, push, permissions and what-if re-planning,
  `.github/workflows/pages.yml`, README. Unknown addresses now go to the start (`+not-found`), and Leaflet is loaded
  only when a map is shown.
- **Checked:** Jest (including `__tests__/webDemo.test.tsx`), types and lint; the built site walked through in headless
  Edge from consent to feedback, with deep-link reloads, served locally the way Pages serves it.
- **Not done:** the published site has **not been seen** (Pages is not enabled yet). No demo video.
- **Limits:** only the sample trips; changing budget, time or priority does not recompute. The Pune map lines are
  straight between stops (the acceptance fixture has no road shapes). The demo's clock is fixed at 10 Nov 2026.

## Fixes after v1.0.0 (2026-12-06): demo parsing, demo date and known bugs

| Known issue | Fix | Tests |
|---|---|---|
| 60 (and 46, 84 for typed text) typed requests need an LLM key | `app/agents/conversation/rules.py`: a deterministic rule-based parser runs when the LLM is off, fails or is too slow, before any question. It reads budget (Rs 100, ₹100, 100 rupees, १०० रुपये, शंभर रुपयांत, ढाई सौ, donshe), deadline (by 9 AM, quarter past eight, 9 baje tak, ९ वाजेपर्यंत, साडे नऊच्या आत), "in 30 minutes", departure and tomorrow, the walking wish (weight only) and a stated walking limit, cheapest / fastest / safest / comfortable / on time, avoided and only modes, and "from X to Y" / "X se Y" / "X हून Y" / "to Y" with the curated gazetteer sheets and the saved places. It fills the same Extraction as the LLM, so places, never-invent, weights and the one question are unchanged. `llm_parse_failed` is sent only when the rules could not finish the request (then the form still takes over). | `tests/unit/test_rule_parser.py` (pieces, demo sentences en / hi / mr, all 9 city examples, the 345-sentence eval with the LLM off: 100 % on every field); `test_orchestrator_language.py::test_typed_demo_without_llm_key_returns_routes`. Live stack, no key: the three typed demo sentences return Bus 125 first, Auto + Metro Rs 237 removed, 130–890 ms. |
| 0, 97 demo date on a holiday | The demo moved from 2026-11-10 (Diwali Balipratipada) to **Thursday 2026-11-12, 07:40**. Not 11 Nov: that is Bhaubeej, a state-office holiday whose `festival` crowd flag would distort the story. Changed in the Demo time toggle (en / hi / mr), DEMO_NOW, fixtures, contracts examples, docs, scripts, the language eval, CLAUDE.md, the web demo samples. The Pune OTP fixtures were re-recorded. Holiday data and holiday tests keep 10 Nov (there it means Diwali). | whole suite; live: crowd now Medium on the 07:50 bus and High from 08:05 (was Low). |
| 97 "wait" advice | On the ordinary Thursday the stub crowd only rises through the morning peak, so a later bus is never emptier and the advice is honestly "take this bus". `.\tasks.ps1 demo-wait` keeps its own date, Tue 17 Nov (SPPU exam window), and now has `--now`; it was also fixed to put the deadline on the same day (it pointed at 17 Nov while the date was elsewhere). Verified: take_now → **wait +7 min, next_bus_less_crowded**. | manual run |
| 78 first request 401 | Already fixed in Phase 16 (commit before the answer). Probed the live API: 28 new users, 0 × 401. New regression test: 8 simultaneous sign-ups, each firing a plan, preferences, bookings and a refresh the moment the tokens arrive. | `test_security_api.py::test_new_users_first_requests_never_answer_401` |
| 70 passengers | Bus, metro and train fares are per person; auto and cab per vehicle (an auto seats 3, a cab 4, so 4 people in an auto journey pay for 2). New optional `Metrics.fare_per_person_inr` / `fare_per_vehicle_inr` (scoring); the booking agent and the booking screen use them (a "per vehicle" row appears when there is an auto or cab). A plan saved before the split with an auto or cab keeps the old rule. | `test_booking_monitoring.py` (3 tests), `BookingScreen.test.tsx` |
| 72 alerts marked read by GET | `GET /v1/alerts` changes nothing (`include_read=true` returns earlier ones too); new `POST /v1/alerts/{id}/read` (404 for another user's alert, repeatable). The app keeps each alert, then acknowledges it; a failed acknowledgement only means it comes again (the store ignores duplicates). | `test_api_booking.py::test_live_event_creates_alerts_and_pushes`, `TripScreen.test.tsx` |
| 83 another city's place | `resolve()` prefers a usable hit in the reference city (the user's, or the origin's for the destination) and flags a hit from elsewhere (`other_city`); saved places are never displaced. The agent asks one question ('"Shivajinagar" is in Pune, not Nashik. Which place in Nashik do you mean?') unless both ends agree on that city (planning a Mumbai trip from Pune still works). `/v1/places/suggest` lists the user's city first; the app says "Nothing found in Nashik. These places are in another city." when no result is local. | `test_rule_parser.py` (4 tests), `PlacesScreen.test.tsx` |
| 61 removed tab | New optional `Removed.modes` and `Removed.route_short_names`; the Removed tab names the option ("Metro Purple + Auto", "Bus 125") with the reason below. Contracts and app types regenerated. | `test_decision.py`, `ResultsScreen.test.tsx` |

Also: the GitHub Pages samples (`frontend/mocks/samples/`) were re-recorded for the new date and fields; README
reordered (pitch, GIF and "The problem" before "Try it locally"; the empty "Demo video" section removed).

Verification (2026-12-06): `.\tasks.ps1 test-services` **1267 passed**; app `npm test` **387 passed**, lint and
typecheck clean; ruff and mypy (in Docker) clean.

Still open from this list: the GIF and screenshots in the README show the old date and the old follow-up question
(re-record them, needs a screen capture); the rule parser was tuned on sentences of the same patterns as its eval,
so real users will find phrasings it misses (they get the one question, as before); the "wait" advice cannot be
shown on the acceptance demo morning itself (see 97 above).

## Doc checklists (Phase 17, final)

`[x]` done with evidence · `[~]` partly · `[ ]` not done.

### Doc 1 §9 (ML models and data)

| | Item | Evidence, or what is missing and why |
|---|---|---|
| [ ] | Contracts agreed with the agents person | written in `contracts/models/` and tested (`tests/contract/test_contracts.py`); no second person has signed them off |
| [x] | Stub endpoints for all models working | `ml/serving/tests/test_serving.py::test_predict_matches_stub_in_order`, `tests/contract/test_stubs.py` |
| [ ] | Drive folders created and shared | the tree is mirrored in `ml/TravelAI/`; creating and sharing it needs your Google account (`gdrive` remote) |
| [~] | D1, D3, D4 downloaded and validated | D3 done; D1 built from published lists (no Transitland key or operator feed); D4 typed and validated, many rows `provisional`. `tests/unit/test_data_download.py` |
| [~] | Pollers running and uploading nightly | worker jobs run (`tests/unit/test_worker_jobs.py`); weather records; traffic needs a key, live bus needs a feed, upload needs rclone |
| [~] | Crowd feedback form live | in-app tap and `/v1/feedback` work (`FeedbackScreen.test.tsx`, `test_feedback_stored_without_user_id`); nobody outside this PC uses it yet, no Google Form |
| [x] | Licences recorded | `ml/TravelAI/01_data/LICENCES.md` (Nashik timetable source terms unchecked, said there) |
| [~] | First trained model compared against its stub | all six, **on simulated data only**: `ml/TravelAI/05_logs/compare/`, `tests/contract/test_model_swap.py::test_comparison_on_the_same_1000_cases` |
| [~] | `registry.json` and `06_serving_bundle/` updated after each approval | works for staging (`test_approve_moves_current_to_previous_and_copies`); nothing approved for production: simulated models are refused (`test_simulated_model_never_approved_for_production`) |

### Doc 2 §12 (agents)

| | Item | Evidence, or what is missing and why |
|---|---|---|
| [x] | Repo, folders and `.env.example` created | repository layout, `.env.example` |
| [ ] | Contracts signed off by both people | needs the ML person and a frontend reviewer |
| [x] | All stubs return the correct format and pass contract tests | `tests/contract/test_stubs.py::test_stub_outputs_valid_and_aligned` |
| [x] | Model client with fallback to stubs | `tests/unit/test_model_client.py::test_failures_fall_back_to_stub` |
| [x] | Orchestrator graph runs end to end on stubs | `tests/integration/test_orchestrator_chain.py::test_chain_on_recorded_otp` |
| [x] | Filter, Pareto and ranking covered by unit tests | `tests/unit/test_decision.py` (`test_apply_filters_and_closest`, `test_pareto_each_criterion`, `test_score_formula_exact`) |
| [x] | Next-bus rule and What-If outputs working | `tests/unit/test_next_bus.py`; manual run above |
| [x] | Explanation numbers verified against facts | `test_template_numbers_are_facts` (en, hi, mr), `test_demo_explanation_numbers_in_every_language` |
| [x] | Feedback endpoint live and storing in the agreed format | `test_feedback_stored_without_user_id`, `test_export_feedback_csv` |
| [x] | Latency under 2 seconds on the demo request | `test_demo_request`; live 0.86 s first, about 0.1 s repeated; `docs/PERFORMANCE.md` (one request at a time, stub models, no LLM) |

### Backend Guide §18

| | Item | Evidence, or what is missing and why |
|---|---|---|
| [x] | Repo, folders and `.env.example` created | as above |
| [ ] | Contracts signed off by both people (models and agents) | as above |
| [x] | All stubs return the correct format and pass contract tests | `tests/contract/test_stubs.py` |
| [x] | Model client with fallback and `model_call_log` | `tests/unit/test_model_client.py`, `tests/integration/test_api_plan.py::test_demo_through_the_api` |
| [x] | Database migrations, seed and GTFS load working | `tests/integration/test_db.py`, `test_loaders_db.py`; loaded database of three cities |
| [x] | Orchestrator runs end to end on stubs | `test_orchestrator_chain.py` |
| [x] | Filter, Pareto and ranking covered by unit tests | `tests/unit/test_decision.py` |
| [x] | Next-bus rule and What-If outputs working | `tests/unit/test_next_bus.py` |
| [x] | Explanation numbers verified against facts in en, hi, mr | `test_template_numbers_are_facts`, `test_orchestrator_language.py`. LLM wording only with scripted answers |
| [~] | Feedback endpoint live; nightly export to the ML person's Drive tested | endpoint and export tested (`test_nightly_export_writes_both_files_and_uploads`, upload faked); **no real Drive upload**: needs rclone and the remote |
| [x] | Auth, rate limit and demo booking working with the Demo label | `test_otp_login_demo`, `test_rate_limit_429`, `test_book_writes_the_ticket_booking_and_route_choice`, `TicketScreen.test.tsx`. Login is a demo code: no SMS provider |
| [x] | Latency under 2 seconds on the demo request | as above |
| [~] | Open items O1 to O7, M1 and M2 closed | all implemented (`test_contracts.py` checks M1; `feature_list.json` per version folder for M2); agreeing them needs the other roles |

### Frontend Guide §14

| | Item | Evidence, or what is missing and why |
|---|---|---|
| [x] | App created, mock server and generated types working | `frontend/__tests__/contract.test.ts`, `npm run mock`, Maestro on mocks |
| [~] | All 16 screens built with loading, empty and error states | built, one test file per screen in `frontend/__tests__/`; **seen on web only** |
| [~] | Three languages complete, Devanagari fonts checked | every key exists in en / hi / mr (`app.test.ts`); fonts checked on web (screenshot `docs/screenshots/results-marathi.png`); no native-speaker review, no phone |
| [x] | Sliders normalise to 1 and presets work | `frontend/__tests__/weights.test.ts` |
| [x] | Every estimate carries a visible Estimate tag | `JourneyCard.test.tsx` and the screen tests |
| [x] | Demo ticket watermark cannot be hidden | `TicketScreen.test.tsx` |
| [x] | Feedback tap works in two taps and reaches `/v1/feedback` | `FeedbackScreen.test.tsx`, Maestro `book_and_feedback.yaml`, manual run |
| [~] | Voice record, upload and playback work | `VoiceNightOffline.test.tsx`; web checked in Phase 14; **not on a phone**; transcription too slow on this PC today (known issue 94) |
| [x] | Full example runs end to end on stub models | Maestro `full_demo.yaml` on mocks and the real backend; typed text goes through the form until an LLM key is set |
| [~] | Open items O1 to O7 agreed and closed | implemented; sign-off open |

### Frontend Guide §12 (testing) — still open

Maestro on a device; manual checks on a low-end phone, slow network, large font, screen reader and airplane mode;
60 fps with 30 cards (not met on a throttled browser, Phase 16).

## Not done, and why

| Item | Why | What it takes |
|---|---|---|
| Real trained models | no real rows: Doc 1 asks for weeks of live-feed / traffic data, crowd taps and surveys | collectors with a key / feed, users, 4–6 weeks |
| Deployment on a server | no VM or domain (your decision: none now) | `docs/DEPLOY.md` |
| Real logins | no SMS provider | a DLT-registered sender |
| LLM parsing and wording | no LLM key | `LLM_PROVIDER`, `LLM_API_KEY`, then `scripts/record_llm_responses.py` |
| Live bus and traffic | no GTFS-Realtime feed, no TomTom / HERE key | feed URLs, a key |
| Phone testing, Android builds, push | no Android tooling, Expo or Firebase account | a phone, EAS, Firebase |
| Operator timetables and official fare charts | not published / not supplied | feeds or charts |
| Drive folders and upload | needs your Google account | `rclone config` |
| Contract sign-off, native-speaker and legal review | needs people | reviewers |
| Real payments and tickets | out of scope: demo by design | operator or ONDC integration |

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
  - OTP's host port is 8081 (`OTP_PORT`; the other stack holds 8080). See "Ports" below.

- Ports (after Phase 6): every host port is fixed and configurable in `.env` as `API_PORT` 8001, `PG_PORT` 5433,
  `REDIS_PORT` 6380, `OTP_PORT` 8081, `ML_PORT` 9001, `LANG_PORT` 9100 (replacing `POSTGRES_HOST_PORT`,
  `REDIS_HOST_PORT`, `OTP_HOST_PORT`, `API_HOST_PORT`). The Expo dev server will use 8082.
  - The request asked for project name `travel-agent` with api 8000 and ml 9000. The other stack on this PC
    (`C:\projects\travel-agent`) already runs as compose project `travel-agent` on 8000 / 9000, so you chose to
    keep the unique name and use 8001 / 9001 instead; both stacks run side by side.
  - `app/core/config.py` and `.env.example` defaults point at these host ports (DATABASE_URL :5433, REDIS_URL
    :6380, OTP_URL :8081, MODEL_BASE_URL :9001, PUBLIC_BASE_URL :8001, CORS :8082). Inside compose the
    services keep their internal ports (`x-app-env`). CI keeps its own service ports (5432 / 6379).
  - `tasks.ps1 run` / `make run` serve on `API_PORT` (8001), the same port as the api container: run one at a time.

- Phase 6 choices:
  - Refresh tokens are tracked in a new `refresh_tokens` table (migration 0003, cascade on user delete), so they
    rotate and Delete my data revokes them. Access tokens stay stateless, but every authenticated request checks
    that the user row exists (one PK lookup), so a deleted account is locked out at once.
  - `POST /v1/feedback` requires login (it keeps spam out of the crowd training data) but never stores the user
    id. Ratings are accepted only for the caller's own booking.
  - `/v1/config`, `/health`, `/v1/models/status` and `GET /media/{signed}` need no login. The app reads config
    before login, and the media link is itself the credential.
  - Geocoder cache key is `geocode:{lang}:{normalised query}`: the spec's `geocode:{q}` plus the language,
    because Nominatim returns localised names.
  - Geocoder throttling skips rather than queues: a suggest call never waits for the 1 req/s slot.
  - The Redis `TTL` table keeps exactly the spec's keys; OTP keys (`otp:`, `otp_fail:`, `otp_send:`) are additions
    with their own constants.
  - Saved places are limited to home / college / work through the API. City is filled from the bounding boxes.
  - City boxes and centres come from `app/utils/geo.py` (CITY_BBOX, same as the data scripts). The old
    `config.json` fixture had slightly different illustrative boxes and was regenerated.
  - The live-events handler (alerts) is left for later; the endpoint validates and accepts (202, `handled: false`).

- Phase 7 choices:
  - Agents 4 and 5 return small wrappers (`LastMileOutput {journeys, warnings}`, `ScoringOutput {scored, warnings,
    night_mode}`) so warnings travel with the result, like `RoutePlannerOutput`. Doc 2's outputs (enriched
    journeys, a list of ScoredJourney) are their main fields.
  - An auto variant replaces every end walk that is over the limit in **one** copy (not one copy per end), so a
    journey yields at most two candidates.
  - Both agents call the fare model: Agent 4 for the displayed cost of auto/cab miles, Agent 5 for every paid leg
    (§10.2 "every paid leg including last mile"). The inputs are the same, so the numbers agree; each is one
    batch.
  - Waits in time_min = scheduled boarding/transfer gaps + first/last-mile pickup waits. §10.3 names the
    last-mile wait; the gaps at stops are part of door-to-door time too.
  - step_free is True only when **every** leg is known to be step-free (§10.3 literally). Buses, autos and
    untagged walks are unknown, so most journeys show unknown rather than a guessed "yes".
  - Walk-only journeys use the road curve for p_on_time (p50 = p90, so 0.98 / 0.5 / 0.02).
  - Mixed road + transit journeys take p_on_time from the transit legs only, as §10.3 says; their slower road
    time still shows in time_min_p50, and the decision filter checks the p50 arrival (Phase 8).
  - safety_factors (O4) are the factors of the lowest-scoring stop or segment, so they explain the score shown.
  - Additions: cache keys `live:{trip_id}` (GTFS-Realtime later) and `traffic:{corridor}:{slot}`; settings
    WEATHER_*, TRAFFIC_PROVIDER / TRAFFIC_TIMEOUT_MS, AUTO_VARIANT_WALK_M, REFERENCE_WARMUP; modules
    `app/data/reference.py` and `app/clients/_tls.py` (helpers beside the Backend Guide §3 files, like media.py).

- Phase 8 choices:
  - Agent 6 runs before Agent 7 (Backend Guide §8 order), so the orchestrator picks its top journeys with the
    decision's pure `select()` (filter, Pareto, formula). The rank model may still reorder afterwards; next-bus
    advice is about the formula's rank 1.
  - Next-bus advice only for a bus as the top journey's first transit leg. reason_code is
    `estimate_from_schedule` whenever no trip has live data (Doc 2), even when the rule says wait; the rule's own
    code is logged. The fare is the same for every trip of the route (the budget check uses it).
  - p_on_time of a later bus = the delay model's p_on_time for that bus with the slack left after it; the
    journey's other legs keep their scheduled times.
  - What-if shifts the whole journey by the offset (headway-based timetables: the same pattern later in the
    day). Labels are in the user's language (en: "Leave now", "Leave +20 min", "Peak", "After peak").
  - No-result: `recommendations` hold the 3 closest options (Frontend S07 "no-route state") and every removed
    journey stays in `removed`. Pareto is skipped there (the user should see the nearest misses).
  - Reasons compare against all scored candidates (so "cheapest" means cheapest of every option, removed ones
    included); low_walk is absolute (<= 400 m).
  - Night profile beats saved weights after sunset (sliders still win): every account has saved weights (the
    defaults at sign-up), so the profile would otherwise never apply.
  - Form path: max_walk_m comes only from the form (the app pre-fills it from preferences); the saved value
    goes to the Conversation agent as a user default (Phase 9).
  - Idempotency replays only `ok`. A `clarify` row is the clarification answer's request_id; an `error` (OTP
    down) is retried rather than replayed with "try again".
  - Persistence is injectable (`routes_chat.saver_dep`, `orchestrator_dep`) so the API tests use the
    rolled-back session and the fixed demo data.
  - New warning codes (allowed, generic banner): `routing_partial`, `routing_unavailable`, `no_routes`,
    `lastmile_unavailable`, `scoring_fallback`, `next_bus_unavailable`, `decision_fallback`.
  - Additions (optional fields, internal agent objects, not exported contracts): DecisionInput.journeys / now,
    DecisionOutput.facts / no_result, ExplanationFact, NextBusWhatIfInput.journeys / language,
    NextBusWhatIfOutput.warnings. Modules `decision/reasons.py`, `orchestrator/parse.py`, `data/plans.py`;
    error `clock_skew`; timing `NODE_TIMEOUT_MS`, `WHATIF_MIN_REMAINING_MS`.
  - Commit trailers: none (CLAUDE.md "Git commits").

- Phase 9 choices:
  - LLM client: the Anthropic provider uses the official `anthropic` SDK (added to requirements). A second,
    OpenAI-compatible provider over httpx keeps the client provider-agnostic (self-hosted models, other
    vendors). The default Anthropic model is `claude-opus-5-5` at effort `low`; whether that meets the 600 ms
    parse budget has to be measured with a key (see Needs from user).
  - The LLM returns the extraction schema, not a ParsedRequest: coordinates, limits and weights are computed in
    code (CLAUDE.md rule 2). Only text, language, time and place NAMES go to the LLM, never coordinates or ids.
  - Saved labels ("college") count as exact matches and win over a gazetteer alias with the same word. Backend
    Guide lists saved places after trigram; the user's own place should win.
  - No origin stated: the user's location (the demo text has no origin). A question is asked only when there is
    no location either.
  - Text path: the saved `max_walk_m` (preferences) is a hard limit, as Backend Guide's reconciliation allows
    ("or has a saved default"); the form path still takes the walking limit from the form only (Phase 8).
  - Weights base: the night profile beats saved weights after sunset (same as the form path in Phase 8).
  - ASR time is outside the 1.8 s planning budget (the deadline is moved by it); `latency_ms` still reports
    the full time (3.0 s for the live voice request on CPU).
  - Low ASR confidence (< 0.3) asks the user to type instead of parsing noise; the transcript is still echoed.
  - Clarification questions are spoken too when voice replies are on.
  - TTS audio is re-hosted by the API (MEDIA_DIR/tts, signed link), so the app only talks to the API and Delete
    my data removes it.
  - Language-service models load lazily with a background preload; a failed model stays failed until the
    container restarts (`/health` is 503 only for ASR, which voice needs).
  - The eval's CI answers are synthetic (no key). They are labelled as such everywhere, and the 100 % result is
    reported as a pipeline check, not as LLM accuracy.
  - New warning codes: `asr_unavailable`, `asr_low_confidence`. Additions: `FinalResponse.transcript`,
    `UserContext.voice_replies`, media folder `tts/`, settings LLM_* / ASR_* / TRANSLATE_* / TTS_*.

- Phase 10 choices:
  - Bookings keep a snapshot of the booked journey (migration 0004): plan_results expires after 24 h, but the
    trip timeline, history and monitoring need it longer.
  - Only journeys the plan recommended can be booked (their metrics give the price); removed options cannot.
  - `is_demo` is always true, not only under DEMO_MODE: no real booking exists yet.
  - Alerts: no action when the deadline still holds (the trip works); rebook only when arrive_by is threatened,
    so a trip without a deadline only gets informative alerts.
  - `GET /v1/alerts` marks what it returns as read (the spec's "unread, mark read").
  - Booking right after planning waits for the in-process plan save (up to 3 s) instead of making persistence
    synchronous.
  - The worker writes D9 and D8 rows only from real provider / feed answers, never estimated values.
  - Route-level cache warm-up: the crowd cache key has no trip, so warm items use a synthetic `<route>_warm` trip
    and stop_sequence 0 / stops_total 1 (the stops' order along a route is not in the DB yet).
  - The weather job runs hourly (spec) instead of every 30 min.

- Phase 12 choices (the first three were agreed with the plan):
  - Node 26 for the app (SDK 58 does not support Node 20); CLAUDE.md updated.
  - Chat and voice requests carry no `form`, exactly as Frontend Guide §7. The chips are used by the Form tab,
    and the clarify state offers "Use the form instead", which keeps the request_id.
  - Skip on onboarding goes to the consent step, which must be accepted.
  - `app.config.ts` instead of `app.json`, so `frontend/.env` can use the plain names `API_BASE_URL`,
    `MAP_STYLE_URL`, `SENTRY_DSN`, `USE_MOCKS`. `MAP_STYLE_URL` is a raster tile template for now. Sentry is
    not installed.
  - `user_location` is the origin chip: a chosen start, else the phone's location, else Hinjewadi Phase 1.
  - The form's walk chip starts from the saved `max_walk_m` (Phase 8 decision).
  - The language chosen on the phone wins over the account's stored language.
  - A different account on the same phone starts with empty preferences and plan cache.
  - Setup does not save until the stored preferences have loaded, and never sends `saved_places`.
  - The `NNpct_on_time` reason chip is hidden unless `config.show_p_on_time` is true (CLAUDE.md rule 9).
  - Voice is 16 kHz mono WAV: expo-audio's PCM stream on phones, a Web Audio encoder on web.
  - Mock layer: plain handlers, not MSW. `npm run lint` calls ESLint directly (`expo lint` crashes on this PC
    when it starts npm).

- Phase 12.5 choices:
  - Mukta replaces Noto Sans / Noto Sans Devanagari (Frontend Guide §2), as the prompt asked.
  - A fifth button style, `cta` (auto yellow), holds the one main action of a screen.
  - Palette gaps: no dark laterite was given, so #B5532F is used there for fills only; in light mode it is not
    used as text on the page background (4.46:1). Dark badge pairs, the "sunken" fill (the Estimate background),
    errors (the High pair) and control edges (the muted text colour, because #E3DED3 is too faint for 3:1) are
    derived choices.
  - The dark hero is a surface card, not a large light-green block.
  - Metro colours: Purple #903373, Aqua #007CB0 (Wikipedia). Other metro lines use rail green.
  - Swapping places turns "My location" into a destination point; swapping back restores it.
  - Saving preferences shows a toast.

- Phase 13 choices:
  - A re-plan of a **form** request repeats the form. A **typed or spoken** request is sent again as text (also
    for new priorities, instead of the form the prompt names): the response does not carry the parsed limits, so a
    form would silently drop the user's budget or deadline. "Use this time" and "Raise budget" need a form; after a
    typed request it is built from the best journey's ends, without those limits (the What-if sheet says so).
  - Crowd, seat chance and safety always carry the Estimate tag (CLAUDE.md rule 9), not only under their warning.
  - Safety and score are shown out of 100; no "safe / unsafe" thresholds were invented.
  - "Leave by" appears on option 1 only: `latest_safe_departure` is worked out for that journey.
  - Leg durations on the mode strip are read from each leg's own depart and arrive times.
  - `model_versions` is read from the recommendation, beside `metrics` (Phase 1 decision).
  - The no-route state is recognised by every recommendation also being in `removed`.
  - Compare variants needs both journeys among the recommendations (`variant_of`).
  - Take this bus opens the route; Wait for next closes the sheet and shows the next arrival. Neither calls the
    backend (there is no endpoint for it).
  - Cost breakdown shows the total and the auto / cab first and last mile: the response has no per-leg fare.

- Phase 14 choices:
  - The one sum the app does: the booking review's total = per-person cost × passengers, the booking agent's own
    rule (there is no quote endpoint). The ticket shows the backend's `total_cost_inr`.
  - Tickets, alerts and sent feedback are one on-phone store (`store/trips.ts`, at most 50 tickets). It is cleared
    on Log out, on Delete my data and when another account signs in.
  - Delete my data also withdraws the consent, so the app returns to the consent screen.
  - Crowd feedback `time` is the bus leg's scheduled boarding time.
  - Stars are sent once; if chosen before the second tap they travel with the crowd answer.
  - Trip phase and "Rate this ride" use the real clock (as the backend does). The trip timeline uses the app
    clock, so the developer's Demo time moves it.
  - Rebooking is a form request: current location (else the start of the unfinished leg) to the booked end, with
    the booked limits; a deadline that has passed is dropped. The booking itself is not cancelled.
  - Voice off: the tab opens and explains (your prompt). Microphone denied: the tab stays locked with a settings
    link (Frontend Guide §8).
  - Night mode mirrors the backend: toggle, else saved setting, else sunset. Sliders beat the night profile,
    which beats saved priorities; night weights are shown but never sent.
  - Distance units (metric / imperial) are a phone setting; the account has no such field. Typed walk limits stay
    in metres.
  - Push registers only in Android development / store builds. iPhone is not registered: the backend sends through
    FCM, and the Firebase iOS SDK is not set up.

- Phase 15 choices (the first three agreed with the plan):
  - The Mumbai box was widened (73.13 → 73.15 E, 19.30 → 19.32 N) to hold Kalyan and Bhayandar.
  - Autos are removed from Mumbai's island city using a hand-drawn polygon (south of Mahim creek and Sion).
  - Provisional fare slabs are estimates (CLAUDE.md rule 8 updated to say so).
  - One OTP graph; `routing_client` router selection stays configurable per city.
  - Mumbai only: separate train and metro searches and an 800 ms planner budget (Backend Guide §12 says 400 ms;
    warm planner calls there took 200–770 ms). The 1.8 s deadline is unchanged.
  - A trip between cities or outside them ends in `status=error` with the new codes `cross_city` /
    `outside_service_area` (generic banner in the app; the text is the explanation).
  - The user's city only reorders place matches; match scores and thresholds are unchanged.
  - Mumbai metro got its own heavier crowd table; the rule version is now `crowd-v0.2.0-mode-rules`.
  - OSM relations are used for stop order wherever they exist; the clip uses `osmium-tool` from the official
    Debian image, not a third-party osmium image.
  - Trans-Harbour, Nerul–Uran, Navi Mumbai Metro and other cities' bus operators were left out (outside the
    requested lines).
  - Mumbai metro badges use rail green: new line colours were not added without asking.

- Phase 16 choices:
  - The route planner may run past its 400 ms budget, up to 1.2 s (`OTP_HARD_TIMEOUT_MS`; node timeout 1.4 s,
    inside the 1.8 s deadline), instead of answering "unavailable" (Backend Guide §12).
  - Graph order: display enrichment now runs before the explanation, so the ranked list is complete first.
  - `/v1/plan/stream` sends `ranked`, `explanation`, `done`; the app still uses `/v1/plan` (React Native's fetch
    does not stream).
  - Voice requests accept only the API's own upload links.
  - A production API refuses demo mode unless `ALLOW_DEMO_IN_PROD=true` with its own 8-digit code.
  - Beyond the prompt, all additive: logout endpoint, rate limits beyond plan and login, an empty `ASR_URL`
    meaning "voice not deployed".

## Known issues

0. **(Phase 4) The demo date 2026-11-10 is Diwali Balipratipada, a Maharashtra public holiday**
   (officeholidays.com; GAD list). With holidays_events loaded, `day_type` for the demo is `holiday` and the stubs'
   hour band is off-peak. Since Phase 7 the holidays reach every model input (is_holiday, event_flag, day
   type), so a live demo request on that date is scored as a holiday. The e2e demo uses fixed stub data
   (Phase 8), but a decision is needed (see Needs from user).
   **Resolved 2026-12-06:** the demo moved to Thursday 2026-11-12 (see "Fixes after v1.0.0").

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
4. **Resolved (fixed ports).** The other stack (`C:\projects\travel-agent`) publishes 8000, 5432, 6379, 8080 and
   9000. This repo's host ports are now fixed defaults that avoid all of them (api 8001, postgres 5433, redis 6380,
   otp 8081, ml-serving 9001, lang-service 9100; CLAUDE.md "Ports"), so both stacks run at once. This repo's containers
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

13. (Phase 6) No SMS provider is integrated (`SMS_PROVIDER=none`): only DEMO_MODE logins work; outside demo mode
    `/v1/auth/otp/request` answers 503.
14. (Phase 6) The geocoder defaults to the public nominatim.openstreetmap.org, which is fine for development but
    its usage policy rules out heavy production use. Point `GEOCODER_URL` at a self-hosted Nominatim (same API) or
    a commercial provider before launch, or set `GEOCODER_ENABLED=false`.
15. (Phase 6) Voice files live on a local volume (`mediadata`); object storage is a later swap behind
    `app/data/media.py`. Audio duration is read from container headers (WAV byte rate, M4A mvhd); a file with a
    lying header is caught later by the language service.
16. (Phase 6) export_feedback.py is a script; scheduling it nightly in the worker is part of the worker phase.

17. (Phase 7) **Accessibility data is thin.** Pune osm_features has 34 kerbs and 482 wheelchair tags, and no
    `steps` kind (`d3_osm.py` does not extract `highway=steps` or footway `surface`). Most walk legs come out
    unknown. Fix in a data pass: extract steps, footway surface/smoothness and sidewalk tags, then reload.
18. (Phase 7) **Road times without a traffic key** use the eta stub's typical speeds (17 km/h at 07:40, shoulder).
    That is much slower than OTP's free-flow car time (19 min for the 15.7 km demo pair against about 59 min). An
    auto + metro journey can then look as if the auto misses the metro on p50 while p_on_time (transit legs
    only, §10.3) stays high. The decision filter's p50 arrival check catches it; a traffic key fixes the numbers.
19. (Phase 7) With no traffic key every road journey carries `traffic_unavailable`. The eta passthrough also
    flags it whenever its rules version answers, even with live traffic (the §10.1 rule kept from Phase 3).
20. (Phase 7) After a restart, the first request for a city-day gets the default weather (dry 27 °C) until the
    background fetch or the worker fills Redis (about 3 s).

21. (Phase 8) **First plan after an API restart** can time out every OTP query while the background warm-up
    runs (seen once: 433 ms, all mode sets late). The response is status error with the retry message
    (fixed in this phase; it used to say "no route"). The next request was fine (851 ms, then 250 ms).
22. (Phase 8) The Conversation agent is a placeholder: every text or voice request returns a clarification with
    `llm_parse_failed` (forms work). Phase 9 adds the LLM parse.
23. (Phase 8) Live demo numbers differ from the acceptance numbers: real fares (bus Rs 40, Auto + Metro about
    Rs 237) and the holiday (Known issue 0: crowd comes out Low at 07:50). The acceptance test uses the fixture
    data (Rs 35 / Rs 122).
24. (Phase 8) What-if "Peak" equals "Leave +20 min" for the demo (both 08:00), and latest_safe_departure comes
    from shifting the journey in 5-minute steps, not from the next real trip times.

25. (Phase 9) **No LLM key is configured**, so text and voice requests always end in a clarifying question
    (`llm_parse_failed`), and explanations use the templates. Forms work fully.
26. (Phase 9) The language eval's 100 % is on **synthetic** LLM answers: it checks place resolution, never-invent
    and time / money handling, not the LLM's extraction. Record real answers before quoting an accuracy.
27. (Phase 9) IndicTrans2 and Indic Parler-TTS are **gated** on Hugging Face: translation answers 503 and TTS
    uses espeak-ng until an `HF_TOKEN` with accepted terms is set. Translation is only used with
    `LLM_TRANSLATE_INPUT=true`, so the default path does not need it.
28. (Phase 9) On CPU, Whisper small takes about 2-3 s per clip, Indic Parler-TTS several seconds per sentence
    (its `audio_url` will usually be null within the 2 s budget), and espeak-ng sounds robotic (its Marathi is
    hard even for Whisper). A GPU or a smaller TTS fixes this.
29. (Phase 9) The Indic Parler-TTS speaker descriptions (Thoma / Divya / Sanjay) follow the model card's
    recommended speakers from memory; check them once the model is downloaded.
30. (Phase 9) The eval patterns, hi / mr clarification questions and prompts need a native speaker's review
    (Needs from user).
31. (Phase 10) **No traffic key: the D9 corridor poller records nothing.** Doc 1 asks for 4-6 weeks of rows
    before ETA / delay models can train, so the key is time-critical.
32. (Phase 10) No GTFS-Realtime feed is known for PMPML, Pune Metro, BEST or Nashik city buses: the live bus
    poller is off, `live:` delays stay empty, so crowd `live_delay_min` is 0 and next-bus is schedule-based.
33. (Phase 10) rclone is not in the worker image: the nightly files are written to `ml/TravelAI/01_data/raw/` on
    the host, and the Drive upload is skipped. Run `ml/scripts/sync_drive.ps1` on the host, or add rclone and
    its config to the worker.
34. (Phase 10) Push is a no-op until a Firebase service account is configured; the app's 30 s alert polling
    covers it meanwhile.
35. (Phase 10) The plan-save wait in `/v1/book` is per API process. With several processes, a booking that
    reaches another process within milliseconds of the plan can still get a 404, and the app should retry.
36. (Phase 10) Mumbai and Nashik corridor end points are approximate landmark coordinates; check them before
    their data is used.

37. (Phase 11) **Every trained model is simulated.** Labels come from our own rules and assumptions, so a model
    mostly learns them back. None may go to production; retrain on real rows first.
38. (Phase 11) The safety label is an OSM proxy (`00_docs/safety_label_assumptions.md`). Its Spearman 0.97 is
    agreement with our assumptions, and unmapped areas look unsafe.
39. (Phase 11) The ranker loses to the weighted formula on simulated choices, and D16 route_choices does not
    log the other candidates, so a real learning-to-rank set cannot be built yet.
40. (Phase 11) `p_on_time` is not calibrated on real data (`calibrated: false`): keep
    `CALIBRATED_P_ON_TIME=false`.
41. (Phase 11) Real crowd taps carry no load percentage (level midpoints are used), the delay contract has no
    live recent-delay field (the route's historic median is used), and there is no Pune rail GTFS (simulated
    train routes).
42. (Phase 11) Windows Smart App Control sometimes blocks a numpy / pandas / matplotlib DLL on first load in
    `.venv`; running the command again works. Docker is unaffected.
43. (Phase 11) CI has no Pune data, so the tests that train models skip there.
44. (Phase 11) `test_places_geocoder_fallback` (Phase 6) failed once in a full Docker run: the geocoder slot
    was already taken (`geocoder_throttled`). It passed in the six later runs that included it; the cause was
    not found.

45. (Phase 12) **The app has not run on a phone.** Web is verified and the Android bundle builds, but Expo Go
    behaviour is untested: recording, secure store, permissions, the map (the public OSM tile server may refuse
    the Android map's requests; set `MAP_STYLE_URL` if tiles stay blank) and audio playback. The MMKV path
    runs only in a development build and has never run.
46. (Phase 12) Without an LLM key every chat and voice request ends in a clarifying question; only the form
    returns routes.
    **Resolved 2026-12-06 for typed text:** the rule-based parser answers without a key; voice still needs a transcript.
47. (Phase 12) The plan response has no parsed constraints, so the chips show only what the user set in the app.
    An additive `FinalResponse` field would be needed to show what was understood.
48. (Phase 12) The Maestro flows in `frontend/e2e/` are written but have never run (no Maestro or Android tools).
49. (Phase 12) Log out removes the tokens from the phone but cannot revoke the refresh token (no logout
    endpoint). On web, tokens are kept in localStorage.
50. (Phase 12) On web the 429 message has no waiting time: CORS does not expose `Retry-After`.
51. (Phase 12) Not yet in the app: Delete my data (the consent text promises deletion; the button comes with
    S16), and the rating screen (the "Rate your last ride" banner opens the Trips placeholder).
52. (Phase 12) The loading stages advance by time; `/v1/plan` reports no progress.
53. (Phase 12) `npm audit` lists 20 moderate advisories inside Expo's own tool chain; the offered fix is a
    breaking change, so nothing was changed. CI has no frontend job yet.
54. (Phase 12) The question audio (speaker button) has not been heard: it needs voice replies and TTS inside
    the time budget.
55. (Phase 12.5) **The new design has not been seen on a phone** (also known issue 45). Large text was imitated in
    the browser, not set on a device; screen-reader order was not listened to.
56. (Phase 12.5) Mukta has tabular figures for Latin digits only: times and prices in Devanagari digits do not
    line up exactly.
57. (Phase 12.5) The app icon and splash drawing are still Expo's default art (only their colours changed).
58. (Phase 12.5) S01, with the consent text, comes before the language choice (Frontend Guide order), so a first
    run shows it in English.
59. (Phase 12.5) Metro line colours come from a community source; no demo response contains a metro leg, so the
    coloured badge is covered by a unit test but has not been seen on a screen.

60. (Phase 13) On the real backend the typed demo sentence still ends in a question (no LLM key, known issue 46);
    Results were verified through the Form tab. With mocks the sentence reaches Results.
    **Resolved 2026-12-06:** the typed demo sentence returns routes on the real backend (rule-based parser).
61. (Phase 13) `removed` carries only `journey_id` and `reason`, so the Removed tab cannot name a route ("Auto +
    Metro" appears only in the explanation). It shows the reason and the id; only a closest option shows its modes.
    **Resolved 2026-12-06:** optional `modes` / `route_short_names` on each removed item; the tab names the route.
62. (Phase 13) The response has no parsed limits (known issue 47): after a typed request the summary shows the
    words sent, and "Use this time" or "Raise budget" cannot repeat limits stated in them.
63. (Phase 13) The live route engine is uneven (known issue 21): in browser runs one plan answered
    `routing_unavailable` (Retry worked), some answers lacked the metro (`routing_partial`) and one lacked the
    next-bus advice (`next_bus_unavailable`, so no strip). On live data "Leave +20 min" arrives 9:01 and gives the
    no-route state.
64. (Phase 13) Not seen on live data, only in tests: the on-time chance (flag off), the speaker button (no TTS),
    Compare variants (no walk / auto pair in the demo answers) and metro legs on the map.
65. (Phase 13) Phone behaviour of S07–S10 is unchecked; 60 fps with 30 cards was not measured (the test only
    shows that FlashList draws part of the list).
66. **Resolved (Phase 14).** One minute / hour is singular in Hindi and Marathi.

Also resolved in Phase 14: the first part of 51 (Delete my data and the rating screen exist).

67. (Phase 14) **S11–S16 have not run on a phone** (with 45, 55 and 65). Unchecked there: the QR code, the file
    storage, microphone and playback, permissions, offline in airplane mode, TalkBack and large text.
68. (Phase 14) The Maestro flows have **never run with Maestro** (no Maestro, adb or Android tooling here). The web
    replay checks their ids and order, not Maestro's behaviour on a device.
69. (Phase 14) **No push has been received.** Expo Go cannot receive them and there is no Firebase project; the
    registration code is covered by unit tests with a mocked module only. iPhone push is not set up.
70. (Phase 14) The backend multiplies the **whole journey cost, auto and cab included, by the passengers**
    (`booking/agent.py`). Up to three can share one auto, so such totals are probably too high.
    **Resolved 2026-12-06:** per-person fares x passengers, auto / cab per vehicle (3 / 4 seats).
71. (Phase 14) A demo-time booking (10 Nov) is already past by the real clock: its ticket reads "Expired", no
    delay alert is created for it, while the trip timeline follows the demo clock. Test alerts with Demo time off.
72. (Phase 14) `GET /v1/alerts` marks what it returns as read: a lost answer loses that alert, and a reinstalled
    app cannot fetch earlier ones.
    **Resolved 2026-12-06:** GET is read-only; the app acknowledges with POST /v1/alerts/{id}/read.
73. (Phase 14) The backend accepts several ratings per booking, and crowd taps are anonymous: after a reinstall or
    on a second phone the app can ask again.
74. (Phase 14) In Expo Go the app is loaded from the PC: "offline" can only be tried with the app already open.
75. (Phase 14) Imperial units change the app's distances only; the backend's explanation text is unaffected.
76. (Phase 14) Large text was imitated in the browser; no screen reader was listened to.
77. (Phase 14) `test_live_events_carry_crowd_feedback` (`tests/integration/test_api_booking.py`) reads the first
    `crowd_feedback` row of stop PUN:S_2231, not the one it wrote. It **fails whenever the dev database holds a
    real tap for that stop**, for example after the phone check's feedback step. Fix: also filter on the test's own
    `time`. Not changed in this frontend phase.

78. (Phase 15, **found in Phase 6 code**) **A new user's first request can answer 401.** `/v1/auth/otp/verify`
    returns the tokens before the new user row is committed (the session commits after the response). In a check
    on 2026-11-29, 9 of 40 immediate requests got 401 and succeeded 200 ms later. The app may then try a refresh
    or return to login right after sign-up. Likely fix: `await session.commit()` before returning in
    `app/api/routes_auth.py`. Not changed in this phase.
    **Resolved (Phase 16), regression test added 2026-12-06** (8 simultaneous sign-ups, no 401).
79. (Phase 15) Mumbai and Nashik timetables are headway-based assumptions: arrival times, next-bus advice and
    "on time" there say nothing about the real service.
80. (Phase 15) 68 of 132 Nashik stops have interpolated positions.
81. (Phase 15) Mumbai bus coverage is small (23 routes), and suburban lines end at the city box, so some trips
    show fewer or worse options than really exist.
82. (Phase 15) Mumbai planner calls are close to the limit on this PC (up to about 770 ms of 800): on a loaded
    machine some mode sets may be dropped (`routing_partial`).
83. (Phase 15) A place name with no match in the user's city returns another city's (from Nashik, "Shivaji
    Nagar" suggests Pune's), which then ends in the one-city message. Saved places such as "college" belong to
    one city.
    **Resolved 2026-12-06:** the user's city wins; a place found only elsewhere is asked about, never taken silently.
84. (Phase 15) The language eval is still Pune only; the Mumbai and Nashik example sentences were only checked for
    place lookup, and without an LLM key every typed request ends in a question (known issue 46).
85. (Phase 15) The compose file defines one `otp` service: serving cities separately needs further services or
    hosts.

86. (Phase 16) **60 fps with 30 cards is not met** on the throttled browser profiles (13–47 fps), and the first
    result is borderline on the 6x profile. Nothing was measured on a phone; the cause of slow frames was not
    isolated.
87. (Phase 16) The CI workflow has **not been seen running on GitHub**.
88. (Phase 16) The deployment was not tried on a VM: Let's Encrypt issuance, the language service in the
    production stack, graph building there and EAS builds are untested. VM sizes are estimates from this PC.
89. (Phase 16) No load test: every latency figure is one request at a time. No real LLM was measured.
90. (Phase 16) Next-bus and what-if exceed 200 ms on the first requests after a start (p95 207–306 ms).
91. (Phase 16) A phone that accepted the old consent text is not asked again; the text names no grievance contact
    and has had no legal review.
92. (Phase 16) One full test run stalled on this PC when it ran out of memory (about 650 MB free; the other
    stack's health checks failed for a while too). It did not recur; the cause was not identified. Close heavy
    programs, or cap the tests container, if it happens again.
93. (Phase 16) The language service container runs as root and accepts `audio_url` (internal only in production).

Resolved in Phase 16: 49 (logout revokes the token), 50 (CORS exposes `Retry-After`), 53 (CI has a frontend job;
the `npm audit` advisories remain), 78 (sign-up race). Reduced: 21 and 63 (OTP warm-up and the hard limit).

94. (Phase 17) **Voice is too slow on this PC with the whole stack running:** Whisper small took 20–35 s per clip
    (Phase 9 measured 2–3 s), the API waits 6 s (`ASR_TIMEOUT_MS`), so every voice plan ended in `asr_unavailable`.
    Memory was short (about 0.6–1.5 GB free on the host); the cause was not isolated. Try with the other stack and
    heavy programs closed, a smaller `ASR_MODEL_SIZE`, or a GPU. Test clips were espeak speech, not a person.
95. (Phase 17) What-if and latest safe departure use real trips only for the **first** transit leg and only as far
    as its known departures (about four). Later times and later transfers still shift as a block.
96. (Phase 17) The Maestro runs needed a **patched Maestro** for the web driver and a 2000 px high window. On a
    device they are untested (`appId: host.exp.exponent`, Expo Go).
97. (Phase 17) The next-bus "wait" advice cannot be seen with the app's demo time (10 Nov is a holiday) and there
    is no live feed: show it with `.\tasks.ps1 demo-wait` (simulated delay) or `npm run mock`.
    **Resolved 2026-12-06 in part:** the demo morning is a normal weekday now (peak crowd shows); "wait" itself still needs `demo-wait` (exam-window morning) or mocks.
98. (Phase 17) The consent text's contact is the placeholder `contact@example.com` until `GRIEVANCE_CONTACT` is set.
99. (Phase 17) The repository has no licence file, so others may read but not reuse the code.
100. (Phase 17) Six Expo packages have newer patch releases (`expo-doctor`); run `npx expo install --check` and retest
     before the next app change.

Resolved in Phase 17: 24 (latest safe departure; "Peak" equalling "+20 min" for the demo remains, it is the same
08:00), 48 and 68 in part (Maestro now runs, web driver only), 77 (the crowd test reads its own row), 91 in part
(a contact address is shown; still no legal review, and old consent is not asked again).

## Needs from user

- [ ] (Web demo) **Enable GitHub Pages:** the repository answered 404 without a login on 2026-12-05, so it looks
      private. On a free plan Pages needs a public repository. Then Settings -> Pages -> Source: **GitHub Actions**,
      and re-run the `pages` workflow.
- [ ] (Web demo) Before the demo is public: the Nashik sample comes from the BusKosh-based timetable whose terms are
      unchecked (below). Check them, or have the sample removed.
- [ ] (Web demo) A demo video link for the README.
- [ ] (Phase 17) **CI:** run `gh auth login` and I can read the run, or open the Actions tab and send me anything red.
- [ ] (Phase 17) Set a real, monitored `GRIEVANCE_CONTACT` (`frontend/.env`, and per EAS environment) before anyone
      else uses the app.
- [ ] (Phase 17) Rehearse `docs/DEMO_SCRIPT.md` once before presenting, between about 06:00 and 22:00, with heavy
      programs closed; on a phone if you will present on one.
- [ ] (Phase 17) Decide on a licence for the repository, and whether to make it public (the CI badge and the clone
      command work for others only then). Check the Nashik timetable terms first.
- [ ] (Phase 16) **A domain name and a cloud VM** (4 vCPU / 8 GB without voice, 8 vCPU / 16 GB with it, ports 80
      and 443, a DNS `A` record) and an email address for Let's Encrypt, then follow `docs/DEPLOY.md`.
- [ ] (Phase 16) Decide how people sign in on a public server: an SMS provider, or a private demo
      (`docs/SECURITY.md`, "Before going public").
- [ ] (Phase 16) An Expo account for the EAS builds (`eas init`, `API_BASE_URL` per environment).
- [ ] (Phase 16) A phone check of speed: first result and scrolling 30 results on a preview build.
- [ ] (Phase 16) Review the new consent text in all three languages (native speaker and legal), and name a
      grievance contact.
- [x] (Phase 15) The sign-up race (known issue 78): fixed in Phase 16.
- [ ] (Phase 15) **Nashik bus data:** check the BusKosh terms or get timetables / GTFS from Citilinc before any
      public use.
- [ ] (Phase 15) `TRANSITLAND_API_KEY` or operator GTFS for BEST and Citilinc, and real suburban and metro
      timetables.
- [ ] (Phase 15) Check fares against official charts and set `verification` in `manual/fares/`: BEST above 10 km,
      Mumbai metro (per line), suburban second class, Citilinc stages, Nashik taxi and night surcharge.
- [ ] (Phase 15) Someone who knows the cities to check the BEST corridors M01–M15, Nashik stop positions, the
      island-city auto boundary and the new landmarks.
- [ ] (Phase 15) A native Marathi / Hindi speaker to review `errors.crossCity`, `error.cross_city`, the Mumbai and
      Nashik example sentences and the new place names.
- [ ] (Phase 15) App check on web or phone: Plan with the location in Mumbai or Nashik (examples, start point),
      Pick on map (centre), an outside location, a form trip between two cities.
- [ ] (Phase 15) Optional: Trans-Harbour and Navi Mumbai lines, and Mumbai metro line colours.
- [ ] (Phase 14) Do the phone check in the Phase 14 section.
- [ ] (Phase 14) For push: a Firebase Android app (`google-services.json` for `dev.travelagent.app`, set
      `GOOGLE_SERVICES_FILE`), an EAS or Android Studio development build, and the backend service account (Phase 10
      item below).
- [ ] (Phase 14) To run the end-to-end flows **on a phone** (web driver done in Phase 17): install Maestro and adb, then
      `maestro test -e APP_URL=exp://<PC-IP>:8082 frontend/e2e/full_demo.yaml`, on mocks and on the real backend.
- [x] (Phase 14) Decide how auto and cab fares scale with passengers (known issue 70): per vehicle, done 2026-12-06.
- [ ] (Phase 14) A native Hindi / Marathi speaker to review the new strings (`booking`, `ticket`, `trip`, `push`,
      `feedback`, `trips`, `profile`, `voice`).
- [ ] (Phase 13) Do the phone check in the Phase 13 section.
- [~] (Phase 13) Decide on two optional response fields (additive): the modes of each `removed` journey (done
      2026-12-06, closes 61), and the parsed constraints (still open, issue 62).
- [ ] (Phase 13) A native Hindi / Marathi speaker to review the new strings (`results`, `route`, `nextbus`,
      `whatif` in `frontend/src/i18n/`).
- [ ] (Phase 12.5) Do the phone check in the Phase 12.5 section.
- [ ] (Phase 12.5) Decide whether the consent screen should offer the language choice first (known issue 58).
- [ ] (Phase 12.5) Optional: an app icon and splash artwork; confirm the metro colours with Maha-Metro.
- [ ] (Phase 12) Open the app on your Android phone (steps in the Phase 12 section) and report anything that
      fails, especially the map, the microphone and playback.
- [ ] (Phase 12) A native Hindi / Marathi speaker to review `frontend/src/i18n/hi.json` and `mr.json`.
- [ ] (Phase 12) Review the consent text on onboarding (`onboarding.consent` in `frontend/src/i18n/`) for DPDP.
- [ ] (Phase 12) Before launch: a map tile provider (`MAP_STYLE_URL`); for MapLibre, MMKV and push, an Expo
      account (EAS) or Android Studio to make development builds.
- [ ] (Phase 11) Real training data: crowd feedback form live and collecting (D10), the auto / cab wait survey
      (D11, 300+ rows), sample trips with actual durations (`raw/traffic/sample_trips_*.csv`, 1,000+), a safety
      survey (`raw/safety/safety_survey_*.csv`, 200+) and 4-6 weeks of live-feed / traffic polls.
- [ ] (Phase 11) Decide whether route_choices may also log the offered candidates' numbers (anonymised), which
      the real ranker needs.
- [ ] (Phase 11) Share the model files through Drive (`06_serving_bundle`): they are not in Git.
- [ ] (Phase 10) **Traffic key now** (TomTom or HERE, `TRAFFIC_PROVIDER` + `TRAFFIC_API_KEY`): the D9 poller
      needs weeks of rows before the ETA model can train. Check the plan's terms on storing results.
- [ ] (Phase 10) A Firebase project and a service-account JSON key for FCM HTTP v1: put the file outside the repo,
      mount it into the api and worker containers and set `FCM_SERVICE_ACCOUNT_FILE` (and `FCM_PROJECT_ID` if it
      differs).
- [ ] (Phase 10) GTFS-Realtime URLs (vehicle positions and / or trip updates) for any operator that publishes them
      -> `GTFS_RT_FEEDS`.
- [ ] (Phase 10) Drive upload of the nightly exports: rclone + the `gdrive` remote in the worker, or a host task
      running `ml/scripts/sync_drive.ps1` after 02:10.
- [ ] (Phase 10) Check the Mumbai and Nashik corridor coordinates in `worker/corridors.json`.
- [ ] (Phase 9) **An LLM**: `LLM_PROVIDER=anthropic` + `LLM_API_KEY` (optionally `LLM_MODEL`; the default is
      `claude-opus-5-5`), or `LLM_PROVIDER=openai` + `LLM_BASE_URL` + `LLM_MODEL` for an OpenAI-compatible or
      self-hosted model. Then measure the parse against the 600 ms budget (`LLM_PARSE_TIMEOUT_MS`); a faster
      model or a larger budget is your call. Then run `python scripts/record_llm_responses.py` (paid: one call
      per query, 345) and commit the recorded answers so CI measures the real model.
- [ ] (Phase 9) A Hugging Face read token in `.env` (`HF_TOKEN`) from an account that accepted the terms of
      `ai4bharat/indictrans2-indic-en-dist-200M`, `ai4bharat/indictrans2-en-indic-dist-200M` and
      `ai4bharat/indic-parler-tts`. Then `docker compose --profile lang run --rm lang-service python -m
      lang_service.download_models`.
- [ ] (Phase 9) A native Marathi / Hindi speaker to review `app/agents/conversation/prompts/parse_system.md`,
      the clarification and explanation strings in `app/utils/i18n.py`, and the eval queries.
- [ ] (Phase 9) Optional: a GPU host for the language service (Parler-TTS within the budget, Whisper medium).
- [ ] (Phase 7) Traffic: a TomTom or HERE key (`TRAFFIC_PROVIDER`, `TRAFFIC_API_KEY`) for live road times.
      Check the plan's terms on caching results (we cache 15 min per corridor) before enabling.
- [ ] (Phase 7) Weather: the free Open-Meteo API is for non-commercial use. A commercial launch needs their API
      key (`WEATHER_API_KEY` + the customer-api host). The app must show "Weather data by Open-Meteo.com" (CC BY
      4.0); this goes in the About screen in the frontend phase.
- [ ] (Phase 7) A native speaker to review the Hindi and Marathi strings in `app/utils/i18n.py`.
- [ ] `PROMPTS_FULL.md` (phase list above is provisional).
- [x] **Decide the demo-date holiday** (Known issue 0): moved to Thu 2026-11-12 on 2026-12-06. 2026-11-10 is a public holiday (Diwali). Either the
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
- [ ] (Phase 6) An SMS provider for real OTP logins (DLT-registered sender and template for India) and its key;
      until then only demo login works.
- [ ] (Phase 6) Before production: a self-hosted Nominatim or a geocoding provider (`GEOCODER_URL`), `PUBLIC_BASE_URL`
      set to the public HTTPS API address (voice links), and strong 32+ character `JWT_SECRET`, `SERVICE_TOKEN`,
      `PHONE_HASH_SECRET` (the API refuses dev secrets when `APP_ENV=prod`).
- [ ] (Phase 6) The rclone remote `gdrive` (listed above) is also what export_feedback.py uploads with; the script
      skips the upload until it exists.

## Doc checklist notes from earlier phases (history; the current state is "Doc checklists (Phase 17, final)")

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
- Backend Guide §18 (Phase 6): [~] Feedback endpoint live (done); nightly export script tested against the DB; the
  Drive upload is untested until the `gdrive` rclone remote exists, and the nightly schedule comes with the worker.
- Backend Guide §18 (Phase 6): [~] Auth and rate limit working (done; the limiter attaches to /v1/plan in Phase 8);
  demo booking is a later phase.
- Backend Guide §18: O7 (support endpoints) implemented for config, auth, preferences, places, voice upload and
  feedback; bookings list and alerts come with the booking phase.
- Frontend Guide §14 prerequisite: auth_tokens.json and voice_upload.json fixtures + contracts added; config.json now
  carries the slider presets (Frontend §7), so the app can read them instead of hard-coding them.

- Backend Guide §18 (Phase 7): open items O3 (leg polylines for walk / road legs), O4 (`metrics.safety_factors`)
  and O6 (metro / train crowd rule) implemented. Doc 2 §5 Agents 4 and 5 rules: one batch call per model, stub on
  failure, never drop a journey, cost_is_estimate from any fare estimate, night mode after sunset.

- Backend Guide §18 (Phase 8): [x] Orchestrator runs end to end on stubs. [x] Filter, Pareto and ranking covered
  by unit tests. [x] Next-bus rule and What-If outputs working. [~] Explanation numbers verified against facts in
  en, hi, mr (template text; the LLM wording comes in Phase 9 and goes through the same check). [x] Latency under
  2 seconds on the demo request (fixed data about 30 ms; live warm 250-850 ms). [~] Auth and rate limit (now on
  /v1/plan) done; demo booking is a later phase.
- Doc 2 §12 (Phase 8): Agent 1 (time budget, fallbacks with warnings, clarify stops the graph), Agent 6 (rule in
  code, schedule-based reason code), Agent 7 (steps 1-6, no-result path) implemented.

- Backend Guide §18 (Phase 9): [x] Explanation numbers verified against facts in en, hi, mr (template and LLM
  text; number words included). Doc 2 §9 / Backend Guide §15 "Language": [~] the evaluation set exists (345
  queries); the per-language report runs on synthetic answers until a real LLM is recorded.
- Doc 1 §9 D15: [~] step 3 (own evaluation queries) done; AI4Bharat / Common Voice downloads not done.
- Frontend Guide §9: the backend returns `transcript` (echo) and `audio_url` (speaker button) as described.

- Backend Guide §18 (Phase 10): [x] Auth, rate limit and demo booking working with the Demo label. [~] Feedback
  endpoint live; nightly export to the ML person's Drive: export scheduled and tested, the Drive upload waits for
  rclone. Doc 2 §5 Agent 8 / 9 outputs as specified (booking, alerts, feedback_saved).
- Doc 1 §6 D6 (daily job), D8 (live bus poller), D9 (15-minute corridor poller): built; D8 / D9 collect once a
  feed / key exists.

- Doc 1 §9 (Phase 11): [~] "First trained model compared against its stub": the comparison runs for all six
  models, on simulated data only. [~] "registry.json and 06_serving_bundle updated after each approval": works
  for staging; nothing approved for production yet.
- Backend Guide §10.4 (Phase 11): [x] steps 1-5 and 7 exercised in staging with crowd. [ ] step 6 (production)
  waits for a model that is better on real data.

- Frontend Guide §14 (Phase 12): [x] App created, mock server and generated types working. [~] Screens: S01-S06
  of 16, with loading, empty and error states. [~] Three languages complete for these screens; Devanagari checked
  on web. [x] Sliders normalise to 1 and presets work. [~] Estimate tags on every estimate shown so far. [~]
  Voice record and upload work on web; phone and playback unverified. [ ] Full example on stub models: works
  through the form on the real backend, S07 comes in Phase 13.

- Frontend Guide §14 (Phase 12.5): [~] Devanagari fonts checked (web). [x] Estimate tags use icon and text. [~]
  §12 manual checks (large font, screen reader, low-end phone) still to do on a device.

- Frontend Guide §14 (Phase 13): [~] Screens: S01–S10 of 16. [x] Every estimate on these screens carries a visible
  Estimate tag. [~] Full example runs end to end on stub models (web, real backend, through the form; typed text
  needs an LLM key). [~] Three languages complete for these screens; checked on web.
- Frontend Guide §12 (Phase 13): [x] component tests for JourneyCard (crowd levels, estimate flags, long Marathi).
  [ ] manual device checks.

- Frontend Guide §14 (Phase 14): [~] All 16 screens built with loading, empty and error states (verified on web).
  [~] Three languages complete; Devanagari checked on web. [x] Sliders normalise to 1 and presets work. [x] Every
  estimate carries a visible Estimate tag. [x] Demo ticket watermark cannot be hidden. [x] Feedback tap works in two
  taps and reaches /v1/feedback. [~] Voice record, upload and playback work (web; phone unverified). [x] Full
  example runs end to end on stub models (web, real backend, through the form; typed text needs an LLM key). [ ] Open
  items O1 to O7 agreed and closed (implemented; sign-off is the ML person's and yours).
- Frontend Guide §12 (Phase 14): [x] unit, component and contract tests. [~] End-to-end flows written and replayed
  on web; [ ] run with Maestro. [ ] Manual: low-end phone, slow network, large font, screen reader, airplane mode.
  [ ] Performance on a device.

- Phase 15: Doc 1 §9 D1 / D3 / D4 [~] now for Mumbai and Nashik too (built fallback feeds; OSM extracts; fares
  partly provisional). Backend Guide §11 "repeat the steps with other city prefixes" done. Frontend Guide §8
  "We cover Pune, Mumbai and Nashik" in place.

- Backend Guide §18 (Phase 16): [x] Latency under 2 seconds on the demo request (p95 under 0.5 s on this PC).
  [x] Auth, rate limit and demo booking working with the Demo label. Backend Guide §14: [~] CI (ruff, mypy, pytest,
  image build) written and reproduced locally, not yet seen passing on GitHub; one cloud VM: files ready, not run.
- Backend Guide §13 (Phase 16): [x] JWT + refresh, rate limits, CORS, secrets in env, phone hash only, rounded
  coordinates in logs, Delete my data. [~] DPDP consent and purpose (needs review). [~] HTTPS in production
  (tried with a self-signed certificate).
- Frontend Guide §12 (Phase 16): [~] first result within 2.5 s (web emulation); [ ] 60 fps with 30 cards;
  [ ] manual device checks.

## Phase 4 verification (2026-11-27, before Phase 5)

| Check | Result |
|---|---|
| 1. Pune GTFS | `raw/gtfs/pmpml_built_2026-11-27.zip`: stops 60, routes 17, trips 6,099, stop_times 51,435, calendar 3, all coordinates present, valid. `raw/gtfs/punemetro_built_2026-11-27.zip`: stops 29, routes 2, trips 992, stop_times 14,880, calendar 3, valid. Both built from published data. The validator now also rejects an empty calendar. |
| 2. Clipped Pune OSM | Was **missing**; fixed: `raw/osm/pune_2026-11-27.osm.pbf`, 17,347,516 bytes. |
| 3. DB (Pune) | stops 89, routes 19, headways 12,436, fare_rules 23, gazetteer 1,525, auto_stands 36, holidays_events 106, osm_features 9,158. |
| 4. Demo pair | Board PUN:125 at PUN:S_2231, 229 m from the origin; trip 125_0750_01, 38 min to COEP Hostel. Metro + auto possible: auto 10.3 km to PCMC Metro, Purple Line (PUN:PL) to Civil Court, walk 133 m to COEP (Rs 236 real; demo Rs 120 from fixtures). `check_demo_data.py` now proves the metro link from headways. |
| 5. pytest | api container: 439 passed, 1 skipped (Phase 8 orchestrator demo). Windows venv: 426 passed, 14 skipped (DB/Redis). A timing-flaky Phase 3 test (`test_predict_many_runs_concurrently`, 0.3 s → 0.45 s bound) was fixed. |
