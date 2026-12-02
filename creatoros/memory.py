"""Local memory capture, scoped search, and explainable context retrieval."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Any

from creatoros.errors import ValidationError
from creatoros.storage import StorageEngine, utc_now_iso

MEMORY_SCOPES = ("global", "brand", "project", "account")
_SCOPE_FIELDS = ("scope", "brand_id", "project_id", "account_id")
_STOP_WORDS = frozenset("a an and are as at by for from in is it of on or that the this to with you your".split())


def _scope_key(record: dict[str, Any]) -> tuple[str | None, ...]:
    return tuple(record.get(field) or None for field in _SCOPE_FIELDS)


def add_memory(
    storage: StorageEngine,
    *,
    summary: str,
    scope: str = "brand",
    kind: str = "learning",
    brand_id: str | None = None,
    project_id: str | None = None,
    account_id: str | None = None,
    provenance: str = "user_session",
    confidence: float = 0.9,
    tags: list[str] | None = None,
    related_ids: list[str] | None = None,
    actor: str = "system",
) -> dict[str, Any]:
    """Save a note with ordinary provenance, without claiming user confirmation."""
    if not 0 <= confidence <= 1:
        raise ValidationError("Memory confidence must be between 0 and 1.")
    record = {
        "scope": scope, "brand_id": brand_id, "project_id": project_id,
        "kind": kind, "summary": summary.strip(), "provenance": provenance,
        "confidence": confidence, "tags": tags or [], "related_ids": related_ids or [],
    }
    if account_id is not None:
        record["account_id"] = account_id
    return storage.create("memory", record, actor=actor)


def remember_user_feedback(
    storage: StorageEngine,
    *,
    summary: str,
    evidence: str,
    source_ref: str | None = None,
    scope: str = "brand",
    kind: str = "preference",
    brand_id: str | None = None,
    project_id: str | None = None,
    account_id: str | None = None,
    tags: list[str] | None = None,
    related_ids: list[str] | None = None,
    replaces_id: str | None = None,
    actor: str = "system",
) -> dict[str, Any]:
    """Capture an explicitly confirmed preference or feedback with minimal evidence."""
    evidence = evidence.strip()
    if not 1 <= len(evidence) <= 500:
        raise ValidationError("Provide between 1 and 500 characters of user confirmation evidence.")
    if kind not in {"preference", "feedback"}:
        raise ValidationError("Confirmed memory must be a preference or feedback.")
    record = {
        "scope": scope, "brand_id": brand_id, "project_id": project_id, "account_id": account_id,
        "kind": kind, "summary": summary.strip(), "provenance": "user_confirmation",
        "confidence": 1.0, "tags": tags or [], "related_ids": related_ids or [],
    }
    if replaces_id:
        record["replaces_id"] = replaces_id
    confirmation = {"evidence": evidence}
    if source_ref and source_ref.strip():
        confirmation["source_ref"] = source_ref.strip()

    with storage.locked():
        for existing in storage.list("memory", scope=scope):
            stored_confirmation = existing.get("confirmation") or {}
            if all(existing.get(key) == value for key, value in record.items()) and all(
                stored_confirmation.get(key) == confirmation.get(key) for key in ("evidence", "source_ref")
            ):
                return existing

        record["confirmation"] = {**confirmation, "confirmed_at": utc_now_iso()}
        if not replaces_id:
            return storage.create("memory", record, actor=actor)

        previous = storage.read("memory", replaces_id)
        if previous.get("archived") or previous.get("deleted"):
            raise ValidationError(f"Memory '{replaces_id}' is already inactive.")
        if _scope_key(previous) != _scope_key(record) or previous["kind"] != kind:
            raise ValidationError("A correction must retain the original memory's scope and kind.")
        with storage.transaction("memory_correction"):
            replacement = storage.create("memory", record, actor=actor)
            storage.archive("memory", replaces_id, actor=actor)
            return replacement


def resolve_memory_scope(
    storage: StorageEngine, *, brand_id: str | None = None,
    project_id: str | None = None, account_id: str | None = None,
) -> tuple[str, str | None, str | None]:
    """Resolve active defaults or explicit selectors, rejecting conflicting owners."""
    if not any((brand_id, project_id, account_id)):
        active = storage.load_config()["system"]
        brand_id = active.get("active_brand_id") or None
        project_id = active.get("active_project_id") or None
    owners = {brand_id} if brand_id else set()
    if project_id:
        owners.add(storage.read("project", project_id)["brand_id"])
    if account_id:
        owners.add(storage.read("account", account_id)["brand_id"])
    if len(owners) > 1:
        raise ValidationError("The selected project and account must belong to the selected brand.")
    return next(iter(owners), ""), project_id, account_id


def search_memories(
    storage: StorageEngine,
    *,
    query: str = "",
    brand_id: str | None = None,
    project_id: str | None = None,
    account_id: str | None = None,
    scope: str | None = None,
    kind: str | None = None,
    tag: str | None = None,
    include_archived: bool = False,
    include_global: bool = True,
) -> list[dict[str, Any]]:
    """Search applicable records without ranking their relevance."""
    if project_id or account_id:
        brand_id, project_id, account_id = resolve_memory_scope(
            storage, brand_id=brand_id, project_id=project_id, account_id=account_id,
        )
    results: list[dict[str, Any]] = []
    q = _normalized(query)
    for mem in storage.list("memory", include_archived=include_archived):
        if mem["scope"] == "global":
            if not include_global or any(mem.get(field) for field in _SCOPE_FIELDS[1:]):
                continue
        elif brand_id is not None and mem.get("brand_id") != brand_id:
            continue
        if mem.get("project_id") and (brand_id is not None or project_id is not None) and mem["project_id"] != project_id:
            continue
        if mem.get("account_id") and mem["account_id"] != account_id:
            continue
        if scope is not None and mem["scope"] != scope:
            continue
        if kind is not None and mem["kind"] != kind:
            continue
        if tag is not None and tag not in mem.get("tags", []):
            continue
        searchable = " ".join([mem["summary"], mem.get("provenance", ""), *mem.get("tags", [])])
        if q and q not in _normalized(searchable):
            continue
        results.append(mem)
    return results


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _terms(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", _normalized(text))) - _STOP_WORDS


def get_compact_context(
    storage: StorageEngine,
    *,
    brand_id: str,
    project_id: str | None = None,
    account_id: str | None = None,
    query: str = "",
    related_ids: list[str] | None = None,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Rank scoped memories using related IDs, lexical matches, and stable tie-breakers."""
    if not 1 <= limit <= 50:
        raise ValidationError("Memory context limit must be between 1 and 50.")
    candidates = search_memories(storage, brand_id=brand_id or "", project_id=project_id, account_id=account_id)
    goal_terms = _terms(query)
    related = set(related_ids or [])
    ranked = []
    for memory in candidates:
        summary_hits = goal_terms & _terms(memory["summary"])
        tag_hits = goal_terms & _terms(" ".join(memory.get("tags", [])))
        related_hits = related & set(memory.get("related_ids", []))
        confirmed = bool(memory.get("confirmation"))
        matched = bool(summary_hits or tag_hits or related_hits)
        if not matched and (goal_terms or related) and not (confirmed and memory["kind"] == "preference"):
            continue

        specificity = sum(bool(memory.get(field)) for field in _SCOPE_FIELDS[1:])
        created_at = datetime.fromisoformat(memory["created_at"].upper()).timestamp()
        priority = (
            -len(related_hits), -(len(summary_hits) + 2 * len(tag_hits)), -specificity,
            -int(confirmed), -memory["confidence"], -created_at, memory["id"],
        )
        if related_hits:
            reason = "Linked to requested records"
        elif matched:
            reason = "Matched goal terms"
        elif confirmed and memory["kind"] == "preference":
            reason = "Confirmed preference for this scope"
        else:
            reason = "Applicable context for this scope"
        ranked.append((priority, {
            **{key: memory.get(key) for key in (
                "id", "scope", "kind", "summary", "confidence", "provenance", "confirmation",
                "brand_id", "project_id", "account_id",
            )},
            "tags": memory.get("tags", []),
            "related_ids": memory.get("related_ids", []),
            "retrieval": {
                "reason": reason,
                "matched_terms": sorted(summary_hits | tag_hits),
                "matched_related_ids": sorted(related_hits),
            },
        }))
    ranked.sort(key=lambda item: item[0])
    return [memory for _, memory in ranked[:limit]]
