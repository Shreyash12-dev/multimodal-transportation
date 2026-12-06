"""Conversation agent (Agent 2): never-invent, places, clarification, voice, failures, weights, answers."""

from __future__ import annotations

import io
import json
import wave
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.agents.conversation import agent, asr, translate
from app.agents.conversation.agent import ConversationContext, ConversationDeps
from app.agents.conversation.geocode import MANUAL_GAZETTEER, MemoryPlaceSearch, saved_places_from
from app.core.config import get_settings
from app.data import media
from app.data.gazetteer import GazetteerIndex, load_csv
from app.schemas.common import Weights
from app.schemas.request import ConversationInput
from tests.llm_fakes import FakeLLM, extraction

NOW = "2026-11-12T07:40:00+05:30"
HOME = {"lat": 18.5913, "lon": 73.7389}
COEP = {"name": "COEP Technological University", "lat": 18.5293, "lon": 73.8568, "city": "pune"}
PLACES = MemoryPlaceSearch(GazetteerIndex(load_csv(MANUAL_GAZETTEER)))
CTX = ConversationContext(saved_places=saved_places_from({"college": COEP}))
DEMO_TEXT = "I have Rs 100, need to reach college by 9 AM, and don't want to walk much"


def inp(text: str | None = DEMO_TEXT, **kw: Any) -> ConversationInput:
    args: dict[str, Any] = {
        "request_id": "r_c1",
        "input_type": "text",
        "text": text,
        "language_hint": "en",
        "user_location": HOME,
        "now": NOW,
        "user_defaults": {"max_walk_m": 800},
    }
    args.update(kw)
    return ConversationInput(**args)


async def parse(
    text: str | None, answer: dict[str, Any] | None, ctx: ConversationContext = CTX, **kw: Any
) -> Any:
    deps = kw.pop("deps", None) or ConversationDeps(llm=FakeLLM(answer), places=PLACES)
    return await agent.parse(inp(text, **kw), ctx, deps)


# ---------------------------------------------------------------- the demo request
async def test_demo_request() -> None:
    r = await parse(
        DEMO_TEXT,
        extraction(destination="college", arrive_by="09:00", max_cost_inr=100, preferences={"walk": "high"}),
    )
    p = r.parsed
    assert not p.needs_clarification and r.warnings == [] and r.dropped == []
    assert p.origin.name == "My location" and (p.origin.lat, p.origin.lon) == (18.5913, 73.7389)
    assert p.destination.name == "COEP Technological University"
    c = p.constraints
    assert c.max_cost_inr == 100 and c.arrive_by.isoformat() == "2026-11-12T09:00:00+05:30"
    assert c.min_p_on_time == 0.7  # from config, because arrive_by exists
    assert c.max_walk_m == 800  # the saved hard limit; "don't want to walk much" is only a weight
    assert p.weights.walk == max(p.weights.model_dump().values())
    assert abs(p.weights.total() - 1) < 1e-9 and p.confidence == 0.9


# ---------------------------------------------------------------- never invent
@pytest.mark.parametrize(
    ("text", "answer", "budget", "deadline"),
    [
        ("college jaana hai", {"max_cost_inr": 100, "arrive_by": "09:00"}, None, None),  # nothing said
        ("मला शंभर रुपयांत कॉलेजला जायचे आहे", {"max_cost_inr": 100}, 100, None),  # number word
        ("मला १०० रुपयांत कॉलेजला जायचे आहे", {"max_cost_inr": 100}, 100, None),  # Devanagari digits
        ("मला १०० रुपयांत कॉलेजला जायचे आहे", {"max_cost_inr": 150}, None, None),  # wrong number
        ("कॉलेजला नऊ वाजेपर्यंत", {"arrive_by": "09:00"}, None, "09:00"),
        ("कॉलेजला साडे नऊच्या आत", {"arrive_by": "09:30"}, None, "09:30"),
        ("कॉलेजला साडे नऊच्या आत", {"arrive_by": "09:00"}, None, None),  # 9:00 was not said
        ("कॉलेज पौने दस बजे तक", {"arrive_by": "09:45"}, None, "09:45"),
        ("college by 6 pm", {"arrive_by": "18:00"}, None, "18:00"),
        ("college by 9", {"arrive_by": "21:00"}, None, "21:00"),  # 9 was said; the LLM chose evening
        ("college do sau rupaye", {"max_cost_inr": 200}, 200, None),
    ],
)
async def test_never_invent(
    text: str, answer: dict[str, Any], budget: float | None, deadline: str | None
) -> None:
    r = await parse(text, extraction(destination="college", **answer))
    c = r.parsed.constraints
    assert c.max_cost_inr == budget
    assert (c.arrive_by.strftime("%H:%M") if c.arrive_by else None) == deadline
    assert (c.min_p_on_time is not None) == (deadline is not None)


