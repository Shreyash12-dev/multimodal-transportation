"""Phase 11 ML pipeline: cleaning rules, simulation, feature builders, metrics, training save format, compare,
approval gates (Doc 1 §3, §4, §7, §8). Needs the ML runtime (pandas, LightGBM); skipped where it is not
installed."""

from __future__ import annotations

import importlib
import json
import math
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

pd = pytest.importorskip("pandas")
pytest.importorskip("lightgbm")
pytest.importorskip("scipy")

from jsonschema import Draft202012Validator, FormatChecker  # noqa: E402

from ml.scripts.approve_model import ApprovalError, approve  # noqa: E402
from ml.training import lookups  # noqa: E402
from ml.training import metrics as M  # noqa: E402
from ml.training.features import SPECS, feature_list, rows_for  # noqa: E402
from ml.training.paths import CONTRACTS, NOTEBOOKS  # noqa: E402
from tests.conftest import FIXTURES  # noqa: E402
from tests.contract.test_stubs import random_items  # noqa: E402
from tests.ml_support import SIM_VERSION  # noqa: E402

CLEANING = NOTEBOOKS / "cleaning"
HAVE_DATA = not lookups.timetable().empty and not lookups.safety_grid().empty
needs_data = pytest.mark.skipif(
    not HAVE_DATA, reason="Pune GTFS / OSM grid not on disk (Phase 4 data scripts)"
)
FOLDERS = {
    "crowd": "crowd",
    "delay": "delay",
    "eta": "eta",
    "lastmile": "lastmile",
    "safety": "safety",
    "ranker": "ranker",
}
KEY = {"ranker": "rank"}


def cleaning(name: str) -> Any:
    if str(CLEANING) not in sys.path:
        sys.path.insert(0, str(CLEANING))
    return importlib.import_module(name)


