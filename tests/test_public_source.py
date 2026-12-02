"""Verify the public ZIP and fresh-workspace bootstrapping together."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

from creatoros.cli import main
from creatoros.storage import StorageEngine
from scripts.export_source import export_source


def test_public_source_zip_creates_clean_workspace(tmp_path: Path, monkeypatch) -> None:
    source = Path(__file__).resolve().parent.parent
    output = tmp_path / "source.zip"
    exported = export_source(source, output)
    checkout = tmp_path / "public checkout"
    with ZipFile(output) as archive:
        members = set(archive.namelist())
        assert archive.testzip() is None
        assert len(members) == exported
        assert {"LICENSE", "SETUP.md", "config.example.json", "site/index.html", "site/privacy.html", "site/terms.html"} <= members
        assert "demo/data/brands/brand-default.json" in members
        assert "docs/TASKS.md" not in members
        assert not any(name.split("/")[0] in {"config.json", "data", "assets", "logs", "backups", "effects"} for name in members)
        assert not any(name.endswith((".pem", ".key", ".secret.json")) for name in members)
        archive.extractall(checkout)

    monkeypatch.chdir(checkout)
    assert main(["workspace", "init", "--json"]) == 0
    assert main(["--root", str(checkout), "doctor", "--json"]) == 0
    storage = StorageEngine(checkout)
    config = storage.load_config()
    assert config["system"]["name"] == "ClipCrop"
    assert config["system"]["active_brand_id"] == ""
    assert storage.validate_all() == []
    assert storage.list("brand") == []
    assert not (checkout / "data" / "approval-owner.pem").exists()
