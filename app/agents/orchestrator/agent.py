"""Orchestrator (Agent 1). Doc 2 §5, Backend Guide §9.

Placeholder: built in Phase 8. Single entry point: run(input) -> output.
"""

from __future__ import annotations

from typing import Any, TypeAlias

OrchestratorInput: TypeAlias = dict[str, Any]
OrchestratorOutput: TypeAlias = dict[str, Any]


def run(input: OrchestratorInput) -> OrchestratorOutput:
    """Run the orchestrator agent."""
    raise NotImplementedError("Orchestrator agent is built in Phase 8")
