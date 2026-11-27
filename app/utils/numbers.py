"""(+) Numbers and clock times mentioned in English, Hindi, Marathi and code-mixed text.

Used by the Conversation agent's never-invent check (Backend Guide §9 Agent 2 step 6: every number or time in
the constraints must appear in the user's text) and by the explanation number check (Agent 7 step 7).

numbers_mentioned("मला १०० रुपयांत नऊ वाजेपर्यंत")  -> {100.0, 9.0}
numbers_mentioned("do sau rupaye", "दोनशे")         -> {2.0, 100.0, 200.0}
times_mentioned("साडे नऊ वाजता")                    -> {(9, 30), (9, 0)}
Read: ASCII and Devanagari digits (1,200 / 9:30 / 9.30 / 1.5k), number words 0-20 and the tens, hundreds and
thousands in en / hi / mr and their Latin spellings, Marathi "-शे" hundreds (दोनशे = 200, दीडशे = 150),
fractions dedh / dhai / डेढ़ / ढाई / दीड / अडीच, and the clock words saade / sava / paune (साडे / सव्वा /
पावणे, साढ़े / सवा / पौने) and half past / quarter past / quarter to. Generous on purpose: the check only asks
"was this number said", so extra candidates (a bare 9 also allows 9:00) never invent anything.
"""

from __future__ import annotations

import re
from typing import Final

DEVANAGARI_DIGITS: Final = str.maketrans("०१२३४५६७८९", "0123456789")

_UNITS: Final[dict[str, float]] = {}


def _add(value: float, *words: str) -> None:
    for w in words:
        _UNITS[w] = float(value)


# English
_EN_0_TO_20: Final = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty"
)
for _i, _w in enumerate(_EN_0_TO_20.split(" ")):
    _add(float(_i), _w)
for _v, _w in ((30, "thirty"), (40, "forty"), (50, "fifty"), (60, "sixty"), (70, "seventy"), (80, "eighty")):
    _add(float(_v), _w)
_add(90.0, "ninety")
_add(100, "hundred")
_add(1000, "thousand")
# Hindi (Devanagari + Latin)
_add(1, "एक", "ek")
_add(2, "दो")
_add(3, "तीन", "teen")
_add(4, "चार", "char", "chaar")
_add(5, "पाँच", "पांच", "paanch", "panch")
_add(6, "छह", "छः", "छे", "chhe", "chhah")
_add(7, "सात", "saat")
_add(8, "आठ", "aath")
_add(9, "नौ", "nau")
_add(10, "दस", "das")
_add(11, "ग्यारह", "gyarah", "gyara")
_add(12, "बारह", "barah", "bara")
_add(15, "पंद्रह", "pandrah")
_add(20, "बीस", "bees")
_add(25, "पच्चीस", "pachchis", "pachis")
_add(30, "तीस", "tees", "tis")
_add(40, "चालीस", "chalis", "chaalis")
_add(45, "पैंतालीस", "paintalis")
_add(50, "पचास", "pachas", "pachaas")
_add(60, "साठ", "saath")
_add(70, "सत्तर", "sattar")
_add(75, "पचहत्तर", "pachattar")
_add(80, "अस्सी", "assi")
_add(90, "नब्बे", "nabbe")
_add(100, "सौ", "sau", "सो")
_add(1000, "हज़ार", "हजार", "hazar", "hazaar", "hajar")
# Marathi (Devanagari + Latin)
_add(2, "दोन", "don")
_add(5, "पाच", "pach")
_add(6, "सहा", "saha")
_add(9, "नऊ", "nau")
_add(10, "दहा", "daha")
_add(11, "अकरा", "akra")
_add(12, "बारा", "bara")
_add(15, "पंधरा", "pandhra")
_add(20, "वीस", "vees")
_add(25, "पंचवीस", "panchvis")
_add(30, "तीस")
_add(40, "चाळीस", "chalis")
_add(45, "पंचेचाळीस")
_add(50, "पन्नास", "pannas")
_add(60, "साठ")
_add(70, "सत्तर")
_add(80, "ऐंशी", "ainshi")
_add(90, "नव्वद", "navvad")
_add(100, "शंभर", "shambhar", "shambar")
_add(1000, "हजार")

MULTIPLIERS: Final[dict[str, float]] = {
    "hundred": 100,
    "सौ": 100,
    "sau": 100,
    "शंभर": 100,
    "shambhar": 100,
    "thousand": 1000,
    "हज़ार": 1000,
    "हजार": 1000,
    "hazar": 1000,
    "hazaar": 1000,
    "hajar": 1000,
}
# Latin words that are also common English words: a number only before a multiplier ("do sau" = 200)
WEAK_WORDS: Final[dict[str, float]] = {"do": 2.0}
FRACTIONS: Final[dict[str, float]] = {
    "dedh": 1.5,
    "derh": 1.5,
    "डेढ़": 1.5,
    "डेढ": 1.5,
    "दीड": 1.5,
    "deed": 1.5,
    "dhai": 2.5,
    "dhaai": 2.5,
    "ढाई": 2.5,
    "अडीच": 2.5,
    "adich": 2.5,
}
# Marathi hundreds written as one word: दोनशे (200), तीनशे, पाचशे, दीडशे (150), अडीचशे (250)
_MR_HUNDREDS: Final = re.compile(r"^(?P<n>[ऀ-ॿ]+?)शे$")
_LATIN_HUNDREDS: Final = re.compile(r"^(?P<n>[a-z]+?)she$")

