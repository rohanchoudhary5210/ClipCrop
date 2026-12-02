"""Provider-independent session startup, immediate handover checkpointing, and completion."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from creatoros.backups import create_backup
from creatoros.context import in_scope
from creatoros.docs_sync import sync_tasks_doc
from creatoros.errors import CreatorOSError, SessionCompletionError, ValidationError
from creatoros.memory import get_compact_context
from creatoros.schemas import assert_valid_record
from creatoros.storage import StorageEngine, safe_resolve, utc_now_iso


def _handover_path(root: Path) -> Path:
    return safe_resolve(root, Path("data") / "handover.json")


def _scoped_handover_path(root: Path, brand: str, project: str) -> Path:
    scope = hashlib.sha256(json.dumps([brand, project]).encode("utf-8")).hexdigest()[:32]
    return safe_resolve(root, Path("data") / "handovers" / f"{scope}.json")


def _current_handover(storage: StorageEngine, brand: str, project: str) -> dict[str, Any] | None:
    for path in (_scoped_handover_path(storage.root, brand, project), _handover_path(storage.root)):
        if storage.file_exists(path):
            record = storage.read_json(path)
            assert_valid_record(storage.root, "handover", record)
            if (record["active_brand_id"], record["active_project_id"]) == (brand, project):
                return record
    return None


def _pending_tasks(storage: StorageEngine, brand: str, project: str) -> list[dict[str, Any]]:
    return [
        task for task in storage.list("task")
        if task.get("status") not in {"completed", "cancelled"} and in_scope(task, brand, project)
    ]


def _sessions_in_scope(storage: StorageEngine, brand: str, project: str) -> list[dict[str, Any]]:
    return [
        item for item in storage.list("session")
        if (item["active_brand_id"], item["active_project_id"]) == (brand, project)
    ]


def _last_completed(sessions: list[dict[str, Any]]) -> dict[str, Any] | None:
    return max(
        (item for item in sessions if item["ended_at"] is not None),
        key=lambda item: (datetime.fromisoformat(item["ended_at"].upper()), item["id"]),
        default=None,
    )


def save_handover(
    storage: StorageEngine,
    *,
    objective: str = "",
    completed_work: list[str] | None = None,
    important_decisions: list[str] | None = None,
    changed_records: list[str] | None = None,
    blockers: list[str] | None = None,
    next_actions: list[str] | None = None,
    actor: str = "system",
) -> dict[str, Any]:
    """Immediately persist a compact handover record for cross-assistant continuity."""
    with storage.transaction("session_handover"):
        config = storage.load_config()
        sys_cfg = config["system"]
        active_brand = sys_cfg.get("active_brand_id") or ""
        active_project = sys_cfg.get("active_project_id") or ""

        pending = [
            f"{t['id']}: {t['title']} [{t['status']}]"
            for t in _pending_tasks(storage, active_brand, active_project)
        ]

        existing = _current_handover(storage, active_brand, active_project) or {}
        record = {
            "updated_at": utc_now_iso(),
            "updated_by": actor,
            "objective": objective or existing.get("objective", ""),
            "active_brand_id": active_brand,
            "active_project_id": active_project,
            "completed_work": completed_work if completed_work is not None else existing.get("completed_work", []),
            "pending_tasks": pending,
            "important_decisions": (
                important_decisions if important_decisions is not None else existing.get("important_decisions", [])
            ),
            "changed_records": changed_records if changed_records is not None else existing.get("changed_records", []),
            "blockers": blockers if blockers is not None else existing.get("blockers", []),
            "next_recommended_actions": (
                next_actions if next_actions is not None else existing.get("next_recommended_actions", [])
            ),
        }
        assert_valid_record(storage.root, "handover", record)
        storage.write_json(_scoped_handover_path(storage.root, active_brand, active_project), record)
        storage.write_json(_handover_path(storage.root), record)
        storage.append_activity("handover_saved", {"objective": record["objective"]}, actor=actor)
        return record


def start_session(storage: StorageEngine, *, actor: str = "system") -> dict[str, Any]:
    """Load compact workspace context, handover state, pending tasks, and agent instructions."""
    with storage.locked():
        config = storage.load_config()
        sys_cfg = config["system"]
        active_brand_id = sys_cfg.get("active_brand_id") or ""
        active_project_id = sys_cfg.get("active_project_id") or ""

        active_brand = storage.read("brand", active_brand_id) if active_brand_id and storage.exists("brand", active_brand_id) else None
        active_project = (
            storage.read("project", active_project_id)
            if active_project_id and storage.exists("project", active_project_id)
            else None
        )
        if (active_brand_id and not active_brand) or (
            active_project_id and (not active_project or active_project["brand_id"] != active_brand_id)
        ) or any(
            record.get("deleted") or record.get("archived") or record.get("status") == "archived"
            for record in (active_brand, active_project) if record
        ):
            raise ValidationError("Active brand/project context is invalid. Switch to an existing matching context.")

        accounts = storage.list("account", brand_id=active_brand_id) if active_brand_id else []
        pending_tasks = _pending_tasks(storage, active_brand_id, active_project_id)
        content_items = [
            item for item in storage.list("content", brand_id=active_brand_id)
            if in_scope(item, active_brand_id, active_project_id)
        ] if active_brand_id else []
        compact_memories = get_compact_context(storage, brand_id=active_brand_id, project_id=active_project_id or None, limit=6)
        decisions = [item for item in storage.list("decision") if in_scope(item, active_brand_id, active_project_id)]
        decisions = sorted(decisions, key=lambda item: item["created_at"])[-5:]
        handover = _current_handover(storage, active_brand_id, active_project_id)
        sessions = _sessions_in_scope(storage, active_brand_id, active_project_id)
        current_session = next((item for item in sessions if item["ended_at"] is None), None)
        last_session = _last_completed(sessions)

        agents_dir = storage.root / "agents"
        skills_dir = storage.root / "skills"
        agents = sorted(p.name for p in agents_dir.glob("*.md")) if agents_dir.is_dir() else []
        skills = sorted(p.name for p in skills_dir.glob("*.md")) if skills_dir.is_dir() else []
        changelog = safe_resolve(storage.root, "docs/CHANGELOG.md")
        recent_changes = changelog.read_text(encoding="utf-8").splitlines()[2:25] if changelog.is_file() else []

        event = "session_resumed"
        if current_session is None:
            current_session = storage.create("session", {
                "started_at": utc_now_iso(),
                "ended_at": None,
                "active_brand_id": active_brand_id,
                "active_project_id": active_project_id,
                "summary": "",
                "next_actions": [],
            }, actor=actor)
            event = "session_started"
        storage.append_activity(event, {
            "session_id": current_session["id"], "brand_id": active_brand_id, "project_id": active_project_id,
        }, actor=actor)
        return {
            "system": sys_cfg,
            "active_brand": active_brand,
            "active_project": active_project,
            "accounts": accounts,
            "pending_tasks": pending_tasks,
            "content_summary": [
                {"id": c["id"], "title": c["title"], "status": c["status"], "platform": c["platform"], "revision": c["revision"]}
                for c in content_items
            ],
            "memories": compact_memories,
            "decisions": decisions,
            "recent_changes": recent_changes,
            "handover": handover,
            "current_session": current_session,
            "last_session": last_session,
            "agents": agents,
            "skills": skills,
        }


def end_session(
    storage: StorageEngine,
    *,
    summary: str,
    next_actions: list[str],
    objective: str = "",
    completed_work: list[str] | None = None,
    important_decisions: list[str] | None = None,
    changed_records: list[str] | None = None,
    blockers: list[str] | None = None,
    feedback: str = "",
    actor: str = "system",
) -> dict[str, Any]:
    """Validate workspace, persist session & handover records, sync docs/TASKS.md, and backup."""
    with storage.locked():
        errors = storage.validate_all()
        if errors:
            raise ValidationError("Cannot complete session with validation errors:\n" + "\n".join(errors))

        config = storage.load_config()
        sys_cfg = config["system"]
        brand = sys_cfg.get("active_brand_id") or ""
        project = sys_cfg.get("active_project_id") or ""
        with storage.transaction("session_completion"):
            sessions = _sessions_in_scope(storage, brand, project)
            current_session = next((item for item in sessions if item["ended_at"] is None), None)
            last_session = _last_completed(sessions) if current_session is None else None
            request = {
                "summary": summary.strip(),
                "feedback": feedback.strip(),
                "next_actions": [item.strip() for item in next_actions if item.strip()],
            }
            request.update({
                key: value for key, value in {
                    "objective": objective or None, "completed_work": completed_work,
                    "important_decisions": important_decisions, "changed_records": changed_records, "blockers": blockers,
                }.items() if value is not None
            })
            if last_session and all(last_session.get(key) == value for key, value in request.items()):
                session_record = last_session
            else:
                now = utc_now_iso()
                started_at = current_session["started_at"] if current_session else now
                ended_at = max(started_at, now, key=lambda timestamp: datetime.fromisoformat(timestamp.upper()))
                checkpoint = _current_handover(storage, brand, project) or {}
                changes = {
                    "started_at": started_at,
                    "ended_at": ended_at,
                    "active_brand_id": brand,
                    "active_project_id": project,
                    "objective": checkpoint.get("objective", ""),
                    "completed_work": checkpoint.get("completed_work", []) + [request["summary"]],
                    "pending_tasks": [task["id"] for task in _pending_tasks(storage, brand, project)],
                    "important_decisions": checkpoint.get("important_decisions", []),
                    "changed_records": checkpoint.get("changed_records", []),
                    "blockers": checkpoint.get("blockers", []),
                    **request,
                }
                if current_session:
                    session_record = storage.update(
                        "session", current_session["id"], changes, expected_revision=current_session["revision"], actor=actor,
                    )
                else:
                    session_record = storage.create("session", changes, actor=actor)


            handover = save_handover(
                storage,
                objective=session_record.get("objective", ""),
                completed_work=session_record.get("completed_work", []),
                important_decisions=session_record.get("important_decisions", []),
                changed_records=session_record.get("changed_records", []),
                blockers=session_record.get("blockers", []),
                next_actions=session_record["next_actions"],
                actor=actor,
            )
            sync_tasks_doc(storage.root)

        try:
            backup_info = None
            if config.get("governance", {}).get("auto_backup_on_session_end", True):
                backup_info = create_backup(storage.root, scope="data", reason="session_end")
        except (OSError, CreatorOSError, ValueError) as exc:
            raise SessionCompletionError(f"Session '{session_record['id']}' was saved. Failed while creating the backup: {exc}") from exc

        return {"session": session_record, "handover": handover, "backup": backup_info}
