"""Resolve and switch active CreatorOS context."""

from typing import Any

from creatoros.errors import ValidationError
from creatoros.storage import StorageEngine


def switch_context(
    storage: StorageEngine, *, brand_id: str | None = None, project_id: str | None = None,
) -> dict[str, str]:
    with storage.locked():
        config = storage.load_config()
        system = config["system"]
        previous_brand = system.get("active_brand_id") or ""
        brand = previous_brand if brand_id is None else brand_id
        project = (system.get("active_project_id") or "") if brand == previous_brand else ""
        if project_id is not None:
            project = project_id
            if project and brand_id is None and not brand:
                brand = storage.read("project", project)["brand_id"]
        if brand:
            record = storage.read("brand", brand)
            if record.get("deleted") or record.get("archived") or record.get("status") == "archived":
                raise ValidationError(f"Brand '{brand}' is archived or deleted.")
        if project:
            record = storage.read("project", project)
            if record.get("brand_id") != brand or record.get("deleted") or record.get("status") == "archived" or record.get("archived"):
                raise ValidationError(f"Project '{project}' is outside the active brand or unavailable.")
        result = {"active_brand_id": brand, "active_project_id": project}
        system.update(result)
        storage.save_config(config)
        storage.append_activity("context_switched", result)
        return result


def in_scope(record: dict[str, Any], brand: str, project: str) -> bool:
    """Include workspace-wide and brand-wide context, plus the active project's records."""
    return (record.get("brand_id") or "") in ("", brand) and (record.get("project_id") or "") in ("", project)


def check_active_scope(storage: StorageEngine, entity_type: str, record_id: str) -> None:
    context = storage.load_config()["system"]
    brand = context.get("active_brand_id") or ""
    project = context.get("active_project_id") or ""
    if brand and not in_scope(storage.read(entity_type, record_id), brand, project):
        raise ValidationError(f"The requested {entity_type} is outside the active brand/project. Switch context first.")