# clock words: (minutes, hour offset) -> saade nau = 9:30, sava nau = 9:15, paune nau = 8:45
CLOCK_WORDS: Final[dict[str, tuple[int, int]]] = {
    "साडे": (30, 0),
    "साढ़े": (30, 0),
    "साढे": (30, 0),
    "saade": (30, 0),
    "sade": (30, 0),
    "saadhe": (30, 0),
    "sadhe": (30, 0),
    "सव्वा": (15, 0),
    "सवा": (15, 0),
    "sava": (15, 0),
    "savva": (15, 0),
    "sawa": (15, 0),
    "पावणे": (45, -1),
    "पौने": (45, -1),
    "paune": (45, -1),
    "pavne": (45, -1),
    "paavne": (45, -1),
}

# Latin letters and Devanagari letters + vowel signs (not \w: it splits words at the vowel signs)
_TOKEN: Final = re.compile(r"\d+(?:[.:]\d+)?|[A-Za-zऀ-ॣॱ-ॿ]+")
_THOUSANDS: Final = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_CLOCK: Final = re.compile(r"\b(\d{1,2})[:.](\d{2})\b")
_DIGIT_K: Final = re.compile(r"\b(\d+(?:\.\d+)?)\s*k\b", re.IGNORECASE)


def normalise_digits(text: str) -> str:
    """Devanagari digits to ASCII, 1,200 -> 1200."""
    return _THOUSANDS.sub("", text.translate(DEVANAGARI_DIGITS))


def _strip_suffix(token: str) -> str:
    """Marathi / Hindi case endings glued to a number word: शंभरमध्ये -> शंभर, नऊला -> नऊ."""
    for suffix in ("मध्ये", "पर्यंत", "पेक्षा", "च्या", "ला", "ना", "ची", "चा", "चे", "त", "ात"):
        if token.endswith(suffix) and token[: -len(suffix)] in _UNITS:
            return token[: -len(suffix)]
    return token


def word_value(token: str) -> float | None:
    t = _strip_suffix(token.lower())
    if t in _UNITS:
        return _UNITS[t]
    if t in FRACTIONS:
        return FRACTIONS[t]
    for pattern in (_MR_HUNDREDS, _LATIN_HUNDREDS):
        m = pattern.match(t)
        if m:
            base = m.group("n")
            v = _UNITS.get(base, FRACTIONS.get(base))
            if v is not None:
                return v * 100
    return None


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(normalise_digits(text).lower())


def numbers_mentioned(*texts: str) -> set[float]:
    """Every number a text mentions (digits, words, multiplied forms like do sau = 200, 1.5k = 1500)."""
    out: set[float] = set()
    for text in texts:
        plain = normalise_digits(text)
        for m in _DIGIT_K.finditer(plain):
            out.add(float(m.group(1)) * 1000)
        toks = tokens(plain)
        prev: float | None = None
        for tok in toks:
            value: float | None = None
            if tok[0].isdigit():
                if ":" in tok or (tok.count(".") == 1 and _CLOCK.fullmatch(tok)):
                    h, mnt = re.split(r"[:.]", tok)
                    out.update({float(h), float(mnt)})
                    value = float(h)
                else:
                    value = float(tok)
            elif tok in WEAK_WORDS:
                prev = WEAK_WORDS[tok]
                continue
            elif tok in MULTIPLIERS and prev is not None:
                out.add(prev * MULTIPLIERS[tok])
                prev = None
                continue
            else:
                value = word_value(tok)
            if value is not None:
                out.add(value)
            prev = value
    return out


def times_mentioned(*texts: str) -> set[tuple[int, int]]:
    """Clock times (hour 0-12 as said, minute) a text mentions. A bare number n gives (n, 0), except an hour
    that belongs to a fraction word ("साडे नऊ" is 9:30 only, never 9:00)."""
    out: set[tuple[int, int]] = set()
    for text in texts:
        plain = normalise_digits(text).lower()
        for m in _CLOCK.finditer(plain):
            h, mnt = int(m.group(1)), int(m.group(2))
            if h <= 24 and mnt < 60:
                out.add((h % 12, mnt))
        toks = tokens(plain)
        part_of_fraction: set[int] = set()
        for i, tok in enumerate(toks):
            if tok in CLOCK_WORDS and i + 1 < len(toks):
                hour = float(toks[i + 1]) if toks[i + 1].isdigit() else word_value(toks[i + 1])
                if hour is not None and hour.is_integer():
                    minutes, shift = CLOCK_WORDS[tok]
                    out.add((int(hour + shift) % 12, minutes))
                    part_of_fraction.add(i + 1)
            # English: half past 9, quarter past 9, quarter to 9
            if i >= 2 and toks[i - 1] in ("past", "to") and toks[i - 2] in ("half", "quarter"):
                hour = float(tok) if tok.isdigit() else word_value(tok)
                if hour is not None and hour.is_integer():
                    minutes, shift = {
                        "half past": (30, 0),
                        "quarter past": (15, 0),
                        "quarter to": (45, -1),
                    }.get(f"{toks[i - 2]} {toks[i - 1]}", (0, 0))
                    out.add((int(hour + shift) % 12, minutes))
                    part_of_fraction.add(i)
        for i, tok in enumerate(toks):
            if i in part_of_fraction:
                continue
            value = float(tok) if tok.isdigit() else word_value(tok)
            if value is not None and value.is_integer() and 0 <= value <= 24:
                out.add((int(value) % 12, 0))
            if value is not None and not value.is_integer() and value < 13:  # dedh baje = 1:30
                out.add((int(value) % 12, 30))
    return out
