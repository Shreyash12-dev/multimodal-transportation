"""ML serving app on :9000: POST /predict/{crowd,delay,eta,safety,lastmile,fare,rank} (Doc 1 §3-4).

Placeholder: built in Phase 14. Request {"items": [...]}, response {"items": [...]} in the same order (M1).
Each trained model falls back to its rules version on failure and reports the rules model_version.
"""

from __future__ import annotations

from fastapi import FastAPI

app = FastAPI(title="TravelAI ML serving", version="0.1.0")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
