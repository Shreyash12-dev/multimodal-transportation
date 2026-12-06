"""Rule-based parse (Known issue 60): typed requests work without an LLM key.

The LLM is switched off in every test here: what is checked is the deterministic fallback in
app/agents/conversation/rules.py and the agent around it (never-invent, places, one question).
"""

from __future__ import annotations

from typing import Any

import pytest

from app.agents.conversation import agent, rules
from app.agents.conversation.agent import ConversationContext, ConversationDeps
from app.agents.conversation.geocode import MemoryPlaceSearch, saved_places_from
from app.schemas.request import ConversationInput
from tests.llm_fakes import FakeLLM
from tests.unit import test_conversation_eval as language_eval

NOW = "2026-11-11T07:40:00+05:30"
COEP = {"name": "COEP Technological University", "lat": 18.5293, "lon": 73.8568, "city": "pune"}
CTX = ConversationContext(saved_places=saved_places_from({"college": COEP}))
NO_LLM = ConversationDeps(llm=FakeLLM(enabled=False), places=MemoryPlaceSearch())
WHERE = {
    "pune": {"lat": 18.5913, "lon": 73.7389},
    "mumbai": {"lat": 19.1197, "lon": 72.8464},
    "nashik": {"lat": 20.0020, "lon": 73.7800},
}
DEMO = {
    "en": "I have Rs 100, need to reach college by 9 AM, and don't want to walk much",
    "hi": "मेरे पास ₹100 हैं, सुबह 9 बजे तक कॉलेज पहुँचना है, ज़्यादा पैदल नहीं चलना",
    "mr": "माझ्याकडे ₹100 आहेत, सकाळी 9 पर्यंत कॉलेजला पोहोचायचे आहे, जास्त चालायचे नाही",
}


async def parse(text: str, lang: str = "en", city: str = "pune", ctx: ConversationContext = CTX) -> Any:
    inp = ConversationInput(
        request_id="r_rules",
        input_type="text",
        text=text,
        language_hint=lang,
        user_location=WHERE[city],
        now=NOW,
    )
    return await agent.parse(inp, ctx, NO_LLM)


# ---------------------------------------------------------------- the demo sentences, no question
@pytest.mark.parametrize("lang", ["en", "hi", "mr"])
async def test_demo_sentence_needs_no_llm(lang: str) -> None:
    r = await parse(DEMO[lang], lang)
    p = r.parsed
    assert not p.needs_clarification and r.warnings == [] and not r.llm_failed and r.dropped == []
    assert p.language == lang
    assert (p.origin.lat, p.origin.lon) == (18.5913, 73.7389)  # the user's location
    assert p.destination.name == "COEP Technological University"  # the saved "college"
    c = p.constraints
    assert c.max_cost_inr == 100 and c.arrive_by.isoformat() == "2026-11-11T09:00:00+05:30"
    assert c.min_p_on_time == 0.7 and c.max_walk_m is None  # the wish is a weight, never a limit
    assert p.weights.walk == max(p.weights.model_dump().values())
    assert p.confidence == rules.RULE_CONFIDENCE


@pytest.mark.parametrize(
    ("city", "lang", "text", "origin", "destination", "budget", "deadline"),
    [
        ("mumbai", "en", "I have Rs 100, need to reach Bandra Kurla Complex from Andheri by 10 AM",
         "Andheri", "Bandra Kurla Complex", 100, "10:00"),
        ("mumbai", "mr", "माझ्याकडे ₹100 आहेत, अंधेरीहून बीकेसीला सकाळी 10 पर्यंत पोहोचायचे आहे",
         "अंधेरी", "कुर्ला", 100, "10:00"),
        ("nashik", "hi", "सीबीएस से नासिक रोड स्टेशन सुबह 9 बजे तक पहुँचना है, ₹50 के अंदर",
         "सीबीएस", "नासिक रोड", 50, "09:00"),
        ("nashik", "en", "I need to go from CBS to Nashik Road station by 9 AM, under Rs 50",
         "CBS", "Nashik Road", 50, "09:00"),
    ],
)  # fmt: skip
async def test_city_examples_need_no_llm(
    city: str, lang: str, text: str, origin: str, destination: str, budget: float, deadline: str
) -> None:
    p = (await parse(text, lang, city, ConversationContext())).parsed
    assert not p.needs_clarification
    assert origin in p.origin.name and destination in p.destination.name
    assert p.constraints.max_cost_inr == budget and p.constraints.arrive_by.strftime("%H:%M") == deadline


