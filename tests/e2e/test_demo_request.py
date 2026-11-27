"""Acceptance demo (CLAUDE.md): must always pass once the orchestrator exists (Phase 8).

"I have Rs 100, need to reach college by 9 AM, and don't want to walk much"
origin Hinjewadi Phase 1 (18.5913, 73.7389) -> COEP (18.5293, 73.8568), now 2026-11-10T07:40:00+05:30.
Expect: status ok; Metro + auto (~Rs 120) removed as over_budget; Bus PUN:125 + walk (~Rs 35) rank 1;
every number in explanation_text is in the facts list; latency < 2 s.
Fixed data: tests/fixtures/demo_gtfs (GTFS + fixture-only fare table + expected.json); the data part is
already checked by tests/e2e/test_demo_data.py (Phase 4).
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.skip(reason="Orchestrator built in Phase 8; un-skip then")


def test_demo_request() -> None:
    raise AssertionError("enable in Phase 8")
