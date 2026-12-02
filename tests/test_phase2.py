"""Comprehensive Phase 2 pytest suite for CreatorOS."""

from __future__ import annotations

import json
import io
import os
import shutil
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest

from creatoros.backups import create_backup, preview_restore, restore_backup, verify_backup
from creatoros.approval import content_hash, has_current_approval, initialize_owner
from creatoros.cli import main as cli_main
from creatoros.context import switch_context
from creatoros.errors import (
    ApprovalRequiredError,
    BackupError,
    ConcurrencyError,
    DuplicateRecordError,
    LifecycleError,
    PathSecurityError,
    SessionCompletionError,
    TransactionRecoveryRequired,
    ValidationError,
)
from creatoros.lifecycle import approve_content_human, create_content, revoke_content_human, transition_content, update_content
from creatoros.memory import add_memory, get_compact_context, search_memories
from creatoros.migrations import migrate_workspace
from creatoros.sessions import end_session, save_handover, start_session
from creatoros.storage import StorageEngine, atomic_write_bytes, atomic_write_json, safe_resolve
from creatoros.tasks import complete_task, create_task, update_task
from creatoros.transactions import list_transactions, recover_transactions

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
TEST_PASSPHRASE = b"test-only passphrase"


@pytest.fixture
def ws(tmp_path: Path, monkeypatch) -> Path:
    """Create an isolated temporary CreatorOS workspace with demo data loaded."""
    root = tmp_path / "CreatorOS"
    ignore_runtime = shutil.ignore_patterns(".venv", "backups", "logs", "__pycache__", ".pytest_cache", "node_modules", "dist")

    def ignore(directory: str, names: list[str]) -> set[str]:
        ignored = set(ignore_runtime(directory, names))
        if Path(directory) == WORKSPACE_ROOT:
            ignored.update({"data", "assets", "effects"})
        return ignored

    shutil.copytree(
        WORKSPACE_ROOT, root, ignore=ignore,
    )
    (root / "assets").mkdir()
    storage = StorageEngine(root)
    config = storage.load_config()
    config["system"].update(active_brand_id="", active_project_id="")
    config["governance"].update(auto_backup_on_session_end=True, max_backup_snapshots=20)
    storage.save_config(config)
    with monkeypatch.context() as isolated:
        isolated.chdir(root)
        assert cli_main(["--root", str(root), "demo", "load"]) == 0
    return root


@pytest.fixture
def owner_key(ws: Path) -> Path:
    path = ws.parent / "owner.pem"
    with patch("creatoros.approval._require_terminal"), patch("creatoros.approval._confirm"), patch(
        "creatoros.approval._password", return_value=TEST_PASSPHRASE,
    ):
        initialize_owner(StorageEngine(ws), path)
    return path


def _approve(storage: StorageEngine, content_id: str, key: Path, *, after_prompt=None) -> dict:
    with patch("creatoros.approval._require_terminal"), patch(
        "creatoros.approval._confirm", side_effect=after_prompt,
    ), patch("creatoros.approval._password", return_value=TEST_PASSPHRASE):
        return approve_content_human(storage, content_id, approver_name="Test owner", owner_key=key)


@pytest.mark.parametrize(("phrase", "accepted"), [("EO", True), ("ENROLL OWNER", True), ("E", False)])
def test_owner_enrollment_confirmation_phrase(tmp_path, monkeypatch, phrase, accepted):
    root = tmp_path / "workspace"
    root.mkdir()
    storage = StorageEngine(root)
    key = tmp_path / "owner.pem"
    monkeypatch.setattr("sys.stdin", io.StringIO(phrase + "\n"))
    with patch("creatoros.approval._require_terminal"), patch(
        "creatoros.approval._password", return_value=TEST_PASSPHRASE,
    ) as password:
        if accepted:
            assert initialize_owner(storage, key)["fingerprint"]
            assert password.call_count == 2
        else:
            with pytest.raises(ApprovalRequiredError, match="confirmation did not match"):
                initialize_owner(storage, key)
            password.assert_not_called()
    assert key.is_file() is accepted
    assert (root / "data" / "approval-owner.pem").is_file() is accepted


def test_full_schema_validation_and_invalid_rejection(ws: Path) -> None:
    storage = StorageEngine(ws)
    assert storage.validate_all() == []

    with pytest.raises(ValidationError):
        storage.create("brand", {"id": "brand-bad", "name": "Missing required fields"})


def test_duplicate_id_rejected(ws: Path) -> None:
    storage = StorageEngine(ws)
    existing = storage.read("brand", "brand-default")
    with pytest.raises(DuplicateRecordError):
        storage.create("brand", existing)


