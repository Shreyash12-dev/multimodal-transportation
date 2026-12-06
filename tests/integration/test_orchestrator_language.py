"""Phase 9 through the orchestrator on the fixed demo data: text and voice input with the real Conversation
agent (LLM doubles), LLM explanation wording with the number check in en / hi / mr, the template fallback,
TTS within the deadline, and the deadline skipping the LLM wording."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from app.agents.conversation.asr import Transcript
from app.agents.conversation.geocode import MANUAL_GAZETTEER, MemoryPlaceSearch
from app.agents.decision import explain
from app.agents.orchestrator.agent import Orchestrator, OrchestratorDeps
from app.agents.orchestrator.state import UserContext
from app.data.gazetteer import GazetteerIndex, load_csv
from app.schemas.agents import ExplanationFact
from app.schemas.request import OrchestratorInput
from tests.demo_planner import demo_form_request, demo_planner, demo_reference, no_weather
from tests.journey_builders import spy
from tests.llm_fakes import FakeLLM, extraction

pytestmark = pytest.mark.usefixtures("demo_fares")

DEMO_TEXT = "I have Rs 100, need to reach college by 9 AM, and don't want to walk much"
COLLEGE = {"name": "COEP Technological University", "lat": 18.5293, "lon": 73.8568, "city": "pune"}
USER = UserContext(user_id="u_lang1", language="en", saved_places={"college": COLLEGE}, max_walk_m=800)
DEMO_PARSE = extraction(
    destination="college", arrive_by="09:00", max_cost_inr=100, preferences={"walk": "high"}
)
PLACES = MemoryPlaceSearch(GazetteerIndex(load_csv(MANUAL_GAZETTEER)))


def deps(llm: FakeLLM | None = None, **kw: Any) -> OrchestratorDeps:
    args: dict[str, Any] = {
        "route_planner": demo_planner,
        "models": spy(),
        "reference": demo_reference(),
        "use_cache": False,
        "weather": no_weather,
        "next_bus_otp": False,
        "llm": llm or FakeLLM(DEMO_PARSE),
        "places": PLACES,
    }
    return OrchestratorDeps(**{**args, **kw})


def text_request(text: str = DEMO_TEXT, lang: str = "en", **kw: Any) -> OrchestratorInput:
    body: dict[str, Any] = {
        "request_id": "r_text01",
        "input_type": "text",
        "text": text,
        "language_hint": lang,
        "user_location": {"lat": 18.5913, "lon": 73.7389},
        "now": "2026-11-12T07:40:00+05:30",
    }
    body.update(kw)
    return OrchestratorInput.model_validate(body)


# ---------------------------------------------------------------- text and voice
async def test_demo_as_text_end_to_end() -> None:
    out = await Orchestrator(deps()).run(text_request(), USER)
    r = out.response
    assert r.status == "ok" and r.transcript is None
    assert out.parsed is not None and out.parsed.destination.name == "COEP Technological University"
    assert out.parsed.constraints.max_cost_inr == 100 and out.parsed.constraints.max_walk_m == 800
    best = r.recommendations[0]
    assert best.journey.legs[1].route_id == "PUN:125" and best.metrics.total_cost_inr == 35
    assert {x.reason for x in r.removed} == {"over_budget"}
    assert explain.check_numbers(r.explanation_text, out.facts) == []
    assert "conversation" in out.timings and r.latency_ms < 2000


async def test_text_that_needs_a_place_clarifies_in_marathi() -> None:
    llm = FakeLLM(extraction(language="mr", arrive_by="09:00"))
    r = (await Orchestrator(deps(llm)).run(text_request("नऊ वाजेपर्यंत पोहोचायचे आहे", "mr"), USER)).response
    assert r.status == "clarify" and r.language == "mr" and r.clarification_question == "तुम्हाला कुठे जायचे आहे?"


async def test_llm_failure_uses_the_form_when_the_request_has_one() -> None:
    req = text_request(
        "hello", form=demo_form_request()["form"], ui_overrides=demo_form_request()["ui_overrides"]
    )  # text the rule-based fallback cannot read either
    out = await Orchestrator(deps(FakeLLM(None))).run(req, USER)
    r = out.response
    assert r.status == "ok" and "llm_parse_failed" in r.warnings
    assert r.recommendations[0].journey.legs[1].route_id == "PUN:125"


async def test_llm_failure_without_form_clarifies() -> None:
    r = (await Orchestrator(deps(FakeLLM(None))).run(text_request("hello"), USER)).response
    assert r.status == "clarify" and r.warnings == ["llm_parse_failed"]


@pytest.mark.parametrize(
    ("lang", "text"),
    [
        ("en", DEMO_TEXT),
        ("hi", "मेरे पास ₹100 हैं, सुबह 9 बजे तक कॉलेज पहुँचना है, ज़्यादा पैदल नहीं चलना"),
        ("mr", "माझ्याकडे ₹100 आहेत, सकाळी 9 पर्यंत कॉलेजला पोहोचायचे आहे, जास्त चालायचे नाही"),
    ],
)
async def test_typed_demo_without_llm_key_returns_routes(lang: str, text: str) -> None:
    """Known issue 60: no LLM key -> the rule-based parser, ranked routes, no question."""
    out = await Orchestrator(deps(FakeLLM(enabled=False))).run(text_request(text, lang), USER)
    r = out.response
    assert r.status == "ok" and r.language == lang and "llm_parse_failed" not in r.warnings
    assert r.recommendations[0].journey.legs[1].route_id == "PUN:125"
    assert {x.reason for x in r.removed} == {"over_budget"}
    assert explain.check_numbers(r.explanation_text, out.facts) == []


async def test_voice_echoes_the_transcript_and_asr_time_is_outside_the_budget() -> None:
    async def slow_asr(url: str, hint: str | None) -> Transcript:
        await asyncio.sleep(2.0)  # longer than the whole 1.8 s planning budget
        return Transcript(DEMO_TEXT, "en", 0.92)

    req = text_request(input_type="voice", text=None, audio_url="https://api.test/media/x")
    out = await Orchestrator(deps(transcribe=slow_asr)).run(req, USER)
    r = out.response
    assert r.status == "ok" and r.transcript == DEMO_TEXT
    assert r.recommendations[0].journey.legs[1].route_id == "PUN:125"
    assert r.what_if  # the deadline was moved by the ASR time, so optional work still ran
    assert out.parsed is not None and out.parsed.confidence == pytest.approx(0.9 * 0.92)


# ---------------------------------------------------------------- explanation wording
GOOD = {
    "en": "Take Bus 125: Rs 35 and about 56 min, you arrive around 8:35 AM, before your 9:00 AM deadline. "
    "Auto + Metro was removed because about Rs 122 is over your Rs 100 limit.",
    "hi": "बस 125 लें: ₹35, लगभग 56 मिनट, सुबह 8:35 के आसपास पहुँचेंगे। ऑटो + मेट्रो हटाया गया क्योंकि लगभग ₹122 "
    "आपकी ₹100 की सीमा से ज़्यादा है।",
    "mr": "बस 125 घ्या: ₹35, सुमारे 56 मिनिटे, सकाळी 8:35 च्या सुमारास पोहोचाल. रिक्षा + मेट्रो काढले कारण सुमारे "
    "₹122 तुमच्या ₹100 मर्यादेपेक्षा जास्त आहे.",
}


@pytest.mark.parametrize("lang", ["en", "hi", "mr"])
async def test_llm_wording_is_used_when_every_number_is_a_fact(lang: str) -> None:
    llm = FakeLLM(DEMO_PARSE | {"language": lang}, text=GOOD[lang])
    out = await Orchestrator(deps(llm)).run(text_request(lang=lang), USER)
    r = out.response
    assert r.status == "ok" and r.language == lang
    assert r.explanation_text == GOOD[lang]
    assert explain.check_numbers(r.explanation_text, out.facts) == []
    sent = json.loads(next(u for kind, u in llm.calls if kind == "text"))
    assert sent["language"] == lang and sent["draft"] and {f["key"] for f in sent["facts"]} >= {"best.cost"}


@pytest.mark.parametrize(
    ("lang", "bad"),
    [
        ("en", "Take Bus 125 for Rs 30, you will be there by 8:20 AM."),
        ("hi", "बस 125 लें, ₹४० में, लगभग 50 मिनट।"),
        ("mr", "बस 125 घ्या, पस्तीस नाही तर चाळीस रुपयांत."),  # number words are checked too
    ],
)
async def test_llm_wording_with_a_wrong_number_falls_back_to_the_template(lang: str, bad: str) -> None:
    llm = FakeLLM(DEMO_PARSE | {"language": lang}, text=bad)
    out = await Orchestrator(deps(llm)).run(text_request(lang=lang), USER)
    r = out.response
    assert r.explanation_text != bad and r.explanation_text.split(" ")[0] in ("Best:", "सबसे", "सर्वोत्तम:")
    assert explain.check_numbers(r.explanation_text, out.facts) == []


async def test_deadline_spent_keeps_the_template() -> None:
    class Clock:
        t = 0.0

        def __call__(self) -> float:
            return self.t

    clock = Clock()

    async def slow_planner(inp: Any) -> Any:
        out = await demo_planner(inp)
        clock.t += 1.75  # 50 ms left: below the explain reserve
        return out

    llm = FakeLLM(DEMO_PARSE, text=GOOD["en"])
    out = await Orchestrator(deps(llm, route_planner=slow_planner)).run(text_request(), USER, clock=clock)
    assert out.response.status == "ok" and out.response.explanation_text.startswith("Best: Bus 125")
    assert not any(kind == "text" for kind, _ in llm.calls)  # the LLM was not asked to word it


async def test_word_function_directly() -> None:
    facts = [ExplanationFact(key="a", value="Rs 35"), ExplanationFact(key="b", value="Bus 125")]
    assert await explain.word("Best: Bus 125. Rs 35.", facts, "en", FakeLLM(text="Bus 125, Rs 35."), 500) == (
        "Bus 125, Rs 35.",
        True,
    )
    assert await explain.word("T", facts, "en", FakeLLM(text=None), 500) == ("T", False)
    assert await explain.word("T", facts, "en", FakeLLM(enabled=False, text="x"), 500) == ("T", False)
    assert await explain.word("T", facts, "en", FakeLLM(text="Rs 36"), 500) == ("T", False)
    assert await explain.word("T", facts, "en", FakeLLM(text="ok"), 0) == ("T", False)


# ---------------------------------------------------------------- TTS
async def test_tts_audio_url_when_ready_within_the_budget() -> None:
    spoken: list[tuple[str, str, str]] = []

    async def speak(text: str, lang: str, user_id: str) -> str:
        spoken.append((text, lang, user_id))
        return "https://api.test/media/tts-token"

    user = UserContext(**{**USER.__dict__, "voice_replies": True})
    r = (await Orchestrator(deps(speak=speak)).run(text_request(), user)).response
    assert r.audio_url == "https://api.test/media/tts-token"
    assert spoken == [(r.explanation_text, "en", "u_lang1")]


async def test_slow_tts_gives_null_and_never_blocks_the_budget() -> None:
    cancelled: list[bool] = []

    async def slow(text: str, lang: str, user_id: str) -> str:
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            cancelled.append(True)
            raise
        return "late"

    user = UserContext(**{**USER.__dict__, "voice_replies": True})
    out = await Orchestrator(deps(speak=slow)).run(text_request(), user)
    assert out.response.audio_url is None and out.response.latency_ms < 2000
    await asyncio.sleep(0)
    assert cancelled == [True]


async def test_no_tts_unless_the_user_wants_voice_replies() -> None:
    called: list[str] = []

    async def speak(text: str, lang: str, user_id: str) -> str:
        called.append(text)
        return "x"

    r = (await Orchestrator(deps(speak=speak)).run(text_request(), USER)).response
    assert r.audio_url is None and called == []


async def test_clarification_question_is_spoken_too() -> None:
    async def speak(text: str, lang: str, user_id: str) -> str:
        return f"audio:{lang}"

    user = UserContext(**{**USER.__dict__, "voice_replies": True})
    llm = FakeLLM(extraction(language="hi"))
    r = (await Orchestrator(deps(llm, speak=speak)).run(text_request("कहीं जाना है", "hi"), user)).response
    assert r.status == "clarify" and r.audio_url == "audio:hi"
