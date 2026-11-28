"""Whole ML pipeline in one command (Doc 1 §8 weeks 3-7):

    python -m ml.training.pipeline [--model crowd ...] [--version v0.2.0] [--skip-clean] [--n-sim N]

1. cleaning   04_notebooks/cleaning/*.py           raw/ -> processed/*_clean_<date>.parquet (real rows only)
2. simulate   ml/training/simulate.py              processed/sim/<model>_sim_<date>.parquet (simulated)
3. features   ml/training/features/build.py        02_features/<model>_features_<date>.parquet
4. train      ml/training/train_<model>.py         03_models/<model>/<version>[-sim]/
5. compare    ml/training/compare.py               05_logs/compare/ + comparison.json
Approval stays a separate, deliberate step:
    python ml/scripts/approve_model.py <model> <version> [--stage staging]
"""

from __future__ import annotations

import argparse
import json
import runpy
import time
from pathlib import Path

from ml.training import train_crowd, train_delay, train_eta, train_lastmile, train_ranker, train_safety
from ml.training.compare import compare
from ml.training.paths import LOGS, NOTEBOOKS, today
from ml.training.simulate import SIM_DIR, simulate

TRAINERS = {
    "crowd": train_crowd.train,
    "delay": train_delay.train,
    "eta": train_eta.train,
    "lastmile": train_lastmile.train,
    "safety": train_safety.train,
    "ranker": train_ranker.train,
}
CLEANERS = (
    "clean_crowd_feedback.py",
    "clean_traffic.py",
    "clean_live_feed.py",
    "clean_lastmile_survey.py",
    "build_safety_labels.py",
)


def run_cleaning() -> None:
    import sys

    folder = NOTEBOOKS / "cleaning"
    sys.path.insert(0, str(folder))
    try:
        for script in CLEANERS:
            runpy.run_path(str(folder / script), run_name="__main__")
    finally:
        sys.path.remove(str(folder))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=sorted(TRAINERS), action="append")
    ap.add_argument("--version", default="v0.2.0")
    ap.add_argument("--skip-clean", action="store_true")
    ap.add_argument("--n-sim", type=int)
    args = ap.parse_args(argv)
    models = args.model or sorted(TRAINERS)
    if not args.skip_clean:
        run_cleaning()
    SIM_DIR.mkdir(parents=True, exist_ok=True)
    summary = {}
    for model in models:
        t0 = time.perf_counter()
        sim_file = SIM_DIR / f"{model}_sim_{today()}.parquet"
        if not sim_file.exists():
            simulate(model, args.n_sim).to_parquet(sim_file, index=False)
        folder: Path = TRAINERS[model](args.version, None)
        report = compare(folder)
        pm = report["primary_metric"]
        summary[model] = {
            "folder": str(folder.relative_to(folder.parents[2])),
            "is_simulated": report["is_simulated"],
            pm["name"]: {"stub": pm["stub"], "trained": pm["trained"]},
            "better": report["better"],
            "seconds": round(time.perf_counter() - t0, 1),
        }
        print(f"{model}: {json.dumps(summary[model])}")
    out = LOGS / "training" / f"pipeline_{today()}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"summary -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
