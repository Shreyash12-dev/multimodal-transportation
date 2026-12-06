"""(+) Deterministic rule-based parse of a typed travel request: the first fallback when the LLM is off, fails
or is too slow (Known issue 60). It fills the same Extraction the LLM fills, so everything after it (place
resolution, never-invent check, weights, one question) is unchanged.

extract(text, language) -> Extraction | None       (None: nothing recognisable, the agent asks its question)

What it reads, in English, Hindi, Marathi and their Latin spellings:
  budget       Rs 100 / ₹100 / 100 rupees / 100 rs / १०० रुपये / शंभर रुपयांत / ढाई सौ रुपये / donshe rupayat /
               budget 50 / under 100 / can spend up to 300 / 80 bucks
  deadline     by 9 AM / before 8:45 / at 10:30 / half past nine / quarter to nine / 9 baje tak / ९ वाजेपर्यंत /
               साडे नऊच्या आत / पावणे दहाच्या आधी / saade aath paryant; "in 30 minutes" / "within half an hour"
  departure    leave at 8 / leaving at 8:15; tomorrow / kal / उद्या (+1 day),
               day after tomorrow / parso / परवा (+2)
  walking      the wish ("don't want to walk much", "kam chalna", "कमी चालायचे", "ज़्यादा पैदल नहीं") raises the
               walk weight only; a stated limit ("max 500 m walk", "1 km पेक्षा जास्त चालायचे नाही") is max_walk_m
  preferences  cheapest / sasta / स्वस्त (cost), fastest / jaldi / लवकर (time), safest / सुरक्षित (safety),
               comfortable / less crowd / गर्दी नको / भीड़ कम (crowd), on time / वेळेवर (on_time)
  modes        "no auto", "avoid metro", "बस नको", "auto nahi" (avoid); "only metro", "फक्त मेट्रो" (only)
  places       names from the curated gazetteer sheets (all three cities, any script, glued case endings
               such as कॉलेजला / स्वारगेटहून stripped) and the saved-place words ("college", "कॉलेज",
               "home", "ghar" ...).
               Origin markers: "from X", "I'm at X", "X se", "X से", "X हून / वरून / पासून / कडून", "X te / ते /
               to Y"; any other place is the destination. Names not in the sheets: "to X", "reach X",
               "X jaana", "X ला जायचे" give the text as written, and the agent's normal lookup (database
               gazetteer, trigram, geocoder, one question) takes it from there.
The texts it returns are always words from the request; the agent's never-invent check still runs on every
number and time.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Final

from app.agents.conversation.parser import Extraction, Preferences
from app.data.gazetteer import LABEL_SYNONYMS, SavedPlace, compact, load_csv, normalise
from app.utils.cities import CITIES
from app.utils.numbers import CLOCK_WORDS, MULTIPLIERS, WEAK_WORDS, normalise_digits, word_value

RULE_CONFIDENCE: Final = 0.8
MAX_NAME_WORDS: Final = 7

# ---------------------------------------------------------------- word lists
_CURRENCY_PREFIXES: Final = ("rupe", "rupa", "rupy", "rupi", "रुपय", "रुपए", "रुपै", "रुपे", "रूपय", "रूपए")
_CURRENCY_WORDS: Final = frozenset({"rs", "inr", "rupee", "rupees", "bucks", "रु", "rup"})
_BUDGET_LEAD: Final = frozenset(
    {"budget", "बजट", "बजेट", "under", "within", "max", "maximum", "upto", "spend", "खर्च", "kharch"}
)
_AM: Final = frozenset({"am", "सुबह", "सकाळी", "subah", "sakali", "morning", "सवेरे"})
_PM: Final = frozenset(
    {"pm", "शाम", "संध्याकाळी", "sham", "shaam", "evening", "रात", "रात्री", "raat", "ratri", "दोपहर", "दुपारी"}
)
_CLOCK_UNITS: Final = frozenset(
    {"baje", "बजे", "वाजता", "वाजे", "vajta", "vaje", "vajata", "o", "clock", "oclock", "hrs", "h", "m"}
)
# words after a time that make it a deadline (Hindi / Marathi put them after the time)
_DEADLINE_AFTER: Final = frozenset(
    {
        "tak",
        "तक",
        "पर्यंत",
        "paryant",
        "vajeparyant",
        "वाजेपर्यंत",
        "आत",
        "aat",
        "आधी",
        "aadhi",
        "adhi",
        "pehle",
        "पहले",
        "पहिले",
        "before",
    }
)
_DEADLINE_BEFORE: Final = frozenset({"by", "before", "till", "until", "til", "latest"})
_AT_WORDS: Final = frozenset({"at", "@"})
_AT_AFTER: Final = frozenset({"वाजता", "vajta", "vajata"})
_LEAVE_WORDS: Final = frozenset({"leave", "leaving", "depart", "departing", "start", "starting"})
_LEAVE_AFTER: Final = frozenset({"nikalna", "nikalunga", "निकलना", "निकलूंगा", "निघायचे", "निघायचं", "nighayche"})
_NOT_A_TIME_AFTER: Final = frozenset(
    {"phase", "फेज", "फेस", "no", "number", "नंबर", "platform", "gate", "sector", "lane", "galli"}
)
_MINUTE_WORDS: Final = re.compile(r"^(?:min|mins|minute|minutes|मिनट|मिनिट|मिनिटात|मिनटों|मिनिटांत|minat)$")

_ORIGIN_AFTER: Final = frozenset(
    {"se", "से", "pasun", "पासून", "varun", "वरून", "hun", "हून", "kadun", "कडून", "te", "ते", "to", "sey"}
)
_ORIGIN_SUFFIXES: Final = ("पासून", "वरून", "हून", "कडून", "से")
_DEST_SUFFIXES: Final = ("पर्यंत", "मध्ये", "जवळ", "ावर", "वर", "ला", "ना", "त", "को", "तक")
_ALL_SUFFIXES: Final = _ORIGIN_SUFFIXES + _DEST_SUFFIXES
_CURRENT: Final = re.compile(
    r"\b(?:from here|from my location|from current location|yaha?n se|yahaan se|ithun|ithoon)\b"
    r"|यहाँ से|यहां से|इथून",
    re.I,
)
_VAGUE: Final = frozenset(
    {"somewhere", "anywhere", "kahin", "kahi", "कहीं", "कही", "कुठेतरी", "kuthetari", "कुठे", "kuthe"}
)
# single words that are never taken as a place on their own
_STOP: Final = frozenset(
    {
        "to",
        "from",
        "the",
        "and",
        "station",
        "road",
        "bus",
        "metro",
        "train",
        "auto",
        "cab",
        "stop",
        "temple",
        "mall",
        "park",
        "city",
        "market",
        "hospital",
        "university",
        "स्टेशन",
        "रोड",
        "मंदिर",
    }
)

_WALK_WISH: Final = re.compile(
    r"(?:don ?t|do not|dont|not|never)\s+(?:want\s+to\s+|like\s+to\s+)?walk"
    r"|(?:less|least|minimum|minimal|min|little|no|limited)\s+walk"
    r"|walk(?:ing)?\s+(?:less|little|as little)"
    r"|(?:kam|कम)\s+(?:chal|चल|paidal|पैदल)"
    r"|(?:paidal|पैदल)\s+(?:kam|कम)"
    r"|(?:zyada|jyada|jada|ज्यादा|जादा|ज़्यादा)\s+(?:paidal|पैदल|chal|चल)\S*\s+(?:nahi|नहीं|ना)"
    r"|पैदल\s+नहीं|paidal\s+nahi"
    r"|(?:kami|कमी)\s+(?:chal|चाल)"
    r"|(?:jast|jaast|जास्त)\s+(?:chal|चाल)\S*\s+(?:nahi|नाही|nako|नको)"
    r"|(?:चालायचे|चालायचं|चालणे|chalayche|chalaycha|chalna)\s+(?:नाही|नको|nahi|nako)",
    re.I,
)
_PREFS: Final[dict[str, re.Pattern[str]]] = {
    "cost": re.compile(
        r"\b(?:cheap|cheapest|cheaper|low cost|economical|budget friendly|sasta|sasti|saste|swasta|svasta)\b"
        r"|सस्ता|सस्ती|सस्ते|स्वस्त",
        re.I,
    ),
    "time": re.compile(
        r"\b(?:fast|fastest|faster|quick|quickest|asap|hurry|urgent|jaldi|jaldii|lavkar|tez)\b"
        r"|जल्दी|तेज|लवकर|घाई",
        re.I,
    ),
    "safety": re.compile(r"\b(?:safe|safest|safer|surakshit)\b|सुरक्षित", re.I),
    "crowd": re.compile(
        r"\b(?:comfortable|comfort|comfy|uncrowded|aaram|aram|aaramat|araamat)\b"
        r"|(?:less|no|not|avoid|without)\s+(?:crowd|crowded|rush|bheed|bheedh)"
        r"|(?:crowd|bheed|bheedh|gardi)\s+(?:kam|nako|nahi)"
        r"|आराम|भीड\s*कम|भीड़\s*कम|कम\s*भीड|गर्दी\s*नको|गर्दी\s*नसलेला|कमी\s*गर्दी",
        re.I,
    ),
    "on_time": re.compile(r"\b(?:on time|reliable|punctual)\b|वेळेवर|समय पर|time par", re.I),
}
_COST_LOW: Final = re.compile(
    r"money (?:is )?no (?:issue|problem)|(?:paise|paisa) ki chinta nahi|पैसे की चिंता नहीं|पैशांची चिंता नाही",
    re.I,
)
_MODE_WORDS: Final[dict[str, str]] = {
    "bus": "bus",
    "buses": "bus",
    "बस": "bus",
    "pmpml": "bus",
    "metro": "metro",
    "मेट्रो": "metro",
    "train": "train",
    "local": "train",
    "ट्रेन": "train",
    "लोकल": "train",
    "auto": "auto",
    "autos": "auto",
    "rickshaw": "auto",
    "ricksha": "auto",
    "rikshaw": "auto",
    "ऑटो": "auto",
    "रिक्षा": "auto",
    "रिक्शा": "auto",
    "cab": "cab",
    "cabs": "cab",
    "taxi": "cab",
    "uber": "cab",
    "ola": "cab",
    "कॅब": "cab",
    "कैब": "cab",
    "टॅक्सी": "cab",
    "टैक्सी": "cab",
}
_AVOID_BEFORE: Final = frozenset({"no", "avoid", "without", "except", "not", "skip"})
_AVOID_AFTER: Final = frozenset({"nahi", "nahin", "नहीं", "nako", "नको", "mat", "मत", "नाही", "nai"})
_ONLY: Final = frozenset({"only", "sirf", "सिर्फ", "फक्त", "fakt", "phakt", "just"})
_TOMORROW: Final = re.compile(r"\b(?:tomorrow|kal|udya|udyaa)\b|कल|उद्या", re.I)
_DAY_AFTER: Final = re.compile(r"day after tomorrow|\bparso\b|\bparva\b|परसों|परवा", re.I)
_WITHIN: Final = re.compile(r"\b(?:in|within)\s+(\d{1,3})\s*(?:min|mins|minute|minutes)\b", re.I)
_HALF_HOUR: Final = re.compile(r"half an hour|half hour|आधे घंटे|अर्ध्या तासात|aadhe ghante", re.I)
_WALK_LIMIT: Final = re.compile(
    r"(\d+(?:\.\d+)?)\s*(km|kms|kilometre|kilometres|kilometer|kilometers|किमी|किलोमीटर|m|metre|metres|"
    r"meter|meters|मीटर)(?![a-z])",
    re.I,
)
_WALK_WORD: Final = re.compile(r"walk|chal|चल|चाल|paidal|पैदल", re.I)
# English / Latin grammar for a place that is not in the gazetteer sheets
_TO_PLACE: Final = re.compile(
    r"\b(?:to|reach|till|until)\s+(?P<p>[^,.?!;]+?)(?=\s+(?:by|before|at|under|with|within|from|for|in|and|"
    r"tak|se|cheap|fast)\b|[,.?!;]|$)",
    re.I,
)
_LEADING_VERBS: Final = frozenset(
    {
        "go",
        "get",
        "reach",
        "to",
        "the",
        "come",
        "travel",
        "going",
        "me",
        "a",
        "an",
        "at",
        "mujhe",
        "mala",
        "मुझे",
        "मला",
        "मी",
        "हमें",
        "main",
        "mai",
        "humko",
        "hamko",
        "mereko",
        "yaar",
        "please",
    }
)
_NOT_A_PLACE_START: Final = frozenset(
    {
        "walk",
        "spend",
        "pay",
        "have",
        "leave",
        "start",
        "be",
        "take",
        "do",
        "know",
        "plan",
        "find",
        "catch",
        "book",
        "wait",
        "travel",
        "use",
        "avoid",
        "my",
        "your",
        "work",
        "मुझे",
        "मला",
    }
)
_LATIN_GO: Final = re.compile(
    r"(?P<p>[a-z][a-z ]{1,40}?)\s+"
    r"(?:jaana|jana|jaana hai|pahunchna|pahuchna|la jayche|la jaycha|la jaayche)\b",
    re.I,
)
_DEVANAGARI_GO: Final = re.compile(
    r"(?P<p>[ऀ-ॿ][ऀ-ॿ ]{1,40}?)(?:ला|ना)?\s+(?:जायचे|जायचं|जाना|पहुँचना|पहुंचना|पोहोचायचे)"
)


# ---------------------------------------------------------------- the gazetteer word index
@dataclass(frozen=True)
class Mention:
    text: str  # the words as written (what the agent resolves)
    start: int  # token positions in the normalised text
    end: int
    suffix: str = ""  # a case ending glued to the last word (कॉलेजला -> ला)


@lru_cache(maxsize=1)
def gazetteer_names() -> frozenset[str]:
    """Normalised and space-less names and aliases from the curated sheets of the three cities."""
    from app.agents.conversation.geocode import MANUAL_DIR

    names: set[str] = set()
    for city in CITIES:
        try:
            entries = load_csv(MANUAL_DIR / f"{city}.csv")
        except OSError:
            continue
        for e in entries:
            for n in e.names():
                norm = normalise(n)
                if norm and norm not in _STOP and len(norm) >= 3:
                    names.add(norm)
                    names.add(compact(n))
    # the saved-place words ("home", "ghar", "office") count only for a user who saved that place
    for words in LABEL_SYNONYMS.values():
        names.difference_update(normalise(w) for w in words)
    return frozenset(names)


def _saved_words(saved: Sequence[SavedPlace]) -> set[str]:
    out: set[str] = set()
    for p in saved:
        label = normalise(p.label)
        out.add(label)
        out.update(normalise(w) for w in LABEL_SYNONYMS.get(label, ()))
    return out


def _known(phrase: str, names: frozenset[str], saved: set[str]) -> bool:
    return phrase in saved or phrase in names or phrase.replace(" ", "") in names


def find_places(words: list[str], saved: Sequence[SavedPlace] = ()) -> list[Mention]:
    """Longest gazetteer / saved-place matches, left to right, without overlaps."""
    names, saved_set = gazetteer_names(), _saved_words(saved)
    out: list[Mention] = []
    i = 0
    while i < len(words):
        found: Mention | None = None
        for size in range(min(MAX_NAME_WORDS, len(words) - i), 0, -1):
            span = words[i : i + size]
            phrase = " ".join(span)
            if size == 1 and (phrase in _STOP or len(phrase) < 3):
                continue
            if _known(phrase, names, saved_set):
                found = Mention(phrase, i, i + size)
                break
            last = span[-1]
            for suffix in _ALL_SUFFIXES:
                if last.endswith(suffix) and len(last) > len(suffix):
                    stem = " ".join([*span[:-1], last[: -len(suffix)]])
                    if (size > 1 or stem not in _STOP) and _known(stem, names, saved_set):
                        found = Mention(stem, i, i + size, suffix)
                        break
            if found:
                break
        if found:
            out.append(found)
            i = found.end
        else:
            i += 1
    return out


_LINK_WORDS: Final = frozenset({"te", "ते", "to"})


def _is_origin(m: Mention, words: list[str], more_follow: bool) -> bool:
    if m.suffix in _ORIGIN_SUFFIXES:
        return True
    before = words[max(0, m.start - 2) : m.start]
    after = words[m.end] if m.end < len(words) else ""
    if before[-1:] == ["from"]:
        return True
    if len(before) == 2 and before[1] in ("at", "in") and before[0] in ("m", "am"):  # I'm at X / I am in X
        return True
    if after in _LINK_WORDS:  # "X to Y", "X ते Y": X is the origin only when a place follows
        return more_follow
    return after in _ORIGIN_AFTER


def _clean_unknown(text: str) -> str | None:
    words = text.strip().split()
    while words and words[0].lower() in _LEADING_VERBS:
        words = words[1:]
    if not words or any(w.lower() in _VAGUE for w in words) or len(words) > 5:
        return None
    if words[0].lower() in _NOT_A_PLACE_START:
        return None
    phrase = " ".join(words)
    if normalise(phrase) in _STOP or normalise(phrase) in {
        "route",
        "college route",
        "there",
        "here",
        "home now",
    }:
        return None
    return phrase


def unknown_destination(text: str) -> str | None:
    """A place the sheets do not know, from simple grammar ("to X", "X jaana", "X ला जायचे")."""
    for pattern in (_TO_PLACE, _LATIN_GO, _DEVANAGARI_GO):
        for m in pattern.finditer(text):
            cleaned = _clean_unknown(m.group("p"))
            if cleaned:
                return cleaned
    return None


def places(text: str, saved: Sequence[SavedPlace] = ()) -> tuple[str | None, str | None, bool]:
    """(origin text, destination text, origin is the current location)."""
    words = normalise(text).split()
    here = bool(_CURRENT.search(text))
    mentions = find_places(words, saved)
    origin = next((m for n, m in enumerate(mentions) if _is_origin(m, words, n + 1 < len(mentions))), None)
    rest = [m for m in mentions if m is not origin]
    if origin is None and len(rest) >= 2 and not here:  # "Swargate, Kothrud" / "पुणे स्टेशन ते बाणेर"
        origin = rest.pop(0)
    destination = rest[0] if rest else None
    dest_text = destination.text if destination else None
    if dest_text is None and not any(w in _VAGUE for w in words):
        # after the origin's words when there is one ("स्वारगेटहून शनिवार वाड्याला जायचे")
        dest_text = unknown_destination(" ".join(words[origin.end :]) if origin else text)
        if dest_text and origin and normalise(dest_text) == origin.text:
            dest_text = None
    return (origin.text if origin and not here else None), dest_text, here


# ---------------------------------------------------------------- numbers: budget
def _tokens(text: str) -> list[str]:
    plain = normalise_digits(text).replace("₹", " rs ").replace("/-", " rs ").lower()
    plain = re.sub(r"\b(rs|inr)\.", r"\1 ", plain)
    plain = re.sub(r"(\d)(rs|inr|km|m)\b", r"\1 \2", plain)
    return re.findall(r"\d+(?:[.:]\d+)?|[a-zऀ-ॣॱ-ॿ]+|@", plain)


def _is_currency(tok: str) -> bool:
    return tok in _CURRENCY_WORDS or tok.startswith(_CURRENCY_PREFIXES)


def _num(tok: str) -> float | None:
    if re.fullmatch(r"\d+(?:\.\d+)?", tok):
        return float(tok)
    return word_value(tok)


def _number_before(toks: list[str], k: int) -> float | None:
    """The number written just before position k: 100 / शंभर / ढाई सौ / do sau / a hundred / दोनशे."""
    j = k
    while j > 0 and k - j < 3:
        prev = toks[j - 1]
        if _num(prev) is not None or prev in MULTIPLIERS or prev in WEAK_WORDS or prev == "a":
            j -= 1
        else:
            break
    seq = toks[j:k]
    if not seq:
        return None
    total, cur, seen = 0.0, 0.0, False
    for tok in seq:
        if tok in MULTIPLIERS:
            cur = (cur or 1.0) * MULTIPLIERS[tok]
            total, cur, seen = total + cur, 0.0, True
        elif tok in WEAK_WORDS:
            cur = WEAK_WORDS[tok]
        elif tok == "a":
            cur = 1.0
        else:
            v = _num(tok)
            if v is not None:
                cur, seen = v, True
    value = total + cur if seen else None
    return value if value and ":" not in "".join(seq) else None


def _number_after(toks: list[str], k: int) -> float | None:
    for tok in toks[k + 1 : k + 4]:
        if tok in ("of", "upto", "up", "to", "rs", "inr", "is"):
            continue
        if ":" in tok:
            return None
        return _num(tok) if re.fullmatch(r"\d+(?:\.\d+)?", tok) else None
    return None


def budget(text: str) -> float | None:
    toks = _tokens(text)
    for k, tok in enumerate(toks):
        if _is_currency(tok):
            value = _number_after(toks, k) if tok in ("rs", "inr") else None
            value = value or _number_before(toks, k) or _number_after(toks, k)
            if value:
                return value
    for k, tok in enumerate(toks):
        if tok in _BUDGET_LEAD:
            value = _number_after(toks, k)
            nxt = toks[k + 1 : k + 4]
            unit_follows = any(re.fullmatch(r"km|m|min|mins|minutes|am|pm", t) for t in nxt[1:2])
            if value and not unit_follows:
                return value
    m = re.search(r"(\d+)\s*(?:rs\s*)?max\b", normalise_digits(text), re.I)
    return float(m.group(1)) if m else None


# ---------------------------------------------------------------- times
@dataclass(frozen=True)
class TimeSaid:
    hour: int
    minute: int
    start: int
    end: int  # token after the time (and its am / pm / baje words)
    meridiem: str | None = None
    marker: str | None = None  # a deadline word glued to the hour (नऊच्या, vajeparyant)


def _hour_of(tok: str) -> tuple[float | None, str | None]:
    """The hour a word or number stands for, and a glued ending that marks it ("दहाच्या" -> 10, 'च्या')."""
    for suffix in ("च्या", "पर्यंत"):
        if tok.endswith(suffix) and len(tok) > len(suffix):
            base = tok[: -len(suffix)]
            v = _num(base)
            if v is not None:
                return v, suffix
    return _num(tok), None


def _time_at(toks: list[str], i: int) -> TimeSaid | None:
    tok = toks[i]
    if i > 0 and toks[i - 1] in _NOT_A_TIME_AFTER:  # "Phase 1", "platform 3"
        return None
    hour: float | None
    minute = 0
    j = i + 1
    marker: str | None = None
    if tok in CLOCK_WORDS and i + 1 < len(toks):
        hour, marker = _hour_of(toks[i + 1])
        if hour is None or not hour.is_integer():
            return None
        minute, shift = CLOCK_WORDS[tok]
        hour += shift
        j = i + 2
    elif tok in ("half", "quarter") and i + 2 < len(toks) and toks[i + 1] in ("past", "to"):
        hour, marker = _hour_of(toks[i + 2])
        if hour is None or not hour.is_integer():
            return None
        minute, shift = {"half past": (30, 0), "quarter past": (15, 0), "quarter to": (45, -1)}.get(
            f"{tok} {toks[i + 1]}", (0, 0)
        )
        hour += shift
        j = i + 3
    elif re.fullmatch(r"\d{1,2}[:.]\d{2}", tok):
        h, mnt = re.split(r"[:.]", tok)
        hour, minute = float(h), int(mnt)
    else:
        hour, marker = _hour_of(tok)
        if hour is None or not hour.is_integer():
            return None
    if not 0 <= hour <= 24 or minute >= 60:
        return None
    meridiem: str | None = None
    while j < len(toks) and (
        toks[j] in _CLOCK_UNITS
        or toks[j] in ("am", "pm", "a", "p")
        or toks[j]
        in (
            "वाजेपर्यंत",
            "vajeparyant",
        )
    ):
        if toks[j] in ("am", "a"):
            meridiem = "am"
        elif toks[j] in ("pm", "p"):
            meridiem = "pm"
        elif toks[j] in ("वाजेपर्यंत", "vajeparyant"):
            marker = "पर्यंत"
        j += 1
        if toks[j - 1] in ("a", "p") and j < len(toks) and toks[j] == "m":
            j += 1
    # a bare number word must be followed by a clock word, am / pm or a deadline word to be a time
    bare = (
        tok not in CLOCK_WORDS
        and tok not in ("half", "quarter")
        and not re.fullmatch(r"\d{1,2}[:.]\d{2}", tok)
    )
    has_unit = j > i + 1 or marker is not None
    if bare and not has_unit and not (j < len(toks) and toks[j] in _DEADLINE_AFTER):
        before = toks[i - 1] if i > 0 else ""
        if before not in _DEADLINE_BEFORE | _AT_WORDS:
            return None
    for back in toks[max(0, i - 2) : i]:
        if back in _AM:
            meridiem = meridiem or "am"
        if back in _PM:
            meridiem = meridiem or "pm"
    return TimeSaid(int(hour) % 24, minute, i, j, meridiem, marker)


def _hhmm(t: TimeSaid) -> str:
    h = t.hour
    if t.meridiem == "pm" and h < 12:
        h += 12
    if t.meridiem == "am" and h == 12:
        h = 0
    return f"{h:02d}:{t.minute:02d}"


def times(text: str) -> tuple[str | None, str | None]:
    """(arrive_by, depart_time) as "HH:MM"."""
    toks = _tokens(text)
    arrive: str | None = None
    depart: str | None = None
    i = 0
    while i < len(toks):
        t = _time_at(toks, i)
        if t is None:
            i += 1
            continue
        before = toks[max(0, t.start - 2) : t.start]
        after = toks[t.end] if t.end < len(toks) else ""
        after2 = toks[t.end + 1] if t.end + 1 < len(toks) else ""
        deadline = (
            t.marker is not None
            or after in _DEADLINE_AFTER
            or (after == "se" and after2 == "pehle")
            or bool(before[-1:] and before[-1] in _DEADLINE_BEFORE)
        )
        leaving = any(w in _LEAVE_WORDS for w in before) or after in _LEAVE_AFTER or after2 in _LEAVE_AFTER
        if deadline and arrive is None:
            arrive = _hhmm(t)
        elif leaving and depart is None:
            depart = _hhmm(t)
        elif arrive is None and (
            bool(before[-1:] and before[-1] in _AT_WORDS)
            or any(toks[k] in _AT_AFTER for k in range(t.start + 1, t.end))
            or t.meridiem is not None
            or t.end > t.start + 1
        ):
            arrive = _hhmm(t)
        i = t.end
    return arrive, depart


def within_minutes(text: str) -> int | None:
    m = _WITHIN.search(normalise_digits(text))
    if m:
        return int(m.group(1))
    if _HALF_HOUR.search(text):
        return 30
    toks = _tokens(text)
    for k, tok in enumerate(toks[1:], start=1):
        if _MINUTE_WORDS.match(tok):
            v = _num(toks[k - 1])
            if v and v.is_integer() and v <= 180:
                return int(v)
    return None


def walk_limit(text: str) -> float | None:
    for clause in re.split(r"[,.;!?]", normalise_digits(text)):
        if not _WALK_WORD.search(clause):
            continue
        m = _WALK_LIMIT.search(clause)
        if m:
            value, unit = float(m.group(1)), m.group(2).lower()
            return value * 1000 if unit.startswith(("k", "कि")) else value
    return None


# ---------------------------------------------------------------- modes and wishes
def modes(text: str) -> tuple[list[str], list[str]]:
    toks = _tokens(text)
    avoid: list[str] = []
    only: list[str] = []
    for k, tok in enumerate(toks):
        mode = _MODE_WORDS.get(tok)
        if mode is None:
            continue
        before = toks[max(0, k - 2) : k]
        after = toks[k + 1] if k + 1 < len(toks) else ""
        prev = before[-1] if before else ""
        prev2 = before[0] if len(before) == 2 else ""
        avoided = prev in _AVOID_BEFORE or (prev in ("the", "any", "a", "by") and prev2 in _AVOID_BEFORE)
        if avoided or after in _AVOID_AFTER:
            avoid.append(mode)
        elif any(w in _ONLY for w in before) or after in _ONLY:
            only.append(mode)
    return list(dict.fromkeys(avoid)), [m for m in dict.fromkeys(only) if m not in avoid]


def preferences(text: str) -> Preferences:
    low = text.lower()
    levels = {k: ("high" if p.search(low) else "normal") for k, p in _PREFS.items()}
    if _COST_LOW.search(low):
        levels["cost"] = "low"
    walk = "high" if _WALK_WISH.search(normalise(text)) or _WALK_WISH.search(low) else "normal"
    return Preferences(walk=walk, **levels)


def _said_anything(values: Iterable[object]) -> bool:
    return any(v not in (None, [], False) for v in values)


# ---------------------------------------------------------------- entry point
def extract(text: str, language: str, saved: Sequence[SavedPlace] = ()) -> Extraction | None:
    """The request as an Extraction, or None when nothing in it was recognised."""
    if not text.strip():
        return None
    origin, destination, here = places(text, saved)
    arrive, depart = times(text)
    avoid, only = modes(text)
    prefs = preferences(text)
    day = 2 if _DAY_AFTER.search(text) else 1 if _TOMORROW.search(text) else 0
    ext = Extraction(
        language=language if language in ("en", "hi", "mr") else "en",
        origin=origin,
        origin_is_current_location=here,
        destination=destination,
        depart_time=depart,
        depart_day_offset=day,
        arrive_by=arrive,
        arrive_within_min=within_minutes(text) if arrive is None else None,
        max_cost_inr=budget(text),
        max_walk_m=walk_limit(text),
        avoid_modes=avoid,
        only_modes=only,
        preferences=prefs,
        confidence=RULE_CONFIDENCE if destination else 0.5,
    )
    wishes = [lvl for lvl in prefs.model_dump().values() if lvl != "normal"]
    if (
        not _said_anything(
            [
                origin,
                destination,
                arrive,
                depart,
                ext.arrive_within_min,
                ext.max_cost_inr,
                ext.max_walk_m,
                avoid,
                only,
            ]
        )
        and not wishes
    ):
        return None
    return ext