async def test_relative_deadline_and_walk_limits() -> None:
    r = await parse(
        "college in 30 minutes, walk max 1 km",
        extraction(destination="college", arrive_within_min=30, max_walk_m=1000),
    )
    assert r.parsed.constraints.arrive_by.isoformat() == "2026-11-12T08:10:00+05:30"
    assert r.parsed.constraints.max_walk_m == 1000
    r = await parse("college in half an hour", extraction(destination="college", arrive_within_min=30))
    assert r.parsed.constraints.arrive_by is not None
    invented = await parse(
        "college please", extraction(destination="college", arrive_within_min=45, max_walk_m=300)
    )
    assert invented.parsed.constraints.arrive_by is None
    assert invented.parsed.constraints.max_walk_m == 800 and set(invented.dropped) == {
        "arrive_within_min",
        "max_walk_m",
    }
    no_saved = await parse("college please", extraction(destination="college"), user_defaults={})
    assert no_saved.parsed.constraints.max_walk_m is None


async def test_depart_time_and_modes() -> None:
    r = await parse(
        "Swargate to college, leave at 6 pm, no auto",
        extraction(origin="Swargate", destination="college", depart_time="18:00", avoid_modes=["auto"]),
    )
    p = r.parsed
    assert p.depart_after.isoformat() == "2026-11-12T18:00:00+05:30"
    assert p.origin.name == "Swargate Bus Stand" and "auto" not in p.constraints.modes_allowed
    only = await parse("only metro to college", extraction(destination="college", only_modes=["metro"]))
    assert only.parsed.constraints.modes_allowed == ["metro"]
    unsaid = await parse("to college", extraction(destination="college", depart_time="10:00"))
    assert unsaid.parsed.depart_after.isoformat() == NOW and unsaid.dropped == ["depart_time"]


# ---------------------------------------------------------------- places and clarification
@pytest.mark.parametrize(
    ("lang", "text", "dest", "expected"),
    [
        ("en", "near Dagdusheth please", "near Dagdusheth", "Shreemant Dagdusheth Halwai Ganpati Temple"),
        ("mr", "मला दगडूशेठजवळ जायचे आहे", "दगडूशेठजवळ", "Shreemant Dagdusheth Halwai Ganpati Temple"),
        ("hi", "दगडूशेठ के पास जाना है", "दगडूशेठ के पास", "Shreemant Dagdusheth Halwai Ganpati Temple"),
        ("mr", "मला कॉलेजला जायचे आहे", "कॉलेजला", "COEP Technological University"),
        ("hi", "Swargate se Shaniwar Wada", "Shaniwar Wada", "Shaniwar Wada"),
    ],
)
async def test_places_in_three_scripts(lang: str, text: str, dest: str, expected: str) -> None:
    r = await parse(text, extraction(language=lang, destination=dest), language_hint=lang)
    assert not r.parsed.needs_clarification and r.parsed.destination is not None
    assert r.parsed.language == lang
    lat, lon = r.parsed.destination.lat, r.parsed.destination.lon
    entry = next(e for e in load_csv(MANUAL_GAZETTEER) if e.name_en == expected)
    assert abs(lat - entry.lat) < 0.002 and abs(lon - entry.lon) < 0.002


@pytest.mark.parametrize(
    ("lang", "question"),
    [("en", "Where do you want to go?"), ("hi", "आपको कहाँ जाना है?"), ("mr", "तुम्हाला कुठे जायचे आहे?")],
)
async def test_missing_destination_asks_one_question(lang: str, question: str) -> None:
    r = await parse("by 9", extraction(language=lang, arrive_by="09:00"), language_hint=lang)
    p = r.parsed
    assert p.needs_clarification and p.clarification_question == question
    assert p.origin is not None and p.constraints.arrive_by is not None  # kept for the answer


async def test_unknown_place_and_no_location() -> None:
    r = await parse("to Xyzzyville", extraction(destination="Xyzzyville"))
    assert r.parsed.needs_clarification and "Xyzzyville" in r.parsed.clarification_question
    no_loc = await parse("to college", extraction(destination="college"), user_location=None)
    assert no_loc.parsed.clarification_question == "Where are you starting from?"


