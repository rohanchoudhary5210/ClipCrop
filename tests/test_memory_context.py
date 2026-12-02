"""Scoped memory capture, correction, and explainable local retrieval."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

from creatoros.agency import build_brief
from creatoros.backups import create_backup, restore_backup
from creatoros.cli import main
from creatoros.context import switch_context
from creatoros.errors import ValidationError
from creatoros.memory import add_memory, get_compact_context, remember_user_feedback, search_memories
from creatoros.storage import StorageEngine

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def memory_workspace(tmp_path: Path) -> StorageEngine:
    root = tmp_path / "Workspace"
    root.mkdir()
    for name in ("agents", "skills", "workflows", "schemas"):
        shutil.copytree(WORKSPACE_ROOT / name, root / name)
    config = json.loads((WORKSPACE_ROOT / "config.json").read_text(encoding="utf-8"))
    config["system"].update(active_brand_id="", active_project_id="")
    storage = StorageEngine(root)
    storage.save_config(config)
    for brand in ("brand-one", "brand-two"):
        storage.create("brand", {
            "id": brand, "name": brand, "tagline": "", "target_audience": "Designers", "pillars": ["Design"],
            "voice": {"tone": ["clear"], "style_rules": [], "avoid_phrases": []}, "status": "active",
        })
    for account, brand in (("acc-main", "brand-one"), ("acc-alt", "brand-one"), ("acc-other", "brand-two")):
        storage.create("account", {"id": account, "brand_id": brand, "platform": "x", "handle": account, "status": "active"})
    for project, brand in (("proj-first", "brand-one"), ("proj-next", "brand-one"), ("proj-other", "brand-two")):
        storage.create("project", {"id": project, "brand_id": brand, "name": project, "goal": "", "status": "active"})
    switch_context(storage, brand_id="brand-one", project_id="proj-first")
    return storage


def test_confirmed_capture_is_scoped_and_distinguished_from_existing_notes(memory_workspace, capsys) -> None:
    storage = memory_workspace

    def run(*args: str, code: int = 0):
        assert main(["--root", str(storage.root), "--json", "memory", *args]) == code
        return json.loads(capsys.readouterr().out)

    original = run("add", "--kind", "feedback", "--summary", "Short captions worked", "--provenance", "editorial notes")
    arguments = (
        "remember", "--kind", "feedback", "--scope", "account", "--account", "acc-main", "--project", "proj-first",
        "--summary", "Use shorter captions for this launch", "--evidence", "Yes, keep these captions to two lines.",
        "--source-ref", "launch feedback", "--related-id", "cnt-brief",
    )
    saved = run(*arguments)
    assert run(*arguments)["id"] == saved["id"]
    assert saved["brand_id"] == "brand-one" and saved["project_id"] == "proj-first"
    assert saved["confirmation"]["source_ref"] == "launch feedback"
    assert "confirmation" not in original

    matching = run("context", "--account", "acc-main", "--project", "proj-first", "--goal", "captions",
                   "--related-id", "cnt-brief")
    assert matching[0]["id"] == saved["id"]
    assert matching[0]["retrieval"]["matched_related_ids"] == ["cnt-brief"]
    assert matching[0]["confirmation"]["evidence"] == "Yes, keep these captions to two lines."
    assert matching[1]["id"] == original["id"] and matching[1]["confirmation"] is None
    assert saved["id"] not in [item["id"] for item in run("list", "--account", "acc-main")]
    assert saved["id"] not in [item["id"] for item in run("search", "captions")]
    assert saved["id"] not in [item["id"] for item in run("list", "--account", "acc-alt", "--project", "proj-first")]
    assert run("archive", saved["id"], "--account", "acc-alt", code=1)["error"] == "ValidationError"
    assert run("archive", saved["id"], "--account", "acc-main")["archived"] is True
    assert storage.validate_all() == []


def test_ranked_brief_respects_scope_and_explains_matches(memory_workspace) -> None:
    storage = memory_workspace
    outside = [
        add_memory(storage, scope="brand", brand_id="brand-two", summary="Workshop captions from another brand"),
        add_memory(storage, scope="project", brand_id="brand-one", project_id="proj-next", summary="Workshop captions from another project"),
        add_memory(storage, scope="account", brand_id="brand-one", account_id="acc-alt", summary="Workshop captions from another account"),
    ]
    unrelated = add_memory(storage, scope="brand", brand_id="brand-one", summary="Shipping invoices", confidence=1.0)
    lexical = add_memory(storage, scope="account", brand_id="brand-one", account_id="acc-main",
                         summary="Workshop captions for the launch", tags=["captions"], confidence=0.5)
    linked = add_memory(storage, scope="project", brand_id="brand-one", project_id="proj-first",
                        summary="Bench layout approved", related_ids=["idea-123"], confidence=0.2)
    fallback = remember_user_feedback(storage, scope="global", summary="Prefer plain language",
                                      evidence="Keep it simple in every brand.")

    kwargs = {"brand_id": "brand-one", "project_id": "proj-first", "account_id": "acc-main",
              "goal": "Draft workshop captions", "related_ids": ["idea-123"]}
    brief = build_brief(storage, "drafting", **kwargs)
    assert brief["memory_goal"] == "Draft workshop captions"
    assert [item["id"] for item in brief["memories"]] == [linked["id"], lexical["id"], fallback["id"]]
    assert brief["memories"][0]["retrieval"]["matched_related_ids"] == ["idea-123"]
    assert brief["memories"][1]["retrieval"]["matched_terms"] == ["captions", "workshop"]
    assert brief["memories"][2]["retrieval"]["reason"] == "Confirmed preference for this scope"
    assert not {item["id"] for item in brief["memories"]} & {item["id"] for item in [unrelated, *outside]}
    assert brief == build_brief(StorageEngine(storage.root), "drafting", **kwargs)
    assert all(item["account_id"] is None for item in get_compact_context(storage, brand_id="brand-one"))
    with pytest.raises(ValidationError, match="must belong"):
        get_compact_context(storage, brand_id="brand-one", project_id="proj-other", account_id="acc-main")


def test_correction_archives_only_matching_scope_and_can_be_retried(memory_workspace) -> None:
    storage = memory_workspace
    original = remember_user_feedback(
        storage, scope="account", brand_id="brand-one", account_id="acc-main", summary="Use three caption lines",
        evidence="Three lines works.",
    )
    replacement = {
        "scope": "account", "brand_id": "brand-one", "account_id": "acc-main", "summary": "Use two caption lines",
        "evidence": "Change it to two lines.", "replaces_id": original["id"],
    }
    with pytest.raises(ValidationError, match="scope and kind"):
        remember_user_feedback(storage, **{**replacement, "account_id": "acc-alt"})

    with patch.object(storage, "archive", side_effect=OSError("simulated failure")):
        with pytest.raises(OSError, match="simulated failure"):
            remember_user_feedback(storage, **replacement)
    assert storage.list("memory") == [original]

    updated = remember_user_feedback(storage, **replacement)
    assert remember_user_feedback(storage, **replacement)["id"] == updated["id"]
    assert storage.read("memory", original["id"])["archived"]
    assert [item["id"] for item in search_memories(storage, account_id="acc-main")] == [updated["id"]]
    assert storage.validate_all() == []


def test_confirmed_memory_and_retrieval_survive_workspace_restore(memory_workspace, tmp_path: Path) -> None:
    storage = memory_workspace
    saved = remember_user_feedback(storage, scope="account", brand_id="brand-one", account_id="acc-main",
                                  summary="Use short café examples", evidence="I confirmed the café examples.")
    context = {"brand_id": "brand-one", "account_id": "acc-main", "query": "CAFÉ examples"}
    baseline = get_compact_context(storage, **context)
    assert [row["id"] for row in baseline] == [saved["id"]]
    restore = tmp_path / "Restored"
    backup = create_backup(storage.root, scope="workspace")
    restore_backup(storage.root / backup["path"], restore)
    restored = StorageEngine(restore)
    assert restored.validate_all() == []
    assert get_compact_context(restored, **context) == baseline
