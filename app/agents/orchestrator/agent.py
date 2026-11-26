"""Orchestrator agent (Agent 1). Doc 2 §5, Backend Guide §9.

Placeholder: built in Phase 8. Single entry point: run(input) -> output.
"""

from __future__ import annotations

from app.schemas.request import OrchestratorInput
from app.schemas.response import FinalResponse


def run(input: OrchestratorInput) -> FinalResponse:
    """Run the orchestrator agent."""
    raise NotImplementedError("Orchestrator agent is built in Phase 8")
