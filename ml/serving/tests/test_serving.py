"""ML serving app: order preserved, fallback to rules on error/timeout/bad output, validation, latency,
registry-driven loading, and the registry/bundle tooling."""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.stubs import RULES_VERSIONS, STUBS
from ml.scripts.approve_model import ApprovalError, approve, dump_registry
from ml.serving.main import create_app
from ml.serving.models import MODEL_NAMES, REQUIRED_FILES
from ml.serving.settings import TRAVELAI, ServingSettings
from tests.contract.test_stubs import random_items

ROOT = Path(__file__).resolve().parents[3]
CONTRACTS = ROOT / "contracts" / "models"
REGISTRY_MODELS = ("crowd", "delay", "eta", "safety", "lastmile")


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(ServingSettings()))


@dataclass
class FakePredictor:
    model: str
    model_version: str
    kind: str = "lightgbm"
    behaviour: str = "raise"

    def predict(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if self.behaviour == "raise":
            raise RuntimeError("forced failure")
        if self.behaviour == "slow":
            time.sleep(0.5)
        if self.behaviour == "short":
            return STUBS[self.model](items)[:-1]
        if self.behaviour == "bad":
            return [{**o, "crowd_level": "Very High"} for o in STUBS[self.model](items)]
        return [{**o, "model_version": self.model_version} for o in STUBS[self.model](items)]


def use_fake(client: TestClient, model: str, behaviour: str) -> None:
    slot = client.app.state.service.registry.slots[model]  # type: ignore[attr-defined]
    slot.primary = FakePredictor(model, f"{model}-v0.2.0-lgbm", behaviour=behaviour)


# ---------------------------------------------------------------- endpoints
def test_health_and_registry(client: TestClient) -> None:
    health = client.get("/health").json()
    assert health["status"] == "ok"
    assert health["models"] == RULES_VERSIONS
    reg = client.get("/registry").json()["models"]
    for model in REGISTRY_MODELS:
        assert reg[model]["current"] == RULES_VERSIONS[model].removeprefix(f"{model}-")
        assert reg[model]["load_error"] is None and reg[model]["kind"] == "rules"
    assert reg["fare"]["current"] is None and reg["fare"]["serving"] == "fare-v1-rto"


@pytest.mark.parametrize("model", MODEL_NAMES)
def test_predict_matches_stub_in_order(client: TestClient, model: str) -> None:
    items = random_items(model, 20, seed=7)
    r = client.post(f"/predict/{model}", json={"items": items})
    assert r.status_code == 200, r.text
    assert r.json()["items"] == STUBS[model](items)
    assert r.headers["X-Model-Fallback"] == "false"
    reversed_out = client.post(f"/predict/{model}", json={"items": items[::-1]}).json()["items"]
    assert reversed_out == r.json()["items"][::-1]


def test_empty_batch(client: TestClient) -> None:
    r = client.post("/predict/crowd", json={"items": []})
    assert r.status_code == 200 and r.json() == {"items": []}


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"items": [{"city": "pune"}]}, 422, "validation_error"),
        ({"rows": []}, 422, "validation_error"),
        ({"items": [{**random_items("crowd", 1)[0], "route_id": "125"}]}, 422, "validation_error"),
    ],
)
def test_input_validated_against_contract(client: TestClient, body: Any, status: int, code: str) -> None:
    r = client.post("/predict/crowd", json=body)
    assert r.status_code == status and r.json()["error"]["code"] == code


