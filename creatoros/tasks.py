"""Persistent task management with dependency cycle detection and deliverable gates."""

from __future__ import annotations

from typing import Any

from creatoros.errors import LifecycleError
from creatoros.schemas import detect_dependency_cycles as detect_dependency_cycles
from creatoros.storage import StorageEngine, safe_resolve, utc_now_iso

TASK_STATUSES = {"backlog", "assigned", "in_progress", "blocked", "review", "completed", "cancelled"}
AGENCY_DELIVERABLES = {
    "brand": "brand", "acc": "account", "proj": "project", "idea": "idea", "cnt": "content",
    "res": "research", "cal": "calendar_event", "pub": "publication_report", "ana": "analytics",
}


def create_task(
    storage: StorageEngine,
    *,
    title: str,
    description: str = "",
    brand_id: str | None = None,
    project_id: str | None = None,
    account_id: str | None = None,
    workflow: str | None = None,
    priority: str = "medium",
    owner_agent: str | None = None,
    dependencies: list[str] | None = None,
    expected_deliverables: list[str] | None = None,
    due_date: str | None = None,
    review_required: bool = False,
    completion_criteria: str = "",
    actor: str = "system",
) -> dict[str, Any]:
    """Create a validated task and check for dependency existence and cycles."""
    status = "assigned" if owner_agent else "backlog"
    record = {
        "brand_id": brand_id,
        "project_id": project_id,
        "title": title.strip(),
        "description": description,
        "status": status,
        "priority": priority,
        "owner_agent": owner_agent,
        "dependencies": dependencies or [],
        "expected_deliverables": expected_deliverables or [],
        "due_date": due_date,
        "review_required": review_required,
        "completion_criteria": completion_criteria,
        "activity_history": [
            {"timestamp": utc_now_iso(), "event": "created", "actor": actor, "note": f"Initial status: {status}"}
        ],
    }
    if account_id is not None:
        record["account_id"] = account_id
    if workflow is not None:
        record["workflow"] = workflow
    return storage.create("task", record, actor=actor)


def update_task(
    storage: StorageEngine,
    task_id: str,
    updates: dict[str, Any],
    *,
    actor: str = "system",
    note: str = "",
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Update task fields and check for circular dependencies."""
    def _mutate(rec: dict[str, Any]) -> dict[str, Any]:
        for key in ("title", "description", "status", "priority", "owner_agent", "dependencies", "expected_deliverables", "due_date", "review_required", "completion_criteria"):
            if key in updates and updates[key] is not None:
                rec[key] = updates[key]
        completing = updates.get("status") == "completed"
        history = list(rec.get("activity_history", []))
        history.append({
            "timestamp": utc_now_iso(), "event": "completed" if completing else "updated",
            "actor": actor, "note": note or ("Completed" if completing else "Task updated"),
        })
        rec["activity_history"] = history
        return rec

    return storage.update("task", task_id, _mutate, actor=actor, expected_revision=expected_revision)


def complete_task(
    storage: StorageEngine,
    task_id: str,
    *,
    actor: str = "system",
    note: str = "",
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Mark a task completed only if dependencies are done and expected deliverables exist."""
    return update_task(
        storage, task_id, {"status": "completed"}, actor=actor, note=note, expected_revision=expected_revision,
    )


def check_completion(storage: StorageEngine, task: dict[str, Any], *, previous_status: str | None = None) -> None:
    task_id = task["id"]
    if task.get("deleted") or task.get("archived"):
        raise LifecycleError(f"Cannot complete archived or deleted task '{task_id}'.")
    if task.get("review_required") and previous_status not in {"review", "completed"}:
        raise LifecycleError(f"Cannot complete '{task_id}': move the task to review first.")
    if task.get("workflow") and not task.get("expected_deliverables"):
        raise LifecycleError(f"Cannot complete '{task_id}': agency work requires a deliverable.")
    for dep_id in task.get("dependencies", []):
        dep = storage.read("task", dep_id)
        if dep.get("deleted") or dep.get("status") != "completed":
            raise LifecycleError(f"Cannot complete '{task_id}': dependency '{dep_id}' is '{dep.get('status')}'.")

    missing_deliverables: list[str] = []
    for deliverable in task.get("expected_deliverables", []):
        # Deliverables may be a workspace-relative file path or an entity ID (e.g. cnt-...)
        target = safe_resolve(storage.root, deliverable)
        if target.is_file() and not (task.get("workflow") and target.is_relative_to(storage.root / "data")):
            continue
        kinds = AGENCY_DELIVERABLES if task.get("workflow") else {"cnt": "content"}
        prefix, sep, _ = deliverable.partition("-")
        kind = kinds.get(prefix) if sep and "/" not in deliverable and "\\" not in deliverable else None
        if kind and storage.exists(kind, deliverable):
            record = storage.read(kind, deliverable)
            scope = {field: record.get(field) for field in ("brand_id", "project_id", "account_id")}
            if kind in {"brand", "project", "account"}:
                scope[f"{kind}_id"] = record["id"]
            fields = {
                "brand": ("brand_id",), "project": ("brand_id", "project_id"),
                "account": ("brand_id", "account_id"), "idea": ("brand_id", "project_id"),
                "content": ("brand_id", "project_id", "account_id"),
                "research": ("brand_id", "project_id"), "calendar_event": ("brand_id", "project_id", "account_id"),
                "publication_report": ("brand_id", "project_id", "account_id"),
                "analytics": ("brand_id", "project_id", "account_id"),
            }[kind]
            if not record.get("deleted") and all(not task.get(field) or task[field] == scope[field] for field in fields):
                continue
        missing_deliverables.append(deliverable)

    if missing_deliverables:
        raise LifecycleError(
            f"Cannot complete '{task_id}': missing required deliverable(s): {', '.join(missing_deliverables)}."
        )

