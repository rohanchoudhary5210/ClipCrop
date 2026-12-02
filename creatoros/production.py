"""Scoped research, drafting, scheduling, and manually sourced performance records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from creatoros.approval import content_revision, has_current_approval
from creatoros.errors import ApprovalRequiredError, LifecycleError, ValidationError
from creatoros.lifecycle import create_content, transition_content, update_content
from creatoros.storage import StorageEngine, safe_resolve, utc_now_iso

METRICS = ("impressions", "likes", "comments", "shares", "saves", "clicks")


@dataclass(frozen=True)
class ProductionScope:
    brand_id: str | None
    project_id: str | None = None
    account_id: str | None = None

    def matches(self, record: dict[str, Any]) -> bool:
        return bool(self.brand_id) and (
            record.get("brand_id") == self.brand_id
            and (record.get("project_id") or None) in (None, self.project_id)
            and (not self.account_id or record.get("account_id") in (None, self.account_id))
        )

    def require_brand(self) -> str:
        if not self.brand_id:
            raise ValidationError("Select an active brand or pass --brand before writing production records.")
        return self.brand_id


def resolve_production_scope(
    storage: StorageEngine, *, brand_id: str | None = None, project_id: str | None = None,
    account_id: str | None = None,
) -> ProductionScope:
    """Match explicit selectors, or use the workspace's active brand and project."""
    if not any((brand_id, project_id, account_id)):
        active = storage.load_config()["system"]
        brand_id, project_id = active.get("active_brand_id") or None, active.get("active_project_id") or None
    owners = {brand_id} if brand_id else set()
    for kind, record_id in (("project", project_id), ("account", account_id)):
        if record_id:
            owners.add(_available(storage, kind, record_id)["brand_id"])
    if len(owners) > 1:
        raise ValidationError("The selected project and account must belong to the selected brand.")
    brand = next(iter(owners), None)
    if brand:
        _available(storage, "brand", brand)
    return ProductionScope(brand, project_id, account_id)


def _available(storage: StorageEngine, kind: str, record_id: str) -> dict[str, Any]:
    record = storage.read(kind, record_id)
    if record.get("archived") or record.get("deleted") or record.get("status") == "archived":
        raise LifecycleError(f"{kind.replace('_', ' ').title()} '{record_id}' is unavailable.")
    return record


def _scoped(storage: StorageEngine, scope: ProductionScope, kind: str, record_id: str) -> dict[str, Any]:
    record = _available(storage, kind, record_id)
    if not scope.matches(record):
        raise ValidationError(f"Record '{record_id}' is outside the selected brand, project or account.")
    return record


def archive_account(
    storage: StorageEngine, account_id: str, *, brand_id: str, expected_revision: int | None = None,
    actor: str = "system",
) -> dict[str, Any]:
    """Retire a brand's destination while preserving records linked to it."""
    with storage.locked():
        scope = resolve_production_scope(storage, brand_id=brand_id)
        _scoped(storage, scope, "account", account_id)
        return storage.archive("account", account_id, expected_revision=expected_revision, actor=actor)


def list_records(storage: StorageEngine, scope: ProductionScope, kind: str) -> list[dict[str, Any]]:
    if not scope.brand_id:
        return []
    return [item for item in storage.list(kind, brand_id=scope.brand_id) if scope.matches(item)]


def _required_text(value: str, label: str) -> str:
    value = value.strip()
    if not value:
        raise ValidationError(f"Provide {label}.")
    return value


def _web_url(value: str) -> str:
    value = value.strip()
    try:
        url = urlsplit(value)
        valid = url.scheme in {"http", "https"} and url.hostname and url.username is None and url.password is None
        # Accessing the port validates its syntax and range.
        if url.port is not None:
            valid = valid and url.port > 0
    except ValueError as exc:
        raise ValidationError("Use a valid HTTP or HTTPS link.") from exc
    if not valid or any(character.isspace() or ord(character) < 32 for character in value):
        raise ValidationError("Use a valid HTTP or HTTPS link without credentials.")
    return value


def _source(storage: StorageEngine, reference: str) -> str:
    reference = _required_text(reference, "a source reference")
    if "://" in reference:
        return _web_url(reference)
    if not safe_resolve(storage.root, reference).is_file():
        raise ValidationError(f"Source file '{reference}' does not exist in the workspace.")
    return reference


