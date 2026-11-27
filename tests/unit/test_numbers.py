"""Numbers and clock times said in English, Hindi, Marathi and code-mixed text (never-invent check)."""

from __future__ import annotations

import pytest

from app.utils.numbers import normalise_digits, numbers_mentioned, times_mentioned, tokens, word_value


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Rs 100", {100}),
        ("₹१००", {100}),
        ("Rs 1,200 max", {1200}),
        ("budget 1.5k", {1.5, 1500}),
        ("a hundred rupees", {100}),
        ("two hundred", {2, 200}),
        ("सौ रुपये", {100}),
        ("दो सौ रुपये", {200}),
        ("डेढ़ सौ", {1.5, 150}),
        ("ढाई सौ", {2.5, 250}),
        ("शंभर रुपयांत", {100}),
        ("शंभरमध्ये", {100}),
        ("दोनशे", {200}),
        ("दीडशे रुपयांत", {150}),
        ("पाचशे", {500}),
        ("do sau rupaye", {200}),
        ("donshe rupayat", {200}),
        ("pachas rupaye", {50}),
        ("नऊ वाजता", {9}),
        ("पन्नास", {50}),
    ],
)
def test_numbers_mentioned(text: str, expected: set[float]) -> None:
    assert {float(x) for x in expected} <= numbers_mentioned(text)


def test_common_english_words_are_not_numbers() -> None:
    assert numbers_mentioned("do you know, I have no idea, it is sat on the tin") == set()


@pytest.mark.parametrize(
    ("text", "hm"),
    [
        ("by 9 AM", (9, 0)),
        ("by 9:30", (9, 30)),
        ("before 9.30", (9, 30)),
        ("by half past nine", (9, 30)),
        ("quarter past eight", (8, 15)),
        ("quarter to ten", (9, 45)),
        ("9 बजे तक", (9, 0)),
        ("साढ़े नौ बजे तक", (9, 30)),
        ("सवा आठ बजे तक", (8, 15)),
        ("पौने दस बजे तक", (9, 45)),
        ("नऊ वाजेपर्यंत", (9, 0)),
        ("साडे नऊच्या आत", (9, 30)),
        ("सव्वा आठपर्यंत", (8, 15)),
        ("पावणे दहाच्या आधी", (9, 45)),
        ("९:३० वाजेपर्यंत", (9, 30)),
        ("saade nau baje tak", (9, 30)),
        ("dedh baje", (1, 30)),
        ("by 6 pm", (6, 0)),
        ("18:00 tak", (6, 0)),
    ],
)
def test_times_mentioned(text: str, hm: tuple[int, int]) -> None:
    assert hm in times_mentioned(text)


@pytest.mark.parametrize("text", ["साडे नऊच्या आत", "साढ़े नौ बजे", "half past nine", "saade nau baje"])
def test_fraction_hour_is_not_a_whole_hour(text: str) -> None:
    assert (9, 0) not in times_mentioned(text) and (9, 30) in times_mentioned(text)


def test_helpers() -> None:
    assert normalise_digits("₹१,२००") == "₹1200"
    assert tokens("मला शंभर रुपयांत") == ["मला", "शंभर", "रुपयांत"]  # vowel signs stay inside words
    assert word_value("नऊला") == 9 and word_value("तीनशे") == 300 and word_value("xyz") is None
