"""Conversation (Agent 2). Doc 2 §5, Backend Guide §9.

Placeholder: built in Phase 9. Single entry point: run(input) -> output.
"""

from __future__ import annotations

from typing import Any, TypeAlias

ConversationInput: TypeAlias = dict[str, Any]
ConversationOutput: TypeAlias = dict[str, Any]


def run(input: ConversationInput) -> ConversationOutput:
    """Run the conversation agent."""
    raise NotImplementedError("Conversation agent is built in Phase 9")
