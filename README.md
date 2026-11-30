# AI Multimodal Travel Decision Agent

Door-to-door trip planner for Pune, Mumbai and Nashik across walk, bus, metro, train, auto and cab. Understands
English, Hindi, Marathi and mixed text or voice; scores routes with ML models (with rule-based stubs as fallback);
ranks them by the user's priorities and explains the choice.

- Specification: [docs/](docs/) — read [CLAUDE.md](CLAUDE.md) first.
- Status: [PROGRESS.md](PROGRESS.md).
- Running it for others: [docs/DEPLOY.md](docs/DEPLOY.md), [docs/SECURITY.md](docs/SECURITY.md),
  [docs/PERFORMANCE.md](docs/PERFORMANCE.md).

## Quick start (Windows, PowerShell)

```powershell
.\tasks.ps1 setup      # .venv (Python 3.11), requirements, .env from .env.example
.\tasks.ps1 up         # postgres (PostGIS) + redis in Docker
.\tasks.ps1 run        # API on http://localhost:8001  (GET /health)
.\tasks.ps1 test       # pytest
.\tasks.ps1 lint       # ruff + mypy
```

Linux / CI: the same targets via `make`.

## The three cities

```powershell
.\scripts\load_all.ps1 -Download   # build / extract the data in Docker and load it (all three cities)
.\tasks.ps1 load                   # load data already downloaded     (.\tasks.ps1 load nashik for one city)
.\tasks.ps1 otp                    # build the routing graph and serve it on OTP_PORT (8081)
docker compose --profile routing up -d --wait postgres redis otp api
```

**Routing is one OpenTripPlanner graph holding all three cities** (`routing/all`). It was chosen because Docker
here has little memory: one Java server, one port. Measured on this PC (Docker 7.6 GiB):

| | Build peak (container) | Serving (peak under load) |
|---|---|---|
| All three cities | 1.7 GiB (1.45 GiB with the default 2 GB heap) | 1.1-1.3 GiB with `-Xmx1536m`; limit 2 GiB |
| Pune alone | 1.1 GiB | not re-measured |
| Mumbai alone | 1.2 GiB | |
| Nashik alone | 0.5 GiB | |

Docker Desktop needs about **4 GiB free** for this stack (OTP up to 2 GiB, the rest well under 1 GiB; the language
service needs 3 GiB more when it runs). To serve a city from its own router instead, build it with
`.\scripts\build_otp_graph.ps1 -City mumbai` and give its address in `OTP_URL_MUMBAI`; see
[routing/README.md](routing/README.md). Trips are planned inside one city.

Data for Mumbai and Nashik is **built from published lists and OpenStreetMap, with headway-based timetables**; it
is not an operator feed. See "Data quality per city" in [PROGRESS.md](PROGRESS.md).

## Ports

Fixed host ports, chosen so this stack runs next to another local project (compose name `travel-agent`, which holds
8000, 5432, 6379, 8080 and 9000). Do not change them in later phases. Each can be overridden in `.env` only if
something else takes it; containers keep their internal ports, so compose service URLs never change.

| Service | Host port | `.env` variable | Container port | From the host |
|---------|-----------|-----------------|----------------|---------------|
| api (FastAPI) | 8001 | `API_PORT` | 8000 | http://localhost:8001/health |
| postgres (PostGIS) | 5433 | `PG_PORT` | 5432 | `localhost:5433` |
| redis | 6380 | `REDIS_PORT` | 6379 | `redis://localhost:6380/0` |
| otp (OpenTripPlanner) | 8081 | `OTP_PORT` | 8080 | http://localhost:8081/otp/ |
| ml-serving | 9001 | `ML_PORT` | 9000 | http://localhost:9001/health |
| lang-service | 9100 | `LANG_PORT` | 9100 | http://localhost:9100/health |
| Expo dev server (frontend) | 8082 | - | - | `cd frontend; npm start` (see [frontend/README.md](frontend/README.md)) |

Compose project name: `multimodal-transportation`. Never `travel-agent`: that name belongs to the other stack, and
reusing it would take over its containers and volumes.

## Layout

| Path | What |
|------|------|
| `contracts/` | JSON Schemas shared with the ML person (models) and the app (agents) |
| `app/` | FastAPI app, 9 agents, clients, stubs, data layer |
| `alembic/` | Database migrations |
| `worker/` | arq background jobs |
| `ml/` | ML serving (host :9001), training, local mirror of the Drive tree `TravelAI/` |
| `lang_service/` | ASR, translation, TTS (host :9100) |
| `frontend/` | Expo React Native app |
| `routing/` | OpenTripPlanner config (GTFS/OSM not in Git) |
| `tests/` | unit, contract, integration, e2e, fixtures |
| `scripts/`, `deploy/` | Data loading, demo, latency benchmark; Dockerfiles, production compose, nginx, CI |
