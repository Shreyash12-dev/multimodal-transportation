"""Latency budget helpers (Backend Guide §8 node wrapper, §12 budgets).

Each orchestrator node runs with its own timeout from NODE_BUDGET_MS, capped by what is left of the global
1.8 s deadline. When the deadline passes, optional work (what-if, LLM wording) is skipped.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Final, TypeVar

T = TypeVar("T")

GLOBAL_DEADLINE_MS: Final = 1800

NODE_BUDGET_MS: Final[dict[str, int]] = {
    "conversation": 600,  # skipped for form / slider requests
    "route_planner": 400,
    "lastmile_scoring": 500,  # last-mile + scoring, batched and parallel
    "next_bus_whatif": 200,
    "decision": 300,
}

MODEL_BATCH_TIMEOUT_MS: Final = 300


class Deadline:
    """Monotonic deadline for one request."""

    def __init__(self, budget_ms: int = GLOBAL_DEADLINE_MS, *, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self.start = clock()
        self.budget_ms = budget_ms

    def elapsed_ms(self) -> int:
        return int((self._clock() - self.start) * 1000)

    def remaining_ms(self) -> int:
        return max(0, self.budget_ms - self.elapsed_ms())

    def expired(self) -> bool:
        return self.remaining_ms() <= 0

    def node_timeout_ms(self, node: str) -> int:
        """Timeout for a node: its own budget, never past the global deadline."""
        return min(NODE_BUDGET_MS.get(node, self.budget_ms), self.remaining_ms())


async def run_with_budget(
    coro_fn: Callable[[], Awaitable[T]],
    timeout_ms: int,
    fallback: Callable[[], T],
) -> tuple[T, bool, int]:
    """Run coro_fn with a timeout. Returns (result, used_fallback, elapsed_ms).

    Any exception or timeout yields fallback(); callers add the matching warning code.
    """
    start = time.monotonic()
    try:
        if timeout_ms <= 0:
            raise TimeoutError
        result = await asyncio.wait_for(coro_fn(), timeout=timeout_ms / 1000)
        used_fallback = False
    except Exception:
        result = fallback()
        used_fallback = True
    return result, used_fallback, int((time.monotonic() - start) * 1000)
