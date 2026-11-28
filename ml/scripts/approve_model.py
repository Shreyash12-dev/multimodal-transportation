"""Approve a model version (Doc 1 §7 "Registry file", §4 rule 3):

    python ml/scripts/approve_model.py <model> <version> [--stage production|staging] [--travelai ml/TravelAI]
                                       [--dry-run]

1. Checks 03_models/<model>/<version>/ has metadata.json, metrics.json, feature_list.json, input_schema.json,
   output_schema.json (+ every model file of a trained kind: metadata model_files, or model.txt /
   model.joblib).
2. A trained version needs comparison.json from ml/training/compare.py (stub vs trained on the same 1,000
   test cases) saying better = true for this model_version. Rules versions (the stubs) need none: approving
   one is the roll-back.
3. Stage production (default): refuses a model trained on simulated data (metadata is_simulated, CLAUDE.md
   rule 11). Updates registry.json (previous = old current, current = <version>).
   Stage staging: simulated models allowed (pipeline / swap tests). Updates registry_staging.json, which
   starts as a copy of registry.json; registry.json is never touched. Point ml-serving at it with
   ML_REGISTRY_FILE=registry_staging.json (docs/MODEL_SWAP.md).
4. Copies the folder to 06_serving_bundle/<model>/<version>/ and the registry file to 06_serving_bundle/.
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
STAGES = ("production", "staging")
REGISTRY_FILES = {"production": "registry.json", "staging": "registry_staging.json"}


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
    if meta.get("kind", "rules") != "rules":
        files = list((meta.get("model_files") or {}).values())
        if files:
            absent = [f for f in files if not (folder / f).exists()]
            if absent:
                raise ApprovalError(f"{folder} has no model file {', '.join(absent)}")
        elif not any((folder / f).exists() for f in MODEL_FILES):
            raise ApprovalError(f"{folder} has no model file ({' or '.join(MODEL_FILES)})")
    return meta


def check_trained(folder: Path, meta: dict[str, Any], stage: str) -> None:
    """Comparison gate (better than the stub) and the simulated-data rule."""
    if meta.get("kind", "rules") == "rules":
        return
    if stage == "production" and meta.get("is_simulated"):
        raise ApprovalError(
            f"{meta.get('model_version')} was trained on simulated data (is_simulated=true): "
            "never approved for production. Use --stage staging to test the swap."
        )
    comparison = folder / "comparison.json"
    if not comparison.exists():
        raise ApprovalError(f"{folder} has no comparison.json: run python -m ml.training.compare first")
    report: dict[str, Any] = json.loads(comparison.read_text(encoding="utf-8"))
    if report.get("trained_version") != meta.get("model_version"):
        raise ApprovalError(
            f"comparison.json is for {report.get('trained_version')}, not {meta.get('model_version')}"
        )
    if not report.get("better"):
        pm = report.get("primary_metric") or {}
        raise ApprovalError(
            f"{meta.get('model_version')} is not better than {report.get('stub_version')} "
            f"({pm.get('name')}: stub {pm.get('stub')} vs trained {pm.get('trained')}, "
            f"fast_enough={report.get('fast_enough')}): not approved"
        )


def approve(
    travelai: Path, model: str, version: str, dry_run: bool = False, stage: str = "production"
) -> dict[str, Any]:
    if model not in MODELS:
        raise ApprovalError(f"unknown model {model!r}; one of {', '.join(MODELS)}")
    if stage not in STAGES:
        raise ApprovalError(f"unknown stage {stage!r}; one of {', '.join(STAGES)}")
    folder_name = MODEL_DIRS.get(model, model)
    src = travelai / "03_models" / folder_name / version
    meta = check_folder(src)
    check_trained(src, meta, stage)

    models_dir = travelai / "03_models"
    registry_path = models_dir / REGISTRY_FILES[stage]
    source = registry_path if registry_path.exists() else models_dir / "registry.json"
    registry: dict[str, Any] = json.loads(source.read_text(encoding="utf-8")) if source.exists() else {}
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
        shutil.copyfile(registry_path, bundle / registry_path.name)
    return registry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("model")
    parser.add_argument("version")
    parser.add_argument("--stage", choices=STAGES, default="production")
    parser.add_argument("--travelai", type=Path, default=ROOT / "ml" / "TravelAI")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        registry = approve(args.travelai, args.model, args.version, args.dry_run, args.stage)
    except ApprovalError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    prefix = "[dry run] " if args.dry_run else ""
    print(f"{prefix}{args.stage} {args.model}: {json.dumps(registry[args.model])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
