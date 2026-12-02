"""Scoped reads and owner actions backed by the shared CreatorOS services."""

from __future__ import annotations

import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from creatoros.agency import list_workflows, queue_work
from creatoros.approval import DELIVERABLE_FIELDS, content_fingerprint, content_revision, has_current_approval
from creatoros.dashboard.auth import CHALLENGE_SECONDS, AgentAccess, Challenge, DashboardAuth
from creatoros.dashboard.imports import parse_metrics_csv
from creatoros.dashboard.review import preview_asset, version_history, video_asset, workspace_asset
from creatoros.errors import ConcurrencyError, LifecycleError
from creatoros.lifecycle import commit_owner_approval, commit_owner_revocation, create_content, transition_content, update_content
from creatoros.memory import get_compact_context, remember_user_feedback
from creatoros.production import (
    ProductionScope, archive_account, cancel_calendar, confirm_calendar, create_idea, list_calendar, list_records, plan_calendar,
    record_performance, record_publication, record_research, resolve_production_scope, review_research, select_idea,
)
from creatoros.schemas import APPROVAL_GATED_STATUSES
from creatoros.storage import StorageEngine
from creatoros.tasks import update_task

RecordId = Annotated[str, StringConstraints(min_length=1, max_length=100)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Revision = Annotated[int, Field(strict=True, ge=1)]
View = Literal["overview", "content", "review", "calendar", "tasks", "memory", "performance", "research", "brands", "reels"]
ApprovalAction = Literal["approve", "revoke"]
GRANT_STATUSES = {"review", "revision_requested", "approved"}
REVOKE_STATUSES = APPROVAL_GATED_STATUSES - {"published", "analyzed"}
ACTOR = "dashboard-owner"


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScopeInput(Input):
    brand_id: RecordId | None = None
    project_id: RecordId | None = None
    account_id: RecordId | None = None


class Unlock(Input):
    password: str = Field(min_length=1, max_length=4096)


class BrandInput(Input):
    name: Label
    tagline: str = ""
    target_audience: str = ""
    pillars: list[Label] = Field(default_factory=list)
    tone: list[Label] = Field(default_factory=list)


class AccountInput(Input):
    brand_id: RecordId
    platform: Literal["x", "linkedin", "instagram", "youtube_shorts", "tiktok", "newsletter"]
    handle: Label


class AccountArchiveInput(Input):
    brand_id: RecordId
    revision: Revision


class ProjectInput(Input):
    brand_id: RecordId
    name: Label
    goal: str = ""


class CopyInput(Input):
    title: Label
    hook: str = ""
    body: str = ""
    caption: str = ""
    cta: str = ""


class DraftInput(ScopeInput, CopyInput):
    format: Literal["post", "thread", "carousel", "short_video_script", "newsletter_issue"] = "post"


class EditInput(ScopeInput, CopyInput):
    revision: Revision
    asset_paths: list[Annotated[str, StringConstraints(min_length=1, max_length=500)]] | None = Field(default=None, max_length=30)


class MoveInput(ScopeInput):
    revision: Revision
    status: Literal["scripting", "review", "revision_requested", "recording", "editing", "ready"]


class QueueInput(ScopeInput):
    workflow: Label
    title: Label
    description: str = ""
    deliverables: list[Label] = Field(min_length=1, max_length=30)


class TaskInput(ScopeInput):
    revision: Revision
    status: Literal["in_progress", "blocked", "review", "completed"]
    note: str = ""


class PlanInput(ScopeInput):
    content_id: RecordId
    at: str = Field(max_length=64)
    note: str = ""


class SlotInput(ScopeInput):
    revision: Revision
    action: Literal["confirm", "cancel"]
    note: str = ""


class MemoryInput(ScopeInput):
    summary: str = Field(min_length=1, max_length=1000)
    evidence: str = Field(min_length=1, max_length=500)
    kind: Literal["preference", "feedback"]
    scope: Literal["brand", "project", "account"]


class PrepareInput(ScopeInput):
    content_id: RecordId
    action: ApprovalAction


class ApprovalInput(Input):
    challenge: str = Field(min_length=1, max_length=100)
    confirmation: str = Field(max_length=150)
    notes: str = Field(default="", max_length=2000)


class PublicationInput(ScopeInput):
    content_id: RecordId
    owner_report: str = Field(min_length=1, max_length=2000)
    url: str | None = None
    post_id: str | None = None
    published_at: str | None = None


class PerformanceContext(ScopeInput):
    publication_report_id: RecordId
    source: Label
    captured_at: str
    window_start: str
    window_end: str


class PerformanceInput(PerformanceContext):
    metrics: dict[str, Annotated[int, Field(strict=True, ge=0)]]


class PerformanceCsvInput(PerformanceContext):
    csv_text: str = Field(min_length=1, max_length=8192)


class EvidenceInput(Input):
    source: str = Field(min_length=1, max_length=2048)
    claim: str = Field(min_length=1, max_length=2000)


class ResearchInput(ScopeInput):
    topic: Label
    summary: str = Field(min_length=1, max_length=6000)
    evidence: list[EvidenceInput] = Field(min_length=1, max_length=20)


class ResearchReviewInput(ScopeInput):
    revision: Revision
    outcome: Literal["reviewed", "needs_evidence"]
    note: str = Field(min_length=1, max_length=2000)
    evidence: list[EvidenceInput] | None = Field(default=None, max_length=20)


class IdeaInput(ScopeInput):
    title: Label
    angle: str = Field(max_length=2000)


class IdeaSelectionInput(ScopeInput):
    revision: Revision
    note: str = Field(min_length=1, max_length=2000)
    research_ids: list[RecordId] = Field(max_length=20)


def _scope(storage: StorageEngine, selectors: ScopeInput, agent: AgentAccess | None = None) -> ProductionScope:
    requested = selectors.model_dump(include=set(ScopeInput.model_fields))
    if agent:
        bound = agent.scope
        if any(value is not None and value != getattr(bound, name) for name, value in requested.items()):
            raise HTTPException(403, "The requested scope is outside the agent credential.")
        requested = {name: getattr(bound, name) for name in requested}
    return resolve_production_scope(storage, **requested)


def _visible(storage: StorageEngine, scope: ProductionScope, kind: str, record_id: str) -> dict[str, Any]:
    record = storage.read(kind, record_id)
    scoped = scope.matches(record) or (kind == "task" and scope.brand_id is None and not record.get("brand_id"))
    if not scoped or record.get("deleted") or record.get("archived") or record.get("status") == "archived":
        raise HTTPException(404, "The record is unavailable in the selected scope.")
    return record


def _records(storage: StorageEngine, scope: ProductionScope, kind: str) -> list[dict[str, Any]]:
    records = list_records(storage, scope, kind)
    if kind == "task" and scope.brand_id is None:
        records = [record for record in storage.list(kind) if not record.get("brand_id")]
    return sorted(records, key=lambda record: record["updated_at"], reverse=True)


def _content_rows(storage: StorageEngine, scope: ProductionScope, *, review: bool = False) -> list[dict[str, Any]]:
    return [
        {**record, "content_revision": content_revision(record), "current_approval": has_current_approval(storage, record)}
        for record in _records(storage, scope, "content")
        if not review or record["status"] in GRANT_STATUSES | REVOKE_STATUSES
    ]


def _metadata(storage: StorageEngine, scope: ProductionScope | None) -> dict[str, Any]:
    def entries(kind: str, fields: tuple[str, ...]) -> list[dict[str, Any]]:
        rows = storage.list(kind)
        if scope:
            attribute = f"{kind}_id"
            rows = [row for row in rows if row["id"] == getattr(scope, attribute)]
        return [{name: row.get(name) for name in fields} for row in rows]

    active = storage.load_config()["system"]
    return {
        "brands": entries("brand", ("id", "name", "tagline", "target_audience", "pillars", "voice")),
        "projects": entries("project", ("id", "brand_id", "name", "goal")),
        "accounts": entries("account", ("id", "brand_id", "platform", "handle", "revision")),
        "active_brand_id": scope.brand_id if scope else active.get("active_brand_id"),
        "active_project_id": scope.project_id if scope else active.get("active_project_id"),
        "workflows": list_workflows(),
    }


def _view(storage: StorageEngine, scope: ProductionScope, name: View, goal: str, agent: bool) -> dict[str, Any]:
    if name == "reels":
        return {}  # the Reel studio page loads /api/reels itself and polls it
    if name in {"content", "review"}:
        return {"content": _content_rows(storage, scope, review=name == "review")}
    if name == "calendar":
        return {"calendar": list_calendar(storage, scope), "content": _records(storage, scope, "content")}
    if name == "tasks":
        return {"tasks": _records(storage, scope, "task")}
    if name == "memory":
        # Workspace-wide memory may contain personal preferences unrelated to the agent's delegation.
        if agent:
            raise HTTPException(403, "Memory retrieval requires an owner session.")
        return {"memories": get_compact_context(
            storage, brand_id=scope.brand_id or "", project_id=scope.project_id, account_id=scope.account_id, query=goal,
        )}
    if name == "performance":
        return {
            "reports": _records(storage, scope, "publication_report"), "metrics": _records(storage, scope, "analytics"),
            "content": _records(storage, scope, "content"),
        }
    if name == "research":
        return {"research": _records(storage, scope, "research"), "ideas": _records(storage, scope, "idea")}
    if name == "brands":
        return _metadata(storage, scope)
    content = _content_rows(storage, scope)
    tasks = _records(storage, scope, "task")
    calendar = list_calendar(storage, scope)
    return {
        "counts": {
            "content": len(content), "review": sum(row["status"] in {"review", "revision_requested"} for row in content),
            "calendar": sum(row["effective_status"] == "confirmed" for row in calendar),
            "tasks": sum(row["status"] not in {"completed", "cancelled"} for row in tasks),
        },
        "content": content[:5],
        "calendar": [row for row in calendar if row["effective_status"] != "cancelled"][:5],
    }


def make_router(storage: StorageEngine, auth: DashboardAuth) -> APIRouter:
    router = APIRouter(prefix="/api")

    def current_item(selectors: ScopeInput, content_id: str, revision: int):
        item = _visible(storage, _scope(storage, selectors), "content", content_id)
        if item["revision"] != revision:
            raise ConcurrencyError("The item changed. Refresh the view to inspect the latest version.")
        return item

    def save_performance(body: PerformanceContext, metrics: dict[str, int], *, deduplicate: bool = False):
        return record_performance(
            storage, _scope(storage, body), body.publication_report_id, source=body.source,
            captured_at=body.captured_at, window_start=body.window_start, window_end=body.window_end,
            metrics=metrics, deduplicate=deduplicate,
        )

    @router.get("/session")
    def session(request: Request, response: Response):
        return auth.status(request, response)

    @router.post("/session/unlock")
    def unlock(request: Request, response: Response, body: Unlock):
        return auth.unlock(request, response, body.password)

    @router.post("/session/lock")
    def lock(request: Request, response: Response, _body: Input):
        auth.lock(request, response)
        return {"unlocked": False}

    @router.get("/workspace")
    def workspace(request: Request):
        agent = auth.read_access(request)
        with storage.locked():
            return _metadata(storage, _scope(storage, ScopeInput(), agent) if agent else None)

    @router.get("/view/{name}")
    def view(name: View, request: Request, selectors: Annotated[ScopeInput, Depends()], goal: str = Query("", max_length=500)):
        agent = auth.read_access(request)
        with storage.locked():
            return _view(storage, _scope(storage, selectors, agent), name, goal, agent is not None)

    @router.post("/owner/brand", status_code=201)
    def brand(request: Request, body: BrandInput):
        with auth.owner_mutation(request):
            return storage.create("brand", {
                **body.model_dump(exclude={"tone"}), "status": "active",
                "voice": {"tone": body.tone, "style_rules": [], "avoid_phrases": []},
            }, actor=ACTOR)

    @router.post("/owner/account", status_code=201)
    def account(request: Request, body: AccountInput):
        with auth.owner_mutation(request):
            resolve_production_scope(storage, brand_id=body.brand_id)
            return storage.create("account", {**body.model_dump(), "status": "active"}, actor=ACTOR)

    @router.post("/owner/account/{account_id}/archive")
    def retire_account(request: Request, account_id: RecordId, body: AccountArchiveInput):
        with auth.owner_mutation(request):
            return archive_account(
                storage, account_id, brand_id=body.brand_id, expected_revision=body.revision, actor=ACTOR,
            )

    @router.post("/owner/project", status_code=201)
    def project(request: Request, body: ProjectInput):
        with auth.owner_mutation(request):
            resolve_production_scope(storage, brand_id=body.brand_id)
            return storage.create("project", {**body.model_dump(), "status": "active"}, actor=ACTOR)

    @router.post("/owner/content", status_code=201)
    def draft(request: Request, body: DraftInput):
        with auth.owner_mutation(request):
            scope = _scope(storage, body)
            if not scope.account_id:
                raise HTTPException(400, "Select a destination account first.")
            destination = storage.read("account", scope.account_id)
            return create_content(
                storage, brand_id=scope.require_brand(), project_id=scope.project_id, account_id=scope.account_id,
                platform=destination["platform"], content_format=body.format,
                **body.model_dump(include=set(CopyInput.model_fields)), actor=ACTOR,
            )

    @router.post("/owner/content/{content_id}/edit")
    def edit(request: Request, content_id: RecordId, body: EditInput):
        with auth.owner_mutation(request):
            item = _visible(storage, _scope(storage, body), "content", content_id)
            changes = body.model_dump(include=set(CopyInput.model_fields))
            if body.asset_paths is not None:
                for path in set(body.asset_paths) - set(item.get("asset_paths", [])):
                    workspace_asset(storage, path)
                changes["asset_paths"] = list(dict.fromkeys(body.asset_paths))
            return update_content(
                storage, content_id, changes, expected_revision=body.revision, changed_by=ACTOR,
            )

    @router.get("/owner/content/{content_id}/history")
    def history(
        request: Request, content_id: RecordId, selectors: Annotated[ScopeInput, Depends()],
        revision: Annotated[int, Query(ge=1)],
    ):
        if auth.read_access(request):
            raise HTTPException(403, "Review details require an owner session.")
        with storage.locked():
            return {"versions": version_history(storage, current_item(selectors, content_id, revision))}

    @router.get("/owner/content/{content_id}/asset/{index}")
    def asset(
        request: Request, content_id: RecordId, index: int, selectors: Annotated[ScopeInput, Depends()],
        revision: Annotated[int, Query(ge=1)], sha256: Annotated[str | None, Query(pattern=r"^[0-9a-f]{64}$")] = None,
    ):
        if auth.read_access(request):
            raise HTTPException(403, "Asset previews require an owner session.")
        with storage.locked():
            return preview_asset(storage, current_item(selectors, content_id, revision), index, expected_hash=sha256)

    @router.get("/owner/content/{content_id}/video/{index}")
    def content_video(
        request: Request, content_id: RecordId, index: int, selectors: Annotated[ScopeInput, Depends()],
        revision: Annotated[int, Query(ge=1)],
    ):
        if auth.read_access(request):
            raise HTTPException(403, "Video playback requires an owner session.")
        with storage.locked():
            path = video_asset(storage, current_item(selectors, content_id, revision), index)
        return FileResponse(path, media_type="video/mp4")

    @router.post("/owner/content/{content_id}/status")
    def move(request: Request, content_id: RecordId, body: MoveInput):
        with auth.owner_mutation(request):
            _visible(storage, _scope(storage, body), "content", content_id)
            return transition_content(storage, content_id, body.status, actor=ACTOR, expected_revision=body.revision)

    @router.post("/owner/approval/prepare")
    def prepare(request: Request, body: PrepareInput):
        with auth.owner_mutation(request) as owner:
            content = _visible(storage, _scope(storage, body), "content", body.content_id)
            valid = GRANT_STATUSES if body.action == "approve" else REVOKE_STATUSES
            if content["status"] not in valid:
                raise LifecycleError(f"Content in '{content['status']}' cannot complete this approval action.")
            digest, assets = content_fingerprint(storage, content)
            if len(owner.challenges) >= 8:
                del owner.challenges[next(iter(owner.challenges))]
            token = secrets.token_urlsafe(32)
            owner.challenges[token] = Challenge(body.action, content, digest, auth.clock() + CHALLENGE_SECONDS)
            return {
                "challenge": token, "confirmation": f"{body.action.upper()} {content['id']}",
                "content_id": content["id"], "action": body.action, "content_revision": content_revision(content),
                "revision": content["revision"], "sha256": digest, "assets": assets, "expires_in": CHALLENGE_SECONDS,
                "deliverables": {key: content.get(key) for key in DELIVERABLE_FIELDS},
            }

    @router.post("/owner/approval/commit")
    def commit(request: Request, body: ApprovalInput):
        with auth.owner_mutation(request) as owner:
            challenge = owner.challenges.pop(body.challenge, None)
            if challenge is None or auth.clock() >= challenge.expires_at:
                raise HTTPException(409, "This review confirmation expired or was used. Open a fresh review.")
            content = challenge.content
            if body.confirmation != f"{challenge.action.upper()} {content['id']}":
                raise HTTPException(400, "The typed confirmation did not match. Open a fresh review.")
            if challenge.action == "approve":
                return commit_owner_approval(storage, content, challenge.digest, owner.key, label=ACTOR, notes=body.notes)
            return commit_owner_revocation(storage, content, owner.key, actor=ACTOR, digest=challenge.digest)

    @router.post("/owner/task", status_code=201)
    def queue(request: Request, body: QueueInput):
        with auth.owner_mutation(request):
            scope = _scope(storage, body)
            return queue_work(
                storage, body.workflow, title=body.title, description=body.description, deliverables=body.deliverables,
                brand_id=scope.brand_id, project_id=scope.project_id, account_id=scope.account_id,
            )

    @router.post("/owner/task/{task_id}")
    def task(request: Request, task_id: RecordId, body: TaskInput):
        with auth.owner_mutation(request):
            _visible(storage, _scope(storage, body), "task", task_id)
            return update_task(
                storage, task_id, {"status": body.status}, note=body.note, actor=ACTOR, expected_revision=body.revision,
            )

    @router.post("/owner/calendar", status_code=201)
    def plan(request: Request, body: PlanInput):
        with auth.owner_mutation(request):
            return plan_calendar(storage, _scope(storage, body), body.content_id, at=body.at, note=body.note)

    @router.post("/owner/calendar/{event_id}")
    def slot(request: Request, event_id: RecordId, body: SlotInput):
        with auth.owner_mutation(request):
            scope = _scope(storage, body)
            if body.action == "confirm":
                return confirm_calendar(storage, scope, event_id, expected_revision=body.revision)
            return cancel_calendar(storage, scope, event_id, note=body.note, expected_revision=body.revision)

    @router.post("/owner/memory", status_code=201)
    def remember(request: Request, body: MemoryInput):
        with auth.owner_mutation(request):
            scope = _scope(storage, body)
            if (body.scope == "project" and not scope.project_id) or (body.scope == "account" and not scope.account_id):
                raise HTTPException(400, "Select the project or account for this memory.")
            return remember_user_feedback(
                storage, scope=body.scope, kind=body.kind, summary=body.summary, evidence=body.evidence,
                brand_id=scope.require_brand(), project_id=scope.project_id if body.scope == "project" else None,
                account_id=scope.account_id if body.scope == "account" else None, actor=ACTOR,
            )

    @router.post("/owner/publication-report", status_code=201)
    def report(request: Request, body: PublicationInput):
        with auth.owner_mutation(request):
            return record_publication(
                storage, _scope(storage, body), body.content_id, owner_report=body.owner_report,
                url=body.url, post_id=body.post_id, published_at=body.published_at,
            )

    @router.post("/owner/performance", status_code=201)
    def performance(request: Request, body: PerformanceInput):
        with auth.owner_mutation(request):
            return save_performance(body, body.metrics)

    @router.post("/owner/performance/import", status_code=201)
    def import_performance(request: Request, body: PerformanceCsvInput):
        with auth.owner_mutation(request):
            return save_performance(body, parse_metrics_csv(body.csv_text), deduplicate=True)

    @router.post("/owner/research", status_code=201)
    def capture(request: Request, body: ResearchInput):
        with auth.owner_mutation(request):
            return record_research(
                storage, _scope(storage, body), topic=body.topic, summary=body.summary,
                evidence=[(entry.source, entry.claim) for entry in body.evidence],
            )

    @router.post("/owner/research/{research_id}/review")
    def assess(request: Request, research_id: RecordId, body: ResearchReviewInput):
        with auth.owner_mutation(request):
            evidence = [(entry.source, entry.claim) for entry in body.evidence] if body.evidence is not None else None
            return review_research(
                storage, _scope(storage, body), research_id, outcome=body.outcome, note=body.note,
                evidence=evidence, expected_revision=body.revision,
            )

    @router.post("/owner/idea", status_code=201)
    def idea(request: Request, body: IdeaInput):
        with auth.owner_mutation(request):
            return create_idea(storage, _scope(storage, body), title=body.title, angle=body.angle)

    @router.post("/owner/idea/{idea_id}/select")
    def select(request: Request, idea_id: RecordId, body: IdeaSelectionInput):
        with auth.owner_mutation(request):
            return select_idea(
                storage, _scope(storage, body), idea_id, note=body.note, research_ids=body.research_ids,
                expected_revision=body.revision,
            )

    return router
