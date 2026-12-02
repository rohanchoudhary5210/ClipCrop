"""Schema migration utilities (v1.0.0 -> v2.0.0) with automatic pre-migration backup."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from creatoros import SCHEMA_VERSION, __version__
from creatoros.backups import create_backup
from creatoros.errors import ValidationError
from creatoros.schemas import APPROVAL_GATED_STATUSES, ENTITY_SPECS, assert_valid_record, check_referential_integrity
from creatoros.storage import StorageEngine, safe_resolve, utc_now_iso

_CONTENT_STATUS_MAP = {
    "draft": "scripting",
    "briefed": "scripting",
    "ready_for_review": "review",
}

_TASK_STATUS_MAP = {
    "pending": "backlog",
    "done": "completed",
}

_MEMORY_KIND_MAP = {
    "voice_feedback": "feedback",
    "audience_insight": "observation",
    "platform_learning": "learning",
    "workflow_note": "learning",
}


def migrate_record(entity_type: str, record: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Migrate a single record to SCHEMA_VERSION (2.0.0). Returns (updated, changed)."""
    if record.get("schema_version") == SCHEMA_VERSION:
        return _retire_legacy_approval(record) if entity_type == "content" else (record, False)
    if record.get("schema_version") not in (None, "1.0.0"):
        raise ValidationError(f"Unsupported schema version '{record['schema_version']}' for '{record.get('id')}'.")

    rec = dict(record)
    rec["schema_version"] = SCHEMA_VERSION
    rec.setdefault("revision", 1)
    rec.setdefault("archived", False)
    rec.setdefault("deleted", False)

    if entity_type == "content":
        rec["status"] = _CONTENT_STATUS_MAP.get(rec.get("status", ""), rec.get("status", "idea"))
        approval = dict(rec.get("approval") or {})
        approval.setdefault("approved", False)
        approval.setdefault("approved_by", None)
        approval.setdefault("approved_at", None)
        approval.setdefault("approved_revision", None)
        approval.setdefault("authorization_source", None)
        rec["approval"] = approval
        rec, _ = _retire_legacy_approval(rec)

    elif entity_type == "task":
        rec["status"] = _TASK_STATUS_MAP.get(rec.get("status", ""), rec.get("status", "backlog"))
        rec.setdefault("dependencies", [])
        rec.setdefault("expected_deliverables", [])
        rec.setdefault("review_required", False)
        rec.setdefault("activity_history", [])

    elif entity_type == "memory":
        rec.setdefault("scope", "project" if rec.get("project_id") else "brand" if rec.get("brand_id") else "global")
        old_cat = rec.pop("category", None)
        rec.setdefault("kind", _MEMORY_KIND_MAP.get(old_cat or "", "learning"))
        rec.setdefault("provenance", rec.pop("source", "migrated-v1"))
        rec.setdefault("confidence", 0.9)
        rec.setdefault("related_ids", [])

    return rec, True


def _retire_legacy_approval(record: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    approval = record.get("approval") or {}
    if approval.get("authorization_source") == "owner_signature" or (
        not approval.get("approved") and record.get("status") not in APPROVAL_GATED_STATUSES
    ):
        return record, False
    if record["status"] in {"published", "analyzed"}:
        raise ValidationError(f"Historical content '{record['id']}' lacks signed approval. Preserve and review its history before migrating.")
    updated = {
        **record, "legacy_approval": approval, "status": "review", "scheduled_for": None,
        "revision": record["revision"] + 1, "updated_at": utc_now_iso(),
        "approval": {
            "approved": False, "approved_by": None, "approved_at": None, "approved_revision": None,
            "authorization_source": None, "notes": "Previous approval requires fresh owner confirmation.",
        },
    }
    return updated, True


def migrate_workspace(root: Path, *, create_pre_backup: bool = True) -> dict[str, Any]:
    """Migrate all existing v1 records in data/ to v2.0.0 safely."""
    storage = StorageEngine(root)
    root = storage.root
    with storage.locked():
        loaded = storage.load_all_entities()
        pending = {}
        for entity_type, records in loaded.items():
            for record_id, record in records.items():
                updated, changed = migrate_record(entity_type, record)
                assert_valid_record(root, entity_type, updated)
                records[record_id] = updated
                if changed:
                    pending[safe_resolve(root, Path("data") / ENTITY_SPECS[entity_type].data_dir / f"{record_id}.json")] = updated
        errors = check_referential_integrity(loaded, storage=storage)
        if errors:
            raise ValidationError("\n".join(errors))
        migrated_files = [path.relative_to(root).as_posix() for path in pending]

        config = storage.load_config()
        version = config["system"].get("schema_version")
        if version not in (None, "1.0.0", SCHEMA_VERSION):
            raise ValidationError(f"Unsupported workspace schema version '{version}'.")
        if version != SCHEMA_VERSION or config["system"].get("version") != __version__:
            config["system"].update(schema_version=SCHEMA_VERSION, version=__version__)
            pending[safe_resolve(root, "config.json")] = config

        backup_info = create_backup(root, scope="data", reason="pre-migration") if pending and create_pre_backup else None
        with storage.transaction("schema_migration"):
            for path, updated in pending.items():
                storage.write_json(path, updated)

    return {
        "schema_version": SCHEMA_VERSION,
        "migrated_count": len(migrated_files),
        "migrated_files": migrated_files,
        "backup": backup_info,
        "migrated_at": utc_now_iso(),
    }
