"""step_free and footpath_quality per leg (Backend Guide §9 Agent 4 step 2).

Walk legs: OSM features within WALK_RADIUS_M of the walk path (osm_features footway, kerb, wheelchair,
steps).
  step_free   False  steps (highway=steps), a raised kerb, or wheelchair=no on the path
              True   no blocker and positive evidence: a lowered / flush / rolled kerb or
                     wheelchair=yes/limited
              None   no evidence either way (unknown, never guessed)
  footpath    worst of the evidence: surface (paved good, gravel-like fair, unpaved poor), smoothness, and
              wheelchair=limited (at most fair) / wheelchair=no (poor); None without evidence.
Metro legs: stations are step-free by default (lifts and level boarding), footpath not applicable.
Bus, train, auto and cab legs: unknown (None).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Final

from app.data.reference import WalkFeature
from app.schemas.journey import Leg
from app.schemas.scoring import Accessibility, FootpathQuality

WALK_RADIUS_M: Final = 25.0
QUALITY_ORDER: Final[dict[str, int]] = {"good": 0, "fair": 1, "poor": 2}

GOOD_SURFACES: Final = frozenset(
    {
        "paved",
        "asphalt",
        "concrete",
        "paving_stones",
        "concrete:plates",
        "concrete:lanes",
        "chipseal",
        "metal",
    }
)
FAIR_SURFACES: Final = frozenset(
    {
        "compacted",
        "fine_gravel",
        "gravel",
        "sett",
        "cobblestone",
        "unhewn_cobblestone",
        "pebblestone",
        "bricks",
        "grass_paver",
        "wood",
    }
)
POOR_SURFACES: Final = frozenset(
    {"unpaved", "dirt", "ground", "earth", "mud", "sand", "grass", "woodchips", "rock"}
)
GOOD_SMOOTHNESS: Final = frozenset({"excellent", "good"})
FAIR_SMOOTHNESS: Final = frozenset({"intermediate"})
POOR_SMOOTHNESS: Final = frozenset({"bad", "very_bad", "horrible", "very_horrible", "impassable"})
STEP_FREE_KERBS: Final = frozenset({"lowered", "flush", "rolled", "no"})
BLOCKING_KERBS: Final = frozenset({"raised"})


def worst(values: Iterable[FootpathQuality | None]) -> FootpathQuality | None:
    out: FootpathQuality | None = None
    for v in values:
        if v is not None and (out is None or QUALITY_ORDER[v] > QUALITY_ORDER[out]):
            out = v
    return out


def _surface_quality(tags: dict[str, str]) -> FootpathQuality | None:
    found: list[FootpathQuality | None] = []
    surface = tags.get("surface", "")
    if surface in GOOD_SURFACES:
        found.append("good")
    elif surface in FAIR_SURFACES:
        found.append("fair")
    elif surface in POOR_SURFACES:
        found.append("poor")
    smooth = tags.get("smoothness", "")
    if smooth in GOOD_SMOOTHNESS:
        found.append("good")
    elif smooth in FAIR_SMOOTHNESS:
        found.append("fair")
    elif smooth in POOR_SMOOTHNESS:
        found.append("poor")
    wheelchair = tags.get("wheelchair", "")
    if wheelchair == "limited":
        found.append("fair")
    elif wheelchair == "no":
        found.append("poor")
    return worst(found)


def assess_walk(features: Iterable[WalkFeature]) -> Accessibility:
    blocked = positive = False
    qualities: list[FootpathQuality | None] = []
    for f in features:
        tags = f.tags
        kerb = tags.get("kerb", "")
        wheelchair = tags.get("wheelchair", "")
        if (
            f.kind == "steps"
            or tags.get("highway") == "steps"
            or kerb in BLOCKING_KERBS
            or wheelchair == "no"
        ):
            blocked = True
        if kerb in STEP_FREE_KERBS or wheelchair in ("yes", "designated", "limited"):
            positive = True
        if f.kind in ("footway", "wheelchair"):
            qualities.append(_surface_quality(tags))
    step_free = False if blocked else (True if positive else None)
    return Accessibility(step_free=step_free, footpath_quality=worst(qualities))


def leg_accessibility(leg: Leg, walk_features: Iterable[WalkFeature] | None = None) -> Accessibility | None:
    if leg.mode == "walk":
        return assess_walk(walk_features or ())
    if leg.mode == "metro":
        return Accessibility(step_free=True)
    return None