async def test_language_eval_without_llm() -> None:
    """The 345-sentence eval with the LLM off: the rules alone."""
    out = await language_eval.run_eval(FakeLLM(enabled=False))
    for field in language_eval.FIELDS:
        assert out["report"]["all"][field] >= 0.95, (field, out["report"]["all"], out["failures"][:5])


# ---------------------------------------------------------------- pieces
@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("I have Rs 100", 100),
        ("₹250 तक खर्च कर सकता हूँ", 250),
        ("under a hundred rupees", 100),
        ("१०० रुपये", 100),
        ("शंभर रुपयांत", 100),
        ("बजट ढाई सौ रुपये", 250),
        ("donshe rupayat", 200),
        ("can spend up to 300", 300),
        ("100 rs max", 100),
        ("80 bucks", 80),
        ("budget Rs. 50", 50),
        ("by 9 AM", None),
        ("within 30 minutes", None),
        ("Hinjewadi Phase 1", None),
    ],
)
def test_budget(text: str, value: float | None) -> None:
    assert rules.budget(text) == value


@pytest.mark.parametrize(
    ("text", "arrive", "depart"),
    [
        ("by 9 AM", "09:00", None),
        ("before 8:45", "08:45", None),
        ("by 6:00 PM, leaving from Viman Nagar", "18:00", None),
        ("9 baje tak", "09:00", None),
        ("९ वाजेपर्यंत", "09:00", None),
        ("नऊ वाजेपर्यंत", "09:00", None),
        ("साडे नऊच्या आत", "09:30", None),
        ("पावणे दहाच्या आधी", "09:45", None),
        ("by quarter past eight", "08:15", None),
        ("saade aath paryant", "08:30", None),
        ("leave at 8:15, reach by 9", "09:00", "08:15"),
        ("Hinjewadi Phase 1 paryant", None, None),  # a phase number is not a time
        ("I have Rs 100", None, None),
    ],
)
def test_times(text: str, arrive: str | None, depart: str | None) -> None:
    assert rules.times(text) == (arrive, depart)


@pytest.mark.parametrize(
    ("text", "wishes"),
    [
        ("don't want to walk much", {"walk"}),
        ("kam chalna hai", {"walk"}),
        ("कमी चालायचे", {"walk"}),
        ("ज़्यादा पैदल नहीं चलना", {"walk"}),
        ("cheapest option", {"cost"}),
        ("sabse sasta route", {"cost"}),
        ("fastest route", {"time"}),
        ("लवकर जायचे आहे", {"time"}),
        ("safest way at night", {"safety"}),
        ("comfortable trip", {"crowd"}),
        ("गर्दी नको", {"crowd"}),
        ("भीड़ कम वाला रास्ता", {"crowd"}),
        ("to college", set()),
    ],
)
def test_wishes(text: str, wishes: set[str]) -> None:
    prefs = rules.preferences(text).model_dump()
    assert {k for k, v in prefs.items() if v == "high"} == wishes


@pytest.mark.parametrize(
    ("text", "avoid", "only"),
    [
        ("no auto please", ["auto"], []),
        ("बस नको", ["bus"], []),
        ("auto nahi", ["auto"], []),
        ("only metro", [], ["metro"]),
        ("avoid crowded buses", [], []),  # a crowd wish, not "no bus"
    ],
)
def test_modes(text: str, avoid: list[str], only: list[str]) -> None:
    assert rules.modes(text) == (avoid, only)


def test_walk_limit_only_when_a_number_is_said() -> None:
    assert rules.walk_limit("max 500 m walking") == 500
    assert rules.walk_limit("don't want to walk more than 1 km") == 1000
    assert rules.walk_limit("don't want to walk much") is None


