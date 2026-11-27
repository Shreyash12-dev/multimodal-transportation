"""Conversation agent evaluation (Doc 1 D15, Backend Guide §15 "Language"): 345 queries in English, Hindi,
Marathi, Hinglish and Marathi-English (tests/fixtures/language_eval.json) -> accuracy per language and per
field
(origin, destination, budget, deadline, clarification).

CI: the LLM is replayed from tests/fixtures/llm_recorded/parse_responses.json. Those answers are SYNTHETIC
(what a correct parser returns, see scripts/build_language_eval.py), so CI measures everything after the LLM:
place resolution in three scripts, never-invent with Devanagari digits and number words, time conversion,
clarification. Live mode measures the real LLM:
    LANG_EVAL_LIVE=1 pytest tests/unit/test_conversation_eval.py -s     (LLM_PROVIDER / LLM_API_KEY set)
The report is printed (-s) and written to the pytest cache directory as language_eval_report.json.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest

from app.agents.conversation import agent as conversation
from app.agents.conversation.geocode import MANUAL_GAZETTEER, MemoryPlaceSearch, saved_places_from
from app.clients.llm_client import LLM, get_llm_client
from app.data.gazetteer import GazetteerIndex, load_csv
from app.schemas.request import ConversationInput
from app.utils.geo import haversine_m
from tests.conftest import FIXTURES

EVAL = json.loads((FIXTURES / "language_eval.json").read_text(encoding="utf-8"))
RECORDED = json.loads((FIXTURES / "llm_recorded" / "parse_responses.json").read_text(encoding="utf-8"))
LIVE = os.environ.get("LANG_EVAL_LIVE") == "1"
FIELDS = ("origin", "destination", "budget", "deadline", "clarification")
MATCH_M = 150.0
# the committed D5 manual sheet (the processed gazetteer is not in Git): local runs and CI measure the same
ENTRIES = load_csv(MANUAL_GAZETTEER)
# CI bar on the synthetic replay (the code after the LLM); live runs report and use a lower bar
MIN_ACCURACY = 0.9 if LIVE else 0.95


class ReplayLLM:
    """Answers each query with its recorded response."""

    enabled = True

    def __init__(self) -> None:
        self.by_text = {
            it["text"]: RECORDED["responses"][it["id"]]["response"]
            for it in EVAL["items"]
            if it["id"] in RECORDED["responses"]
        }

    async def json_call(
        self, system: str, user: str, schema: Any, *, timeout_ms: int, name: str = "r"
    ) -> dict[str, Any] | None:
        response: dict[str, Any] | None = self.by_text.get(json.loads(user)["text"])
        return response

    async def text_call(self, system: str, user: str, *, timeout_ms: int) -> str | None:
        return None


def place_coords() -> dict[str, tuple[float, float]]:
    out = {e.name_en: (e.lat, e.lon) for e in ENTRIES}
    for p in EVAL["meta"]["saved_places"].values():
        out[p["name"]] = (p["lat"], p["lon"])
    return out


def same_place(got: Any, expected: str | None, coords: dict[str, tuple[float, float]]) -> bool:
    if expected is None:
        return got is None
    if got is None:
        return False
    if expected == "current_location":
        loc = EVAL["meta"]["user_location"]
        return haversine_m(got.lat, got.lon, loc["lat"], loc["lon"]) < 1
    lat, lon = coords[expected]
    return haversine_m(got.lat, got.lon, lat, lon) < MATCH_M


async def run_eval(llm: LLM) -> dict[str, Any]:
    coords = place_coords()
    meta = EVAL["meta"]
    ctx = conversation.ConversationContext(saved_places=saved_places_from(meta["saved_places"]))
    deps = conversation.ConversationDeps(llm=llm, places=MemoryPlaceSearch(GazetteerIndex(ENTRIES)))
    score: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    failures: list[dict[str, Any]] = []
    for it in EVAL["items"]:
        inp = ConversationInput(
            request_id="r_eval",
            input_type="text",
            text=it["text"],
            language_hint=it["language"],
            user_location=meta["user_location"],
            now=meta["now"],
        )
        result = await conversation.parse(inp, ctx, deps)
        p, exp = result.parsed, it["expected"]
        deadline = p.constraints.arrive_by.strftime("%H:%M") if p.constraints.arrive_by else None
        clar = p.needs_clarification
        checks = {
            "origin": same_place(p.origin, exp["origin"], coords),
            # a query that must clarify is right on destination when it asks; otherwise the place must match
            "destination": clar
            if exp["needs_clarification"]
            else same_place(p.destination, exp["destination"], coords),
            "budget": p.constraints.max_cost_inr == exp["budget"],
            "deadline": deadline == exp["deadline"],
            "clarification": clar == exp["needs_clarification"],
        }
        for f, ok in checks.items():
            score[it["group"]][f].append(int(ok))
            score["all"][f].append(int(ok))
        if not all(checks.values()):
            failures.append(
                {
                    "id": it["id"],
                    "text": it["text"],
                    "failed": [f for f, ok in checks.items() if not ok],
                    "got": {
                        "origin": p.origin.name if p.origin else None,
                        "destination": p.destination.name if p.destination else None,
                        "budget": p.constraints.max_cost_inr,
                        "deadline": deadline,
                        "question": p.clarification_question,
                        "dropped": result.dropped,
                    },
                }
            )
    report = {
        group: {f: round(sum(v) / len(v), 3) for f, v in fields.items()} | {"n": len(fields["origin"])}
        for group, fields in score.items()
    }
    return {"mode": "live" if LIVE else RECORDED["meta"]["source"], "report": report, "failures": failures}


def print_report(out: dict[str, Any]) -> None:
    print(f"\nlanguage eval ({out['mode']} LLM answers)")
    print(f"{'group':<10}" + "".join(f"{f:>15}" for f in FIELDS) + f"{'n':>6}")
    for group, r in out["report"].items():
        print(f"{group:<10}" + "".join(f"{r[f]:>15.3f}" for f in FIELDS) + f"{r['n']:>6}")
    for f in out["failures"][:15]:
        print("  FAIL", f["id"], f["failed"], f["text"], "->", f["got"])


async def test_language_eval(request: pytest.FixtureRequest) -> None:
    if LIVE:
        llm: LLM = get_llm_client()
        if not llm.enabled:
            pytest.skip("LANG_EVAL_LIVE=1 needs LLM_PROVIDER / LLM_MODEL / LLM_API_KEY")
    else:
        llm = ReplayLLM()
    out = await run_eval(llm)
    print_report(out)
    cache = getattr(request.config, "cache", None)  # absent with -p no:cacheprovider
    cache_dir = Path(str(cache.mkdir("language_eval"))) if cache is not None else None
    if cache_dir is not None:
        (cache_dir / "language_eval_report.json").write_text(
            json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    assert EVAL["meta"]["count"] >= 300
    assert {"en", "hi", "mr", "hinglish", "mr_latin"} <= set(out["report"])
    for field in FIELDS:
        assert out["report"]["all"][field] >= MIN_ACCURACY, (
            field,
            out["report"]["all"],
            out["failures"][:10],
        )
    for group, r in out["report"].items():
        for field in FIELDS:
            assert r[field] >= MIN_ACCURACY - 0.05, (group, field, r)