def _evidence(storage: StorageEngine, pairs: list[tuple[str, str]]) -> list[dict[str, str]]:
    if not pairs:
        raise ValidationError("Provide at least one evidence source and the claim it supports.")
    return [{"source": _source(storage, source), "claim": _required_text(claim, "a supported claim")} for source, claim in pairs]


def record_research(
    storage: StorageEngine, scope: ProductionScope, *, topic: str, summary: str,
    evidence: list[tuple[str, str]],
) -> dict[str, Any]:
    with storage.locked():
        claims = _evidence(storage, evidence)
        return storage.create("research", {
            "brand_id": scope.require_brand(), "project_id": scope.project_id,
            "topic": _required_text(topic, "a research topic"), "summary": _required_text(summary, "a research summary"),
            "status": "captured", "evidence": claims, "sources": list(dict.fromkeys(item["source"] for item in claims)),
        })


def review_research(
    storage: StorageEngine, scope: ProductionScope, research_id: str, *, outcome: str, note: str,
    evidence: list[tuple[str, str]] | None = None, expected_revision: int | None = None,
) -> dict[str, Any]:
    if outcome not in {"reviewed", "needs_evidence"}:
        raise ValidationError("Research outcome must be reviewed or needs_evidence.")
    with storage.locked():
        current = _scoped(storage, scope, "research", research_id)
        pairs = evidence if evidence is not None else [(item["source"], item["claim"]) for item in current.get("evidence", [])]
        if outcome == "reviewed" or evidence:
            claims = _evidence(storage, pairs)
        else:
            claims = current.get("evidence", [])
        sources = list(dict.fromkeys([*current["sources"], *(item["source"] for item in claims)]))
        return storage.update("research", research_id, {
            "status": outcome, "evidence": claims, "sources": sources,
            "review_note": _required_text(note, "a research review note"), "reviewed_at": utc_now_iso(),
        }, expected_revision=expected_revision)


def create_idea(
    storage: StorageEngine, scope: ProductionScope, *, title: str, angle: str = "",
    target_platforms: list[str] | None = None, pillar: str | None = None,
) -> dict[str, Any]:
    idea = {
        "brand_id": scope.require_brand(), "project_id": scope.project_id,
        "title": _required_text(title, "an idea title"), "angle": angle,
        "target_platforms": target_platforms or [], "status": "captured",
    }
    if pillar is not None:
        idea["pillar"] = pillar
    return storage.create("idea", idea)


def select_idea(
    storage: StorageEngine, scope: ProductionScope, idea_id: str, *, note: str,
    research_ids: list[str] | None = None, expected_revision: int | None = None,
) -> dict[str, Any]:
    with storage.locked():
        idea = _scoped(storage, scope, "idea", idea_id)
        if idea["status"] not in {"captured", "validated", "selected", "parked"} or idea.get("promoted_content_id"):
            raise LifecycleError(f"Idea '{idea_id}' is already linked to a draft.")
        idea_scope = ProductionScope(idea["brand_id"], idea.get("project_id"))
        findings = list(dict.fromkeys(research_ids if research_ids is not None else idea.get("research_ids", [])))
        _reviewed_findings(storage, idea_scope, findings)
        return storage.update("idea", idea_id, {
            "status": "selected", "selection_note": _required_text(note, "a selection note"),
            "selected_at": utc_now_iso(), "research_ids": findings,
        }, expected_revision=expected_revision)


def _reviewed_findings(storage: StorageEngine, scope: ProductionScope, research_ids: list[str]) -> None:
    for record_id in research_ids:
        finding = _scoped(storage, scope, "research", record_id)
        if finding.get("status") != "reviewed":
            raise LifecycleError(f"Research '{record_id}' needs review before use in a selected idea or draft.")