async def test_geocoder_is_the_last_resort() -> None:
    asked: list[str] = []

    async def geocode(q: str, lang: str) -> list[dict[str, Any]]:
        asked.append(q)
        return [{"name": "Lohegaon Village", "lat": 18.59, "lon": 73.92, "kind": "area"}]

    deps = ConversationDeps(
        llm=FakeLLM(extraction(destination="Xyzabad Colony")), places=PLACES, geocode=geocode
    )
    r = await parse("Xyzabad Colony", None, deps=deps)
    assert asked == ["Xyzabad Colony"] and r.parsed.destination.name == "Lohegaon Village"
    deps.geocode = geocode
    await parse(
        "college",
        None,
        deps=ConversationDeps(llm=FakeLLM(extraction(destination="college")), places=PLACES, geocode=geocode),
    )
    assert len(asked) == 1  # a saved / gazetteer match never calls the geocoder


async def test_clarification_answer_fills_the_asked_slot() -> None:
    first = await parse("I have Rs 100, need to go by 9", extraction(max_cost_inr=100, arrive_by="09:00"))
    assert first.parsed.needs_clarification
    partial = first.parsed.model_dump(mode="json")
    llm = FakeLLM(extraction(origin="Shaniwar Wada"))  # a bare place: the LLM put it in origin
    ctx = ConversationContext(saved_places=CTX.saved_places, partial=partial)
    second = await agent.parse(inp("Shaniwar Wada"), ctx, ConversationDeps(llm=llm, places=PLACES))
    p = second.parsed
    assert not p.needs_clarification and p.destination.name == "Shaniwar Wada"
    assert p.origin.name == "My location"
    assert p.constraints.max_cost_inr == 100 and p.constraints.arrive_by is not None  # limits kept
    sent = json.loads(llm.calls[0][1])
    assert (
        sent["previous_question"] == "Where do you want to go?"
        and sent["known"]["constraints"]["max_cost_inr"] == 100
    )
    assert "18.59" not in llm.calls[0][1] and "lat" not in sent["known"]  # no coordinates leave the API


# ---------------------------------------------------------------- failures
async def test_llm_failure_asks_and_warns() -> None:
    # nothing the rule-based fallback can read either (a place it reads is planned: test_rule_parser.py)
    r = await parse("मला जायचे आहे", None, language_hint=None)
    assert r.llm_failed and r.warnings == ["llm_parse_failed"]
    assert r.parsed.needs_clarification and r.parsed.language == "mr"
    assert r.parsed.clarification_question == "तुम्हाला कुठून कुठे जायचे आहे? तुम्ही फॉर्मही वापरू शकता."


async def test_llm_off_is_a_failure_too() -> None:
    r = await parse("hello", None, deps=ConversationDeps(llm=FakeLLM(enabled=False), places=PLACES))
    assert r.llm_failed


async def test_llm_off_falls_back_to_the_rules() -> None:
    r = await parse("to college", None, deps=ConversationDeps(llm=FakeLLM(enabled=False), places=PLACES))
    assert not r.llm_failed and r.parsed.destination.name == "COEP Technological University"


async def test_devanagari_is_never_english() -> None:
    r = await parse("मुझे कॉलेज जाना है", extraction(language="en", destination="कॉलेज"), language_hint=None)
    assert r.parsed.language == "hi"


# ---------------------------------------------------------------- weights
async def test_weights_from_wishes_sliders_and_night() -> None:
    cheap = await parse(
        "cheapest to college", extraction(destination="college", preferences={"cost": "high", "time": "low"})
    )
    w = cheap.parsed.weights
    assert w.cost > w.time and w.cost == max(w.model_dump().values())
    sliders = Weights(time=0.5, cost=0.1, safety=0.1, crowd=0.1, walk=0.1, on_time=0.1)
    ctx = ConversationContext(saved_places=CTX.saved_places, ui_weights=sliders)
    r = await parse(
        "cheapest to college", extraction(destination="college", preferences={"cost": "high"}), ctx
    )
    assert r.parsed.weights == sliders  # the sliders win
    night = ConversationContext(saved_places=CTX.saved_places, night_override=True)
    r = await parse("to college", extraction(destination="college"), night)
    assert r.parsed.weights.safety == pytest.approx(0.4)


# ---------------------------------------------------------------- voice
def wav_bytes(seconds: float = 1.0, rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))
    return buf.getvalue()


