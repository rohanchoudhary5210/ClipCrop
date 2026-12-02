"""Content lifecycle state machine, revision history, and human approval enforcement."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from creatoros.approval import (
    DELIVERABLE_FIELDS, assert_owner_key, confirm_owner, content_hash, content_revision, has_current_approval, sign_approval,
)
from creatoros.errors import ApprovalRequiredError, ConcurrencyError, LifecycleError, ValidationError
from creatoros.schemas import APPROVAL_GATED_STATUSES
from creatoros.storage import StorageEngine, utc_now_iso

LIFECYCLE_TRANSITIONS: dict[str, set[str]] = {
    "idea": {"research", "scripting", "archived", "cancelled"},
    "research": {"scripting", "idea", "archived", "cancelled"},
    "scripting": {"review", "research", "archived", "cancelled"},
    "review": {"approved", "revision_requested", "rejected", "archived", "cancelled"},
    "revision_requested": {"scripting", "research", "review", "archived", "cancelled"},
    "approved": {"recording", "editing", "ready", "scheduled", "revision_requested", "archived", "cancelled"},
    "recording": {"editing", "revision_requested", "archived", "cancelled"},
    "editing": {"ready", "recording", "revision_requested", "archived", "cancelled"},
    "ready": {"scheduled", "editing", "revision_requested", "archived", "cancelled"},
    "scheduled": {"ready", "revision_requested", "archived", "cancelled"},
    "published": {"analyzed", "archived"},
    "analyzed": {"archived"},
    "rejected": {"idea", "scripting", "archived"},
    "cancelled": {"idea", "archived"},
    "archived": set(),
}

def _pending_approval(notes: str = "") -> dict[str, Any]:
    return {
        "approved": False,
        "approved_by": None,
        "approved_at": None,
        "approved_revision": None,
        "authorization_source": None,
        "notes": notes,
    }


def _validate_account_copy(account: dict[str, Any], content: dict[str, Any]) -> None:
    """Check supplied account limits on publishable text, excluding spoken scripts."""
    constraints = account.get("constraints") or {}
    caption = "\n".join(text for text in (content.get("caption"), content.get("cta")) if text)
    body = "\n".join(text for text in (content.get("hook"), content.get("body"), content.get("cta")) if text)
    final_texts = [caption] if content["format"] == "short_video_script" else [body, caption]
    max_chars, hashtag_limit = constraints.get("max_chars"), constraints.get("hashtag_limit")
    if max_chars is not None and any(len(text) > max_chars for text in final_texts):
        raise ValidationError(f"Draft delivery text exceeds the account's {max_chars}-character limit.")
    if hashtag_limit is not None and any(len(re.findall(r"(?<!\w)#[^\W_][\w]*", text)) > hashtag_limit for text in final_texts):
        raise ValidationError(f"Draft delivery text exceeds the account's {hashtag_limit}-hashtag limit.")


def _require_available_account(storage: StorageEngine, account_id: str) -> dict[str, Any]:
    account = storage.read("account", account_id)
    if account.get("archived") or account.get("deleted") or account["status"] == "archived":
        raise LifecycleError(f"Account '{account_id}' is unavailable.")
    return account


def create_content(
    storage: StorageEngine,
    *,
    brand_id: str,
    account_id: str,
    title: str,
    platform: str,
    content_format: str = "post",
    body: str = "",
    hook: str = "",
    caption: str = "",
    cta: str = "",
    project_id: str | None = None,
    series_id: str | None = None,
    idea_id: str | None = None,
    tags: list[str] | None = None,
    actor: str = "system",
) -> dict[str, Any]:
    """Create a new content item in 'idea' or 'scripting' state and record initial revision."""
    if not storage.exists("brand", brand_id):
        raise ValidationError(f"Unknown brand_id '{brand_id}'.")
    if project_id:
        project = storage.read("project", project_id)
        if project.get("brand_id") != brand_id:
            raise ValidationError(f"Project '{project_id}' does not belong to brand '{brand_id}'.")

    initial_status = "scripting" if body.strip() else "idea"
    record = {
        "brand_id": brand_id,
        "account_id": account_id,
        "project_id": project_id,
        "series_id": series_id,
        "title": title.strip(),
        "platform": platform,
        "format": content_format,
        "status": initial_status,
        "hook": hook,
        "body": body,
        "caption": caption,
        "cta": cta,
        "tags": tags or [],
        "asset_paths": [],
        "scheduled_for": None,
        "approval": _pending_approval(),
        "content_revision": 1,
    }
    with storage.transaction("content_create"):
        account = _require_available_account(storage, account_id)
        if account["brand_id"] != brand_id:
            raise ValidationError(f"Account '{account_id}' does not belong to brand '{brand_id}'.")
        if idea_id:
            record["idea_id"] = idea_id
            _validate_account_copy(account, record)
        created = storage.create("content", record, actor=actor)
        _save_revision_snapshot(storage, created, changed_by=actor, note="Initial version")
        return created


def _save_revision_snapshot(
    storage: StorageEngine,
    content: dict[str, Any],
    *,
    changed_by: str,
    note: str,
) -> None:
    """Persist a ContentRevision snapshot for version history."""
    if storage.list(
        "content_revision", content_id=content["id"], content_revision_number=content["revision"],
        include_archived=True, include_deleted=True,
    ):
        return
    rev_record = {
        "content_id": content["id"],
        "brand_id": content["brand_id"],
        "content_revision_number": content["revision"],
        "snapshot": {
            "title": content.get("title", ""),
            "hook": content.get("hook", ""),
            "body": content.get("body", ""),
            "caption": content.get("caption", ""),
            "cta": content.get("cta", ""),
            "asset_paths": content.get("asset_paths", []),
            "account_id": content.get("account_id"),
            "project_id": content.get("project_id"),
            "series_id": content.get("series_id"),
            "status": content.get("status", ""),
        },
        "changed_by": changed_by,
        "change_note": note,
    }
    storage.create("content_revision", rev_record, actor=changed_by)


def _record_revocation(storage: StorageEngine, current: dict[str, Any], actor: str, reason: str) -> None:
    evidence = current.get("approval") or {}
    grant_id = evidence.get("grant_id")
    if not grant_id or not storage.exists("approval_event", grant_id):
        return
    grant = storage.read("approval_event", grant_id)
    if grant.get("event") == "granted" and grant.get("content_id") == current["id"]:
        storage.create("approval_event", {
            "content_id": current["id"], "grant_id": grant_id, "event": "revoked",
            "actor": actor, "reason": reason,
        }, actor=actor, _content_workflow=True)


def _clear_approval(record: dict[str, Any], reason: str) -> None:
    record["approval"] = _pending_approval(reason)
    record["scheduled_for"] = None


def update_content(
    storage: StorageEngine,
    content_id: str,
    updates: dict[str, Any],
    *,
    expected_revision: int | None = None,
    changed_by: str = "system",
    note: str = "Content updated",
) -> dict[str, Any]:
    """Update deliverables and atomically preserve history and revoke stale approval."""
    changes = {key: updates[key] for key in (*DELIVERABLE_FIELDS, "tags", "scheduled_for") if key in updates}
    with storage.transaction("content_update"):
        current = storage.read("content", content_id)
        changed = any(key in changes and changes[key] != current.get(key) for key in DELIVERABLE_FIELDS)
        claimed_approval = current["approval"]["approved"] or current["status"] in APPROVAL_GATED_STATUSES
        stale = claimed_approval and not has_current_approval(storage, current)
        invalidate = claimed_approval and (changed or stale)
        if current.get("deleted") or ((changed or stale) and current["status"] in {"published", "analyzed", "archived"}):
            raise LifecycleError(f"Cannot edit content in status '{current['status']}'.")

        if changed and current.get("idea_id"):
            candidate = {**current, **changes}
            _validate_account_copy(storage.read("account", candidate["account_id"]), candidate)
        changes["content_revision"] = content_revision(current) + int(changed or stale)
        if invalidate:
            _clear_approval(changes, "Approved deliverables changed or their approval could not be verified.")
            changes["status"] = "review"
        updated = storage.update(
            "content", content_id, changes, expected_revision=expected_revision, actor=changed_by, _content_workflow=True,
        )
        _save_revision_snapshot(storage, current, changed_by=changed_by, note=note)
        if invalidate:
            _record_revocation(storage, current, changed_by, "deliverables_changed" if changed else "approval_no_longer_matches")
        return updated


def transition_content(
    storage: StorageEngine,
    content_id: str,
    target_status: str,
    *,
    actor: str = "system",
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Advance the workflow, verifying or clearing approval as appropriate."""
    if target_status == "published":
        raise LifecycleError("External publishing is disabled. The local workflow stops at scheduling.")
    if target_status == "approved":
        raise ApprovalRequiredError("Use the owner approval operation to enter 'approved'.")

    with storage.transaction("content_transition"):
        current = storage.read("content", content_id)
        if current.get("deleted"):
            raise LifecycleError("Deleted content cannot advance through the workflow.")
        current_status = current["status"]
        if target_status not in LIFECYCLE_TRANSITIONS.get(current_status, set()):
            raise LifecycleError(f"Invalid transition for '{content_id}': '{current_status}' -> '{target_status}'.")
        changes = {"status": target_status}
        if target_status in APPROVAL_GATED_STATUSES:
            if not has_current_approval(storage, current):
                raise ApprovalRequiredError(f"Current owner approval is required to enter '{target_status}'.")
        elif current["approval"]["approved"] or current_status in APPROVAL_GATED_STATUSES:
            _clear_approval(changes, f"Approval cleared when content entered '{target_status}'.")
        if target_status == "archived":
            changes.update(archived=True, archived_at=utc_now_iso())
        if target_status == "scheduled":
            _require_available_account(storage, current["account_id"])
        updated = storage.update(
            "content", content_id, changes, expected_revision=expected_revision, actor=actor, _content_workflow=True,
        )
        if "approval" in changes:
            _record_revocation(storage, current, actor, f"status_changed_to_{target_status}")
        return updated


