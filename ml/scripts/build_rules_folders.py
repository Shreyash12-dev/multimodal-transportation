"""Write the rules-version folder of every registry model (Doc 1 §4 rule 2, §7):

    03_models/<model>/<rules version>/ metadata.json, metrics.json, feature_list.json, input_schema.json,
                                       output_schema.json

The rules "model" is the stub code in app/stubs, so there is no model file. Schemas are copies of
contracts/models. Re-run after a contract change, then approve_model.py to refresh 06_serving_bundle.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.stubs import RULES_VERSIONS  # noqa: E402

RULES_MODELS: dict[str, dict[str, Any]] = {
    "crowd": {
        "algorithm": "rules: hour-band load x prev-bus gap x stop popularity x route position x rain x day",
        "features": [
            "city",
            "stop_id",
            "stop_sequence",
            "stops_total",
            "departure_time",
            "prev_bus_gap_min",
            "live_delay_min",
            "bus_type",
            "weather.rain_mm",
            "is_holiday",
            "event_flag",
        ],
    },
    "delay": {
        "algorithm": "rules: buffer table per mode x hour band, rain buffer, lognormal p_on_time",
        "features": [
            "city",
            "mode",
            "scheduled_departure",
            "scheduled_travel_min",
            "slack_min",
            "weather.rain_mm",
            "is_holiday",
        ],
    },
    "eta": {
        "algorithm": "rules: api_eta_min x peak multiplier; p90 = p50 x 1.3 (1.4 in rain)",
        "features": [
            "city",
            "vehicle",
            "departure_time",
            "distance_km",
            "api_eta_min",
            "weather.rain_mm",
            "is_holiday",
        ],
    },
    "safety": {
        "algorithm": "rules: weighted OSM factors (lighting, activity, police, reports), night multiplier",
        "features": ["city", "entity_type", "entity_id", "polyline", "time"],
    },
    "lastmile": {
        "algorithm": "rules: wait table by area type x hour band, stand distance and rain adjustments",
        "features": [
            "city",
            "point",
            "mode",
            "time",
            "nearest_auto_stand_m",
            "weather.rain_mm",
            "is_holiday",
        ],
    },
}


def version_of(model: str) -> str:
    return RULES_VERSIONS[model].removeprefix(f"{model}-")


def write_folder(travelai: Path, contracts: Path, model: str) -> Path:
    spec = RULES_MODELS[model]
    version = version_of(model)
    out = travelai / "03_models" / model / version
    out.mkdir(parents=True, exist_ok=True)
    metadata = {
        "model_name": model,
        "version": version,
        "model_version": RULES_VERSIONS[model],
        "kind": "rules",
        "implementation": f"app.stubs.{model}_stub",
        "algorithm": spec["algorithm"],
        "trained_on": None,
        "train_date": None,
        "is_simulated": False,
        "notes": "Rule-based stub (week-1 deliverable). Same code as the backend fallback; no model file.",
    }
    files = {
        "metadata.json": metadata,
        "metrics.json": {},
        "feature_list.json": spec["features"],
    }
    for name, data in files.items():
        (out / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    shutil.copyfile(contracts / f"{model}.input.json", out / "input_schema.json")
    shutil.copyfile(contracts / f"{model}.output.json", out / "output_schema.json")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--travelai", type=Path, default=ROOT / "ml" / "TravelAI")
    parser.add_argument("--contracts", type=Path, default=ROOT / "contracts" / "models")
    args = parser.parse_args(argv)
    for model in RULES_MODELS:
        print("wrote", write_folder(args.travelai, args.contracts, model).relative_to(args.travelai))
    return 0


if __name__ == "__main__":
    sys.exit(main())