@pytest.mark.parametrize(
    ("text", "origin", "destination"),
    [
        ("from Swargate to Hinjewadi Phase 1", "swargate", "hinjewadi phase 1"),
        ("Kasba Ganpati to Pimpri, cheapest", "kasba ganpati", "pimpri"),
        ("Deccan se Pune University", "deccan", "pune university"),
        ("वाकडवरून स्वारगेटपर्यंत", "वाकड", "स्वारगेट"),
        ("मला कॉलेजला जायचे आहे", None, "कॉलेज"),
        ("route to Aga Khan Palace", None, "aga khan palace"),
        ("take me to Zorba Bakery Lane", None, "Zorba Bakery Lane"),  # not in the sheets: as written
        ("I want to go somewhere by 10 am", None, None),
        ("I don't want to walk much", None, None),
    ],
)
def test_places(text: str, origin: str | None, destination: str | None) -> None:
    got = rules.places(text, CTX.saved_places)
    assert got[:2] == (origin, destination)


def test_saved_words_need_a_saved_place() -> None:
    assert rules.places("safest route home")[1] is None  # no saved home: never "CT Nursing Home"
    home = saved_places_from({"home": {"name": "Home", "lat": 18.5, "lon": 73.8}})
    assert rules.places("safest route home", home)[1] == "home"


# ---------------------------------------------------------------- the agent around the rules
async def test_nothing_recognised_asks_the_simple_question() -> None:
    r = await parse("hello there")
    assert r.llm_failed and r.warnings == ["llm_parse_failed"] and r.parsed.needs_clarification


async def test_limits_without_a_place_ask_where_and_keep_the_limits() -> None:
    r = await parse("मला कुठेतरी जायचे आहे ९:30 वाजेपर्यंत, १०० रुपयांत", "mr")
    p = r.parsed
    assert p.needs_clarification and p.clarification_question == "तुम्हाला कुठे जायचे आहे?"
    assert r.llm_failed and r.warnings == ["llm_parse_failed"]  # the form can still take over
    assert p.constraints.max_cost_inr == 100 and p.constraints.arrive_by.strftime("%H:%M") == "09:30"


async def test_never_invent_still_applies() -> None:
    r = await parse("to college, fast")
    c = r.parsed.constraints
    assert not r.parsed.needs_clarification
    assert c.max_cost_inr is None and c.arrive_by is None and c.max_walk_m is None


async def test_llm_answer_wins_when_there_is_one() -> None:
    from tests.llm_fakes import extraction

    deps = ConversationDeps(llm=FakeLLM(extraction(destination="Swargate")), places=MemoryPlaceSearch())
    inp = ConversationInput(
        request_id="r_rules", input_type="text", text="to college", language_hint="en",
        user_location=WHERE["pune"], now=NOW,
    )  # fmt: skip
    p = (await agent.parse(inp, CTX, deps)).parsed
    assert "Swargate" in p.destination.name


# ---------------------------------------------------------------- places in another city (Known issue 83)
async def test_a_place_found_only_in_another_city_is_asked_about() -> None:
    r = await parse("I want to go to Swargate", "en", "nashik", ConversationContext())
    p = r.parsed
    assert p.needs_clarification and p.destination is not None
    assert p.clarification_question.startswith('"Swargate') and "Pune, not Nashik" in p.clarification_question


async def test_saved_college_in_another_city_is_asked_about() -> None:
    r = await parse("मला कॉलेजला जायचे आहे", "mr", "nashik")
    q = r.parsed.clarification_question
    assert r.parsed.needs_clarification and "पुणे" in q and "नाशिक" in q


async def test_a_trip_named_in_another_city_is_planned() -> None:
    """Both ends in Mumbai, asked from Pune: no question."""
    p = (await parse("from Andheri to Bandra Kurla Complex", "en", "pune", ConversationContext())).parsed
    assert not p.needs_clarification and "Andheri" in p.origin.name


async def test_the_reference_city_wins_a_shared_name() -> None:
    from app.agents.conversation import geocode

    nashik = (20.0020, 73.7800)
    got = await geocode.resolve("CBS", lang="en", search=MemoryPlaceSearch(), user_location=nashik)
    assert got.ok and got.city == "nashik" and got.other_city is None
