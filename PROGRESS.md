# PROGRESS

Last updated: 2026-11-27 · Current phase: **0 done** · Next: **Phase 1 — contracts and schemas**

## Phases

> **Provisional phase list.** `PROMPTS_FULL.md` is not in the repo. This list is built from the build orders in
> Backend Guide §16, Frontend Guide §11 and Doc 1 §8. Replace it with PROMPTS_FULL.md when that file is added.

- [x] 0 — Structure, config, tooling
- [ ] 1 — Contracts (models + agents JSON Schemas) and Pydantic schemas, fixtures, contract tests
- [ ] 2 — All 7 stubs, ModelClient with fallback + schema validation, /v1/models/status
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
- [ ] 14 — ML: serving endpoints on stubs, data download scripts, simulated data, training pipeline, registry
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

## Decisions and deviations

- `USE_STUB_FARE=true` in `.env.example` (docs say false) until ml-serving is up — per Phase 0 instruction.
- `DATABASE_URL` uses `postgresql+psycopg://` (SQLAlchemy 2 + psycopg 3).
- Orchestrator folder has `agent.py` in addition to `graph.py`/`state.py` (every agent has `run(input) -> output`).
- OTP compose service is under profile `routing` until Phase 5 (no graph yet; it would crash-loop).
- Compose project name is `multimodal-transportation` (see Known issues: name collision).
- FastAPI 0.165 deprecates `ORJSONResponse`; default JSON responses used. orjson is used for JSON logs.
- Extra `tasks.ps1 setup` target (venv + install + Windows workaround below).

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

## Needs from user

- [ ] `PROMPTS_FULL.md` (phase list above is provisional).
- [ ] Stop/remove this repo's colliding containers, then start the renamed stack:
      `docker rm -f travel-agent-postgres-1 travel-agent-redis-1` then `.\tasks.ps1 up`.
- [ ] Before Phase 3: libpq for psycopg on Windows (PostgreSQL client via EDB installer, `bin` on PATH) — or agree to run DB work in Docker.
- [ ] Later phases: GTFS feeds (D1/D2), OSM extract (D3), fare tables (D4), LLM provider + key, traffic API key, Transitland key, FCM key.

## Doc checklists ticked

- Doc 2 §12 / Backend Guide §18: [x] Repo, folders and .env.example created.
