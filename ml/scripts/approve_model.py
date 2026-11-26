"""Approve a model version (Doc 1 §7 "Registry file"):

    python ml/scripts/approve_model.py <model> <version> [--travelai ml/TravelAI] [--dry-run]

1. Checks 03_models/<model>/<version>/ has metadata.json, metrics.json, feature_list.json, input_schema.json,
   output_schema.json (+ model.txt or model.joblib for a trained kind).
2. registry.json: previous = old current, current = <version> (no change when it is already current).
3. Copies the folder to 06_serving_bundle/<model>/<version>/ and registry.json to 06_serving_bundle/.

Before approving a trained model, compare it against its stub on the same 1,000 test cases (Doc 1 §4 rule 3).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = ("metadata.json", "metrics.json", "feature_list.json", "input_schema.json", "output_schema.json")
MODEL_FILES = ("model.txt", "model.joblib")
MODEL_DIRS = {"rank": "ranker"}
MODELS = ("crowd", "delay", "eta", "safety", "lastmile", "rank")


class ApprovalError(RuntimeError):
    pass


def dump_registry(registry: dict[str, Any]) -> str:
    """One line per model, the layout of Doc 1 §7."""
    lines = [f"  {json.dumps(model)}: {json.dumps(entry)}" for model, entry in registry.items()]
    return "{\n" + ",\n".join(lines) + "\n}\n"


def check_folder(folder: Path) -> dict[str, Any]:
    if not folder.is_dir():
        raise ApprovalError(f"{folder} does not exist")
    missing = [f for f in REQUIRED if not (folder / f).exists()]
    if missing:
        raise ApprovalError(f"{folder} is missing {', '.join(missing)}")
    meta: dict[str, Any] = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    if meta.get("kind", "rules") != "rules" and not any((folder / f).exists() for f in MODEL_FILES):
        raise ApprovalError(f"{folder} has no model file ({' or '.join(MODEL_FILES)})")
    return meta


def approve(travelai: Path, model: str, version: str, dry_run: bool = False) -> dict[str, Any]:
    if model not in MODELS:
        raise ApprovalError(f"unknown model {model!r}; one of {', '.join(MODELS)}")
    folder_name = MODEL_DIRS.get(model, model)
    src = travelai / "03_models" / folder_name / version
    check_folder(src)

    registry_path = travelai / "03_models" / "registry.json"
    registry: dict[str, Any] = (
        json.loads(registry_path.read_text(encoding="utf-8")) if registry_path.exists() else {}
    )
    entry = registry.get(model) or {"current": None, "previous": None}
    if entry.get("current") != version:
        entry = {"current": version, "previous": entry.get("current")}
    registry[model] = entry

    bundle = travelai / "06_serving_bundle"
    dst = bundle / folder_name / version
    if not dry_run:
        registry_path.write_text(dump_registry(registry), encoding="utf-8", newline="\n")
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
        bundle.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(registry_path, bundle / "registry.json")
    return registry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("model")
    parser.add_argument("version")
    parser.add_argument("--travelai", type=Path, default=ROOT / "ml" / "TravelAI")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        registry = approve(args.travelai, args.model, args.version, args.dry_run)
    except ApprovalError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    prefix = "[dry run] " if args.dry_run else ""
    print(f"{prefix}{args.model}: {json.dumps(registry[args.model])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
