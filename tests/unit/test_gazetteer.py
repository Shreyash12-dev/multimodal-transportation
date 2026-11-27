"""Gazetteer search (app/data/gazetteer.py) on the committed manual sheet: exact, alias, trigram,
transliteration,
Devanagari, saved places and "near X"."""

from __future__ import annotations

import pytest

from app.data.gazetteer import (
    GazetteerEntry,
    GazetteerIndex,
    SavedPlace,
    load_csv,
    normalise,
    parse_near,
    similarity,
)
from app.schemas.response import PlaceSuggestion
from tests.conftest import ROOT

SHEET = ROOT / "ml" / "TravelAI" / "04_notebooks" / "data_download" / "manual" / "gazetteer" / "pune.csv"
COLLEGE = SavedPlace("college", "COEP Technological University", 18.5293, 73.8568, "pune")


@pytest.fixture(scope="module")
def idx() -> GazetteerIndex:
    return GazetteerIndex(load_csv(SHEET))


def top(idx: GazetteerIndex, q: str, **kw: object) -> str:
    hits = idx.search(q, limit=3, **kw)  # type: ignore[arg-type]
    assert hits, f"no hit for {q!r}"
    return hits[0].name_en or hits[0].name


@pytest.mark.parametrize(
    "q",
    ["COEP", "coep", "CoEP", "College of Engineering Pune", "COEP Tech", "सीओईपी", "coep technological univ"],
)
def test_finds_coep(idx: GazetteerIndex, q: str) -> None:
    assert top(idx, q) == "COEP Technological University"


@pytest.mark.parametrize("q", ["college", "College", "my college", "कॉलेज", "महाविद्यालय"])
def test_college_resolves_to_saved_college(idx: GazetteerIndex, q: str) -> None:
    hits = idx.search(q, saved_places=[COLLEGE])
    assert hits[0].match == "saved" and hits[0].name == "COEP Technological University"
    assert (hits[0].lat, hits[0].lon) == (18.5293, 73.8568)


def test_college_without_saved_place_uses_the_sheet_alias(idx: GazetteerIndex) -> None:
    assert top(idx, "college") == "COEP Technological University"


@pytest.mark.parametrize(
    "q",
    [
        "Dagdusheth",
        "dagdusheth",
        "Dagadusheth",
        "dagdu sheth",
        "Dagdu Sheth",
        "Dagdusheth Ganpati",
        "dagdusheth halwai ganpati",
        "Dagdusheth mandir",
        "Dagdusheth temple",
        "दगडूशेठ",
        "दगडूशेठ गणपती",
        "दगडूसेठ",
        "दगडुशेठ",
        "shrimant dagdusheth",
        "Dagdusheth?",
        "near Dagdusheth",
        "दगडूशेठजवळ",
    ],
)
def test_finds_dagdusheth_variations(idx: GazetteerIndex, q: str) -> None:
    assert top(idx, q) == "Shreemant Dagdusheth Halwai Ganpati Temple"


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("Shaniwar Wada", "Shaniwar Wada"),
        ("shaniwarwada", "Shaniwar Wada"),
        ("शनिवारवाडा", "Shaniwar Wada"),
        ("Swargate", "Swargate Bus Stand"),
        ("स्वारगेट", "Swargate Bus Stand"),
        ("Hinjewadi Phase 1", "Hinjewadi Phase 1"),
        ("Hinjewadi Ph 1", "Hinjewadi Phase 1"),
        ("हिंजवडी फेज १", "Hinjewadi Phase 1"),
        ("hinjewadi phase 2", "Hinjewadi Phase 2"),
        ("Hinjewadi Phase III", "Hinjewadi Phase 3"),
        ("pune stn", "Pune Railway Station"),
        ("SPPU", "Savitribai Phule Pune University"),
        ("पुणे विद्यापीठ", "Savitribai Phule Pune University"),
    ],
)
def test_landmarks_in_three_languages(idx: GazetteerIndex, q: str, expected: str) -> None:
    assert top(idx, q) == expected


@pytest.mark.parametrize(
    ("q", "core"),
    [
        ("near Swargate", "Swargate"),
        ("Near Shaniwar Wada", "Shaniwar Wada"),
        ("close to COEP", "COEP"),
        ("opp. Pune Station", "Pune Station"),
        ("Swargate ke paas", "Swargate"),
        ("स्वारगेट के पास", "स्वारगेट"),
        ("स्वारगेटजवळ", "स्वारगेट"),
        ("शनिवारवाड्याच्या जवळ", "शनिवारवाड्या"),
        ("Swargate javal", "Swargate"),
    ],
)
def test_parse_near(q: str, core: str) -> None:
    assert parse_near(q) == (core, True)


def test_near_queries_return_the_landmark_flagged(idx: GazetteerIndex) -> None:
    hit = idx.search("near Swargate")[0]
    assert hit.name_en == "Swargate Bus Stand" and hit.near is True
    assert idx.search("Swargate")[0].near is False
    assert parse_near("Swargate") == ("Swargate", False)


def test_display_name_follows_language(idx: GazetteerIndex) -> None:
    assert idx.search("Dagdusheth", lang="mr")[0].name == "श्रीमंत दगडूशेठ हलवाई गणपती मंदिर"
    assert idx.search("Dagdusheth", lang="hi")[0].name == "श्रीमंत दगडूशेठ हलवाई गणपति मंदिर"
    assert idx.search("Dagdusheth", lang="en")[0].name == "Shreemant Dagdusheth Halwai Ganpati Temple"


def test_unknown_query_returns_nothing(idx: GazetteerIndex) -> None:
    assert idx.search("xyzzy qwerty") == []
    assert idx.search("") == []


def test_user_location_breaks_ties() -> None:
    a = GazetteerEntry(city="pune", name_en="Bus Stand", lat=18.50, lon=73.80, kind="bus_station", id=1)
    b = GazetteerEntry(city="pune", name_en="Bus Stand", lat=18.60, lon=73.90, kind="bus_station", id=2)
    hits = GazetteerIndex([a, b]).search("bus stand", user_location=(18.601, 73.901))
    assert hits[0].entry_id == 2


def test_hit_is_a_valid_place_suggestion(idx: GazetteerIndex) -> None:
    PlaceSuggestion.model_validate(idx.search("COEP")[0].to_suggestion())


def test_normalise_and_trigrams() -> None:
    assert normalise("  Shaniwar-Wada!! ") == "shaniwar wada"
    assert normalise("वाड़ा") == normalise("वाडा")  # nukta dropped
    assert normalise("फेज १") == "फेज 1"
    assert similarity("Dagdusheth", "Dagadusheth") > 0.4
    assert similarity("abc", "xyz") == 0.0