def validator(model: str, direction: str) -> Draft202012Validator:
    schema = json.loads((CONTRACTS / f"{model}.{direction}.json").read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


# ---------------------------------------------------------------- cleaning (04_notebooks/cleaning)
def test_crowd_feedback_mapping_and_rules() -> None:
    mod = cleaning("clean_crowd_feedback")
    raw = pd.DataFrame(
        {
            "city": ["pune"] * 7,
            "route_id": ["125", "125", "PUN:125", "125", "125", "125", ""],
            "stop_id": ["S_2231"] * 6 + ["S_1"],
            "time": [
                "2026-11-10T08:45:00+05:30",
                "2026-11-10T08:46:00+05:30",
                "2026-11-10T08:47:00+05:30",
                "2026-11-10T08:48:00+05:30",
                "2026-11-10T08:48:20+05:30",
                "2026-11-10T08:49:00",
                "bad",
            ],
            "crowd": ["Empty", "Seats available", "Standing", "Packed", "packed", "Overflowing", "Packed"],
            "could_board": ["yes", "yes", "yes", "no", "no", "yes", "no"],
        }
    )
    out = mod.clean(raw)
    # Empty/Seats -> Low, Standing -> Medium, Packed -> High; double tap in the same minute dropped; unknown
    # level and the row without a route / time dropped
    assert out["crowd_level"].tolist() == ["Low", "Low", "Medium", "High"]
    assert set(out["route_id"]) == {"PUN:125"} and set(out["stop_id"]) == {"PUN:S_2231"}
    assert out["could_board"].tolist() == [True, True, True, False]
    assert str(out["time"].iloc[0].tz) == "Asia/Kolkata"
    assert mod.clean(pd.DataFrame()).empty


def test_lastmile_survey_cleaning() -> None:
    mod = cleaning("clean_lastmile_survey")
    raw = pd.DataFrame(
        {
            "lat": ["18.5290", "18.5291", "19.0760", "28.6", "18.53"],
            "lon": ["73.8750", "73.8751", "72.8777", "77.2", "73.85"],
            "time": ["2026-11-10T08:15:00+05:30"] * 5,
            "vehicle": ["Rickshaw", "uber", "auto", "auto", "auto"],
            "wait_min": ["4", "", "120", "3", "6"],
            "got_ride": ["yes", "no", "yes", "yes", "maybe"],
        }
    )
    out = mod.clean(raw)
    assert out["vehicle"].tolist() == ["auto", "cab", "auto"]  # Delhi row and the unparsable got_ride dropped
    assert out["city"].tolist() == ["pune", "pune", "mumbai"]
    assert out["wait_min"].tolist() == [4.0, 90.0, 90.0]  # gave up -> 90 min, no ride
    assert out["got_ride"].tolist() == [True, False, False]
    assert (out["nearest_auto_stand_m"] >= 0).all()


def test_traffic_cleaning_sanity_limits() -> None:
    mod = cleaning("clean_traffic")
    polls = pd.DataFrame(
        {
            "timestamp": [
                "2026-11-10T08:00:00+05:30",
                "2026-11-10T08:00:00+05:30",
                "2026-11-10T08:15:00+05:30",
                "2026-11-10T08:30:00+05:30",
            ],
            "corridor_id": ["PUN-C01", "PUN-C01", "PUN-C01", "PUN-C02"],
            "api_eta_min": ["41", "41", "-3", "1"],
            "distance_km": ["17.4", "17.4", "17.4", "17"],  # last: 1020 km/h
        }
    )
    out = mod.clean_polls(polls)
    assert (
        len(out) == 1
        and out["city"].iloc[0] == "pune"
        and out["speed_kmph"].iloc[0] == pytest.approx(25.46, 0.01)
    )
    trips = pd.DataFrame(
        {
            "start_time": ["2026-11-10T08:45:00+05:30"] * 3,
            "vehicle": ["auto", "cab", "bike"],
            "origin_lat": ["18.59131", "18.59", "18.59"],
            "origin_lon": ["73.73891", "73.74", "73.74"],
            "dest_lat": ["18.5018", "18.50", "18.50"],
            "dest_lon": ["73.8636", "73.86", "73.86"],
            "distance_km": ["17.4", "17.4", "17.4"],
            "api_eta_min": ["41", "41", "41"],
            "actual_min": ["46", "400", "40"],
        }
    )
    t = mod.clean_trips(trips)
    assert len(t) == 1 and t["origin_lat"].iloc[0] == 18.591 and t["city"].iloc[0] == "pune"


def test_live_feed_delay_is_actual_minus_scheduled(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = cleaning("clean_live_feed")
    stops = pd.DataFrame(
        {
            "stop_id": ["PUN:S_A", "PUN:S_B"],
            "lat": [18.50, 18.52],
            "lon": [73.80, 73.82],
            "mode": ["bus", "bus"],
        }
    )
    monkeypatch.setattr(mod.lookups, "stops", lambda: stops)
    tt = pd.DataFrame(
        {
            "trip_id": ["PUN:T1", "PUN:T1"],
            "route_id": ["PUN:125"] * 2,
            "stop_id": ["PUN:S_A", "PUN:S_B"],
            "stop_sequence": [1, 2],
            "dep_min": [8 * 60 + 0.0, 8 * 60 + 20.0],
            "mode": ["bus", "bus"],
        }
    )
    raw = pd.DataFrame(
        {
            "timestamp": [
                "2026-11-10T08:03:00+05:30",
                "2026-11-10T08:04:00+05:30",
                "2026-11-10T08:29:30+05:30",
                "2026-11-10T08:10:00+05:30",
            ],
            "vehicle_id": ["V1"] * 4,
            "route_id": ["125"] * 4,
            "trip_id": ["T1", "T1", "T1", "T1"],
            "lat": ["18.5001", "18.5002", "18.5200", "18.51"],  # last row between stops: no match
            "lon": ["73.8001", "73.8001", "73.8200", "73.81"],
        }
    )
    out = mod.clean(raw, timetable=tt)
    assert out["stop_id"].tolist() == ["PUN:S_A", "PUN:S_B"]
    assert out["delay_min"].tolist() == [3.0, 9.5]  # first arrival within 80 m minus the timetable


def test_safety_labels_survey_mapping_and_proxy() -> None:
    mod = cleaning("build_safety_labels")
    raw = pd.DataFrame(
        {
            "lat": ["18.52", "18.52", "18.52"],
            "lon": ["73.85", "73.85", "73.85"],
            "time": ["2026-11-10T12:00:00+05:30", "2026-11-10T23:00:00+05:30", "2026-11-10T12:00:00+05:30"],
            "rating": ["5", "1", "9"],
        }
    )
    out = mod.survey_labels(raw)
    assert out["label"].tolist() == [1.0, 0.0] and out["night"].tolist() == [False, True]
    assert not out["is_simulated"].any()
    if HAVE_DATA:
        proxy = mod.proxy_labels()
        assert proxy["is_simulated"].all() and proxy["label"].between(0, 1).all()
        assert set(proxy["label_source"]) == {"osm_proxy"}


# ---------------------------------------------------------------- simulation
@needs_data
@pytest.mark.parametrize("model", ["crowd", "delay", "eta", "lastmile", "safety", "ranker"])
def test_simulated_items_follow_the_contract_and_are_flagged(model: str) -> None:
    from ml.training.simulate import simulate

    a, b = simulate(model, 120, seed=3), simulate(model, 120, seed=3)
    assert a.equals(b)  # seeded: reproducible
    assert a["is_simulated"].all()
    items = [json.loads(s) for s in a["item"]]
    errors = list(validator(KEY.get(model, model), "input").iter_errors({"items": items}))
    assert errors == [], errors[0].message if errors else ""
    if model == "crowd":
        assert set(a["crowd_level"]) <= {"Low", "Medium", "High"} and a["load_pct"].between(0, 100).all()
        assert all(i["route_id"].startswith("PUN:") and i["stop_id"].startswith("PUN:") for i in items)
    if model == "safety":
        assert a["safety_label"].between(0, 1).all()


# ---------------------------------------------------------------- feature builders
DOC1_KEY_FEATURES = {
    "crowd": {
        "prev_bus_gap_min",
        "next_bus_gap_min",
        "hour",
        "dow",
        "is_holiday",
        "stop_type",
        "stop_position",
        "rain_mm",
        "event_flag",
    },
    "delay": {"hour", "dow", "route", "stop_distance_km", "rain_mm", "is_holiday", "route_delay_p50_min"},
}


def test_feature_lists_cover_doc1_key_features() -> None:
    for model, needed in DOC1_KEY_FEATURES.items():
        assert needed <= set(feature_list(model)), model
    for spec in SPECS.values():
        assert set(spec.categorical) <= set(spec.features)


@pytest.mark.parametrize("model", ["crowd", "delay", "eta", "lastmile", "safety", "ranker"])
def test_rows_built_from_contract_items(model: str) -> None:
    items = random_items(KEY.get(model, model), 20)
    rows = rows_for(model, items, {})
    expected = sum(len(i["candidates"]) for i in items) if model == "ranker" else len(items)
    assert len(rows) == expected and all(len(r) == len(SPECS[model].features) for r in rows)


def test_crowd_row_values() -> None:
    item = json.loads((FIXTURES / "models" / "crowd.input.json").read_text())["items"][0]
    row = dict(
        zip(
            feature_list("crowd"),
            rows_for("crowd", [item], {"stop_types": {"PUN:S_2231": "college"}})[0],
            strict=True,
        )
    )
    assert row["hour"] == 8.75 and row["dow"] == 3.0 and row["stop_position"] == pytest.approx(0.4)
    assert row["stop_type"] == 3.0 and row["event_flag"] == 0.0 and row["live_delay_min"] == 3.0
    unknown = rows_for("crowd", [{**item, "event_flag": "parade"}], {})[0]
    assert math.isnan(unknown[feature_list("crowd").index("event_flag")])  # unknown category -> missing


# ---------------------------------------------------------------- metrics
def test_metrics_on_known_values() -> None:
    yt, yp = ["Low", "Low", "High", "Medium"], ["Low", "Medium", "High", "Medium"]
    assert M.accuracy(yt, yp) == 0.75
    assert M.confusion(yt, yp) == [[1, 1, 0], [0, 1, 0], [0, 0, 1]]
    assert M.macro_f1(yt, yp) == pytest.approx((2 / 3 + 2 / 3 + 1) / 3)
    assert M.pinball([10], [4], 0.9) == pytest.approx(5.4) and M.pinball([0], [4], 0.9) == pytest.approx(0.4)
    table = M.calibration_table([0.8] * 10, [1] * 8 + [0] * 2)
    assert table == [{"bin_lo": 0.8, "bin_hi": 0.9, "n": 10, "mean_pred": 0.8, "observed": 0.8}]
    assert M.ece(table) == pytest.approx(0.0)
    assert M.ranking([([0.9, 0.1], 0), ([0.9, 0.1], 1)]) == {
        "top1": 0.5,
        "mrr": 0.75,
        "ndcg_at_3": pytest.approx((1 + 1 / math.log2(3)) / 2),
    }
    assert M.correlations([1, 2, 3], [5, 5, 5])["spearman"] == 0.0


# ---------------------------------------------------------------- training: Doc 1 §7 save format
DOC1_FILES = ("metadata.json", "metrics.json", "feature_list.json", "input_schema.json", "output_schema.json")
METRIC_KEYS = {
    "crowd": {"accuracy", "macro_f1", "confusion_matrix", "mae_load_pct"},
    "delay": {
        "mae_p50_min",
        "pinball_p50",
        "pinball_p90",
        "coverage_p90",
        "calibration",
        "p_on_time_ece",
        "calibrated",
    },
    "eta": {"mae_p50_min", "mape_p50", "coverage_p90"},
    "lastmile": {"mae_wait_p50_min", "coverage_p90", "calibration", "availability_ece"},
    "safety": {"pearson", "spearman", "kendall_tau", "mae"},
    "ranker": {"top1", "mrr", "ndcg_at_3"},
}


@needs_data
@pytest.mark.parametrize("model", sorted(METRIC_KEYS))
def test_trained_folder_follows_doc1_save_format(trained_travelai: Path, model: str) -> None:
    folder = trained_travelai / "03_models" / FOLDERS[model] / SIM_VERSION
    assert all((folder / f).exists() for f in DOC1_FILES)
    meta = json.loads((folder / "metadata.json").read_text())
    key = KEY.get(model, model)
    assert meta["model_version"] == f"{key}-{SIM_VERSION}" and meta["kind"] == "lightgbm"
    assert meta["is_simulated"] is True and "SIMULATED" in meta["warning"]
    assert all((folder / f).exists() for f in meta["model_files"].values())
    assert (folder / "model.txt").exists()
    assert json.loads((folder / "feature_list.json").read_text()) == feature_list(model)
    for direction in ("input", "output"):
        assert json.loads((folder / f"{direction}_schema.json").read_text()) == json.loads(
            (CONTRACTS / f"{key}.{direction}.json").read_text()
        )
    metrics = json.loads((folder / "metrics.json").read_text())
    assert METRIC_KEYS[model] <= set(metrics) and metrics["is_simulated"] is True
    if model == "delay":
        assert metrics["calibrated"] is False  # simulated data never counts as calibrated
    cases = (folder / "test_cases.jsonl").read_text().splitlines()
    assert len(cases) == 1000


@needs_data
@pytest.mark.parametrize("model", sorted(METRIC_KEYS))
def test_comparison_report(trained_travelai: Path, model: str) -> None:
    folder = trained_travelai / "03_models" / FOLDERS[model] / SIM_VERSION
    report = json.loads((folder / "comparison.json").read_text())
    assert report["test_cases"] == 1000 and report["is_simulated"] is True
    assert report["trained_version"] == f"{KEY.get(model, model)}-{SIM_VERSION}"
    assert report["latency_30_items"]["trained"]["p95_ms"] < 200
    assert set(report["stub"]) == set(report["trained"])
    logs = list((trained_travelai.parent / "05_logs" / "compare").glob(f"compare_{KEY.get(model, model)}_*"))
    assert {p.suffix for p in logs} == {".json", ".md"}


@needs_data
def test_corrupt_model_file_serves_rules(trained_travelai: Path, tmp_path: Path) -> None:
    from ml.serving.models import ModelLoadError, load_predictor

    folder = tmp_path / "crowd"
    shutil.copytree(trained_travelai / "03_models" / "crowd" / SIM_VERSION, folder)
    assert load_predictor("crowd", SIM_VERSION, folder).model_version == f"crowd-{SIM_VERSION}"
    (folder / "model_load_pct.txt").write_text("not a model\n")
    with pytest.raises(ModelLoadError, match="cannot load"):
        load_predictor("crowd", SIM_VERSION, folder)
    (folder / "model_load_pct.txt").unlink()
    with pytest.raises(ModelLoadError, match="missing"):
        load_predictor("crowd", SIM_VERSION, folder)


def test_crowd_load_bands_never_cross_a_level() -> None:
    from app.stubs.crowd_stub import level_for
    from ml.serving.models.trained import LEVEL_BANDS

    for level, (lo, hi) in LEVEL_BANDS.items():
        for load in (lo, lo + 0.49, hi - 0.49, hi):
            assert level_for(round(load)) == level, (level, load)


@needs_data
def test_real_rows_become_contract_items(tmp_path: Path) -> None:
    """Cleaned real files (not simulated) turn into contract-valid training items."""
    from ml.training.datasets import REAL

    row = lookups.timetable().query("mode == 'bus' and service_id == 'WK'").iloc[5]
    at = pd.Timestamp("2026-11-10T00:00:00+05:30").tz_convert("Asia/Kolkata")
    at = at + pd.Timedelta(minutes=float(row["dep_min"]))
    base = {"city": "pune", "time": at}
    crowd = {
        **base,
        "route_id": row["route_id"],
        "stop_id": row["stop_id"],
        "crowd_level": "High",
        "load_pct": 90.0,
    }
    live = {
        "city": "pune",
        "mode": "bus",
        "route_id": row["route_id"],
        "trip_id": row["trip_id"],
        "service_date": at.normalize(),
    }
    trip = {
        "city": "pune",
        "vehicle": "auto",
        "start_time": at,
        "origin_lat": 18.591,
        "origin_lon": 73.739,
        "dest_lat": 18.502,
        "dest_lon": 73.864,
        "distance_km": 17.4,
        "api_eta_min": 41.0,
        "actual_min": 46.0,
    }
    survey = {
        **base,
        "lat": 18.529,
        "lon": 73.875,
        "vehicle": "auto",
        "wait_min": 4.0,
        "got_ride": True,
        "nearest_auto_stand_m": 20.0,
    }
    label = {**base, "lat": 18.52, "lon": 73.855, "label": 0.75, "is_simulated": False}
    tables = {
        "crowd_feedback": [crowd],
        "live_feed": [
            {**live, "stop_id": row["stop_id"], "stop_sequence": 1, "scheduled": at, "delay_min": 1.0},
            {
                **live,
                "stop_id": "PUN:S_2215",
                "stop_sequence": 2,
                "scheduled": at + pd.Timedelta(minutes=9),
                "delay_min": 4.0,
            },
        ],
        "eta_trips": [trip],
        "lastmile_survey": [survey],
        "safety_labels": [label],
    }
    for name, rows in tables.items():
        pd.DataFrame(rows).to_parquet(tmp_path / f"{name}_clean_2026-11-28.parquet", index=False)
    for model in ("crowd", "delay", "eta", "lastmile", "safety"):
        out = REAL[model](tmp_path)
        assert len(out) == 1 and not out["is_simulated"].any(), model
        items = [json.loads(v) for v in out["item"]]
        errors = list(validator(model, "input").iter_errors({"items": items}))
        assert errors == [], f"{model}: {errors[0].message}" if errors else ""


# ---------------------------------------------------------------- approval gates
def _copy(trained_travelai: Path, tmp_path: Path) -> Path:
    dst = tmp_path / "TravelAI"
    shutil.copytree(trained_travelai, dst)
    return dst


@needs_data
def test_simulated_model_never_approved_for_production(trained_travelai: Path, tmp_path: Path) -> None:
    travelai = _copy(trained_travelai, tmp_path)
    before = (travelai / "03_models" / "registry.json").read_text()
    with pytest.raises(ApprovalError, match="simulated"):
        approve(travelai, "safety", SIM_VERSION)
    assert (travelai / "03_models" / "registry.json").read_text() == before


@needs_data
def test_staging_approval_leaves_production_registry(trained_travelai: Path, tmp_path: Path) -> None:
    travelai = _copy(trained_travelai, tmp_path)
    before = (travelai / "03_models" / "registry.json").read_text()
    reg = approve(travelai, "safety", SIM_VERSION, stage="staging")
    assert reg["safety"] == {"current": SIM_VERSION, "previous": "v0.1.0-osm-weights"}
    assert reg["crowd"] == {"current": "v0.1.0-rules", "previous": None}  # staging starts from production
    assert (travelai / "03_models" / "registry.json").read_text() == before
    staged = json.loads((travelai / "06_serving_bundle" / "registry_staging.json").read_text())
    assert staged["safety"]["current"] == SIM_VERSION
    assert (travelai / "06_serving_bundle" / "safety" / SIM_VERSION / "model.txt").exists()


@needs_data
def test_approval_needs_a_better_comparison(trained_travelai: Path, tmp_path: Path) -> None:
    travelai = _copy(trained_travelai, tmp_path)
    folder = travelai / "03_models" / "safety" / SIM_VERSION
    report = json.loads((folder / "comparison.json").read_text())
    (folder / "comparison.json").write_text(json.dumps({**report, "better": False}))
    with pytest.raises(ApprovalError, match="not better"):
        approve(travelai, "safety", SIM_VERSION, stage="staging")
    (folder / "comparison.json").write_text(json.dumps({**report, "trained_version": "safety-v9"}))
    with pytest.raises(ApprovalError, match=r"comparison.json is for"):
        approve(travelai, "safety", SIM_VERSION, stage="staging")
    (folder / "comparison.json").unlink()
    with pytest.raises(ApprovalError, match="no comparison"):
        approve(travelai, "safety", SIM_VERSION, stage="staging")
    approve(travelai, "safety", "v0.1.0-osm-weights", stage="staging")  # rules roll-back needs no comparison
