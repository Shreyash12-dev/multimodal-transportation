"""Place resolution for the Conversation agent (Backend Guide §9 Agent 2 step 4).

resolve(text) tries, in order:
  1. exact     a saved place label ("college", "कॉलेज", "home": the user's own words win) or a gazetteer name /
               alias in any script (normalised, "near X" / "X जवळ" / "X ke paas" stripped first)
  2. prefix / trigram   the gazetteer's pg_trgm-style match (one scorer for Postgres and memory)
  3. geocoder  the Nominatim-compatible geocoder (cached, throttled, Pune / Mumbai / Nashik boxes only)
  4. clarify   not found, or two close candidates far apart -> one short question
Marathi and Hindi case endings glued to a name ("कॉलेजला", "स्वारगेटहून", "Swargate se") are tried off when the
text as written does not match well.

Search back ends: DbPlaceSearch (Postgres gazetteer, search_db, 300 ms) falls back to MemoryPlaceSearch (the
processed gazetteer CSV, else the committed manual sheet) when the DB is slow or down.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Final, Literal, Protocol

from app.core.logging import get_logger
from app.data.gazetteer import GazetteerEntry, GazetteerIndex, PlaceHit, SavedPlace, load_csv, parse_near
from app.schemas.common import Place
from app.utils.cities import CITIES
from app.utils.geo import city_containing, haversine_m

log = get_logger(__name__)

ROOT: Final = Path(__file__).resolve().parents[3]
PROCESSED_DIR: Final = ROOT / "ml" / "TravelAI" / "01_data" / "processed"
MANUAL_DIR: Final = ROOT / "ml" / "TravelAI" / "04_notebooks" / "data_download" / "manual" / "gazetteer"
MANUAL_GAZETTEER: Final = MANUAL_DIR / "pune.csv"  # the committed Pune sheet (tests, language eval)
DB_TIMEOUT_S: Final = 0.3
ACCEPT_TRIGRAM: Final = 0.6  # a trigram match this good is taken
WEAK_TRIGRAM: Final = 0.45  # below this the gazetteer has nothing: geocoder
CLOSE_SCORES: Final = 0.08  # two candidates this close ...
FAR_APART_M: Final = 2000.0  # ... and this far apart are ambiguous
CONFIDENCE: Final[dict[str, float]] = {
    "current_location": 1.0,
    "saved": 1.0,
    "exact": 1.0,
    "prefix": 0.9,
    "trigram": 0.75,
    "geocoder": 0.65,
}
# case endings / postpositions glued to a place name or written after it (mr, hi, Hinglish)
_SUFFIXES: Final = (
    "पर्यंत",
    "मध्ये",
    "वरून",
    "कडून",
    "कडे",
    "हून",
    "ला",
    "ना",
    "त",
    "ची",
    "चा",
    "चे",
    "च्या",
    "से",
    "तक",
    "को",
    "में",
    "पर",
)
_LATIN_TAIL: Final = re.compile(r"\s+(se|tak|ko|mein|me|par|pe|la|hun|varun|madhye|paryant|to|from)$", re.I)

Status = Literal["ok", "not_found", "ambiguous"]


@dataclass(frozen=True)
class Resolved:
    status: Status
    place: Place | None = None
    source: str | None = None  # current_location / saved / exact / prefix / trigram / geocoder
    confidence: float = 0.0
    alternatives: tuple[str, ...] = ()
    query: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok" and self.place is not None


class PlaceSearch(Protocol):
    async def search(
        self,
        query: str,
        *,
        lang: str,
        saved_places: Sequence[SavedPlace],
        user_location: tuple[float, float] | None,
    ) -> list[PlaceHit]: ...


@lru_cache(maxsize=1)
def memory_entries() -> tuple[GazetteerEntry, ...]:
    """All three cities: processed/gazetteer_<city>.csv, else the committed manual sheet of that city."""
    entries: list[GazetteerEntry] = []
    for city in CITIES:
        processed = PROCESSED_DIR / f"gazetteer_{city}.csv"
        path = processed if processed.exists() else MANUAL_DIR / f"{city}.csv"
        try:
            entries.extend(load_csv(path))
        except OSError as exc:
            log.warning("gazetteer_csv_missing", extra={"path": str(path), "error": repr(exc)})
    return tuple(entries)


@dataclass
class MemoryPlaceSearch:
    index: GazetteerIndex = field(default_factory=lambda: GazetteerIndex(memory_entries()))

    async def search(
        self,
        query: str,
        *,
        lang: str,
        saved_places: Sequence[SavedPlace],
        user_location: tuple[float, float] | None,
    ) -> list[PlaceHit]:
        local = city_containing(*user_location) if user_location else None
        if local:  # a good match in the user's city needs no scan of the other two
            hits = self.index.search(
                query, lang=lang, saved_places=saved_places, user_location=user_location, city=local
            )
            if hits and hits[0].match in ("saved", "exact", "prefix"):
                return hits
        return self.index.search(query, lang=lang, saved_places=saved_places, user_location=user_location)


@dataclass
class DbPlaceSearch:
    fallback: MemoryPlaceSearch = field(default_factory=MemoryPlaceSearch)

    async def search(
        self,
        query: str,
        *,
        lang: str,
        saved_places: Sequence[SavedPlace],
        user_location: tuple[float, float] | None,
    ) -> list[PlaceHit]:
        try:
            from app.data.db import session_scope
            from app.data.gazetteer import search_db

            async def run() -> list[PlaceHit]:
                async with session_scope() as session:
                    return await search_db(
                        session, query, lang=lang, saved_places=saved_places, user_location=user_location
                    )

            return await asyncio.wait_for(run(), timeout=DB_TIMEOUT_S)
        except Exception as exc:  # DB slow / down: the in-memory gazetteer answers
            log.info("gazetteer_db_fallback", extra={"error": type(exc).__name__})
            return await self.fallback.search(
                query, lang=lang, saved_places=saved_places, user_location=user_location
            )


def variants(text: str) -> list[str]:
    """The text as written, then with a glued case ending or a trailing postposition removed."""
    out = [text.strip()]
    core, near = parse_near(text)
    words = core.split()
    if words:
        last = words[-1]
        for suffix in _SUFFIXES:
            if last.endswith(suffix) and len(last) > len(suffix) + 1:
                stripped = " ".join([*words[:-1], last[: -len(suffix)]])
                out.append(f"near {stripped}" if near else stripped)
                break
        if len(words) > 1 and words[-1] in _SUFFIXES:
            out.append(" ".join(words[:-1]))
    latin = _LATIN_TAIL.sub("", core)
    if latin != core and latin:
        out.append(latin)
    return list(dict.fromkeys(v for v in out if v))


def _place(hit: PlaceHit) -> Place:
    return Place(name=hit.name, lat=hit.lat, lon=hit.lon)


def _judge(hits: list[PlaceHit], query: str, local: str | None = None) -> Resolved | None:
    if not hits:
        return None
    top = hits[0]
    if top.match in ("saved", "exact", "prefix"):
        return Resolved("ok", _place(top), top.match, CONFIDENCE[top.match], query=query)
    if top.score < WEAK_TRIGRAM:
        return None
    rival = next(
        (
            h
            for h in hits[1:]
            if top.score - h.score <= CLOSE_SCORES
            and haversine_m(top.lat, top.lon, h.lat, h.lon) > FAR_APART_M
            # a similar name in another city is no rival for one in the user's city
            and not (local is not None and top.city == local and h.city != local)
        ),
        None,
    )
    if rival is not None:
        return Resolved("ambiguous", None, "trigram", 0.0, (top.name, rival.name), query)
    conf = CONFIDENCE["trigram"] if top.score >= ACCEPT_TRIGRAM else CONFIDENCE["trigram"] - 0.15
    return Resolved("ok", _place(top), "trigram", conf, query=query)


async def resolve(
    text: str,
    *,
    lang: str,
    search: PlaceSearch,
    saved_places: Sequence[SavedPlace] = (),
    user_location: tuple[float, float] | None = None,
    geocode: Any = None,  # async (query, lang) -> list[{name, lat, lon, kind, city}] | None
) -> Resolved:
    best: Resolved | None = None
    local = city_containing(*user_location) if user_location else None
    for q in variants(text):
        hits = await search.search(q, lang=lang, saved_places=saved_places, user_location=user_location)
        judged = _judge(hits, text, local)
        if judged is not None and judged.status == "ok" and judged.source in ("saved", "exact", "prefix"):
            return judged
        if judged is not None and (best is None or judged.confidence > best.confidence):
            best = judged
    if best is not None:
        return best
    if geocode is not None:
        core, _ = parse_near(variants(text)[-1])
        try:
            found = await geocode(core, lang) or []
        except Exception as exc:  # the geocoder is optional
            log.info("geocoder_failed", extra={"error": type(exc).__name__})
            found = []
        for r in found:
            if city_containing(float(r["lat"]), float(r["lon"])):
                place = Place(name=str(r.get("name") or core), lat=float(r["lat"]), lon=float(r["lon"]))
                return Resolved("ok", place, "geocoder", CONFIDENCE["geocoder"], query=text)
    return Resolved("not_found", query=text)


def saved_places_from(prefs: dict[str, Any] | None) -> list[SavedPlace]:
    """UserContext.saved_places ({label: {name, lat, lon, city}}) -> gazetteer SavedPlace list."""
    out = []
    for label, p in (prefs or {}).items():
        if isinstance(p, dict) and p.get("lat") is not None and p.get("lon") is not None:
            out.append(
                SavedPlace(
                    label=label,
                    name=str(p.get("name") or label),
                    lat=float(p["lat"]),
                    lon=float(p["lon"]),
                    city=p.get("city"),
                )
            )
    return out