def _review_message(current: dict[str, Any], digest: str) -> str:
    fields = {field: current.get(field) for field in DELIVERABLE_FIELDS}
    return (
        f"Content {current['id']} at deliverable revision {content_revision(current)}\n"
        f"SHA-256 {digest}\n{json.dumps(fields, ensure_ascii=True, indent=2)}"
    )


def approve_content_human(
    storage: StorageEngine,
    content_id: str,
    *,
    approver_name: str,
    notes: str = "",
    owner_key: Path | None = None,
) -> dict[str, Any]:
    """Unlock the owner credential and confirm the exact content shown for review."""
    label = approver_name.strip()
    if not label:
        raise ApprovalRequiredError("An approver display label is required.")
    with storage.locked():
        current = storage.read("content", content_id)
        if current.get("deleted") or current["status"] not in {"review", "approved", "revision_requested"}:
            raise LifecycleError(f"Content '{content_id}' must be available for review before owner approval.")
        digest = content_hash(storage, current)
    key = confirm_owner(storage, owner_key, _review_message(current, digest), f"APPROVE {content_id}")
    return commit_owner_approval(storage, current, digest, key, label=label, notes=notes)


def commit_owner_approval(
    storage: StorageEngine, current: dict[str, Any], digest: str, key: Any, *, label: str, notes: str = "",
) -> dict[str, Any]:
    """Commit an owner-confirmed review snapshot with the enrolled credential."""
    content_id = current["id"]
    with storage.transaction("content_approve"):
        actual = storage.read("content", content_id)
        if actual != current or content_hash(storage, actual) != digest:
            raise ConcurrencyError(f"Content or assets for '{content_id}' changed after the review prompt.")
        if actual.get("deleted") or actual["status"] not in {"review", "approved", "revision_requested"}:
            raise LifecycleError(f"Content '{content_id}' must be available for review before owner approval.")
        evidence = sign_approval(storage, key, current, digest, label, notes)
        storage.create("approval_event", {
            "id": evidence["grant_id"], "content_id": content_id, "grant_id": evidence["grant_id"],
            "event": "granted", "actor": label, "approval": evidence,
        }, actor=label, _content_workflow=True)
        updated = storage.update("content", content_id, {
            "approval": evidence, "content_revision": content_revision(current), "status": "approved",
        }, expected_revision=current["revision"], actor=label, _content_workflow=True)
        _record_revocation(storage, current, label, "replaced_by_new_owner_grant")
        return updated