def draft_idea(
    storage: StorageEngine, scope: ProductionScope, idea_id: str, *, body: str,
    title: str | None = None, content_format: str = "post", hook: str = "", caption: str = "", cta: str = "",
) -> dict[str, Any]:
    if not scope.account_id:
        raise ValidationError("Select the confirmed destination account with --account.")
    with storage.transaction("draft_selected_idea"):
        idea = _scoped(storage, scope, "idea", idea_id)
        if idea["status"] != "selected" or idea.get("promoted_content_id"):
            raise LifecycleError(f"Idea '{idea_id}' must be selected and have no linked draft.")
        _reviewed_findings(storage, ProductionScope(idea["brand_id"], idea.get("project_id")), idea.get("research_ids", []))
        account = _available(storage, "account", scope.account_id)
        if account["brand_id"] != idea["brand_id"]:
            raise ValidationError("Draft account must belong to the idea's brand.")
        if idea.get("target_platforms") and account["platform"] not in idea["target_platforms"]:
            raise ValidationError("The account's platform is outside the idea's target platforms.")
        draft = create_content(
            storage, idea_id=idea_id, brand_id=idea["brand_id"], account_id=scope.account_id,
            platform=account["platform"], project_id=idea.get("project_id"), title=title or idea["title"],
            content_format=content_format, body=_required_text(body, "the supplied draft body"),
            hook=hook, caption=caption, cta=cta,
        )
        storage.update("idea", idea_id, {"status": "promoted", "promoted_content_id": draft["id"]})
        return draft


def _time(timestamp: str, label: str) -> datetime:
    try:
        value = datetime.fromisoformat(timestamp.upper())
    except ValueError as exc:
        raise ValidationError(f"Use an ISO-8601 timestamp with an offset for {label}.") from exc
    if value.utcoffset() is None:
        raise ValidationError(f"Use an explicit time offset for {label}.")
    return value


def _destination(record: dict[str, Any]) -> dict[str, Any]:
    return {field: record.get(field) for field in ("brand_id", "project_id", "account_id", "platform")}


def plan_calendar(
    storage: StorageEngine, scope: ProductionScope, content_id: str, *, at: str, note: str = "",
) -> dict[str, Any]:
    _time(at, "the planned slot")
    with storage.locked():
        content = _scoped(storage, scope, "content", content_id)
        _available(storage, "account", content["account_id"])
        if content["status"] in {"cancelled", "rejected", "published", "analyzed"}:
            raise LifecycleError(f"Content in status '{content['status']}' is unavailable for planning.")
        for existing in storage.list("calendar_event", content_id=content_id, status="tentative", scheduled_at=at):
            if existing.get("note", "") == note.strip():
                return existing
        return storage.create("calendar_event", {
            **_destination(content), "content_id": content_id, "title": content["title"],
            "scheduled_at": at, "status": "tentative", "note": note.strip(),
        })


def _event_matches_schedule(event: dict[str, Any], content: dict[str, Any]) -> bool:
    return (
        content.get("status") == "scheduled"
        and content.get("scheduled_for") == event["scheduled_at"]
        and (content.get("approval") or {}).get("grant_id") == event.get("approval_grant_id")
    )


def list_calendar(
    storage: StorageEngine, scope: ProductionScope, *, since: str | None = None, until: str | None = None,
) -> list[dict[str, Any]]:
    start = _time(since, "--since") if since else None
    end = _time(until, "--until") if until else None
    if start and end and start >= end:
        raise ValidationError("The calendar range end must be after its start.")
    with storage.locked():
        rows = []
        for event in list_records(storage, scope, "calendar_event"):
            at = _time(event["scheduled_at"], "the calendar slot")
            if (start and at < start) or (end and at >= end):
                continue
            effective = event["status"]
            if effective == "confirmed" and event.get("content_id"):
                content = storage.read("content", event["content_id"])
                account = storage.read("account", content["account_id"])
                if (account.get("archived") or account.get("deleted") or account["status"] == "archived"
                        or not _event_matches_schedule(event, content) or not has_current_approval(storage, content)):
                    effective = "needs_review"
            rows.append((at, {**event, "effective_status": effective}))
        return [row for _, row in sorted(rows, key=lambda item: (item[0], item[1]["id"]))]


def confirm_calendar(
    storage: StorageEngine, scope: ProductionScope, event_id: str, *, expected_revision: int | None = None,
) -> dict[str, Any]:
    with storage.transaction("confirm_calendar_slot"):
        event = _scoped(storage, scope, "calendar_event", event_id)
        if event["status"] not in {"tentative", "confirmed"} or not event.get("content_id"):
            raise LifecycleError(f"Calendar slot '{event_id}' is unavailable for confirmation.")
        content = _scoped(storage, scope, "content", event["content_id"])
        if _available(storage, "account", content["account_id"])["status"] != "active":
            raise LifecycleError("Activate this account before confirming its local schedule.")
        if content["status"] not in {"approved", "ready", "scheduled"} or not has_current_approval(storage, content):
            raise ApprovalRequiredError("The linked item needs current owner approval and a schedulable status.")
        if content.get("scheduled_for") != event["scheduled_at"]:
            content = update_content(storage, content["id"], {"scheduled_for": event["scheduled_at"]}, note="Confirm local calendar slot")
        if content["status"] != "scheduled":
            content = transition_content(storage, content["id"], "scheduled")
        for previous in storage.list("calendar_event", content_id=content["id"], status="confirmed"):
            if previous["id"] != event_id:
                storage.update("calendar_event", previous["id"], {"status": "cancelled", "note": "Replaced by " + event_id})
        return storage.update("calendar_event", event_id, {
            **_destination(content), "status": "confirmed", "approval_grant_id": content["approval"]["grant_id"],
        }, expected_revision=expected_revision)


