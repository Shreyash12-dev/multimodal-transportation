# CLAUDE.md — AI Multimodal Travel Decision Agent (complete build)

Read this file fully at the start of every session. Then read `PROGRESS.md` to see what is already done and what is next.

## What we are building
A door-to-door trip planner for Pune, Mumbai and Nashik across walk, bus, metro, train, auto and cab. It understands text or
voice in English, Hindi, Marathi or mixed language, generates routes, scores them with ML models (crowd, delay, ETA, safety,
last-mile, fare), filters and ranks them by the user's priorities, explains the choice in the user's language, advises
"take this bus or wait", simulates departure times, makes demo bookings, sends delay alerts and collects crowd feedback that
trains the crowd model.

## Source of truth
The four guides in `docs/` are the specification. Follow them exactly:
- `docs/01_ML_Models_and_Data.md` — model contracts, stubs, data collection D1–D16, Google Drive layout, registry, training
- `docs/02_Agents_Contracts_and_Folders.md` — 9 agents, shared objects, model client, folder structure
- `docs/03_Backend_Guide.md` — services, DB tables, API, orchestrator, aggregation rules, fallbacks, security, tests
- `docs/04_Frontend_Guide.md` — 16 screens, components, UI-to-field mapping, warnings, i18n, tests

Open items O1–O7 and M1–M2 (Backend Guide §17, Frontend Guide §13) are ACCEPTED as proposed. Implement them.
If two docs disagree on a field name, the contract JSON in Doc 1 / Doc 2 wins. Additions are optional fields only.

## Machine and repo
- Windows PC. Repo cloned at `D:\project1\multimodal-transportation` (GitHub `Shreyash12-dev/multimodal-transportation`).
- Use PowerShell commands. `make` may not exist on Windows: provide `tasks.ps1` with the same targets as the Makefile
  (run, test, lint, schemas, seed, demo, up, down) and keep the Makefile for Linux/CI.
- Python 3.11 venv at `.venv` (activate with `.venv\Scripts\Activate.ps1`). Node 26 for the app (Expo SDK 58 needs
  Node 22.13+, 24.3+ or 26; Node 20 is not supported).
- Docker Desktop runs postgres (PostGIS), redis, otp, ml-serving, lang-service, worker.

## Repository layout (Doc 2 §7 + Backend Guide §3, plus ML and language services)
```
multimodal-transportation/          (= travel-agent/ from the docs)
  CLAUDE.md PROGRESS.md README.md requirements.txt .env.example .gitignore docker-compose.yml Makefile tasks.ps1
  contracts/models/  contracts/agents/
  app/  (main.py, api/, core/, schemas/, agents/<9 agents>/, clients/, stubs/, data/, utils/)  — exactly Backend Guide §3
  alembic/  routing/ (OTP config; GTFS/OSM not in Git)  models_cache/ (not in Git)
  ml/                ML person's area: serving/ (FastAPI, host :9001), TravelAI/ (local mirror of the Drive tree in Doc 1 §7:
                     00_docs, 01_data, 02_features, 03_models, 04_notebooks, 05_logs, 06_serving_bundle), training/
  lang_service/      ASR + translation + TTS FastAPI on host :9100 (ASR_URL, TRANSLATE_URL, TTS_URL)
  worker/            arq jobs: pollers, monitoring, nightly export, cache warm-up
  frontend/          Expo React Native app = travel-app/ from Frontend Guide §10
  tests/ (unit, contract, integration, e2e, fixtures)  scripts/  docs/  deploy/
```

## Non-negotiable rules
1. Never depend on a trained model. Every model call goes through `ModelClient`; the stub is the fallback and is never deleted.
2. Routing, filtering, Pareto, scoring, ranking and the next-bus rule are deterministic Python. The LLM only parses the request and words the explanation.
3. Field names exactly as in the contracts. Contracts change only with a version bump that keeps the old one working.
4. A failed model, API, LLM or language service never kills a request: fallback + warning code + continue. Only "OTP down / no candidate journeys at all" returns `status=error`.
5. Conventions: ISO 8601 with `+05:30`; `_km`/`_m`, `_min`, `_inr` suffixes; coords `{lat, lon}`; crowd Low/Medium/High + crowd_score 0–1; safety 0–1 (1 safest); probabilities 0–1; IDs prefixed `PUN:`/`MUM:`/`NSK:`; languages en/hi/mr; every model output carries `model_version`.
6. Weights: exactly time, cost, safety, crowd, walk, on_time; sum to 1.
7. Warning codes: crowd_is_estimate, delay_is_estimate, safety_is_estimate, fare_is_estimate, live_bus_missing, traffic_unavailable, llm_parse_failed. Unknown codes are allowed in the app (generic banner).
8. Fare stub is the RTO formula: `fare_is_estimate` comes from a fare's own `is_estimate` (auto/cab, and any fare slab still marked `provisional` in D4), not from being a stub.
9. Label every estimate (crowd, seat chance, safety, auto/cab fare, on-time). Tickets always say Demo. `p_on_time` is shown only when `CALIBRATED_P_ON_TIME=true`.
10. Privacy (DPDP): store only phone_hash; crowd_feedback and route_choices have no user id; round logged coordinates to 3 decimals; voice audio deleted after 24 h; Delete my data removes all user rows.
11. Simulated training data is always marked `is_simulated=true` and a model trained on it is never presented as accurate.
12. Never commit `.env`, secrets, databases, GTFS/OSM dumps, audio or model binaries. Commit `.env.example` and small seed fixtures only.
13. Respect licences and API terms; record every data source in `ml/TravelAI/01_data/LICENCES.md`.

