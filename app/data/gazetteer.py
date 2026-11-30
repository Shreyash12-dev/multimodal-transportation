"""Landmark and local-name lookup (dataset D5).

Exact + trigram search over name_en / name_hi / name_mr / aliases. One score scale, highest wins:
  saved     3.0   the user's own labels ("college", "कॉलेज", "home", "office" ...) -> their saved place
  exact     2.0   normalised query == a name or alias (Dagdusheth, दगडूशेठ, COEP, Swargate ...)
  prefix    1.2+  query starts a run of name words ("Hinjewadi Ph" -> Hinjewadi Phase 1)
  trigram   0-1   pg_trgm-style similarity / word similarity, also on the space-less form, so that
                  "dagdu sheth" ~ "Dagdusheth" and "Dagadusheth" ~ "Dagdusheth"
A small bonus favours places near the user, and a match in the user's city sorts above an equally good one
elsewhere (the same names repeat across Pune, Mumbai and Nashik); scores themselves are not changed by the
city, so the acceptance thresholds mean the same everywhere. "near X" phrasing in English, Hindi and
Marathi ("near Swargate", "Swargate ke paas", "स्वारगेट के पास", "स्वारगेटजवळ") is stripped first and
reported as near=True.

Two back ends share the same scorer: GazetteerIndex (in memory, from the processed CSV or DB rows; used by
tests and as a cache) and search_db() (Postgres: pg_trgm % / <% operators on the GIN indexes fetch candidates,
then they are re-ranked here so both paths order results identically).
"""

from __future__ import annotations

import csv
import math
import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Final, Literal

from app.utils.geo import city_containing, haversine_m

Match = Literal["saved", "exact", "prefix", "trigram"]
MIN_SCORE: Final = 0.3
NEAR_BONUS_MAX: Final = 0.1
NEAR_BONUS_SCALE_KM: Final = 5.0
CITY_BONUS: Final = 0.25  # sort order only: a match in the user's city beats an equal one in another city
CITY_BONUS_MIN: Final = 0.45  # ... when it is a real match, not a faint trigram overlap

# Generic words that mean "my saved place" (label -> words in en / hi / mr / transliterated).
LABEL_SYNONYMS: Final[dict[str, frozenset[str]]] = {
    "college": frozenset(
        {
            "college",
            "my college",
            "clg",
            "kolej",
            "collage",
            "कॉलेज",
            "कालेज",
            "महाविद्यालय",
            "माझे कॉलेज",
            "माझ्या कॉलेज",
            "मेरा कॉलेज",
            "मेरे कॉलेज",
        }
    ),
    "home": frozenset({"home", "my home", "ghar", "ghari", "घर", "घरी", "मेरा घर", "माझे घर"}),
    "work": frozenset({"work", "office", "my office", "ofis", "daftar", "ऑफिस", "कार्यालय", "दफ्तर", "दफ़्तर"}),
}

_NEAR_PREFIX = re.compile(
    r"^(?:near(?:by)?|close to|next to|opposite|opp\.?|behind|beside|in front of|around|nr\.?)"
    r"\s+(?P<place>.+)$",
    re.I,
)
_NEAR_SUFFIX = re.compile(
    r"^(?P<place>.+?)\s*(?:ke\s+(?:paas|pas|nazdeek|najdik|saamne|samne)|chya\s+jaw?al|jaw?al|javal|kade|"
    r"के\s*पास|के\s*नज़दीक|के\s*नजदीक|के\s*सामने|च्या\s*जवळ|जवळील|जवळ|समोर)$",
    re.I,
)
_NUKTA = "़"
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# Query-side abbreviations (word level, after normalisation).
ABBREVIATIONS: Final[dict[str, str]] = {
    "stn": "station",
    "st": "station",
    "rly": "railway",
    "jn": "junction",
    "jct": "junction",
    "ph": "phase",
    "chk": "chowk",
    "rd": "road",
    "univ": "university",
    "clg": "college",
    "hosp": "hospital",
    "opp": "opposite",
    "mkt": "market",
    "mandir": "temple",
    "स्टे": "स्टेशन",
}
_DIGITS = re.compile(r"\d+")


