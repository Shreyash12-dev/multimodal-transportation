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
.\tasks.ps1 run        # API on http://localhost:8000  (GET /health)
.\tasks.ps1 test       # pytest
.\tasks.ps1 lint       # ruff + mypy
```

Linux / CI: the same targets via `make`.

## Layout

| Path | What |
|------|------|
| `contracts/` | JSON Schemas shared with the ML person (models) and the app (agents) |
| `app/` | FastAPI app, 9 agents, clients, stubs, data layer |
| `alembic/` | Database migrations |
| `worker/` | arq background jobs |
| `ml/` | ML serving (:9000), training, local mirror of the Drive tree `TravelAI/` |
| `lang_service/` | ASR, translation, TTS (:9100) |
| `frontend/` | Expo React Native app |
| `routing/` | OpenTripPlanner config (GTFS/OSM not in Git) |
| `tests/` | unit, contract, integration, e2e, fixtures |
| `scripts/`, `deploy/` | Data loading, demo, Dockerfiles, CI |
