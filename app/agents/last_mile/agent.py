"""Last-mile agent (Agent 4). Doc 2 §5, Backend Guide §9.

Placeholder: built in Phase 6. Single entry point: run(input) -> output.
"""

from __future__ import annotations

from app.schemas.agents import LastMileInput
from app.schemas.journey import Journey


def run(input: LastMileInput) -> list[Journey]:
    """Run the last-mile agent."""
    raise NotImplementedError("Last-mile agent is built in Phase 6")
