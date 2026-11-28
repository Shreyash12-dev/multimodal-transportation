"""Stub vs trained on the same 1,000 test cases (Doc 1 §4 rule 3, Backend Guide §10.4 step 3).

    python -m ml.training.compare [--model crowd ...] [--version v0.2.0-sim]

For each model: the trained folder's test_cases.jsonl (1,000 held-out contract items + labels) goes through
the rules version (app/stubs, exactly what ml-serving falls back to) and through the trained version
(ml-serving's loader). Both are scored with the same metrics (ml/training/evaluate.py) and timed on batches
of 30 items.

Writes:
- 05_logs/compare/compare_<model>_<version>_<date>.json and .md   (the report to share)
- 03_models/<model>/<version>/comparison.json                      (read by approve_model.py)

better = the primary metric improves (evaluate.PRIMARY) AND the trained p95 latency for 30 items < 200 ms.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path
from typing import Any

from ml.serving.models import RulesPredictor, load_predictor
from ml.training.common import _dump, predict_batched, read_test_cases
from ml.training.evaluate import PRIMARY, is_better, score
from ml.training.paths import LOGS, MODEL_DIRS, MODELS, REGISTRY_KEY, today

MODELS_ALL = ("crowd", "delay", "eta", "lastmile", "safety", "rank")
LATENCY_LIMIT_MS = 200.0
BATCH = 30


def latency(predictor: Any, items: list[dict[str, Any]], batch: int = BATCH) -> dict[str, float]:
    predictor.predict(items[:batch])  # warm up
    times = []
    for i in range(0, len(items) - batch + 1, batch):
        start = time.perf_counter()
        predictor.predict(items[i : i + batch])
        times.append((time.perf_counter() - start) * 1000)
    times.sort()
    return {
        "batches": len(times),
        "p50_ms": round(statistics.median(times), 2),
        "p95_ms": round(times[int(0.95 * (len(times) - 1))], 2),
        "max_ms": round(times[-1], 2),
    }


def latest_trained(model: str, root: Path | None = None) -> Path | None:
    base = (root or MODELS) / MODEL_DIRS.get(model, model)
    found = []
    for f in base.glob("v*"):
        meta = f / "metadata.json"
        if meta.exists() and json.loads(meta.read_text(encoding="utf-8")).get("kind") == "lightgbm":
            found.append(f)
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def _flat(m: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in m.items() if isinstance(v, int | float) and not isinstance(v, bool)}


def compare(folder: Path, logs: Path | None = None) -> dict[str, Any]:
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    model = REGISTRY_KEY.get(meta["model_name"], meta["model_name"])
    cases = read_test_cases(folder)
    items, labels = [c["item"] for c in cases], [c["labels"] for c in cases]
    stub, trained = RulesPredictor.for_model(model), load_predictor(model, meta["version"], folder)
    stub_m = score(model, predict_batched(stub, items), labels, items)
    trained_m = score(model, predict_batched(trained, items), labels, items)
    lat = {"stub": latency(stub, items), "trained": latency(trained, items)}
    metric, direction = PRIMARY[model]
    better_metric = is_better(model, trained_m, stub_m)
    fast_enough = lat["trained"]["p95_ms"] < LATENCY_LIMIT_MS
    report = {
        "model": model,
        "stub_version": stub.model_version,
        "trained_version": trained.model_version,
        "is_simulated": bool(meta.get("is_simulated")),
        "test_cases": len(items),
        "date": today(),
        "primary_metric": {
            "name": metric,
            "better_is": direction,
            "stub": stub_m[metric],
            "trained": trained_m[metric],
        },
        "stub": stub_m,
        "trained": trained_m,
        "latency_30_items": lat,
        "latency_limit_ms": LATENCY_LIMIT_MS,
        "better_metric": better_metric,
        "fast_enough": fast_enough,
        "better": bool(better_metric and fast_enough),
    }
    if report["is_simulated"]:
        report["note"] = (
            "SIMULATED test cases: the comparison shows the pipeline works. It says nothing about "
            "real-world accuracy; approve for staging only."
        )
    _dump(folder / "comparison.json", report)
    out = (logs or LOGS) / "compare"
    out.mkdir(parents=True, exist_ok=True)
    stem = f"compare_{model}_{meta['version']}_{today()}"
    _dump(out / f"{stem}.json", report)
    (out / f"{stem}.md").write_text(markdown(report), encoding="utf-8", newline="\n")
    return report


def markdown(r: dict[str, Any]) -> str:
    s, t = _flat(r["stub"]), _flat(r["trained"])
    lines = [
        f"# {r['model']}: {r['stub_version']} vs {r['trained_version']} ({r['date']})",
        "",
        f"{r['test_cases']} held-out test cases, same inputs for both."
        + (" **Simulated data: pipeline check only, not real-world accuracy.**" if r["is_simulated"] else ""),
        "",
        "| metric | stub (rules) | trained | change |",
        "|---|---|---|---|",
    ]
    for k in s:
        if k == "n" or k not in t:
            continue
        lines.append(f"| {k} | {s[k]} | {t[k]} | {round(t[k] - s[k], 4):+} |")
    ls, lt = r["latency_30_items"]["stub"], r["latency_30_items"]["trained"]
    pm = r["primary_metric"]
    lines += [
        "",
        f"Latency, batch of 30 (p50 / p95 / max ms): stub {ls['p50_ms']} / {ls['p95_ms']} / {ls['max_ms']}; "
        f"trained {lt['p50_ms']} / {lt['p95_ms']} / {lt['max_ms']} (limit {r['latency_limit_ms']:.0f} ms).",
        "",
        f"Primary metric {pm['name']} ({pm['better_is']} is better): stub {pm['stub']} -> trained "
        f"{pm['trained']}.",
        f"**Better: {'yes' if r['better'] else 'no'}**" + ("" if r["fast_enough"] else " (too slow)"),
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=MODELS_ALL, action="append")
    ap.add_argument("--version", help="version folder (default: newest trained folder per model)")
    args = ap.parse_args(argv)
    for model in args.model or MODELS_ALL:
        base = MODELS / MODEL_DIRS.get(model, model)
        folder = base / args.version if args.version else latest_trained(model)
        if folder is None or not folder.exists():
            print(f"{model}: no trained version folder")
            continue
        r = compare(folder)
        pm = r["primary_metric"]
        print(
            f"{model}: {pm['name']} stub {pm['stub']} -> trained {pm['trained']}; "
            f"p95 {r['latency_30_items']['trained']['p95_ms']} ms; better={r['better']}"
            + (" [SIMULATED]" if r["is_simulated"] else "")
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