def revoke_content_human(
    storage: StorageEngine, content_id: str, *, owner_key: Path | None, actor: str,
) -> dict[str, Any]:
    """Explicitly withdraw approval using the enrolled owner credential."""
    current = storage.read("content", content_id)
    if current.get("deleted") or current["status"] not in APPROVAL_GATED_STATUSES - {"published", "analyzed"}:
        raise LifecycleError(f"Content '{content_id}' has no active approval to revoke.")
    key = confirm_owner(storage, owner_key, f"Withdraw approval for {content_id}.", f"REVOKE {content_id}")
    return commit_owner_revocation(storage, current, key, actor=actor)


def commit_owner_revocation(
    storage: StorageEngine, current: dict[str, Any], key: Any, *, actor: str, digest: str | None = None,
) -> dict[str, Any]:
    """Withdraw owner approval for the unchanged item."""
    content_id = current["id"]
    with storage.transaction("content_revoke"):
        actual = storage.read("content", content_id)
        if actual != current or (digest is not None and content_hash(storage, actual) != digest):
            raise ConcurrencyError(f"Content or assets for '{content_id}' changed after the revocation prompt.")
        if actual.get("deleted") or actual["status"] not in APPROVAL_GATED_STATUSES - {"published", "analyzed"}:
            raise LifecycleError(f"Content '{content_id}' has no active approval to revoke.")
        assert_owner_key(storage, key)
        changes = {"status": "review"}
        _clear_approval(changes, "Approval withdrawn by the owner.")
        updated = storage.update(
            "content", content_id, changes, expected_revision=current["revision"], actor=actor, _content_workflow=True,
        )
        _record_revocation(storage, current, actor, "owner_revoked")
        return updated


def delete_content(storage: StorageEngine, content_id: str, *, actor: str, reason: str) -> dict[str, Any]:
    with storage.transaction("content_delete"):
        current = storage.read("content", content_id)
        changes = {"status": "archived", "archived": True, "deleted": True, "deleted_at": utc_now_iso()}
        if reason:
            changes["delete_reason"] = reason
        _clear_approval(changes, "Content deleted.")
        updated = storage.update("content", content_id, changes, actor=actor, _content_workflow=True)
        _record_revocation(storage, current, actor, "content_deleted")
        return updated


def search_content(
    storage: StorageEngine,
    *,
    query: str = "",
    brand_id: str | None = None,
    project_id: str | None = None,
    account_id: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """Filter and search content items without leaking across brands when brand_id is specified."""
    items = storage.list("content", brand_id=brand_id, project_id=project_id, account_id=account_id, status=status)
    if not query.strip():
        return items
    q = query.lower().strip()
    return [
        item for item in items
        if q in item.get("title", "").lower()
        or q in item.get("body", "").lower()
        or q in item.get("hook", "").lower()
        or any(q in t.lower() for t in item.get("tags", []))
    ]