# ---------------------------------------------------------------- text normalisation and trigrams
# Pure string functions, memoised: a search scores every entry's names, which are the same every time.
@lru_cache(maxsize=65536)
def normalise(text: str) -> str:
    """NFKC, case-fold, drop the Devanagari nukta, punctuation to spaces, collapse whitespace."""
    t = unicodedata.normalize("NFKC", text).casefold().replace(_NUKTA, "").translate(_DEVANAGARI_DIGITS)
    out = []
    for ch in t:
        cat = unicodedata.category(ch)
        out.append(ch if cat[0] in ("L", "N", "M") else " ")
    return re.sub(r"\s+", " ", "".join(out)).strip()


@lru_cache(maxsize=65536)
def compact(text: str) -> str:
    return normalise(text).replace(" ", "")


def expand_query(text: str) -> str:
    """Normalised query with abbreviations spelled out ('pune stn' -> 'pune station')."""
    return " ".join(ABBREVIATIONS.get(w, w) for w in normalise(text).split())


@lru_cache(maxsize=65536)
def trigrams(text: str) -> frozenset[str]:
    """pg_trgm-style: each word padded with two spaces in front and one behind."""
    grams: set[str] = set()
    for word in normalise(text).split():
        padded = f"  {word} "
        grams.update(padded[i : i + 3] for i in range(len(padded) - 2))
    return frozenset(grams)


