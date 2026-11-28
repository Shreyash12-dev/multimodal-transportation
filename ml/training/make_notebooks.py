"""Writes 04_notebooks/training/<model>.ipynb, one notebook per model (Doc 1 §7), matching train_<model>.py.

    python -m ml.training.make_notebooks

The notebooks call the same training / compare functions as the scripts, so the logic lives in one place. They
run locally (repo root on sys.path) or in Colab after mounting Drive and cloning the repo (first cell).
"""

from __future__ import annotations

from typing import Any

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

from ml.training.paths import NOTEBOOKS

MODELS: dict[str, dict[str, Any]] = {
    "crowd": {
        "title": "Crowd model: LightGBM classifier (Low / Medium / High) + regressor (load_pct)",
        "label": "crowd-feedback taps (Empty / Seats -> Low, Standing -> Medium, Packed -> High)",
        "metrics": "accuracy, macro F1, confusion matrix, MAE on load_pct",
        "plots": ["confusion.png"],
        "key": "crowd",
    },
    "delay": {
        "title": "Delay model: LightGBM quantile regression p50 + p90, p_on_time from the quantiles",
        "label": "actual - scheduled arrival from the live feed (clean_live_feed.py)",
        "metrics": "MAE, pinball loss, p90 coverage, calibration of p_on_time (does 80 % mean ~80 %?)",
        "plots": ["calibration.png"],
        "key": "delay",
    },
    "eta": {
        "title": "Road ETA correction: LightGBM on the ratio actual / API ETA",
        "label": "real trip durations vs the traffic API estimate (clean_traffic.py sample trips)",
        "metrics": "MAE, MAPE, p90 coverage",
        "plots": ["p50_vs_actual.png"],
        "key": "eta",
    },
    "lastmile": {
        "title": "Last-mile model: LightGBM wait p50 / p90 + availability classifier",
        "label": "D11 field survey: wait_min and got_ride (clean_lastmile_survey.py)",
        "metrics": "MAE on wait, p90 coverage, calibration of availability_prob",
        "plots": ["calibration.png"],
        "key": "lastmile",
    },
    "safety": {
        "title": "Safety model: gradient boosting on OSM feature aggregates",
        "label": "survey ratings, else the documented OSM proxy (build_safety_labels.py, assumptions A1-A7)",
        "metrics": "correlation with labels (Pearson, Spearman), rank agreement (Kendall tau), MAE",
        "plots": ["score_vs_label.png"],
        "key": "safety",
    },
    "ranker": {
        "title": "Personalisation ranker: LightGBM LambdaRank on route_choices (simulated until real usage)",
        "label": "the journey users picked (D16 route_choices; candidate lists needed first)",
        "metrics": "top-1, MRR, NDCG@3",
        "plots": [],
        "key": "rank",
    },
}

SETUP = """# Colab: mount Drive and clone the repo first, e.g.
#   from google.colab import drive; drive.mount('/content/drive')
#   !git clone https://github.com/<owner>/multimodal-transportation.git /content/repo
#   import os; os.environ['TRAVELAI_DIR'] = '/content/drive/MyDrive/TravelAI'; os.chdir('/content/repo')
import json, sys
from pathlib import Path

ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "ml" / "training").exists())
sys.path.insert(0, str(ROOT))
from ml.training.paths import MODELS, LOGS
"""


def notebook(model: str, spec: dict[str, Any]) -> nbformat.NotebookNode:
    nb = new_notebook()
    folder = "ranker" if model == "ranker" else model
    cells = [
        new_markdown_cell(
            f"# {spec['title']}\n\n"
            f"Doc 1 §3 / §8. Script: `ml/training/train_{model}.py` (this notebook calls it).\n\n"
            f"- **Label:** {spec['label']}\n- **Metrics:** {spec['metrics']}\n"
            f"- **Saved as:** `03_models/{folder}/<version>[-sim]/` (Doc 1 §7 format)\n\n"
            "> Without enough real rows the data is **simulated** (`is_simulated = true`). A model trained "
            "on it only "
            "shows the pipeline works and is never presented as accurate; `approve_model.py` allows it for "
            "staging only."
        ),
        new_code_cell(SETUP),
        new_markdown_cell(
            "## 1. Data and features\nReal cleaned rows when there are enough, else the simulator."
        ),
        new_code_cell(
            f"from ml.training.common import prepare\n\nprep = prepare({model!r})\n"
            "print('simulated:', prep.is_simulated, '| source:', prep.info['source'])\n"
            "print(prep.table['split'].value_counts().to_dict())\nprep.table[prep.features].describe().T"
        ),
        new_markdown_cell("## 2. Train, save, evaluate on the test split"),
        new_code_cell(
            f"from ml.training.train_{model} import train\n\nfolder = train()\nprint(folder)\n"
            "metrics = json.loads((folder / 'metrics.json').read_text())\n"
            "{k: v for k, v in metrics.items() if not isinstance(v, (dict, list))}"
        ),
    ]
    if spec["plots"]:
        cells.append(
            new_code_cell(
                "from IPython.display import Image, display\n\n"
                + "\n".join(f"display(Image(filename=str(folder / {p!r})))" for p in spec["plots"])
            )
        )
    cells += [
        new_markdown_cell("## 3. Compare with the stub on the same 1,000 test cases (Doc 1 §4 rule 3)"),
        new_code_cell(
            "from ml.training.compare import compare, markdown\nfrom IPython.display import Markdown\n\n"
            "report = compare(folder)\nMarkdown(markdown(report))"
        ),
        new_markdown_cell(
            "## 4. Approve (separate, deliberate step)\n\n"
            f"```\npython ml/scripts/approve_model.py {spec['key']} <version>                    # "
            f"production: real data + better only\n"
            f"python ml/scripts/approve_model.py {spec['key']} <version> --stage staging    # simulated "
            f"models: staging only\n```\n"
            "Then follow docs/MODEL_SWAP.md on the backend side."
        ),
    ]
    nb.cells = cells
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    return nb


def main() -> int:
    out = NOTEBOOKS / "training"
    out.mkdir(parents=True, exist_ok=True)
    for model, spec in MODELS.items():
        path = out / f"train_{model}.ipynb"
        nbformat.write(notebook(model, spec), str(path))
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
