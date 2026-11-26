"""Scoring agent (Agent 5). Doc 2 §5, Backend Guide §9.

Placeholder: built in Phase 7. Single entry point: run(input) -> output.
"""

from __future__ import annotations

from app.schemas.agents import ScoringInput
from app.schemas.scoring import ScoredJourney


def run(input: ScoringInput) -> list[ScoredJourney]:
    """Run the scoring agent."""
    raise NotImplementedError("Scoring agent is built in Phase 7")