def test_concurrent_writes_and_revision_conflicts(ws: Path) -> None:
    storage = StorageEngine(ws)
    initial = storage.read("brand", "brand-default")
    assert initial["revision"] == 1

    # Optimistic concurrency conflict
    storage.update("brand", "brand-default", {"tagline": "Updated once"}, expected_revision=1)
    with pytest.raises(ConcurrencyError):
        storage.update("brand", "brand-default", {"tagline": "Stale write"}, expected_revision=1)

    # Parallel locked updates should all succeed sequentially without corruption
    def _worker(i: int) -> int:
        rec = storage.update("brand", "brand-default", lambda r: {**r, "tagline": f"Tagline {i}"})
        return rec["revision"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        revisions = list(pool.map(_worker, range(6)))

    assert len(set(revisions)) == 6
    final = storage.read("brand", "brand-default")
    assert final["revision"] == 8


def test_interrupted_atomic_write_preserves_original(ws: Path) -> None:
    target = ws / "data" / "brands" / "brand-default.json"
    original_bytes = target.read_bytes()

    with patch("creatoros.storage.os.replace", side_effect=OSError("Simulated power loss")):
        with pytest.raises(OSError):
            atomic_write_json(target, {"corrupted": True})

    assert target.read_bytes() == original_bytes
    leftover_tmps = list(target.parent.glob("*.tmp"))
    assert leftover_tmps == []


def test_path_traversal_protection(ws: Path) -> None:
    with pytest.raises(PathSecurityError):
        safe_resolve(ws, "../../outside.json")
    with pytest.raises(PathSecurityError):
        safe_resolve(ws, "C:/Windows/System32/drivers/etc/hosts")

    storage = StorageEngine(ws)
    with pytest.raises(PathSecurityError):
        storage.read("brand", "../secrets")


def test_content_lifecycle_revisions_and_approval_invalidation(ws: Path, owner_key: Path) -> None:
    storage = StorageEngine(ws)
    cnt = create_content(
        storage,
        brand_id="brand-default",
        account_id="acc-x-default",
        project_id="proj-creatoros-launch",
        title="Lifecycle Test Post",
        platform="x",
        body="Initial body text",
    )
    assert cnt["status"] == "scripting"

    # Invalid transition
    with pytest.raises(LifecycleError):
        transition_content(storage, cnt["id"], "scheduled")

    # Move to review
    cnt = transition_content(storage, cnt["id"], "review")
    assert cnt["status"] == "review"

    # Non-interactive AI self-approval must fail
    with pytest.raises(ApprovalRequiredError):
        approve_content_human(storage, cnt["id"], approver_name="ai-agent")

    # Interactive human approval succeeds and binds to revision
    cnt = _approve(storage, cnt["id"], owner_key)
    assert cnt["status"] == "approved"
    assert cnt["approval"]["approved_revision"] == cnt["content_revision"]
    assert cnt["approval"]["content_hash"] == content_hash(storage, cnt)

    # Meaningful edit invalidates approval and preserves revision snapshot
    cnt = update_content(storage, cnt["id"], {"body": "Edited body after approval"}, changed_by="copywriter")
    assert cnt["status"] == "review"
    assert cnt["approval"]["approved"] is False
    assert cnt["approval"]["approved_revision"] is None
    assert {record["event"] for record in storage.list("approval_event", content_id=cnt["id"])} == {"granted", "revoked"}
    revisions = storage.list("content_revision", content_id=cnt["id"])
    assert len(revisions) >= 2

    # External publishing disabled in Phase 2
    with pytest.raises(LifecycleError):
        transition_content(storage, cnt["id"], "published")


def test_brand_isolation_across_accounts_and_memories(ws: Path) -> None:
    storage = StorageEngine(ws)
    b2 = storage.create("brand", {
        "id": "brand-two",
        "name": "Second Brand",
        "tagline": "Separate voice",
        "target_audience": "Designers",
        "pillars": ["Design"],
        "voice": {"tone": ["minimal"], "style_rules": [], "avoid_phrases": []},
        "status": "active",
    })
    with pytest.raises(ValidationError):
        create_content(
            storage,
            brand_id=b2["id"],
            account_id="acc-x-default",  # belongs to brand-default!
            title="Cross-brand leak",
            platform="x",
            body="Should fail",
        )

    add_memory(storage, summary="Secret brand-default tone rule", scope="brand", brand_id="brand-default")
    add_memory(storage, summary="Brand-two visual rule", scope="brand", brand_id="brand-two")
    add_memory(storage, summary="Global creator preference", scope="global", kind="preference")

    b2_ctx = get_compact_context(storage, brand_id="brand-two")
    summaries = [m["summary"] for m in b2_ctx]
    assert "Brand-two visual rule" in summaries
    assert "Global creator preference" in summaries
    assert "Secret brand-default tone rule" not in summaries


def test_task_dependencies_cycles_and_deliverable_gate(ws: Path) -> None:
    storage = StorageEngine(ws)
    t1 = create_task(storage, title="Draft outline", expected_deliverables=["assets/outline.md"])
    t2 = create_task(storage, title="Review outline", dependencies=[t1["id"]])

    # Circular dependency detection
    with pytest.raises(ValidationError):
        update_task(storage, t1["id"], {"dependencies": [t2["id"]]})

    # Missing deliverable blocks completion
    with pytest.raises(LifecycleError):
        complete_task(storage, t1["id"])

    # Create deliverable and complete in order
    (ws / "assets" / "outline.md").write_text("# Outline\n", encoding="utf-8")
    done1 = complete_task(storage, t1["id"])
    assert done1["status"] == "completed"
    done2 = complete_task(storage, t2["id"])
    assert done2["status"] == "completed"


def test_memory_search_and_archive(ws: Path) -> None:
    storage = StorageEngine(ws)
    mem = add_memory(
        storage,
        summary="Prefer punchy 3-line hooks on X",
        scope="brand",
        kind="feedback",
        brand_id="brand-default",
        tags=["hooks", "x"],
    )
    found = search_memories(storage, query="punchy", brand_id="brand-default", tag="hooks")
    assert len(found) == 1
    assert found[0]["id"] == mem["id"]

    storage.archive("memory", mem["id"])
    assert search_memories(storage, query="punchy", brand_id="brand-default") == []


def test_backup_verify_restore_and_invalid_zip(ws: Path, tmp_path: Path) -> None:
    info = create_backup(ws, scope="workspace")
    zip_path = ws / info["path"]
    verified = verify_backup(zip_path)
    assert verified["valid"] is True

    # Restore into a different directory
    restore_target = tmp_path / "restored_ws"
    prev = preview_restore(zip_path, restore_target)
    assert prev["conflicts"] == []
    res = restore_backup(zip_path, restore_target)
    assert res["restored_count"] == verified["file_count"]
    assert (restore_target / "config.json").is_file()

    # Non-destructive restore aborts on conflict
    with pytest.raises(BackupError):
        restore_backup(zip_path, restore_target, overwrite=False)

    # Corrupted ZIP rejected
    bad_zip = tmp_path / "bad.zip"
    bad_zip.write_bytes(b"not a zip file")
    with pytest.raises(BackupError):
        verify_backup(bad_zip)

    # Zip Slip traversal rejected
    slip_zip = tmp_path / "slip.zip"
    with zipfile.ZipFile(slip_zip, "w") as zf:
        zf.writestr("../../evil.txt", "pwned")
        zf.writestr("manifest.json", json.dumps({"checksums": {}}))
    with pytest.raises(PathSecurityError):
        verify_backup(slip_zip)


def test_schema_migration_v1_to_v2(ws: Path) -> None:
    # Write a v1-style task without v2 fields
    v1_task_path = ws / "data" / "tasks" / "task-v1-legacy.json"
    v1_task_path.write_text(json.dumps({
        "id": "task-v1-legacy",
        "title": "Legacy task",
        "status": "pending",
        "priority": "low",
        "created_at": "2026-11-01T10:00:00Z",
        "updated_at": "2026-11-01T10:00:00Z",
    }), encoding="utf-8")

    res = migrate_workspace(ws, create_pre_backup=True)
    assert res["migrated_count"] >= 1
    assert res["backup"] is not None
    migrated = json.loads(v1_task_path.read_text(encoding="utf-8"))
    assert migrated["schema_version"] == "2.0.0"
    assert migrated["status"] == "backlog"
    assert StorageEngine(ws).validate_all() == []


def test_cross_assistant_session_continuity(ws: Path) -> None:
    # Assistant A (e.g. Claude Code) creates content and saves immediate handover
    storage_a = StorageEngine(ws)
    cnt = create_content(
        storage_a,
        brand_id="brand-default",
        account_id="acc-x-default",
        project_id="proj-creatoros-launch",
        title="Cross-Assistant Draft",
        platform="x",
        body="Drafted by Assistant A",
    )
    save_handover(
        storage_a,
        objective="Finish launch thread",
        changed_records=[cnt["id"]],
        next_actions=[f"Review and polish {cnt['id']}"],
        actor="claude_code",
    )

    # Assistant B (e.g. Antigravity) starts fresh from local files only
    storage_b = StorageEngine(ws)
    ctx = start_session(storage_b, actor="antigravity")
    assert ctx["handover"]["objective"] == "Finish launch thread"
    assert cnt["id"] in ctx["handover"]["changed_records"]
    assert any(c["id"] == cnt["id"] for c in ctx["content_summary"])

    end_res = end_session(storage_b, summary="Polished by Assistant B", next_actions=["Human review"])
    assert end_res["session"]["active_brand_id"] == "brand-default"
    assert (ws / "docs" / "TASKS.md").is_file()


def test_open_session_survives_resume_and_backup_restore(ws: Path, tmp_path: Path) -> None:
    storage = StorageEngine(ws)
    with patch("creatoros.sessions.utc_now_iso", return_value="2026-11-30T09:00:00Z"):
        started = start_session(storage, actor="assistant-one")
    session = started["current_session"]
    assert session["ended_at"] is None
    assert started["last_session"] is None
    assert storage.read("session", session["id"]) == session

    resumed = start_session(StorageEngine(ws), actor="assistant-two")
    assert resumed["current_session"] == session
    duplicate = {key: value for key, value in session.items() if key != "id"}
    with pytest.raises(ValidationError, match="already open"):
        storage.create("session", duplicate)
    assert storage.list("session") == [session]

    archive = ws / create_backup(ws)["path"]
    restored = tmp_path / "restored"
    restore_backup(archive, restored)
    shutil.copytree(ws / "schemas", restored / "schemas")
    restored_storage = StorageEngine(restored)
    assert start_session(restored_storage)["current_session"] == session
    with patch("creatoros.sessions.utc_now_iso", return_value="2026-11-30T09:10:00Z"):
        ended = end_session(restored_storage, summary="Completed after restore", next_actions=["Verify output"])
    completed = ended["session"]
    assert completed["id"] == session["id"]
    assert completed["started_at"] == "2026-11-30T09:00:00Z"
    assert completed["ended_at"] == "2026-11-30T09:10:00Z"
    assert verify_backup(restored / ended["backup"]["path"])["valid"]
    next_context = start_session(restored_storage)
    assert next_context["last_session"] == completed
    assert next_context["current_session"]["id"] != completed["id"]


def test_session_completion_reports_backup_failure_after_saving_history(ws: Path) -> None:
    storage = StorageEngine(ws)
    session_id = start_session(storage)["current_session"]["id"]
    with patch("creatoros.sessions.create_backup", side_effect=BackupError("disk error")):
        with pytest.raises(SessionCompletionError, match=f"{session_id}.*creating the backup"):
            end_session(storage, summary="Completed work", next_actions=["Save backup"])
    assert storage.read("session", session_id)["ended_at"] is not None
    retry = end_session(StorageEngine(ws), summary="Completed work", next_actions=["Save backup"])
    assert retry["session"]["id"] == session_id
    assert len(storage.list("session")) == 1
    assert verify_backup(ws / retry["backup"]["path"])["valid"]
    context = start_session(StorageEngine(ws))
    assert context["last_session"]["id"] == session_id
    assert context["last_session"]["summary"] == "Completed work"
    assert context["handover"]["next_recommended_actions"] == ["Save backup"]


def test_session_handover_cli_preserves_omitted_checkpoint_fields(ws: Path, capsys) -> None:
    capsys.readouterr()
    prefix = ["--root", str(ws), "--json", "session"]
    assert cli_main([*prefix, "handover", "--objective", "Release checks", "--next", "Run smoke test",
                     "--done", "Validated the workspace", "--decision", "Use the current engine",
                     "--changed", "docs/ROADMAP.md", "--blocker", "Linux test host needed"]) == 0
    initial = json.loads(capsys.readouterr().out)
    assert cli_main([*prefix, "handover", "--changed", "docs/DECISIONS.md"]) == 0
    updated = json.loads(capsys.readouterr().out)
    assert updated["next_recommended_actions"] == ["Run smoke test"]
    assert updated["completed_work"] == initial["completed_work"] == ["Validated the workspace"]
    assert updated["important_decisions"] == initial["important_decisions"] == ["Use the current engine"]
    assert updated["blockers"] == initial["blockers"] == ["Linux test host needed"]
    assert updated["changed_records"] == ["docs/DECISIONS.md"]


def test_task_review_gate_and_revision_checks_via_cli(ws: Path, capsys) -> None:
    capsys.readouterr()
    prefix = ["--root", str(ws), "--json", "task"]
    assert cli_main([*prefix, "create", "--title", "Review the brief", "--review-required",
                     "--completion-criteria", "Check the account and call to action"]) == 0
    task = json.loads(capsys.readouterr().out)
    task_id = task["id"]
    assert task["review_required"] is True
    assert task["completion_criteria"] == "Check the account and call to action"
    assert cli_main([*prefix, "complete", task_id]) == 1
    assert "review first" in json.loads(capsys.readouterr().out)["message"]
    with pytest.raises(LifecycleError, match="review first"):
        StorageEngine(ws).update("task", task_id, {"status": "completed"})
    assert cli_main([*prefix, "update", task_id, "--status", "review", "--expected-revision", "1"]) == 0
    review = json.loads(capsys.readouterr().out)
    assert cli_main([*prefix, "complete", task_id, "--expected-revision", "1"]) == 1
    assert json.loads(capsys.readouterr().out)["error"] == "ConcurrencyError"
    assert cli_main([*prefix, "complete", task_id, "--expected-revision", str(review["revision"])]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "completed"


def test_explicit_cli_workspace_and_output(ws: Path, tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    capsys.readouterr()
    for args in (
        ["--root", str(ws), "--json", "context", "show"],
        ["context", "--root", str(ws), "--json", "show"],
        ["context", "show", "--root", str(ws), "--json"],
    ):
        assert cli_main(args) == 0
        assert json.loads(capsys.readouterr().out)["active_brand_id"] == "brand-default"

    assert cli_main(["--root", str(tmp_path / "missing"), "status", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["error"] == "FileNotFoundError"


def test_cli_json_round_trips_unicode_through_ascii_stdout(ws: Path) -> None:
    summary = "Hooks for café and 世界"
    result = subprocess.run(
        [sys.executable, "-m", "creatoros", "--json", "memory", "add", "--scope", "global", "--summary", summary],
        cwd=ws, capture_output=True, env={**os.environ, "PYTHONIOENCODING": "ascii"}, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout.decode("ascii"))["summary"] == summary


def test_demo_load_preserves_existing_edits(ws: Path, capsys) -> None:
    storage = StorageEngine(ws)
    edited = storage.update("brand", "brand-default", {"tagline": "My own tagline"})
    capsys.readouterr()
    assert cli_main(["--root", str(ws), "--json", "demo", "load"]) == 1
    assert "would overwrite" in json.loads(capsys.readouterr().out)["message"]
    assert storage.read("brand", "brand-default") == edited


def test_noninteractive_status_transition_cannot_approve_and_stale_confirmation_rejected(ws: Path, owner_key: Path) -> None:
    storage = StorageEngine(ws)
    content_id = "cnt-20261130-001"
    transition_content(storage, content_id, "review")
    with pytest.raises(ApprovalRequiredError):
        transition_content(storage, content_id, "approved")

    def confirm_after_edit(message: str, challenge: str) -> None:
        update_content(StorageEngine(ws), content_id, {"body": "Changed after the approval prompt"})

    with pytest.raises(ConcurrencyError):
        _approve(storage, content_id, owner_key, after_prompt=confirm_after_edit)
    assert storage.read("content", content_id)["approval"]["approved"] is False


def test_schedule_metadata_and_rejected_edits_preserve_approval_history(ws: Path, owner_key: Path) -> None:
    storage = StorageEngine(ws)
    content_id = "cnt-20261130-001"
    transition_content(storage, content_id, "review")
    approved = _approve(storage, content_id, owner_key)
    scheduled = transition_content(storage, content_id, "scheduled")
    before = storage.list("content_revision", content_id=content_id)
    with pytest.raises(ConcurrencyError):
        update_content(storage, content_id, {"body": "Stale"}, expected_revision=1)
    with pytest.raises(ValidationError):
        update_content(storage, content_id, {"scheduled_for": "invalid-time"}, expected_revision=scheduled["revision"])
    assert storage.list("content_revision", content_id=content_id) == before
    changed = update_content(storage, content_id, {"scheduled_for": "2026-12-01T12:00:00Z"})
    assert changed["approval"]["approved_revision"] == changed["content_revision"]
    assert changed["approval"] == approved["approval"]
    assert storage.validate_all() == []
    assert transition_content(storage, content_id, "revision_requested")["approval"]["approved"] is False


def test_failed_initial_revision_write_rolls_back_content_creation(ws: Path) -> None:
    storage = StorageEngine(ws)
    original = storage.list("content")

    def fail_snapshot(path: Path, data: bytes, *, overwrite: bool = True) -> None:
        if path.parent.name == "revisions":
            raise OSError("simulated snapshot write failure")
        atomic_write_bytes(path, data, overwrite=overwrite)

    with patch("creatoros.transactions.atomic_write_bytes", side_effect=fail_snapshot):
        with pytest.raises(OSError, match="snapshot write failure"):
            create_content(storage, brand_id="brand-default", account_id="acc-x-default", title="Snapshot needed", platform="x")
    assert storage.list("content") == original
    assert storage.validate_all() == []


def test_concurrent_processes_enforce_one_revision_winner(ws: Path) -> None:
    script = """
import sys
from pathlib import Path
from creatoros.errors import ConcurrencyError
from creatoros.storage import StorageEngine
try:
    StorageEngine(Path(sys.argv[1])).update("brand", "brand-default", {"tagline": sys.argv[2]}, expected_revision=1)
except ConcurrencyError:
    raise SystemExit(4)
"""
    commands = [[sys.executable, "-c", script, str(ws), tagline] for tagline in ("First", "Second")]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda cmd: subprocess.run(cmd, cwd=WORKSPACE_ROOT, timeout=30).returncode, commands))
    assert sorted(results) == [0, 4]
    assert StorageEngine(ws).read("brand", "brand-default")["revision"] == 2


def test_cross_record_checks_reject_changes_before_write(ws: Path) -> None:
    storage = StorageEngine(ws)
    with pytest.raises(ValidationError, match="platform"):
        create_content(storage, brand_id="brand-default", account_id="acc-x-default", title="Mismatch", platform="linkedin")
    with pytest.raises(ValidationError, match="unknown project"):
        storage.create("idea", {"brand_id": "brand-default", "project_id": "proj-missing", "title": "Idea", "angle": "", "status": "captured"})
    task = create_task(storage, title="Check outputs")
    with pytest.raises(LifecycleError, match="missing required deliverable"):
        update_task(storage, task["id"], {"status": "completed", "expected_deliverables": ["assets/missing.md"]})
    assert storage.read("task", task["id"])["revision"] == 1
    assert storage.validate_all() == []


def test_cli_task_update_can_complete_with_new_deliverable(ws: Path, capsys) -> None:
    capsys.readouterr()
    (ws / "assets" / "brief.txt").write_text("A work product.", encoding="utf-8")
    args = ["--root", str(ws), "--json"]
    assert cli_main([*args, "task", "create", "--title", "Verify", "--project", "proj-creatoros-launch"]) == 0
    task = json.loads(capsys.readouterr().out)
    assert task["brand_id"] == "brand-default"
    assert cli_main([*args, "task", "update", task["id"], "--status", "completed", "--deliverables", "assets/brief.txt"]) == 0
    updated = json.loads(capsys.readouterr().out)
    assert updated["status"] == "completed"
    assert updated["expected_deliverables"] == ["assets/brief.txt"]


def test_bad_record_and_schema_report_validation_errors(ws: Path) -> None:
    storage = StorageEngine(ws)
    absolute = ws / "data" / "tasks" / "task-invalid.json"
    absolute.write_text("[]", encoding="utf-8")
    (ws / "schemas" / "series.schema.json").write_text('{"type": 27}', encoding="utf-8")
    errors = storage.validate_all()
    assert any("expected a JSON object" in issue for issue in errors)
    assert any("Invalid schema file" in issue for issue in errors)


def test_migration_validates_every_record_before_mutating_and_is_repeatable(ws: Path) -> None:
    legacy = ws / "data" / "tasks" / "task-a-legacy.json"
    v1 = {"id": legacy.stem, "title": "Legacy", "status": "pending", "priority": "low",
          "created_at": "2026-11-01T10:00:00Z", "updated_at": "2026-11-01T10:00:00Z"}
    legacy.write_text(json.dumps(v1), encoding="utf-8")
    newer = ws / "data" / "tasks" / "task-z-future.json"
    newer.write_text(json.dumps({**v1, "id": newer.stem, "schema_version": "99.0.0"}), encoding="utf-8")
    original = legacy.read_bytes()
    with pytest.raises(ValidationError, match="Unsupported schema version"):
        migrate_workspace(ws)
    assert original == legacy.read_bytes()
    newer.unlink()
    result = migrate_workspace(ws)
    assert verify_backup(ws / result["backup"]["path"])["valid"]
    assert migrate_workspace(ws)["backup"] is None
    assert StorageEngine(ws).read("task", legacy.stem)["status"] == "backlog"


def test_context_switch_filters_work_and_preserves_each_checkpoint(ws: Path) -> None:
    storage = StorageEngine(ws)
    save_handover(storage, objective="First project", important_decisions=["Keep scoped decisions"])
    other = storage.create("project", {"brand_id": "brand-default", "name": "Second project", "goal": "", "status": "active"})
    add_memory(storage, summary="Second project's notes", scope="project", brand_id="brand-default", project_id=other["id"])
    switch_context(storage, project_id=other["id"])
    assert start_session(storage)["handover"] is None
    assert not start_session(storage)["content_summary"]
    save_handover(storage, objective="Second project")
    switch_context(storage, project_id="proj-creatoros-launch")
    context = start_session(storage)
    assert context["handover"]["objective"] == "First project"
    assert all(memory["summary"] != "Second project's notes" for memory in context["memories"])
    result = end_session(storage, summary="First project done", next_actions=[])
    assert result["session"]["important_decisions"] == ["Keep scoped decisions"]


def test_switching_brands_clears_old_project(ws: Path) -> None:
    storage = StorageEngine(ws)
    brand = storage.read("brand", "brand-default")
    storage.create("brand", {**brand, "id": "brand-other"})
    assert switch_context(storage, brand_id="brand-other") == {"active_brand_id": "brand-other", "active_project_id": ""}
    assert not start_session(storage)["content_summary"]


def test_portable_backups_are_unique_and_restore_exact_bytes(ws: Path, tmp_path: Path) -> None:
    with patch("creatoros.backups.utc_now_iso", return_value="2026-11-30T06:00:00Z"):
        first = create_backup(ws, scope="workspace")
        second = create_backup(ws, scope="workspace")
    assert first["path"] != second["path"]
    archive = ws / first["path"]
    target = tmp_path / "portable workspace"
    assert preview_restore(archive, target)["conflicts"] == []
    assert not target.exists()
    restore_backup(archive, target)
    with zipfile.ZipFile(archive) as bundle:
        for name in bundle.namelist():
            if name != "manifest.json":
                assert (target / name).read_bytes() == bundle.read(name)
    result = subprocess.run([sys.executable, "-m", "creatoros", "validate", "--json"], cwd=target,
                            capture_output=True, text=True, check=True, timeout=30)
    assert json.loads(result.stdout)["valid"]


def test_restore_preflights_manifest_and_rolls_back_write_failures(ws: Path, tmp_path: Path) -> None:
    backup = ws / create_backup(ws)["path"]
    destination = tmp_path / "restore-warning"
    destination.mkdir()
    config = destination / "config.json"
    config.write_bytes(b"original config")
    with zipfile.ZipFile(backup) as original:
        invalid = tmp_path / "unlisted.zip"
        with zipfile.ZipFile(invalid, "w") as bundle:
            for item in original.infolist():
                bundle.writestr(item, original.read(item))
            bundle.writestr("unlisted.txt", "must be covered by the manifest")
    with pytest.raises(BackupError, match="does not match"):
        verify_backup(invalid)
    def interrupted_restore(path: Path, data: bytes, *, overwrite: bool = True) -> None:
        if path.name == "brand-default.json":
            raise OSError("simulated destination error")
        atomic_write_bytes(path, data, overwrite=overwrite)

    with patch("creatoros.transactions.atomic_write_bytes", side_effect=interrupted_restore):
        with pytest.raises(BackupError, match="simulated destination error"):
            restore_backup(backup, destination, overwrite=True)
    assert config.read_bytes() == b"original config"
    assert not (destination / "data/accounts/acc-x-default.json").exists()


def test_owner_approval_rejects_unsigned_records_and_noninteractive_commands(ws: Path, owner_key: Path) -> None:
    storage = StorageEngine(ws)
    content_id = "cnt-20261130-001"
    current = transition_content(storage, content_id, "review")
    result = subprocess.run([
        sys.executable, "-m", "creatoros", "content", "approve", content_id, "--by", "owner", "--key", str(owner_key), "--json",
    ], cwd=ws, capture_output=True, timeout=30)
    assert result.returncode == 1
    assert json.loads(result.stdout)["error"] == "ApprovalRequiredError"
    with patch("creatoros.approval._require_terminal"), patch("creatoros.approval._password", return_value=b"wrong"):
        with pytest.raises(ApprovalRequiredError, match="unlock"):
            approve_content_human(storage, content_id, approver_name="owner", owner_key=owner_key)
    with patch("creatoros.approval._require_terminal"), patch("creatoros.approval._password", return_value=TEST_PASSPHRASE), patch(
        "creatoros.approval.sys.stdin", io.StringIO("yes\n"),
    ):
        with pytest.raises(ApprovalRequiredError, match="confirmation"):
            approve_content_human(storage, content_id, approver_name="owner", owner_key=owner_key)

    evidence = _approve(storage, content_id, owner_key)["approval"]
    fake = {**evidence, "signature": "A" * 88}
    path = ws / "data" / "content" / f"{content_id}.json"
    event_path = ws / "data" / "approval_events" / f"{evidence['grant_id']}.json"
    event = storage.read("approval_event", evidence["grant_id"])
    atomic_write_json(event_path, {**event, "approval": fake})
    atomic_write_json(path, {**current, "status": "approved", "approval": fake})
    assert any("invalid owner approval signature" in issue for issue in storage.validate_all())
    with pytest.raises(ApprovalRequiredError):
        transition_content(storage, content_id, "scheduled")


def test_asset_bytes_and_revocation_invalidate_owner_grant(ws: Path, owner_key: Path, tmp_path: Path) -> None:
    storage = StorageEngine(ws)
    content_id = "cnt-20261130-001"
    asset = ws / "assets" / "image.txt"
    asset.write_bytes(b"approved creative")
    update_content(storage, content_id, {"asset_paths": ["assets/image.txt"]})
    transition_content(storage, content_id, "review")
    approved = _approve(storage, content_id, owner_key)
    assert has_current_approval(storage, approved)

    restored = tmp_path / "signed-restore"
    restore_backup(ws / create_backup(ws, scope="workspace")["path"], restored)
    assert StorageEngine(restored).validate_all() == []
    assert not (restored / owner_key.name).exists()

    asset.write_bytes(b"different creative")
    assert not has_current_approval(storage, approved)
    with pytest.raises(ApprovalRequiredError):
        transition_content(storage, content_id, "scheduled")
    invalidated = update_content(storage, content_id, {})
    assert invalidated["status"] == "review"
    assert invalidated["content_revision"] == approved["content_revision"] + 1
    renewed = _approve(storage, content_id, owner_key)
    with patch("creatoros.approval._require_terminal"), patch("creatoros.approval._confirm"), patch(
        "creatoros.approval._password", return_value=TEST_PASSPHRASE,
    ):
        revoked = revoke_content_human(storage, content_id, owner_key=owner_key, actor="owner")
    assert revoked["status"] == "review"
    assert not has_current_approval(storage, renewed)
    reasons = [event.get("reason") for event in storage.list("approval_event", event="revoked")]
    assert set(reasons) == {"approval_no_longer_matches", "owner_revoked"}
    assert storage.validate_all() == []


def test_interrupted_owner_grant_recovers_content_and_evidence_together(ws: Path, owner_key: Path) -> None:
    storage = StorageEngine(ws)
    content_id = "cnt-20261130-001"
    original = transition_content(storage, content_id, "review")
    script = """
import os
import sys
from pathlib import Path
from unittest.mock import patch
from creatoros.lifecycle import approve_content_human
from creatoros.storage import StorageEngine
from creatoros import transactions
actual_apply = transactions._apply
def interrupted(root, path, expected, intended):
    actual_apply(root, path, expected, intended)
    if path.startswith("data/approval_events/"):
        os._exit(73)
with patch("creatoros.approval._require_terminal"), patch("creatoros.approval._confirm"), patch(
    "creatoros.approval._password", return_value=b"test-only passphrase",
), patch("creatoros.transactions._apply", side_effect=interrupted):
    approve_content_human(StorageEngine(Path(sys.argv[1])), "cnt-20261130-001",
                          approver_name="Fixture", owner_key=Path(sys.argv[2]))
"""
    result = subprocess.run([sys.executable, "-c", script, str(ws), str(owner_key)],
                            cwd=WORKSPACE_ROOT, capture_output=True, timeout=30)
    assert result.returncode == 73, result.stderr
    assert len(list((ws / "data/approval_events").glob("*.json"))) == 1
    with pytest.raises(TransactionRecoveryRequired):
        storage.read("content", content_id)
    assert _transaction_cli(ws, "recover").returncode == 0
    assert storage.list("approval_event") == []
    assert storage.read("content", content_id) == original
    assert has_current_approval(storage, _approve(storage, content_id, owner_key))


def test_legacy_boolean_approval_returns_to_review_without_new_grant(ws: Path) -> None:
    storage = StorageEngine(ws)
    content_id = "cnt-20261130-001"
    current = storage.read("content", content_id)
    legacy = {
        **current["approval"], "approved": True, "approved_by": "owner",
        "approved_at": "2026-11-30T06:00:00Z", "approved_revision": current["revision"],
        "authorization_source": "human_interactive",
    }
    atomic_write_json(ws / "data" / "content" / f"{content_id}.json", {
        **current, "status": "scheduled", "approval": legacy,
    })
    assert any("valid owner approval" in issue for issue in storage.validate_all())
    result = migrate_workspace(ws)
    assert result["migrated_count"] == 1 and result["backup"]
    migrated = storage.read("content", content_id)
    assert migrated["status"] == "review" and migrated["legacy_approval"] == legacy
    assert not migrated["approval"]["approved"]
    assert storage.list("approval_event") == []


_INTERRUPTED_TRANSACTION = r"""
import os
import sys
from pathlib import Path
import creatoros.transactions as journal
from creatoros.storage import StorageEngine

root, phase = Path(sys.argv[1]), sys.argv[2]
storage = StorageEngine(root)
original_journal, original_apply, original_finish = journal._write_journal, journal._apply, journal._finish

def write_journal(root, record):
    if record["state"] == "prepared" and phase == "before_prepare":
        os._exit(73)
    original_journal(root, record)
    if record["state"] == "prepared" and phase == "after_prepare":
        os._exit(73)

def apply(root, path, expected, intended):
    original_apply(root, path, expected, intended)
    if phase in {"after_first", "during_recovery"}:
        os._exit(73)

def finish(root, record, state):
    if state == "committed" and phase == "before_commit":
        os._exit(73)
    original_finish(root, record, state)
    if state == "committed" and phase == "after_commit":
        os._exit(73)

journal._write_journal, journal._apply, journal._finish = write_journal, apply, finish
if phase == "during_recovery":
    with storage.locked(recovery=True):
        journal.recover_transactions(root)
else:
    with storage.transaction("crash_test"):
        storage.update("brand", "brand-default", {"tagline": "New tagline"}, expected_revision=1)
        storage.update("task", "task-001", {"title": "New task title"}, expected_revision=1)
"""


def _interrupt(ws: Path, phase: str) -> None:
    result = subprocess.run([sys.executable, "-c", _INTERRUPTED_TRANSACTION, str(ws), phase], cwd=WORKSPACE_ROOT,
                            capture_output=True, timeout=30)
    assert result.returncode == 73, result.stderr


def _transaction_cli(ws: Path, *args: str):
    return subprocess.run([sys.executable, "-m", "creatoros", "--root", str(ws), "--json", "transaction", *args],
                          cwd=WORKSPACE_ROOT, capture_output=True, timeout=30)


@pytest.mark.parametrize(("phase", "changes", "state"), [
    ("before_prepare", 0, None), ("after_prepare", 0, "prepared"),
    ("after_first", 1, "prepared"), ("before_commit", 2, "prepared"), ("after_commit", 2, "committed"),
])
def test_process_termination_at_transaction_boundaries(ws: Path, phase: str, changes: int, state: str | None) -> None:
    paths = [ws / "data/brands/brand-default.json", ws / "data/tasks/task-001.json"]
    originals = [path.read_bytes() for path in paths]
    _interrupt(ws, phase)
    assert sum(path.read_bytes() != before for path, before in zip(paths, originals)) == changes
    listings = _transaction_cli(ws, "list")
    entries = [entry for entry in json.loads(listings.stdout) if entry.get("operation") == "crash_test"]
    assert [entry["state"] for entry in entries] == ([state] if state else [])
    if entries:
        inspect = json.loads(_transaction_cli(ws, "inspect", entries[0]["id"]).stdout)
        assert [target["expected_revision"] for target in inspect["changes"]] == [1, 1]

    storage = StorageEngine(ws)
    if state == "prepared":
        with pytest.raises(TransactionRecoveryRequired):
            start_session(storage)
        with pytest.raises(TransactionRecoveryRequired):
            storage.update("brand", "brand-default", {"tagline": "Should not write"})
    recovery = _transaction_cli(ws, "recover")
    assert recovery.returncode == 0, recovery.stderr
    assert sum(path.read_bytes() != before for path, before in zip(paths, originals)) == (2 if state == "committed" else 0)
    assert json.loads(_transaction_cli(ws, "recover").stdout) == []
    if state == "prepared":
        assert json.loads(_transaction_cli(ws, "recover", entries[0]["id"]).stdout)[0]["state"] == "rolled_back"
    assert storage.validate_all() == []


def test_recovery_can_be_restarted_after_process_exit(ws: Path) -> None:
    targets = [ws / "data/brands/brand-default.json", ws / "data/tasks/task-001.json"]
    originals = [path.read_bytes() for path in targets]
    _interrupt(ws, "before_commit")
    _interrupt(ws, "during_recovery")
    assert sum(path.read_bytes() != before for path, before in zip(targets, originals)) == 1
    assert _transaction_cli(ws, "recover").returncode == 0
    assert [path.read_bytes() for path in targets] == originals


def test_transaction_conflicts_preserve_unrelated_or_newer_bytes(ws: Path) -> None:
    storage = StorageEngine(ws)
    brand_path = ws / "data/brands/brand-default.json"
    task_path = ws / "data/tasks/task-001.json"
    original_brand = brand_path.read_bytes()
    with pytest.raises(ConcurrencyError):
        with storage.transaction("stale_revision"):
            storage.update("brand", "brand-default", {"tagline": "Staged"}, expected_revision=1)
            storage.update("task", "task-001", {"title": "Stale"}, expected_revision=0)
    assert brand_path.read_bytes() == original_brand
    _interrupt(ws, "before_commit")
    intended = brand_path.read_bytes()
    newer = {**json.loads(task_path.read_bytes()), "revision": 99, "title": "Unrelated newer edit"}
    atomic_write_json(task_path, newer)
    recovery = _transaction_cli(ws, "recover")
    assert recovery.returncode == 1
    assert "Unrelated changes" in json.loads(recovery.stdout)["message"]
    assert brand_path.read_bytes() == intended
    assert json.loads(task_path.read_bytes()) == newer


def test_corrupt_journal_blocks_startup_and_recovery_without_writes(ws: Path) -> None:
    _interrupt(ws, "after_prepare")
    storage = StorageEngine(ws)
    pending = next(entry for entry in list_transactions(ws) if entry["state"] == "prepared")
    path = ws / "logs" / ".transactions" / f"{pending['id']}.json"
    original = (ws / "data/tasks/task-001.json").read_bytes()
    path.write_text('{"broken": true}', encoding="utf-8")
    assert any(entry["state"] == "corrupt" for entry in list_transactions(ws))
    with pytest.raises(TransactionRecoveryRequired):
        start_session(storage)
    with storage.locked(recovery=True):
        with pytest.raises(TransactionRecoveryRequired, match="corrupt"):
            recover_transactions(ws)
    assert (ws / "data/tasks/task-001.json").read_bytes() == original


def test_concurrent_transactions_keep_both_updates(ws: Path) -> None:
    script = """
import sys
from pathlib import Path
from creatoros.storage import StorageEngine
s = StorageEngine(Path(sys.argv[1]))
with s.transaction("concurrent_test"):
    for kind, record_id, field in (("brand", "brand-default", "tagline"), ("task", "task-001", "title")):
        current = s.read(kind, record_id)
        s.update(kind, record_id, {field: current[field] + sys.argv[2]}, expected_revision=current["revision"])
"""
    commands = [[sys.executable, "-c", script, str(ws), marker] for marker in (" [a]", " [b]")]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda cmd: subprocess.run(cmd, cwd=WORKSPACE_ROOT, capture_output=True, timeout=30), commands))
    assert [result.returncode for result in results] == [0, 0], [result.stderr for result in results]
    storage = StorageEngine(ws)
    for kind, record_id, field in (("brand", "brand-default", "tagline"), ("task", "task-001", "title")):
        current = storage.read(kind, record_id)
        assert current["revision"] == 3 and "[a]" in current[field] and "[b]" in current[field]
    assert [record["state"] for record in list_transactions(ws) if record.get("operation") == "concurrent_test"] == ["committed", "committed"]


def test_workspace_backup_skips_effects_library_only(ws: Path) -> None:
    # The effects library is a separately licensed local install: never copy it into a backup.
    (ws / "effects" / "scripts").mkdir(parents=True)
    (ws / "effects" / "scripts" / "fx.py").write_text("print()", encoding="utf-8")
    nested = ws / "assets" / "reels" / "brand-x" / "effects"
    nested.mkdir(parents=True)
    (nested / "keep.txt").write_text("mine", encoding="utf-8")
    info = create_backup(ws, scope="workspace")
    with zipfile.ZipFile(ws / info["path"]) as archive:
        names = archive.namelist()
    assert not any(name.startswith("effects/") for name in names)
    assert "assets/reels/brand-x/effects/keep.txt" in names
