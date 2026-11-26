"""Monitoring (Agent 9). Doc 2 §5, Backend Guide §9.

Placeholder: built in Phase 13. Single entry point: run(input) -> output.
"""

from __future__ import annotations

from typing import Any, TypeAlias

MonitoringInput: TypeAlias = dict[str, Any]
MonitoringOutput: TypeAlias = dict[str, Any]


def run(input: MonitoringInput) -> MonitoringOutput:
    """Run the monitoring agent."""
    raise NotImplementedError("Monitoring agent is built in Phase 13")