def similarity(a: str, b: str) -> float:
    ta, tb = trigrams(a), trigrams(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def word_similarity(query: str, target: str) -> float:
    """Best similarity of the query to any run of consecutive words in target (like pg_trgm
    word_similarity)."""
    q = trigrams(query)
    words = normalise(target).split()
    if not q or not words:
        return 0.0
    n_q = len(normalise(query).split())
    best = 0.0
    for size in {max(1, n_q - 1), n_q, n_q + 1}:
        for i in range(0, max(1, len(words) - size + 1)):
            t = trigrams(" ".join(words[i : i + size]))
            if t:
                best = max(best, len(q & t) / len(q | t))
    return best


def parse_near(query: str) -> tuple[str, bool]:
    """('Swargate', True) for 'near Swargate' / 'Swargate ke paas' / 'स्वारगेटजवळ'; (query, False) otherwise."""
    q = re.sub(r"\s+", " ", query).strip().strip("?.!,")
    for pattern in (_NEAR_PREFIX, _NEAR_SUFFIX):
        m = pattern.match(q)
        if m and m.group("place").strip():
            return m.group("place").strip(), True
    return q, False


# ---------------------------------------------------------------- data objects
@dataclass(frozen=True)
class GazetteerEntry:
    city: str
    name_en: str
    lat: float
    lon: float
    kind: str
    name_hi: str | None = None
    name_mr: str | None = None
    aliases: tuple[str, ...] = ()
    id: int | None = None

    def names(self) -> list[str]:
        return [n for n in (self.name_en, self.name_hi, self.name_mr, *self.aliases) if n]

    def display_name(self, lang: str = "en") -> str:
        if lang == "mr" and self.name_mr:
            return self.name_mr
        if lang == "hi" and self.name_hi:
            return self.name_hi
        return self.name_en


@dataclass(frozen=True)
class SavedPlace:
    """A user's saved place (label is college / home / work or any custom word)."""

    label: str
    name: str
    lat: float
    lon: float
    city: str | None = None


@dataclass(frozen=True)
class PlaceHit:
    name: str
    lat: float
    lon: float
    kind: str
    city: str | None
    score: float
    match: Match
    near: bool = False
    name_en: str | None = None
    entry_id: int | None = None
    matched_text: str | None = field(default=None, compare=False)

    def to_suggestion(self) -> dict[str, Any]:
        """Shape of app.schemas.response.PlaceSuggestion."""
        return {"name": self.name, "lat": self.lat, "lon": self.lon, "kind": self.kind, "city": self.city}


# ---------------------------------------------------------------- scoring (shared by memory and DB back ends)
def saved_place_hit(query: str, saved: Sequence[SavedPlace], near: bool = False) -> PlaceHit | None:
    q = normalise(query)
    for place in saved:
        label = normalise(place.label)
        words = LABEL_SYNONYMS.get(label, frozenset()) | {label}
        if q in {normalise(w) for w in words}:
            return PlaceHit(
                name=place.name,
                lat=place.lat,
                lon=place.lon,
                kind=f"saved:{label}",
                city=place.city,
                score=3.0,
                match="saved",
                near=near,
                name_en=place.name,
                matched_text=place.label,
            )
    return None


def score_entry(query: str, entry: GazetteerEntry) -> tuple[float, Match, str]:
    raw = normalise(query)
    q = expand_query(query)
    qc = q.replace(" ", "")
    if not q:
        return 0.0, "trigram", ""
    q_digits = set(_DIGITS.findall(q))
    best: tuple[float, Match, str] = (0.0, "trigram", "")
    for name in entry.names():
        n = normalise(name)
        if not n:
            continue
        if q == n or raw == n or qc == compact(name) or raw.replace(" ", "") == compact(name):
            return 2.0, "exact", name
        words = n.split()
        q_words = q.split()
        if (
            len(q) >= 3
            and any(" ".join(words[i:]).startswith(q) for i in range(len(words)))
            and (len(q_words) > 1 or len(q) >= 4)
        ):
            cand: tuple[float, Match, str] = (1.2 + 0.3 * min(1.0, len(q) / max(1, len(n))), "prefix", name)
        else:
            s = max(similarity(q, n), word_similarity(q, n) * 0.95, similarity(qc, compact(name)) * 0.95)
            cand = (s, "trigram", name)
        if q_digits and not q_digits <= set(_DIGITS.findall(n)):
            cand = (cand[0] * 0.6, cand[1], cand[2])  # "Phase 1" must not match "Phase 2"
        if cand[0] > best[0]:
            best = cand
    return best


def _near_bonus(entry: GazetteerEntry, user: tuple[float, float] | None) -> float:
    if not user:
        return 0.0
    d_km = haversine_m(user[0], user[1], entry.lat, entry.lon) / 1000
    return NEAR_BONUS_MAX * math.exp(-d_km / NEAR_BONUS_SCALE_KM)


def rank(
    query: str,
    entries: Iterable[GazetteerEntry],
    *,
    lang: str = "en",
    limit: int = 5,
    saved_places: Sequence[SavedPlace] = (),
    user_location: tuple[float, float] | None = None,
    city: str | None = None,
    min_score: float = MIN_SCORE,
) -> list[PlaceHit]:
    core, near = parse_near(query)
    hits: list[PlaceHit] = []
    saved = saved_place_hit(core, saved_places, near)
    if saved:
        hits.append(saved)
    for e in entries:
        if city and e.city != city:
            continue
        s, match, text = score_entry(core, e)
        if s < min_score:
            continue
        hits.append(
            PlaceHit(
                name=e.display_name(lang),
                lat=e.lat,
                lon=e.lon,
                kind=e.kind,
                city=e.city,
                score=round(s + _near_bonus(e, user_location), 4),
                match=match,
                near=near,
                name_en=e.name_en,
                entry_id=e.id,
                matched_text=text,
            )
        )
    local = city_containing(*user_location) if user_location else None

    def order(h: PlaceHit) -> tuple[float, str]:
        bonus = CITY_BONUS if local and h.city == local and h.score >= CITY_BONUS_MIN else 0.0
        return -(h.score + bonus), h.name_en or h.name

    hits.sort(key=order)
    out: list[PlaceHit] = []
    seen: set[tuple[str, float, float]] = set()
    for h in hits:
        key = (h.name_en or h.name, round(h.lat, 4), round(h.lon, 4))
        if key not in seen:
            seen.add(key)
            out.append(h)
        if len(out) >= limit:
            break
    return out


class GazetteerIndex:
    """In-memory gazetteer (tests, offline tools, warm cache)."""

    def __init__(self, entries: Iterable[GazetteerEntry]) -> None:
        self.entries = list(entries)

    def __len__(self) -> int:
        return len(self.entries)

    def search(self, query: str, **kwargs: Any) -> list[PlaceHit]:
        return rank(query, self.entries, **kwargs)


def _aliases(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, (list, tuple)):
        return tuple(str(v) for v in value if v)
    return tuple(a.strip() for a in str(value).split("|") if a.strip())


def _field(row: Any, key: str) -> Any:
    """Column of a dict (CSV) or a SQLAlchemy row."""
    return row.get(key) if isinstance(row, dict) else getattr(row, key, None)


def entry_from_row(row: Any) -> GazetteerEntry:
    def get(key: str) -> Any:
        return _field(row, key)

    return GazetteerEntry(
        id=int(get("id")) if get("id") not in (None, "") else None,
        city=str(get("city")),
        name_en=str(get("name_en")),
        name_hi=get("name_hi") or None,
        name_mr=get("name_mr") or None,
        aliases=_aliases(get("aliases")),
        kind=str(get("kind")),
        lat=float(get("lat")),
        lon=float(get("lon")),
    )


def load_csv(path: Path) -> list[GazetteerEntry]:
    """Rows of processed/gazetteer_<city>.csv or a manual sheet (aliases | separated, # comment lines
    skipped)."""
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return [entry_from_row(r) for r in csv.DictReader(fh) if not (r.get("city") or "").startswith("#")]


# ---------------------------------------------------------------- Postgres back end
_CANDIDATES_SQL = """
SELECT id, city, name_en, name_hi, name_mr, aliases, kind, ST_Y(geom) AS lat, ST_X(geom) AS lon
FROM gazetteer
WHERE (CAST(:city AS text) IS NULL OR city = :city)
  AND (
        name_en % :q OR name_hi % :q OR name_mr % :q
     OR :q <% name_en OR :q <% name_hi OR :q <% name_mr
     OR travel_immutable_array_to_string(aliases) % :q
     OR :q <% travel_immutable_array_to_string(aliases)
     -- ILIKE on the indexed columns: lower(col) LIKE has no index and forced a scan of the whole table
     OR name_en ILIKE :like OR name_hi LIKE :like OR name_mr LIKE :like
     OR travel_immutable_array_to_string(aliases) ILIKE :like
  )
ORDER BY GREATEST(
    word_similarity(:q, name_en), word_similarity(:q, coalesce(name_hi, '')),
    word_similarity(:q, coalesce(name_mr, '')),
    word_similarity(:q, travel_immutable_array_to_string(aliases)))
    + CASE WHEN city = CAST(:local AS text) THEN CAST(:bonus AS float) ELSE 0 END DESC
LIMIT :n
"""


async def load_from_db(session: Any, city: str | None = None) -> list[GazetteerEntry]:
    from sqlalchemy import text

    rows = await session.execute(
        text(
            "SELECT id, city, name_en, name_hi, name_mr, aliases, kind, ST_Y(geom) AS lat, ST_X(geom) AS lon "
            "FROM gazetteer WHERE CAST(:city AS text) IS NULL OR city = :city"
        ),
        {"city": city},
    )
    return [entry_from_row(dict(r._mapping)) for r in rows]


async def search_db(
    session: Any,
    query: str,
    *,
    city: str | None = None,
    lang: str = "en",
    limit: int = 5,
    saved_places: Sequence[SavedPlace] = (),
    user_location: tuple[float, float] | None = None,
) -> list[PlaceHit]:
    """Trigram candidates from Postgres (GIN indexes), re-ranked with the shared scorer."""
    from sqlalchemy import text

    core, _ = parse_near(query)
    q = normalise(core)
    candidates: list[GazetteerEntry] = []
    if q:
        rows = await session.execute(
            text(_CANDIDATES_SQL),
            {
                "q": q,
                "like": f"%{q}%",
                "city": city,
                "local": city_containing(*user_location) if user_location else None,
                "bonus": CITY_BONUS,
                "n": max(20, limit * 5),
            },
        )
        candidates = [entry_from_row(dict(r._mapping)) for r in rows]
    return rank(
        query,
        candidates,
        lang=lang,
        limit=limit,
        saved_places=saved_places,
        user_location=user_location,
        city=city,
    )


async def load_saved_places(session: Any, user_id: str) -> list[SavedPlace]:
    """The user's saved places (saved_places table) for search(..., saved_places=...)."""
    from sqlalchemy import text

    rows = await session.execute(
        text(
            "SELECT label, name, city, ST_Y(geom) AS lat, ST_X(geom) AS lon FROM saved_places "
            "WHERE user_id = :uid ORDER BY label"
        ),
        {"uid": user_id},
    )
    return [
        SavedPlace(label=r.label, name=r.name, lat=float(r.lat), lon=float(r.lon), city=r.city) for r in rows
    ]
