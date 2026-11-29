"""RTO fare formula, same I/O as POST /predict/fare (Doc 1 §3 Fare). Never delete: it is the fallback.

Rules come from the fare_rules table (D4). Until the DB is loaded they are read from
ml/TravelAI/01_data/processed/fare_rules.csv; set_fare_rules() swaps in rows from the DB.
- bus / metro / train: distance slabs (stage fares, metro slabs, rail second class); is_estimate false, except
  when the slab used is still marked provisional in D4 (typed but not checked against a notice).
- auto: RTO meter = base_fare for base_km, then per_km; min_fare; night_pct between 00:00 and 05:00.
- cab: taxi meter x surge 1.0-1.3 (peak hour and long pickup wait raise it); is_estimate true.
A city/mode with no rule uses a generic formula and is flagged as an estimate.
breakdown = {base, distance, night_surcharge} (+ surge for cabs); fare_inr is their sum in whole rupees.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import time
from typing import Any, Final

from app.stubs._common import clip, hour_band, parse_time, read_csv

MODEL_VERSION: Final = "fare-v1-rto"

NIGHT_START: Final = time(0, 0)
NIGHT_END: Final = time(5, 0)
SURGE_BY_BAND: Final = {"peak": 0.15, "shoulder": 0.08, "offpeak": 0.0, "night": 0.05}
SURGE_PER_WAIT_MIN: Final = 0.01
SURGE_MAX: Final = 1.3
FALLBACK_CITY: Final = "pune"


@dataclass(frozen=True)
class Slab:
    max_km: float
    fare: float
    provisional: bool = False


@dataclass(frozen=True)
class Meter:
    base_fare: float
    base_km: float
    per_km: float
    night_pct: float
    min_fare: float


_rules: dict[tuple[str, str], list[Slab] | Meter] | None = None


def _num(row: Mapping[str, Any], key: str, default: float = 0.0) -> float:
    v = row.get(key)
    return default if v is None or v == "" else float(v)


def _provisional(row: Mapping[str, Any]) -> bool:
    """CSV rows carry `verification`; fare_rules rows end `source` with it ("url (provisional)")."""
    if str(row.get("verification") or "").strip() == "provisional":
        return True
    return str(row.get("source") or "").strip().endswith("(provisional)")


def build_rules(rows: Iterable[Mapping[str, Any]]) -> dict[tuple[str, str], list[Slab] | Meter]:
    """Index fare_rules rows (CSV or DB) by (city, mode)."""
    slabs: dict[tuple[str, str], list[Slab]] = {}
    meters: dict[tuple[str, str], Meter] = {}
    for row in rows:
        key = (str(row["city"]).strip(), str(row["mode"]).strip())
        if str(row.get("kind", "")).strip() == "slab":
            slab = Slab(_num(row, "max_km", 999.0), _num(row, "base_fare"), _provisional(row))
            slabs.setdefault(key, []).append(slab)
        else:
            meters[key] = Meter(
                base_fare=_num(row, "base_fare"),
                base_km=_num(row, "base_km", 1.5),
                per_km=_num(row, "per_km"),
                night_pct=_num(row, "night_pct"),
                min_fare=_num(row, "min_fare"),
            )
    out: dict[tuple[str, str], list[Slab] | Meter] = {
        k: sorted(v, key=lambda s: s.max_km) for k, v in slabs.items()
    }
    out.update(meters)
    return out


def set_fare_rules(rows: Iterable[Mapping[str, Any]]) -> None:
    """Replace the CSV rules (called once the fare_rules table is loaded)."""
    global _rules
    _rules = build_rules(rows)


def reset_fare_rules() -> None:
    global _rules
    _rules = None


def _get_rules() -> dict[tuple[str, str], list[Slab] | Meter]:
    global _rules
    if _rules is None:
        _rules = build_rules(read_csv("fare_rules.csv"))
    return _rules


def _rule(city: str, mode: str) -> tuple[list[Slab] | Meter | None, bool]:
    """(rule, exact) - falls back to the same mode in FALLBACK_CITY (then exact=False)."""
    rules = _get_rules()
    if (city, mode) in rules:
        return rules[(city, mode)], True
    return rules.get((FALLBACK_CITY, mode)), False


def _meter_fare(meter: Meter, km: float) -> tuple[int, int]:
    base = round(meter.base_fare)
    extra = round(max(0.0, km - meter.base_km) * meter.per_km)
    if base + extra < meter.min_fare:
        base = round(meter.min_fare)
    return base, extra


def _one(item: dict[str, Any]) -> dict[str, Any]:
    city, mode = item["city"], item["mode"]
    km = max(0.0, float(item.get("distance_km") or 0.0))
    when = parse_time(item["time"])
    breakdown: dict[str, int] = {"base": 0, "distance": 0, "night_surcharge": 0}

    if mode in ("bus", "metro", "train"):
        rule, exact = _rule(city, mode)
        if isinstance(rule, list) and rule:
            slab = next((s for s in rule if km <= s.max_km), rule[-1])
            breakdown["base"] = round(slab.fare)
            is_estimate = not exact or slab.provisional
        else:  # generic transit estimate
            breakdown["base"], breakdown["distance"] = 10, round(max(0.0, km - 5.0) * 1.5)
            is_estimate = True
    else:
        meter_rule, _ = _rule(city, "auto" if mode == "auto" else "taxi")
        meter = meter_rule if isinstance(meter_rule, Meter) else Meter(30.0, 1.5, 20.0, 25.0, 30.0)
        base, extra = _meter_fare(meter, km)
        breakdown["base"], breakdown["distance"] = base, extra
        if NIGHT_START <= when.time() < NIGHT_END:
            breakdown["night_surcharge"] = round((base + extra) * meter.night_pct / 100.0)
        if mode == "cab":
            band = hour_band(city, when, bool(item.get("is_holiday")))
            wait = max(0.0, float(item.get("wait_min") or 0.0))
            surge = clip(1.0 + SURGE_BY_BAND[band] + SURGE_PER_WAIT_MIN * wait, 1.0, SURGE_MAX)
            breakdown["surge"] = round((base + extra) * (surge - 1.0))
        is_estimate = True

    return {
        "fare_inr": sum(breakdown.values()),
        "breakdown": breakdown,
        "is_estimate": is_estimate,
        "model_version": MODEL_VERSION,
    }


def predict(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_one(item) for item in items]
