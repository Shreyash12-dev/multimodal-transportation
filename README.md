# AI Multimodal Travel Decision Agent

[![ci](https://github.com/Shreyash12-dev/multimodal-transportation/actions/workflows/ci.yml/badge.svg)](https://github.com/Shreyash12-dev/multimodal-transportation/actions/workflows/ci.yml)

**[Live demo (sample data)](https://shreyash12-dev.github.io/multimodal-transportation/)**

A door-to-door trip planner for **Pune, Mumbai and Nashik** across walk, bus, metro, train, auto and cab. Ask in
English, Hindi, Marathi or a mix; it builds the routes, scores each one for time, cost, crowd, safety and walking,
removes what breaks your limits, ranks the rest by your priorities and says why in your language.

> *"I have Rs 100, need to reach college by 9 AM, and don't want to walk much."*

<p align="center">
  <img src="docs/screenshots/demo.gif" width="300" alt="The demo: a typed request, a follow-up question, ranked routes, the route map, next-bus and what-if advice, Marathi results, a demo ticket and a delay alert">
</p>

| Ask | Compare | Understand |
|---|---|---|
| <img src="docs/screenshots/plan.png" width="250" alt="Plan screen with the English example sentence"> | <img src="docs/screenshots/results-card.png" width="250" alt="Best option: Bus 125 with time, fare, crowd, seat chance and safety, each estimate labelled"> | <img src="docs/screenshots/results.png" width="250" alt="Results with warnings and the explanation naming the removed option"> |
| **Route** | **Wait or take?** | **Leave later?** |
| <img src="docs/screenshots/route.png" width="250" alt="Route map from Hinjewadi to COEP"> | <img src="docs/screenshots/next-bus.png" width="250" alt="Next-bus advisor"> | <img src="docs/screenshots/what-if.png" width="250" alt="What-if simulator for leaving 20 minutes later"> |
| **मराठी** | **Demo ticket** | **Delay alert** |
| <img src="docs/screenshots/results-marathi.png" width="250" alt="The same results in Marathi"> | <img src="docs/screenshots/ticket.png" width="250" alt="QR ticket with a demo watermark"> | <img src="docs/screenshots/trip-alert.png" width="250" alt="Trip screen with a delay alert"> |

Screenshots are the web build of the app against the local backend (early December 2026, on the old demo date
10 Nov; the GIF still shows the follow-up question the typed request got before the rule-based parser). The delay
alert was sent by hand: no operator publishes a live feed here.

The live demo is the app's web build running on recorded sample answers, with no backend: the Pune demo request in
English, Hindi and Marathi, one Mumbai and one Nashik trip, and the whole flow through to a demo ticket and
feedback. Sign in with any 10-digit number and the code `123456`.

## The problem

A Pune commute is rarely one vehicle. Map apps mostly answer "what is fastest"; a student wants to know what fits
**Rs 100, a 9 AM deadline and tired legs**, whether the next bus will be less packed, and how late they can leave.
This project treats that as a decision problem:

- **Hard limits** (budget, deadline, walking) filter; **soft wishes** become weights.
- Every number is computed by code and every estimate is labelled as one.
- The language model only reads the request and words the answer. It never routes, ranks or invents a number: the
  explanation is checked against a facts list, and falls back to a template if a number does not match. Without an
  LLM key, a rule-based reader in code understands typed requests in English, Hindi and Marathi.
- Nothing depends on a trained model, a live feed or an API key: each has a fallback and a warning code.

## Try it locally

The app alone, with no backend and no Docker (Node 22.13+, 24.3+ or 26):

```powershell
git clone https://github.com/Shreyash12-dev/multimodal-transportation.git
cd multimodal-transportation/frontend
npm install
npm run mock                       # development server on mock answers: http://localhost:8082 (press w)
```

Or exactly what the live demo serves:

```powershell
npm run build:demo                 # static web build with the sample answers, into frontend/dist
npm run serve:demo                 # http://localhost:8082/multimodal-transportation/
```

The full system, with real routing, scoring and booking, is under [Setup](#setup-windows-powershell).

## What it does

| Feature | Detail |
|---|---|
| Door-to-door routes | OpenTripPlanner on GTFS + OpenStreetMap; auto-to-metro and walk/auto variants |
| Scoring | time (p50, p90), fare, crowd and seat chance, safety by time of day, walking, accessibility |
| Decision | constraint filter, Pareto filter, weighted ranking, reason chips, "closest options" when nothing fits |
| Next bus | take this one or wait, from the next 3-4 departures (a code rule) |
| What-if | leave now, +20 min, peak, after peak, latest safe departure |
| Languages and voice | English, Hindi, Marathi, mixed text; speech through Whisper and a TTS service |
| Travel | demo booking with QR ticket (opens offline), delay alerts, two-tap crowd feedback |
| Privacy | only a keyed hash of the phone number; anonymous crowd taps; voice deleted after 24 h; Delete my data |

## Architecture

```mermaid
flowchart TB
  APP["App: Expo / React Native<br/>16 screens, en / hi / mr"] -->|"/v1 JSON + JWT"| API["FastAPI :8001<br/>auth, rate limits"]

  API --> ORCH
  subgraph ORCH["1 Orchestrator: LangGraph, 1.8 s deadline"]
    direction LR
    A2["2 Conversation"] --> A3["3 Route planner"]
    A3 --> A4["4 Last-mile"]
    A3 --> A5["5 Scoring"]
    A4 --> A5
    A5 --> A6["6 Next-bus and What-if"]
    A6 --> A7["7 Decision and explanation"]
  end

  API --> A8["8 Booking (demo)"]
  API --> A9["9 Monitoring and feedback"]
  WORKER["arq worker<br/>pollers, alerts, retention, exports"] --> A9

  ORCH --> CLIENTS["app/clients: every outside call"]
  CLIENTS --> OTP["OpenTripPlanner :8081<br/>GTFS + OSM"]
  CLIENTS --> ML["ml-serving :9001<br/>/predict/*"]
  CLIENTS -. "fallback" .-> STUBS["rule-based stubs<br/>(never deleted)"]
  CLIENTS --> LANG["lang-service :9100<br/>ASR, translation, TTS"]
  CLIENTS --> EXT["LLM, traffic, weather,<br/>geocoder, push"]

  ORCH --> DB[("Postgres + PostGIS :5433")]
  ORCH --> REDIS[("Redis :6380")]
  A8 --> DB
  A9 --> DB
  WORKER --> REDIS
```

A form or slider request skips agent 2. Only "no candidate journey at all" (route engine down) ends in an error.

### The 9 agents

| # | Agent | Job | How |
|---|---|---|---|
| 1 | Orchestrator | runs the graph, time budgets, fallbacks, warnings | LangGraph |
| 2 | Conversation and constraint | text or voice to origin, destination, limits and weights; asks one question | LLM with a JSON schema, then code checks (never invent a limit) |
| 3 | Route planner | 10-30 candidate journeys with the next departures | OpenTripPlanner, deterministic |
| 4 | Last-mile | walking, accessibility, auto variants, auto fare and wait | code + last-mile and fare models |
| 5 | Scoring | all metrics, one batch call per model | code + models |
| 6 | Next-bus and What-if | wait or take; other departure times; latest safe departure | code rule + models |
| 7 | Decision and explanation | filter, Pareto, rank, explain | code; optional LLM wording, number-checked |
| 8 | Booking | demo ticket with QR | code, no payment |
| 9 | Monitoring and feedback | delay alerts, crowd taps, ratings | code |

### The 7 models

Each has one contract ([contracts/models](contracts/models/)), a rule-based stub with the same input and output, and,
except fare, a training script. **What serves today is the rules version.** The trained versions learned from
**simulated** data, so their scores show that the pipeline works and say nothing about real accuracy.

| Model | Predicts | Serving now | Trained version vs stub (1,000 simulated cases) |
|---|---|---|---|
| crowd | crowd level, load, seat chance | `crowd-v0.1.0-rules` | macro F1 0.74 → 0.82 |
| delay | p50 / p90 delay, on-time probability | `delay-v0.1.0-buffer` | pinball loss 0.854 → 0.844 |
| eta | corrected auto / cab time | `eta-v0.1.0-passthrough` | MAE 5.18 → 4.06 min |
| safety | 0-1 score and factors by time of day | `safety-v0.1.0-osm-weights` | Spearman 0.22 → 0.97, against our own proxy label |
| lastmile | auto / cab wait and availability | `lastmile-v0.1.0-rules` | wait MAE 4.79 → 4.27 min |
| rank | personal order of routes | `rank-v0-passthrough` | top-1 0.648 → 0.622 (worse; not used) |
| fare | fare from tariff cards | `fare-v1-rto` | formula, not trained |

Swapping a stub for a trained model, and rolling back: **[docs/MODEL_SWAP.md](docs/MODEL_SWAP.md)**.

## Tech stack

| Layer | Tools |
|---|---|
| API and agents | Python 3.11, FastAPI, Pydantic v2, LangGraph, SQLAlchemy 2 (async), Alembic |
| Routing | OpenTripPlanner 2.6, GTFS, OpenStreetMap |
| Data | PostgreSQL 16 + PostGIS 3.4 + pg_trgm, Redis 7, arq |
| ML | LightGBM, separate FastAPI serving with a model registry |
| Language | provider-agnostic LLM client (Anthropic or OpenAI-compatible), faster-whisper, IndicTrans2, Indic Parler-TTS / espeak-ng |
| App | Expo SDK 58, React Native, TypeScript, expo-router, TanStack Query, Zustand, i18next |
| Quality and delivery | pytest, ruff, mypy (strict), Jest, React Native Testing Library, Maestro, Docker Compose, nginx, GitHub Actions |

## Setup (Windows, PowerShell)

**You need:** Docker Desktop with about 4 GB free for it (3 GB more with voice), Python 3.11, Node 22.13+, 24.3+ or
26, and Git. Python tests and everything that touches the database run **inside Docker**: Windows Smart App Control
can block the database driver in a local venv.

```powershell
git clone https://github.com/Shreyash12-dev/multimodal-transportation.git
cd multimodal-transportation
.\tasks.ps1 setup                 # .venv, requirements, .env copied from .env.example
```

**Data** (once; GTFS, OSM and the routing graph are not in Git):

```powershell
# the OpenStreetMap zone file that contains Maharashtra (about 220 MB)
docker compose run --rm --build --no-deps -v "${PWD}:/srv" api python ml/TravelAI/04_notebooks/data_download/d3_osm.py --pbf
.\scripts\load_all.ps1 -Download  # build the feeds, migrate, load all three cities, seed the demo user
.\tasks.ps1 otp                   # build one routing graph for the three cities and serve it
```

**Run:**

```powershell
docker compose --profile routing --profile ml up -d --build --wait postgres redis otp ml-serving api worker
cd frontend
npm install                       # first time
npm start                         # http://localhost:8082 (press w), or scan the code with Expo Go (SDK 58)
```

No backend at all? `npm run mock` answers every call from the backend's fixtures.

**Voice** (optional): `docker compose --profile lang up -d lang-service`. It needs about 3 GB; on a CPU-only laptop
transcription can take longer than the API waits, and the app then asks you to type.

Linux and CI use the same targets through `make`.

### Docker services and ports

Fixed host ports, chosen so this stack can run next to another local project (compose name `travel-agent`, which
holds 8000, 5432, 6379, 8080 and 9000). Containers keep their internal ports.

| Service | Host port | `.env` variable | Profile |
|---|---|---|---|
| api | 8001 | `API_PORT` | default |
| worker | - | - | default |
| postgres (PostGIS) | 5433 | `PG_PORT` | default |
| redis | 6380 | `REDIS_PORT` | default |
| otp | 8081 | `OTP_PORT` | `routing` |
| ml-serving | 9001 | `ML_PORT` | `ml` |
| lang-service | 9100 | `LANG_PORT` | `lang` |
| Expo dev server | 8082 | - | `cd frontend; npm start` |

The compose project name is `multimodal-transportation`. Routing is one graph for all three cities (about 1.1-1.3 GB
while serving); [routing/README.md](routing/README.md) has the measurements and how to serve a city on its own.
Running it on a server (nginx, TLS, production compose, app builds): [docs/DEPLOY.md](docs/DEPLOY.md).

## Environment keys and fallbacks

Everything works with the defaults in [.env.example](.env.example). Each key adds something; without it the app says so.

| Key | Adds | Without it |
|---|---|---|
| `LLM_PROVIDER`, `LLM_API_KEY` (`LLM_MODEL`, `LLM_BASE_URL`) | typed and spoken requests are understood; LLM wording | text and voice get one question (`llm_parse_failed`); the form and sliders work fully; template explanations |
| `TRAFFIC_PROVIDER`, `TRAFFIC_API_KEY` (TomTom or HERE) | live road times | typical speeds by hour, `traffic_unavailable` |
| `GTFS_RT_FEEDS` | live bus delays | timetable only, `live_bus_missing`, softer wording |
| `WEATHER_API_KEY` | commercial use of Open-Meteo | free forecast (non-commercial); on failure dry, 27 °C |
| `TRANSITLAND_API_KEY` | operator GTFS where published | feeds built from published lists |
| `HF_TOKEN` | gated translation and Indic TTS models | translation off, espeak-ng voice |
| `ASR_URL`, `TTS_URL`, `TRANSLATE_URL` | language service | Voice tab says it is unavailable; text works |
| `FCM_SERVICE_ACCOUNT_FILE` | push notifications | the trip screen checks for alerts every 30 s |
| `SMS_PROVIDER` | real one-time codes | demo login only (no provider is integrated yet) |
| `USE_STUB_<MODEL>=false` | a model served by ml-serving | the stub answers (also the automatic fallback) |
| `JWT_SECRET`, `SERVICE_TOKEN`, `PHONE_HASH_SECRET` | - | development placeholders; a production API refuses them |
| `GRIEVANCE_CONTACT` (`frontend/.env`) | the address in the consent text | placeholder `contact@example.com` |

## Run the demo

Log in with `9999999999` and code `123456` (`DEMO_MODE=true`), set **From** to `Hinjewadi Phase 1` and **To** to
`college`, switch on **Demo time** at the bottom of Plan, and follow **[docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)**, a five-minute walkthrough with the exact inputs. From a terminal:

```powershell
.\tasks.ps1 demo        # the acceptance request against the running API
.\tasks.ps1 demo-wait   # "wait for the next bus", with a clearly labelled simulated live delay
```

On the loaded Pune data the answer is **walk + bus 125, Rs 40, first**, with Auto + Metro (about Rs 237) removed as
over budget. The automated acceptance test uses a fixed fixture set instead (Rs 35; Metro + auto about Rs 120):
`tests/e2e/test_demo_request.py`.

## API

Interactive docs while the API runs: **http://localhost:8001/docs** (switched off in staging and production).
Request and response shapes are JSON Schemas in [contracts/agents](contracts/agents/); the app's TypeScript types
are generated from them. Main calls: `POST /v1/plan`, `POST /v1/book`, `POST /v1/feedback`, `GET /v1/alerts`,
`GET /v1/places/suggest`, `GET /health`, `GET /v1/models/status`.

## Testing and CI

```powershell
.\tasks.ps1 test-services          # the full backend suite in Docker (Postgres, Redis, ml-serving)
cd frontend; npm test; npm run typecheck; npm run lint
maestro test -e APP_URL=exp://<PC-IP>:8082 e2e/full_demo.yaml    # needs Maestro and a device
```

Unit tests cover everything that decides (filter, Pareto, ranking, next-bus rule, aggregation); contract tests run
stubs and trained models through the same schemas; integration and end-to-end tests run against Postgres and Redis
with recorded route-engine answers. [GitHub Actions](.github/workflows/ci.yml) runs a secret scan, ruff, mypy, pytest,
the app's lint, types and Jest, four image builds and a check of the production compose and nginx files.
[A second workflow](.github/workflows/pages.yml) builds the web demo and publishes it to GitHub Pages on every push
to `main`.

Measured latency of the demo request on a laptop: about 0.2-0.3 s (p95), against a 2 s target
([docs/PERFORMANCE.md](docs/PERFORMANCE.md)). Security and privacy: [docs/SECURITY.md](docs/SECURITY.md).

## Data sources and licences

Full record, one row per source: **[ml/TravelAI/01_data/LICENCES.md](ml/TravelAI/01_data/LICENCES.md)**.

| Data | Source | Note |
|---|---|---|
| Streets, places, safety signals, metro and rail stop order | OpenStreetMap (ODbL 1.0) | © OpenStreetMap contributors |
| Bus and metro timetables | built from published route lists; headway based | **not operator feeds** |
| Fares | public tariff notices and press reports | unverified slabs are labelled estimates |
| Weather | Open-Meteo (CC BY 4.0) | Weather data by Open-Meteo.com; free tier is non-commercial |
| Holidays and events | government notifications and public sheets | some dates provisional |
| Speech, translation, voice | Whisper (MIT), IndicTrans2 (MIT), Indic Parler-TTS (Apache-2.0), espeak-ng (GPL-3.0, separate program) | downloaded at run time |

## Limitations

- **No model is trained on real data.** Trained versions are simulated and none is in production.
- **Bookings and payments are demos.** No money moves and no ticket is valid for travel.
- **Login is a demo:** a fixed one-time code; no SMS provider.
- Timetables are built, not official: Mumbai bus coverage is small, Nashik is the thinnest (half its stop positions
  are interpolated, and its timetable source's terms are unchecked). Trips stay inside one city.
- No live bus positions or traffic without feeds and keys. No LLM key is configured: the LLM parser has only been
  measured on recorded, synthetic answers, and typed requests go through the rule-based reader, which reads all 345
  evaluation sentences right but was tuned on sentences of the same patterns.
- Tested on web and in automated tests; **not yet on a physical phone**. Scrolling 30 results misses 60 fps on a
  throttled browser. Push has never been received.
- The production stack has been tried on one PC, not on a server. The consent text has had no legal review.

The complete, numbered list is in [PROGRESS.md](PROGRESS.md).

## Roadmap

1. Phone testing and a preview build; a real map tile provider.
2. An LLM key, then measure parsing in all three languages on real answers.
3. Collect real data: crowd taps, auto wait survey, traffic polls; retrain, compare, swap in only what beats its stub.
4. Operator GTFS and GTFS-Realtime; official fare charts.
5. A server and domain, an SMS provider, push notifications.
6. Real ticketing (operators or ONDC) behind the same booking contract; the personalisation ranker.

## Repository

| Path | What |
|---|---|
| `app/` | FastAPI app, the 9 agents, clients, stubs, data layer |
| `contracts/` | JSON Schemas shared by backend, ML and app |
| `frontend/` | the Expo app ([its README](frontend/README.md)) |
| `ml/` | model serving, training, the local mirror of the shared Drive tree |
| `lang_service/`, `worker/` | speech and translation service; background jobs |
| `routing/` | OpenTripPlanner configuration |
| `tests/`, `scripts/`, `deploy/` | tests, data loading and demos, Docker and production files |
| `docs/` | the four specification guides, deployment, security, performance, model swap, demo script |
| [`PROGRESS.md`](PROGRESS.md) | what is done, what is not, known issues |

## Author

**Shreyash Magar** · GitHub [@Shreyash12-dev](https://github.com/Shreyash12-dev)