async def test_voice_path_sends_the_file_and_echoes_the_transcript(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "MEDIA_DIR", str(tmp_path))
    rel = media.save_voice("u_voice1", "wav", wav_bytes())
    audio_url, _ = media.signed_url(rel)
    sent: list[httpx.Request] = []

    def asr_service(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(
            200, json={"text": "मला नऊ वाजेपर्यंत कॉलेजला जायचे आहे", "language": "mr", "confidence": 0.8}
        )

    http = httpx.AsyncClient(transport=httpx.MockTransport(asr_service))

    async def transcribe(url: str, hint: str | None) -> Any:
        return await asr.transcribe(url, hint, http=http)

    llm = FakeLLM(extraction(language="mr", destination="कॉलेजला", arrive_by="09:00"))
    deps = ConversationDeps(llm=llm, places=PLACES, transcribe=transcribe)
    r = await agent.parse(inp(None, input_type="voice", audio_url=audio_url, language_hint="mr"), CTX, deps)
    body = sent[0].content
    assert b"RIFF" in body and b'name="language_hint"' in body and b"audio_url" not in body  # the file itself
    assert r.transcript == "मला नऊ वाजेपर्यंत कॉलेजला जायचे आहे"
    assert r.parsed.language == "mr" and r.parsed.destination.name == "COEP Technological University"
    assert r.parsed.constraints.arrive_by.strftime("%H:%M") == "09:00"  # "नऊ" in the transcript
    assert r.parsed.confidence == pytest.approx(0.9 * 0.8)


async def test_voice_asr_down_asks_to_type() -> None:
    async def down(url: str, hint: str | None) -> None:
        return None

    deps = ConversationDeps(llm=FakeLLM(extraction()), places=PLACES, transcribe=down)
    r = await agent.parse(
        inp(None, input_type="voice", audio_url="https://x.test/a.wav", language_hint="hi"), CTX, deps
    )
    assert r.warnings == ["asr_unavailable"] and r.parsed.needs_clarification
    assert r.parsed.clarification_question.startswith("माफ़ कीजिए")


async def test_voice_low_confidence_echoes_and_asks() -> None:
    async def doubtful(url: str, hint: str | None) -> Any:
        return asr.Transcript("सच दन पअसे", "mr", 0.06)

    llm = FakeLLM(extraction(language="mr", destination="कॉलेज"))
    deps = ConversationDeps(llm=llm, places=PLACES, transcribe=doubtful)
    r = await agent.parse(
        inp(None, input_type="voice", audio_url="https://x.test/a.wav", language_hint="mr"), CTX, deps
    )
    assert r.warnings == ["asr_low_confidence"] and r.transcript == "सच दन पअसे"
    assert r.parsed.needs_clarification and llm.calls == []  # the LLM is not asked to parse noise


async def test_asr_client_errors_give_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": {"code": "model_unavailable"}})

    http = httpx.AsyncClient(transport=httpx.MockTransport(fail))
    monkeypatch.setattr(get_settings(), "MEDIA_DIR", str(tmp_path))
    audio_url, _ = media.signed_url(media.save_voice("u_voice2", "wav", wav_bytes()))
    assert await asr.transcribe(audio_url, "mr", http=http) is None


# ---------------------------------------------------------------- translation for an English-only model
async def test_translation_protects_place_names(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "LLM_TRANSLATE_INPUT", True)
    bodies: list[dict[str, Any]] = []

    def service(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200, json={"translated_text": "I want to go near दगडूशेठ", "protected_kept": True}
        )

    http = httpx.AsyncClient(transport=httpx.MockTransport(service))

    async def to_english(text: str, lang: str) -> str | None:
        return await translate.to_english(text, lang, http=http)

    llm = FakeLLM(extraction(language="mr", destination="दगडूशेठजवळ"))
    deps = ConversationDeps(llm=llm, places=PLACES, translate=to_english)
    r = await agent.parse(inp("मला दगडूशेठजवळ जायचे आहे", language_hint="mr"), CTX, deps)
    assert "दगडूशेठ" in bodies[0]["protected_terms"]
    assert json.loads(llm.calls[0][1])["english"] == "I want to go near दगडूशेठ"
    assert r.parsed.destination is not None


def test_protected_terms_longest_first() -> None:
    terms = translate.protected_terms("मला दगडूशेठ गणपती आणि Swargate ला जायचे आहे")
    assert "दगडूशेठ गणपती" in terms and "दगडूशेठ" not in terms and "Swargate" in terms
