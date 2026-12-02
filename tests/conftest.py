"""Shared fixtures for Reel Studio tests."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from creatoros.context import switch_context
from creatoros.storage import StorageEngine

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent


def build_reel_workspace(root: Path) -> StorageEngine:
    """A two-brand workspace at `root` with an Instagram account and project per brand."""
    root.mkdir(parents=True)
    for name in ("agents", "skills", "workflows", "schemas"):
        shutil.copytree(WORKSPACE_ROOT / name, root / name)
    (root / "assets").mkdir()
    config = json.loads((WORKSPACE_ROOT / "config.example.json").read_text(encoding="utf-8"))
    config["system"].update(active_brand_id="", active_project_id="")
    storage = StorageEngine(root)
    storage.save_config(config)
    for brand in ("brand-fixture", "brand-other"):
        storage.create("brand", {
            "id": brand, "name": brand, "tagline": "", "target_audience": "Creators", "pillars": ["Tips"],
            "voice": {"tone": ["plain"], "style_rules": [], "avoid_phrases": []}, "status": "active",
        })
        account = f"acc-{brand}"
        storage.create("account", {
            "id": account, "brand_id": brand, "platform": "instagram", "handle": account, "status": "active",
            "constraints": {"max_chars": 2200, "hashtag_limit": 10},
        })
        storage.create("project", {"id": f"proj-{brand}", "brand_id": brand, "name": "Reels", "goal": "", "status": "active"})
    switch_context(storage, brand_id="brand-fixture", project_id="proj-brand-fixture")
    return storage


@pytest.fixture
def reel_workspace(tmp_path: Path) -> StorageEngine:
    return build_reel_workspace(tmp_path / "Reel Work")
