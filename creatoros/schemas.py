"""Schema registry, full JSON Schema validation, and referential integrity checks."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import TYPE_CHECKING, Any

from creatoros import SCHEMA_VERSION
from creatoros.errors import DegradedEnvironmentError, ValidationError

if TYPE_CHECKING:
    from creatoros.storage import StorageEngine

try:
    import jsonschema
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:  # pragma: no cover - tested via explicit degraded check
    jsonschema = None  # type: ignore[assignment]
    Draft202012Validator = None  # type: ignore[assignment,misc]


@dataclass(frozen=True)
class EntitySpec:
    entity_type: str
    data_dir: str
    schema_file: str
    id_prefix: str


ENTITY_SPECS: dict[str, EntitySpec] = {
    "brand": EntitySpec("brand", "brands", "brand.schema.json", "brand"),
    "account": EntitySpec("account", "accounts", "account.schema.json", "acc"),
    "project": EntitySpec("project", "projects", "project.schema.json", "proj"),
    "content": EntitySpec("content", "content", "content.schema.json", "cnt"),
    "task": EntitySpec("task", "tasks", "task.schema.json", "task"),
    "memory": EntitySpec("memory", "memories", "memory.schema.json", "mem"),
    "decision": EntitySpec("decision", "decisions", "decision.schema.json", "dec"),
    "session": EntitySpec("session", "sessions", "session.schema.json", "sess"),
    "idea": EntitySpec("idea", "ideas", "idea.schema.json", "idea"),
    "series": EntitySpec("series", "series", "series.schema.json", "ser"),
    "calendar_event": EntitySpec("calendar_event", "calendar", "calendar_event.schema.json", "cal"),
    "research": EntitySpec("research", "research", "research.schema.json", "res"),
    "competitor": EntitySpec("competitor", "competitors", "competitor.schema.json", "comp"),
    "analytics": EntitySpec("analytics", "analytics", "analytics.schema.json", "ana"),
    "agent_activity": EntitySpec("agent_activity", "agent_activity", "agent_activity.schema.json", "act"),
    "content_revision": EntitySpec("content_revision", "revisions", "content_revision.schema.json", "rev"),
    "approval_event": EntitySpec("approval_event", "approval_events", "approval_event.schema.json", "apv"),
    "publication_report": EntitySpec("publication_report", "publication_reports", "publication_report.schema.json", "pub"),
    "reel_type": EntitySpec("reel_type", "reel_types", "reel_type.schema.json", "rtype"),
    "reel_job": EntitySpec("reel_job", "reel_jobs", "reel_job.schema.json", "rjob"),
}


def ensure_jsonschema_available() -> None:
    """Fail loudly if jsonschema is not installed in the active environment."""
    if jsonschema is None or Draft202012Validator is None:
        raise DegradedEnvironmentError(
            "DEGRADED ENVIRONMENT: 'jsonschema' is not installed. "
            "Full schema validation is unavailable. Run scripts/setup.ps1 or install into .venv."
        )


def load_schema(root: Path, entity_type: str) -> dict[str, Any]:
    """Load the schema for an entity or for the handover checkpoint."""
    if entity_type == "handover":
        filename = "handover.schema.json"
    elif entity_type in ENTITY_SPECS:
        filename = ENTITY_SPECS[entity_type].schema_file
    else:
        raise ValidationError(f"Unknown entity type: '{entity_type}'")
    schema_path = root / "schemas" / filename
    if not schema_path.is_file():
        raise ValidationError(f"Missing schema file: {schema_path}")
    ensure_jsonschema_available()
    try:
        with schema_path.open("r", encoding="utf-8") as handle:
            schema = json.load(handle)
        Draft202012Validator.check_schema(schema)
    except (json.JSONDecodeError, UnicodeError, jsonschema.SchemaError) as exc:
        raise ValidationError(f"Invalid schema file '{schema_path}': {exc.message if hasattr(exc, 'message') else exc}") from exc
    return schema


def validate_record(root: Path, entity_type: str, record: dict[str, Any]) -> list[str]:
    """Validate a single record against its JSON Schema using Draft 2020-12."""
    ensure_jsonschema_available()
    schema = load_schema(root, entity_type)
    checker = FormatChecker()
    checker.checks("date-time", raises=ValueError)(_is_datetime)
    validator = Draft202012Validator(schema, format_checker=checker)
    errors: list[str] = []
    for err in sorted(validator.iter_errors(record), key=lambda e: tuple(map(str, e.path))):
        path = ".".join(str(p) for p in err.path) or "$"
        errors.append(f"{path}: {err.message}")
    if entity_type != "handover" and isinstance(record, dict) and record.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version: expected '{SCHEMA_VERSION}'")
    return errors


def _is_datetime(value: Any) -> bool:
    if not isinstance(value, str):
        return True
    if not re.fullmatch(r"\d{4}-\d\d-\d\d[Tt]\d\d:\d\d:\d\d(?:\.\d+)?(?:[Zz]|[+-](?:[01]\d|2[0-3]):[0-5]\d)", value):
        return False
    datetime.fromisoformat(value.upper())
    return True


def assert_valid_record(root: Path, entity_type: str, record: dict[str, Any]) -> None:
    """Raise ValidationError if record fails schema validation."""
    errors = validate_record(root, entity_type, record)
    if errors:
        raise ValidationError(
            f"Schema validation failed for {entity_type}:\n"
            + "\n".join(f"  - {e}" for e in errors)
        )


APPROVAL_GATED_STATUSES = {"approved", "recording", "editing", "ready", "scheduled", "published", "analyzed"}


def detect_dependency_cycles(tasks: dict[str, dict[str, Any]]) -> list[str]:
    """Find circular task dependencies without recursing through the task graph."""
    try:
        TopologicalSorter({key: task.get("dependencies", []) for key, task in tasks.items()}).prepare()
    except CycleError as exc:
        return [" -> ".join(exc.args[1])]
    return []


def check_referential_integrity(
    loaded: dict[str, dict[str, dict[str, Any]]], *, storage: StorageEngine,
) -> list[str]:
    """Verify references, ownership, and approval across a candidate workspace."""
    errors: list[str] = []
    open_sessions: dict[tuple[str, str], str] = {}
    from creatoros.approval import has_current_approval, verify_grant

    events = loaded.get("approval_event", {})
    for kind, records in loaded.items():
        for record_id, record in records.items():
            label = f"{kind} '{record_id}'"
            prefix = "active_" if kind in {"session", "handover", "workspace"} else ""
            brand_id = record.get(f"{prefix}brand_id")
            project_id = record.get(f"{prefix}project_id")
            if brand_id and brand_id not in loaded.get("brand", {}):
                errors.append(f"{label}: unknown brand_id '{brand_id}'")

            if kind == "session" and record.get("ended_at") is None and not (record.get("archived") or record.get("deleted")):
                scope = (brand_id, project_id)
                existing = open_sessions.setdefault(scope, record_id)
                if existing != record_id:
                    errors.append(f"{label}: another session '{existing}' is already open in this brand/project")

            references = (
                ("project", project_id), ("account", record.get("account_id")),
                ("series", record.get("series_id")), ("content", record.get("content_id")),
                ("content", record.get("promoted_content_id")),
                ("idea", record.get("idea_id")), ("publication_report", record.get("publication_report_id")),
                ("reel_type", record.get("reel_type_id")),
            )
            for target_kind, target_id in references:
                if not target_id:
                    continue
                target = loaded.get(target_kind, {}).get(target_id)
                if target is None:
                    errors.append(f"{label}: unknown {target_kind} '{target_id}'")
                    continue
                if (brand_id or target_kind == "project") and target.get("brand_id") != brand_id:
                    errors.append(f"{label}: {target_kind} '{target_id}' belongs to a different brand")
                if kind in {"content", "idea", "calendar_event"} and target_kind in {"series", "content"}:
                    if target.get("project_id") != project_id:
                        errors.append(f"{label}: {target_kind} '{target_id}' belongs to a different project")
                if target_kind == "idea" and target.get("project_id") != project_id:
                    errors.append(f"{label}: idea '{target_id}' belongs to a different project")
                if target_kind == "content" and kind in {"calendar_event", "publication_report", "analytics"}:
                    if record.get("account_id") and target.get("account_id") != record["account_id"]:
                        errors.append(f"{label}: content '{target_id}' belongs to a different account")
                    if kind == "publication_report" and target.get("project_id") != project_id:
                        errors.append(f"{label}: content '{target_id}' belongs to a different project")
                if target_kind == "publication_report" and any(
                    record.get(field) != target.get(field)
                    for field in ("brand_id", "project_id", "account_id", "content_id", "platform")
                ):
                    errors.append(f"{label}: publication report '{target_id}' has a different destination or content item")
                if record.get("platform") and target.get("platform") and record["platform"] != target["platform"]:
                    errors.append(f"{label}: platform differs from {target_kind} '{target_id}'")

            if kind == "idea":
                for finding_id in record.get("research_ids", []):
                    finding = loaded.get("research", {}).get(finding_id)
                    if not finding or finding.get("brand_id") != brand_id or finding.get("project_id") not in (None, project_id):
                        errors.append(f"{label}: research '{finding_id}' is missing or outside its scope")
            if kind == "calendar_event" and record.get("approval_grant_id"):
                grant = events.get(record["approval_grant_id"])
                if not grant or grant.get("event") != "granted" or grant.get("content_id") != record.get("content_id"):
                    errors.append(f"{label}: the approval grant belongs to a different or missing content record")

            if kind == "task":
                if record.get("account_id") and not brand_id:
                    errors.append(f"{label}: an account-scoped task requires a brand_id")
                for dependency in record.get("dependencies", []):
                    target = loaded.get("task", {}).get(dependency)
                    if target is None:
                        errors.append(f"{label}: unknown dependency '{dependency}'")
                    elif any(
                        target.get(field) and target[field] != record.get(field)
                        for field in ("brand_id", "project_id", "account_id")
                    ):
                        errors.append(f"{label}: dependency '{dependency}' is outside its scope")

            if kind == "memory":
                scope = record.get("scope")
                account_id = record.get("account_id")
                valid_scope = {
                    "global": not (brand_id or project_id or account_id),
                    "brand": bool(brand_id) and not (project_id or account_id),
                    "project": bool(brand_id and project_id) and not account_id,
                    "account": bool(brand_id and account_id),
                }.get(scope)
                if not valid_scope:
                    errors.append(f"{label}: brand/project/account IDs do not match scope '{scope}'")
                previous_id = record.get("replaces_id")
                if previous_id:
                    previous = records.get(previous_id)
                    if previous_id == record_id or previous is None or any(
                        (previous.get(field) or None) != (record.get(field) or None)
                        for field in ("scope", "brand_id", "project_id", "account_id", "kind")
                    ):
                        errors.append(f"{label}: replacement must refer to another memory in the same scope and kind")

            if kind == "content" and (
                record.get("status") in APPROVAL_GATED_STATUSES or (record.get("approval") or {}).get("approved") is True
            ) and not has_current_approval(storage, record, events):
                errors.append(f"{label}: valid owner approval matching the current content revision and hash is required")
            if kind == "approval_event":
                if record.get("event") == "granted":
                    evidence = record.get("approval", {})
                    if record_id != record.get("grant_id") or evidence.get("grant_id") != record_id or not verify_grant(
                        storage, record["content_id"], evidence,
                    ):
                        errors.append(f"{label}: invalid owner approval signature or grant ID")
                else:
                    grant = events.get(record.get("grant_id"))
                    if not grant or grant.get("event") != "granted" or grant.get("content_id") != record.get("content_id"):
                        errors.append(f"{label}: revocation must reference a grant for the same content")

    for cycle in detect_dependency_cycles(loaded.get("task", {})):
        errors.append(f"Circular task dependency detected: {cycle}")
    return errors