## Acceptance demo (must always pass)
"I have Rs 100, need to reach college by 9 AM, and don't want to walk much", origin Hinjewadi Phase 1 (18.5913, 73.7389),
destination COEP (18.5293, 73.8568), now 2026-11-12T07:40:00+05:30, user's college = COEP.
Expect: status ok; Metro + auto (~Rs 120) in `removed` as `over_budget`; Bus PUN:125 + walk (~Rs 35) rank 1; every number in
`explanation_text` exists in the facts list; latency < 2 s. Test: `tests/e2e/test_demo_request.py` (runs with fixed stub data).
`DEMO_MODE=true` allows the fixed 2026 demo time (skips the 5-minute clock check).

## Ports (fixed: never change them in any phase)
Another project runs on this PC at the same time (compose name `travel-agent`, holding 8000, 5432, 6379, 8080, 9000).
This repo always uses the host ports below. Each is overridable in `.env` (defaults in `docker-compose.yml`,
`.env.example`, `app/core/config.py`), but the defaults stay as listed. Containers keep their internal ports, so
compose service URLs (`postgres:5432`, `redis:6379`, `otp:8080`, `ml-serving:9000`, `lang-service:9100`) never change.

| Service | Host port | `.env` var | Container port |
|---------|-----------|------------|----------------|
| api | 8001 | `API_PORT` | 8000 |
| postgres | 5433 | `PG_PORT` | 5432 |
| redis | 6380 | `REDIS_PORT` | 6379 |
| otp | 8081 | `OTP_PORT` | 8080 |
| ml-serving | 9001 | `ML_PORT` | 9000 |
| lang-service | 9100 | `LANG_PORT` | 9100 |
| Expo dev server | 8082 | - | - |

Compose project name is `multimodal-transportation`; never rename it to `travel-agent` (it would take over the other
stack's containers and volumes).

## Design rules (app, from Phase 12.5; Phases 13-14 follow them)
- Colours and sizes come only from `frontend/src/theme` (`useTheme()`, `spacing`, `radius`, `size`, `type`, `motion`). No
  hex / rgb values and no numeric style sizes in `src/` outside `theme/` (`__tests__/design.test.ts` fails on them).
  The palette is "Pune Street"; do not add colours without asking.
- Screens are built from `frontend/src/components/ui` (Button, Card, Chip, Badge, Tag, ModeBadge, SegmentedTabs,
  BottomSheet, Input, SearchBar, OtpInput, SliderRow, ListItem, SwitchRow, Stepper, Header, Screen, EmptyState,
  Illustration, Skeleton, Toast, PageDots, AppText, Icon). Text, TextInput, Modal, Pressable and Switch from
  react-native are lint errors outside the kit: if something is missing, add it to the kit.
- One `cta` button (auto yellow) per screen, for the main action. `primary` is rail green. Accent is for highlights only.
- Radius 8 for controls, 14-16 for cards; flat cards with a 1 px border; one shadow level (`raised`) for what floats.
  Banned: purple/indigo gradients, glassmorphism or blur, glow or neon, emoji as icons, pill shapes everywhere,
  stock 3D illustrations.
- Icons: Material Design Icons through `Icon` only; transport modes use `MODE_ICONS`. Crowd, estimate and mode are always
  icon + text. Metro legs use their line colour, bus legs rail green.
- Font Mukta 400 / 500 / 600 through `AppText`; `numeric` for times and prices.
- Accessibility: text contrast AA, touch targets 44 or more, a label on every control, text may grow (no fixed heights
  around text), rows wrap or shrink for long Marathi and Hindi text, animations respect reduced motion.
- Every new string goes into `en.json`, `hi.json` and `mr.json`.

## Commands
- Services: `docker compose up -d postgres redis otp` (add `--profile ml --profile lang` for model and language services)
- API: `uvicorn app.main:app --reload --port 8001` (or the `api` container on 8001) · Worker: `arq worker.main.WorkerSettings`
- Tests: `pytest -q` · Lint: `ruff check . ; mypy app`
- App: `cd frontend; npm start` (port 8082; `npm run mock` without a backend) · App checks: `npm test ; npm run lint ; npm run typecheck`

## Git commits
- Commits are authored by the repo owner only. Do NOT add any "Co-Authored-By" trailer, "Generated with Claude Code" line, or session link to commit messages or PR descriptions. Plain, descriptive commit messages only.

## Working style for Claude Code
- At the start of a phase: read the referenced doc sections, inspect existing code, extend it. Never rewrite working code without reason.
- At the end of a phase: run tests + lint, fix failures, update `PROGRESS.md` (done, not done, known issues, next phase), tick the matching boxes from the docs' checklists, `git add -A`, commit with the phase name, push.
- If external data/keys are missing (GTFS feed, API key, GPU), build the fallback the docs describe, mark it clearly, and list what the user must provide in PROGRESS.md under "Needs from user". Do not stop the phase.
