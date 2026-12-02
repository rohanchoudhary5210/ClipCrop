"""Structured Phase 5 workflow in isolated local workspaces."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

from creatoros.backups import create_backup, restore_backup
from creatoros.cli import main
from creatoros.context import switch_context
from creatoros.storage import StorageEngine

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def production_workspace(tmp_path: Path) -> StorageEngine:
    root = tmp_path / "Production"
    root.mkdir()
    for name in ("agents", "skills", "workflows", "schemas"):
        shutil.copytree(WORKSPACE_ROOT / name, root / name)
    (root / "assets").mkdir()
    config = json.loads((WORKSPACE_ROOT / "config.json").read_text(encoding="utf-8"))
    config["system"].update(active_brand_id="", active_project_id="")
    storage = StorageEngine(root)
    storage.save_config(config)
    for brand in ("brand-fixture", "brand-other"):
        storage.create("brand", {
            "id": brand, "name": brand, "tagline": "", "target_audience": "Furniture makers", "pillars": ["Design"],
            "voice": {"tone": ["plain"], "style_rules": [], "avoid_phrases": []}, "status": "active",
        })
    for account, brand, platform in (
        ("acc-fixture", "brand-fixture", "instagram"), ("acc-alt", "brand-fixture", "x"),
        ("acc-other", "brand-other", "instagram"),
    ):
        storage.create("account", {
            "id": account, "brand_id": brand, "platform": platform, "handle": account, "status": "active",
            "constraints": {"max_chars": 90, "hashtag_limit": 1},
        })
    for project, brand in (("proj-fixture", "brand-fixture"), ("proj-sibling", "brand-fixture"), ("proj-other", "brand-other")):
        storage.create("project", {"id": project, "brand_id": brand, "name": project, "goal": "", "status": "active"})
    switch_context(storage, brand_id="brand-fixture", project_id="proj-fixture")
    (root / "assets/evidence.md").write_text("Fixture only. The test workshop uses a half-lap joint.\n", encoding="utf-8")
    return storage


def _run(storage: StorageEngine, capsys, *args: str, code: int = 0):
    assert main(["--root", str(storage.root), "--json", *args]) == code
    return json.loads(capsys.readouterr().out)


def _approve(storage: StorageEngine, capsys, content_id: str, *, enroll: bool = True) -> dict:
    key = storage.root.parent / "fixture-owner.pem"
    with patch("creatoros.approval._require_terminal"), patch("creatoros.approval._confirm"), patch(
        "creatoros.approval._password", return_value=b"test owner passphrase",
    ):
        if enroll:
            _run(storage, capsys, "approval", "enroll-owner", "--key", str(key))
        return _run(storage, capsys, "content", "approve", content_id, "--by", "Fixture owner", "--key", str(key))


def _idea(storage: StorageEngine, capsys) -> dict:
    return _run(storage, capsys, "idea", "create", "--brand", "brand-fixture", "--project", "proj-fixture",
                "--title", "Show a half-lap joint", "--pillar", "Design", "--platforms", "instagram")


def test_cli_archives_only_the_selected_brands_account(production_workspace, capsys) -> None:
    storage = production_workspace
    archive = ("account", "archive", "acc-fixture")
    assert _run(storage, capsys, *archive, "--brand", "brand-other", code=1)["error"] == "ValidationError"
    archived = _run(storage, capsys, *archive, "--brand", "brand-fixture", "--expected-revision", "1")
    assert archived["status"] == "archived"
    assert {item["id"] for item in _run(storage, capsys, "account", "list")} == {"acc-alt", "acc-other"}
    assert _run(storage, capsys, "account", "list", "--brand", "brand-fixture", "--status", "archived") == [archived]
    error = _run(storage, capsys, "content", "create", "--brand", "brand-fixture", "--account", "acc-fixture",
                 "--title", "Use an archived destination", "--platform", "instagram", code=1)
    assert error["error"] == "LifecycleError"
    assert storage.list("content") == []


def test_evidence_to_manual_performance_round_trip(production_workspace, capsys, tmp_path: Path) -> None:
    storage = production_workspace
    root = storage.root

    def run(*args: str, code: int = 0):
        return _run(storage, capsys, *args, code=code)

    finding = run("research", "record", "--topic", "Joinery", "--summary", "The example uses a half-lap joint.",
                  "--evidence", "assets/evidence.md", "The test workshop uses a half-lap joint.")
    idea = _idea(storage, capsys)
    selection = ("idea", "select", idea["id"], "--note", "The owner selected this example.", "--research", finding["id"])
    assert run(*selection, code=1)["error"] == "LifecycleError"
    reviewed = run("research", "review", finding["id"], "--outcome", "reviewed", "--note", "Reviewed the fixture source.")
    assert reviewed["evidence"][0]["source"] == "assets/evidence.md"
    selected = run(*selection)
    assert selected["status"] == "selected" and selected["research_ids"] == [finding["id"]]
    research_task = run("agency", "queue", "research", "--title", "Complete evidence review", "--deliverable", finding["id"])
    assert run("task", "complete", research_task["id"])["status"] == "completed"

    script = "Start with the two pieces. Show where they overlap. " * 6
    (root / "assets/script.txt").write_text(script, encoding="utf-8")
    (root / "assets/caption.txt").write_text("See how the pieces fit. #joinery", encoding="utf-8")
    destination = ("--account", "acc-fixture", "--project", "proj-fixture")
    content = run("idea", "draft", idea["id"], *destination, "--format", "short_video_script",
                  "--body-file", "assets/script.txt", "--caption-file", "assets/caption.txt", "--cta", "Save the example.")
    content_id = content["id"]
    assert content["body"] == script.strip() and content["caption"].endswith("#joinery")
    assert content["platform"] == "instagram" and content["idea_id"] == idea["id"]
    assert storage.read("idea", idea["id"])["promoted_content_id"] == content_id
    assert not content["approval"]["approved"]
    assert run("idea", "draft", idea["id"], *destination, "--body", "Try a duplicate.", code=1)["error"] == "LifecycleError"

    at = "2027-01-05T12:30:00+05:30"
    slot = run("calendar", "plan", content_id, "--at", at)
    assert slot["status"] == "tentative"
    assert run("calendar", "plan", content_id, "--at", at)["id"] == slot["id"]
    assert run("calendar", "confirm", slot["id"], code=1)["error"] == "ApprovalRequiredError"
    run("content", "transition", content_id, "review")
    approved = _approve(storage, capsys, content_id)
    assert run("calendar", "confirm", slot["id"], "--expected-revision", "0", code=1)["error"] == "ConcurrencyError"
    assert storage.read("content", content_id)["status"] == "approved"
    assert storage.read("calendar_event", slot["id"])["status"] == "tentative"
    confirmed = run("calendar", "confirm", slot["id"])
    assert confirmed["approval_grant_id"] == approved["approval"]["grant_id"]
    scheduled = storage.read("content", content_id)
    assert scheduled["status"] == "scheduled" and scheduled["scheduled_for"] == at
    assert scheduled["approval"] == approved["approval"]
    in_range = run("calendar", "list", "--since", "2027-01-05T07:00:00Z", "--until", "2027-01-06T00:00:00Z")
    assert [item["effective_status"] for item in in_range] == ["confirmed"]
    assert run("calendar", "list", "--until", "2027-01-05T07:00:00Z") == []

    publication = ("publication", "record", content_id, "--url", "https://example.test/manual/1",
                   "--owner-report", "Fixture owner says this item was posted manually.",
                   "--published-at", "2027-01-05T12:36:00+05:30", "--reported-revision", "1")
    report = run(*publication)
    assert run(*publication)["id"] == report["id"]
    assert storage.read("content", content_id) == scheduled
    assert run("content", "transition", content_id, "published", code=1)["error"] == "LifecycleError"

    (root / "assets/metrics.csv").write_text("metric,value\nimpressions,17\nlikes,0\n", encoding="utf-8")
    result = run(
        "analytics", "record", report["id"], "--source", "assets/metrics.csv",
        "--window-start", "2027-01-05T07:06:00Z", "--window-end", "2027-01-06T07:06:00Z",
        "--captured-at", "2027-01-06T08:00:00Z", "--metric", "impressions=17", "--metric", "likes=0",
    )
    assert result["metrics"] == {"impressions": 17, "likes": 0}
    assert result["publication_report_id"] == report["id"]
    assert storage.validate_all() == []
    assert storage.list("agent_activity") == []
    archive = create_backup(root, scope="workspace")
    target = tmp_path / "Restored"
    restore_backup(root / archive["path"], target)
    restored = StorageEngine(target)
    assert restored.validate_all() == []
    assert _run(restored, capsys, "calendar", "list") == run("calendar", "list")
    assert restored.read("analytics", result["id"]) == result


def test_sources_and_scope_are_checked_before_persisting(production_workspace, capsys) -> None:
    storage = production_workspace

    def run(*args: str, code: int = 0):
        return _run(storage, capsys, *args, code=code)

    for invalid in ("assets/missing.md", "../outside.txt", "https://user:password@example.test/post"):
        run("research", "record", "--topic", "Fixture", "--summary", "Fixture summary", "--evidence", invalid, "Source claim", code=1)
    assert storage.list("research") == []
    other = run("research", "record", "--project", "proj-sibling", "--topic", "Fixture", "--summary", "Other project",
                "--evidence", "assets/evidence.md", "Source claim")
    run("research", "review", other["id"], "--project", "proj-sibling", "--outcome", "reviewed", "--note", "Confirmed fixture.")
    assert run("research", "list") == []
    assert run("research", "list", "--project", "proj-sibling", "--account", "acc-other", code=1)["error"] == "ValidationError"
    idea = _idea(storage, capsys)
    assert run("idea", "select", idea["id"], "--research", other["id"], "--note", "Wrong project", code=1)["error"] == "ValidationError"
    assert storage.read("idea", idea["id"])["status"] == "captured"

    legacy = storage.create("research", {
        "brand_id": "brand-fixture", "project_id": "proj-fixture", "topic": "Older notes",
        "summary": "Historically captured", "sources": ["https://example.test/legacy"],
    })
    assert run("research", "review", legacy["id"], "--outcome", "reviewed", "--note", "Evidence absent", code=1)["error"] == "ValidationError"
    reviewed = run("research", "review", legacy["id"], "--outcome", "reviewed", "--note", "Read source again",
                   "--evidence", "assets/evidence.md", "Actual fixture claim")
    assert reviewed["status"] == "reviewed"
    assert storage.validate_all() == []


def test_copy_limits_and_calendar_invalidation(production_workspace, capsys) -> None:
    storage = production_workspace

    def run(*args: str, code: int = 0):
        return _run(storage, capsys, *args, code=code)

    idea = _idea(storage, capsys)
    run("idea", "select", idea["id"], "--note", "Test selection.")
    assert run("idea", "draft", idea["id"], "--account", "acc-alt", "--project", "proj-fixture",
               "--body", "Wrong platform.", code=1)["error"] == "ValidationError"
    assert run("idea", "draft", idea["id"], "--account", "acc-fixture", "--project", "proj-fixture",
               "--body", "a" * 91, code=1)["error"] == "ValidationError"
    assert run("idea", "draft", idea["id"], "--account", "acc-fixture", "--project", "proj-fixture",
               "--body", "#one #two", code=1)["error"] == "ValidationError"
    assert storage.list("content") == [] and storage.read("idea", idea["id"])["status"] == "selected"
    content = run("idea", "draft", idea["id"], "--account", "acc-fixture", "--project", "proj-fixture", "--body", "Useful draft.")
    content_id = content["id"]
    assert run("content", "update", content_id, "--caption", "#" + "c" * 92, code=1)["error"] == "ValidationError"
    run("content", "transition", content_id, "review")
    _approve(storage, capsys, content_id)
    first = run("calendar", "plan", content_id, "--at", "2027-01-01T10:00:00Z")
    run("calendar", "confirm", first["id"])
    second = run("calendar", "plan", content_id, "--at", "2027-01-02T10:00:00Z")
    run("calendar", "confirm", second["id"])
    assert storage.read("calendar_event", first["id"])["status"] == "cancelled"
    assert storage.read("content", content_id)["scheduled_for"] == second["scheduled_at"]
    run("calendar", "cancel", second["id"], "--note", "Slot withdrawn.")
    assert storage.read("content", content_id)["status"] == "ready"
    assert storage.read("content", content_id)["scheduled_for"] is None

    third = run("calendar", "plan", content_id, "--at", "2027-01-03T10:00:00Z")
    run("calendar", "confirm", third["id"])
    run("content", "update", content_id, "--body", "Changed for fresh review.")
    assert storage.read("content", content_id)["status"] == "review"
    assert next(row for row in run("calendar", "list") if row["id"] == third["id"])["effective_status"] == "needs_review"
    assert run("calendar", "confirm", third["id"], code=1)["error"] == "ApprovalRequiredError"
    run("content", "transition", content_id, "archived")
    assert run("calendar", "cancel", third["id"], "--note", "Archived content.")["status"] == "cancelled"
    assert storage.read("content", content_id)["status"] == "archived"
    assert storage.validate_all() == []


def test_performance_requires_real_fields_without_state_promotion(production_workspace, capsys) -> None:
    storage = production_workspace

    def run(*args: str, code: int = 0):
        return _run(storage, capsys, *args, code=code)

    content = run("content", "create", "--brand", "brand-fixture", "--project", "proj-fixture", "--account", "acc-fixture",
                  "--title", "Historical fixture", "--platform", "instagram", "--body", "Fixture copy.")
    report = run("publication", "record", content["id"], "--post-id", "external-fixture", "--owner-report", "Historical owner fixture.")
    assert report["published_at"] is None and report["reported_revision"] is None
    assert storage.read("content", content["id"]) == content
    args = ("analytics", "record", report["id"], "--source", "assets/evidence.md",
            "--window-start", "2027-01-01T00:00:00Z", "--window-end", "2027-01-02T00:00:00Z")
    for metrics in (("--metric", "likes=-1"), ("--metric", "likes=1", "--metric", "likes=2")):
        assert run(*args, "--captured-at", "2027-01-02T00:00:00Z", *metrics, code=1)["error"] == "ValidationError"
    assert run(*args, "--captured-at", "2027-01-01T01:00:00Z", "--metric", "likes=0", code=1)["error"] == "ValidationError"
    assert run(*args, "--captured-at", "2027-01-02T00:00:00Z", "--metric", "likes=0", "--account", "acc-alt",
               "--project", "proj-fixture", code=1)["error"] == "ValidationError"
    assert storage.list("analytics") == []
