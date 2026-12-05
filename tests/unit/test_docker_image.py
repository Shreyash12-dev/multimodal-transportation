"""The API image holds every committed file under ml/ that the running app reads."""

from __future__ import annotations

from pathlib import Path

from app.agents.conversation.geocode import MANUAL_DIR, ROOT
from app.utils.cities import CITIES


def test_api_image_holds_the_offline_gazetteer() -> None:
    folder = MANUAL_DIR.relative_to(ROOT).as_posix()
    dockerfile = (ROOT / "deploy" / "Dockerfile").read_text(encoding="utf-8")
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()

    assert f"COPY {folder} ./{folder}" in dockerfile
    # ml/ is left out of the build context, so the folder has to be let back in
    assert "ml" in ignore and f"!{folder}" in ignore
    for city in CITIES:
        assert (Path(MANUAL_DIR) / f"{city}.csv").is_file()
