# AI Multimodal Travel Decision Agent

Door-to-door trip planner for Pune, Mumbai and Nashik across walk, bus, metro, train, auto and cab. Understands
English, Hindi, Marathi and mixed text or voice; scores routes with ML models (with rule-based stubs as fallback);
ranks them by the user's priorities and explains the choice.

- Specification: [docs/](docs/) — read [CLAUDE.md](CLAUDE.md) first.
- Status: [PROGRESS.md](PROGRESS.md).

## Quick start (Windows, PowerShell)

```powershell
.\tasks.ps1 setup      # .venv (Python 3.11), requirements, .env from .env.example
.\tasks.ps1 up         # postgres (PostGIS) + redis in Docker
.\tasks.ps1 run        # API on http://localhost:8001  (GET /health)
.\tasks.ps1 test       # pytest
.\tasks.ps1 lint       # ruff + mypy
```

Linux / CI: the same targets via `make`.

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
| `scripts/`, `deploy/` | Data loading, demo, Dockerfiles, CI |