def cancel_calendar(
    storage: StorageEngine, scope: ProductionScope, event_id: str, *, note: str,
    expected_revision: int | None = None,
) -> dict[str, Any]:
    with storage.transaction("cancel_calendar_slot"):
        event = _scoped(storage, scope, "calendar_event", event_id)
        if event["status"] not in {"tentative", "confirmed"}:
            raise LifecycleError(f"Calendar slot '{event_id}' cannot be cancelled from its current status.")
        if event["status"] == "confirmed" and event.get("content_id"):
            content = storage.read("content", event["content_id"])
            if scope.matches(content) and not (content.get("archived") or content.get("deleted")) and _event_matches_schedule(event, content):
                current_grant = has_current_approval(storage, content)
                transition_content(storage, content["id"], "ready" if current_grant else "revision_requested")
                if current_grant:
                    update_content(storage, content["id"], {"scheduled_for": None}, note="Cancel local calendar slot")
        return storage.update("calendar_event", event_id, {
            "status": "cancelled", "note": _required_text(note, "a cancellation note"),
        }, expected_revision=expected_revision)


def record_publication(
    storage: StorageEngine, scope: ProductionScope, content_id: str, *, owner_report: str,
    url: str | None = None, post_id: str | None = None, published_at: str | None = None,
    reported_revision: int | None = None,
) -> dict[str, Any]:
    """Capture the owner's observation of an external post without changing workflow state."""
    url = _web_url(url) if url else None
    post_id = post_id.strip() if post_id else None
    if not (url or post_id):
        raise ValidationError("Provide the owner-reported post URL or post ID.")
    if published_at:
        _time(published_at, "the reported publication time")
    with storage.locked():
        content = _scoped(storage, scope, "content", content_id)
        if reported_revision is not None and not 1 <= reported_revision <= content_revision(content):
            raise ValidationError("The reported deliverable revision is outside the item's revision history.")
        report = {
            **_destination(content), "content_id": content_id, "owner_report": _required_text(owner_report, "the owner's report"),
            "url": url, "post_id": post_id or None, "published_at": published_at, "reported_revision": reported_revision,
        }
        for existing in storage.list("publication_report", content_id=content_id):
            if all(existing.get(field) == value for field, value in report.items()):
                return existing
        return storage.create("publication_report", report)


def record_performance(
    storage: StorageEngine, scope: ProductionScope, report_id: str, *, source: str,
    captured_at: str, window_start: str, window_end: str, metrics: dict[str, int], deduplicate: bool = False,
) -> dict[str, Any]:
    start, end = _time(window_start, "the measurement window start"), _time(window_end, "the measurement window end")
    if not start < end <= _time(captured_at, "the capture time"):
        raise ValidationError("The measurement window must end after it starts and by the capture time.")
    if not metrics or any(name not in METRICS or type(value) is not int or value < 0 for name, value in metrics.items()):
        raise ValidationError("Provide at least one supported metric with a nonnegative whole count.")
    with storage.locked():
        report = _scoped(storage, scope, "publication_report", report_id)
        if report.get("published_at") and end < _time(report["published_at"], "the reported publication time"):
            raise ValidationError("The measurement window must reach the reported publication time.")
        snapshot = {
            **_destination(report), "content_id": report["content_id"], "publication_report_id": report_id,
            "captured_at": captured_at, "window_start": window_start, "window_end": window_end,
            "source": _source(storage, source), "metrics": metrics,
        }
        if deduplicate:
            for previous in storage.list("analytics", publication_report_id=report_id):
                if all(previous.get(field) == value for field, value in snapshot.items()):
                    return previous
        return storage.create("analytics", snapshot)
