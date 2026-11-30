from __future__ import annotations

import csv
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
DEMO_GTFS = FIXTURES / "demo_gtfs"
MINI_GTFS = FIXTURES / "mini_gtfs"


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def demo_fare_rows() -> list[dict[str, str]]:
    """Fixture-only demo fare table (keeps the acceptance-demo numbers fixed: bus 18.6 km = Rs 35)."""
    with (DEMO_GTFS / "fare_rules.csv").open(encoding="utf-8", newline="") as fh:
        return [r for r in csv.DictReader(fh) if not r["city"].startswith("#")]


@pytest.fixture
def demo_fares() -> Iterator[None]:
    """Fare stub uses the demo fare table for the test, then goes back to processed/fare_rules.csv."""
    from app.stubs import fare_stub

    fare_stub.set_fare_rules(demo_fare_rows())
    yield
    fare_stub.reset_fare_rules()


@pytest.fixture(scope="session")
def trained_travelai(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A temp TravelAI tree with small LightGBM versions of all six models (simulated, compared to the stubs).
    Skips where the ML runtime or the Pune data are missing (CI has no data)."""
    for module in ("lightgbm", "pandas", "pyarrow", "scipy"):
        pytest.importorskip(module)
    from ml.training import lookups
    from tests.ml_support import build_trained_travelai

    if lookups.timetable().empty or lookups.safety_grid().empty:
        pytest.skip("Pune GTFS / OSM grid not on disk (run the Phase 4 data scripts)")

    return build_trained_travelai(tmp_path_factory.mktemp("ml"))


@pytest.fixture
def client() -> Iterator[TestClient]:
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c


@pytest.fixture(autouse=True)
def _one_test_address(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every API test calls from the same address, and the counters live in the real Redis for 15 minutes:
    the per-address login limits are lifted here (tests/integration/test_security_api.py sets its own)."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "OTP_REQUEST_IP_LIMIT_15_MIN", 1_000_000)
    monkeypatch.setattr(get_settings(), "AUTH_IP_LIMIT_15_MIN", 1_000_000)


@pytest.fixture(autouse=True)
def _no_live_llm(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Tests never call a real LLM, whatever .env says (LANG_EVAL_LIVE=1 opts the language eval in)."""
    import os

    from app.clients import llm_client
    from app.core.config import get_settings

    if os.environ.get("LANG_EVAL_LIVE") != "1":
        monkeypatch.setattr(get_settings(), "LLM_PROVIDER", "none")
    monkeypatch.setattr(llm_client, "_client", None)
    yield