def test_unknown_model_and_bad_json(client: TestClient) -> None:
    assert client.post("/predict/weather", json={"items": []}).status_code == 404
    r = client.post("/predict/crowd", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 400


# ---------------------------------------------------------------- fallback (Doc 1 §4 rule 4)
@pytest.mark.parametrize("behaviour", ["raise", "slow", "short", "bad"])
def test_fallback_to_rules(client: TestClient, behaviour: str) -> None:
    use_fake(client, "crowd", behaviour)
    items = random_items("crowd", 10, seed=3)
    r = client.post("/predict/crowd", json={"items": items})
    assert r.status_code == 200
    out = r.json()["items"]
    assert out == STUBS["crowd"](items)  # same order, rules answers
    assert {o["model_version"] for o in out} == {"crowd-v0.1.0-rules"}
    assert r.headers["X-Model-Fallback"] == "true"
    assert client.get("/registry").json()["models"]["crowd"]["fallbacks_since_start"] == 1


def test_working_trained_model_is_used(client: TestClient) -> None:
    use_fake(client, "delay", "ok")
    r = client.post("/predict/delay", json={"items": random_items("delay", 5)})
    assert {o["model_version"] for o in r.json()["items"]} == {"delay-v0.2.0-lgbm"}
    assert r.headers["X-Model-Fallback"] == "false"


# ---------------------------------------------------------------- latency (Doc 1 §4 rule 5)
@pytest.mark.parametrize("model", MODEL_NAMES)
def test_latency_30_items(client: TestClient, model: str) -> None:
    body = {"items": random_items(model, 30)}
    client.post(f"/predict/{model}", json=body)  # warm up
    best = float("inf")
    for _ in range(5):
        start = time.perf_counter()
        assert client.post(f"/predict/{model}", json=body).status_code == 200
        best = min(best, (time.perf_counter() - start) * 1000)
    assert best < 200, f"{model}: {best:.1f} ms"


# ---------------------------------------------------------------- registry-driven loading
def make_travelai(tmp_path: Path) -> Path:
    dst = tmp_path / "TravelAI"
    shutil.copytree(TRAVELAI / "03_models", dst / "03_models")
    shutil.copytree(TRAVELAI / "06_serving_bundle", dst / "06_serving_bundle")
    return dst


def settings_for(travelai: Path) -> ServingSettings:
    return ServingSettings(
        registry_path=travelai / "03_models" / "registry.json",
        bundle_dir=travelai / "06_serving_bundle",
        models_dir=travelai / "03_models",
        contracts_dir=CONTRACTS,
    )


def add_trained_version(travelai: Path, model: str, version: str, with_model_file: bool = True) -> Path:
    folder = travelai / "03_models" / model / version
    rules_version = RULES_VERSIONS[model].removeprefix(f"{model}-")
    shutil.copytree(travelai / "03_models" / model / rules_version, folder)
    meta = json.loads((folder / "metadata.json").read_text())
    meta.update(version=version, model_version=f"{model}-{version}", kind="lightgbm", algorithm="LightGBM")
    (folder / "metadata.json").write_text(json.dumps(meta))
    if with_model_file:
        (folder / "model.txt").write_text("tree\n")
    # compare.py's verdict, which approve_model.py requires for a trained kind
    (folder / "comparison.json").write_text(
        json.dumps(
            {"trained_version": f"{model}-{version}", "stub_version": RULES_VERSIONS[model], "better": True}
        )
    )
    return folder


def test_unloadable_registry_version_serves_rules(tmp_path: Path) -> None:
    travelai = make_travelai(tmp_path)
    add_trained_version(travelai, "crowd", "v0.2.0-lgbm")
    approve(travelai, "crowd", "v0.2.0-lgbm")
    c = TestClient(create_app(settings_for(travelai)))
    status = c.get("/registry").json()["models"]["crowd"]
    assert status["current"] == "v0.2.0-lgbm" and status["previous"] == "v0.1.0-rules"
    # "tree\n" is not a LightGBM model (or lightgbm is missing): the rules version keeps serving
    assert status["serving"] == "crowd-v0.1.0-rules" and status["load_error"].startswith("crowd/v0.2.0-lgbm")
    out = c.post("/predict/crowd", json={"items": random_items("crowd", 3)}).json()["items"]
    assert {o["model_version"] for o in out} == {"crowd-v0.1.0-rules"}


def test_missing_registry_or_folder_serves_rules(tmp_path: Path) -> None:
    c = TestClient(create_app(ServingSettings(registry_path=tmp_path / "none.json", contracts_dir=CONTRACTS)))
    assert c.get("/health").json()["models"] == RULES_VERSIONS
    travelai = make_travelai(tmp_path)
    reg = json.loads((travelai / "03_models" / "registry.json").read_text())
    reg["eta"]["current"] = "v9.9.9-ghost"
    (travelai / "03_models" / "registry.json").write_text(json.dumps(reg))
    status = TestClient(create_app(settings_for(travelai))).get("/registry").json()["models"]["eta"]
    assert status["serving"] == "eta-v0.1.0-passthrough" and "missing" in status["load_error"]


# ---------------------------------------------------------------- registry files and approve_model.py
def test_registry_matches_doc_and_stubs() -> None:
    reg = json.loads((TRAVELAI / "03_models" / "registry.json").read_text())
    assert reg == {
        "crowd": {"current": "v0.1.0-rules", "previous": None},
        "delay": {"current": "v0.1.0-buffer", "previous": None},
        "eta": {"current": "v0.1.0-passthrough", "previous": None},
        "safety": {"current": "v0.1.0-osm-weights", "previous": None},
        "lastmile": {"current": "v0.1.0-rules", "previous": None},
    }
    assert (TRAVELAI / "03_models" / "registry.json").read_text() == dump_registry(reg)
    assert (TRAVELAI / "06_serving_bundle" / "registry.json").read_text() == dump_registry(reg)


@pytest.mark.parametrize("model", REGISTRY_MODELS)
def test_rules_folders_complete_and_in_sync(model: str) -> None:
    version = RULES_VERSIONS[model].removeprefix(f"{model}-")
    for base in ("03_models", "06_serving_bundle"):
        folder = TRAVELAI / base / model / version
        assert all((folder / f).exists() for f in REQUIRED_FILES), folder
        meta = json.loads((folder / "metadata.json").read_text())
        assert meta["model_version"] == RULES_VERSIONS[model] and meta["kind"] == "rules"
        assert json.loads((folder / "metrics.json").read_text()) == {}
        for direction in ("input", "output"):
            copy = json.loads((folder / f"{direction}_schema.json").read_text())
            contract = json.loads((CONTRACTS / f"{model}.{direction}.json").read_text())
            assert copy == contract, f"{folder}: rerun ml/scripts/build_rules_folders.py and approve_model.py"


def test_approve_moves_current_to_previous_and_copies(tmp_path: Path) -> None:
    travelai = make_travelai(tmp_path)
    add_trained_version(travelai, "delay", "v0.2.0-lgbm")
    reg = approve(travelai, "delay", "v0.2.0-lgbm")
    assert reg["delay"] == {"current": "v0.2.0-lgbm", "previous": "v0.1.0-buffer"}
    assert (travelai / "06_serving_bundle" / "delay" / "v0.2.0-lgbm" / "model.txt").exists()
    bundle_reg = json.loads((travelai / "06_serving_bundle" / "registry.json").read_text())
    assert bundle_reg["delay"]["current"] == "v0.2.0-lgbm"
    assert approve(travelai, "delay", "v0.2.0-lgbm")["delay"]["previous"] == "v0.1.0-buffer"  # idempotent
    approve(travelai, "delay", "v0.1.0-buffer")  # roll back
    assert json.loads((travelai / "03_models" / "registry.json").read_text())["delay"] == {
        "current": "v0.1.0-buffer",
        "previous": "v0.2.0-lgbm",
    }


def test_approve_rejects_incomplete_folders(tmp_path: Path) -> None:
    travelai = make_travelai(tmp_path)
    with pytest.raises(ApprovalError, match="does not exist"):
        approve(travelai, "crowd", "v0.3.0")
    add_trained_version(travelai, "crowd", "v0.2.0-lgbm", with_model_file=False)
    with pytest.raises(ApprovalError, match="no model file"):
        approve(travelai, "crowd", "v0.2.0-lgbm")
    folder = add_trained_version(travelai, "eta", "v0.2.0-lgbm")
    (folder / "feature_list.json").unlink()
    with pytest.raises(ApprovalError, match=r"feature_list\.json"):
        approve(travelai, "eta", "v0.2.0-lgbm")
    with pytest.raises(ApprovalError, match="unknown model"):
        approve(travelai, "weather", "v1")
    before = (travelai / "03_models" / "registry.json").read_text()
    approve(travelai, "crowd", "v0.1.0-rules", dry_run=True)
    assert (travelai / "03_models" / "registry.json").read_text() == before
