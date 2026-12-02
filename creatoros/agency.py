"""Local agency briefs and task handoffs for chat assistants."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from creatoros.context import in_scope
from creatoros.errors import ValidationError
from creatoros.memory import get_compact_context
from creatoros.storage import StorageEngine, safe_resolve
from creatoros.tasks import create_task


@dataclass(frozen=True)
class Workflow:
    title: str
    agent: str
    skills: tuple[str, ...]
    completion_criteria: str
    requires_brand: bool = True
    requires_account: bool = False
    review_required: bool = False


WORKFLOWS = {
    "onboarding": Workflow(
        "Brand onboarding", "content_strategist", ("brand_voice_adaptation",),
        "The user confirmed the audience, pillars, voice and intended destinations. Save only the confirmed details.",
        requires_brand=False,
    ),
    "research": Workflow(
        "Research", "researcher", ("source_evaluation",),
        "Separate supported findings, user-supplied context and open questions. Link evidence for factual claims.",
    ),
    "ideas": Workflow(
        "Content ideas", "content_strategist", ("idea_evaluation",),
        "Each selected idea names its audience, pillar, angle and supporting evidence or uncertainty.",
    ),
    "drafting": Workflow(
        "Scripts and captions", "copywriter", ("brand_voice_adaptation", "script_and_caption"),
        "The script or caption fits the selected account, cites supporting material and is ready for editorial review.",
        requires_account=True, review_required=True,
    ),
    "review": Workflow(
        "Human review preparation", "editor", ("editorial_review",),
        "The review packet identifies the current deliverable revision, evidence issues, and the owner's pending decision.",
        requires_account=True,
    ),
    "calendar": Workflow(
        "Content calendar", "producer", ("calendar_planning",),
        "Each slot includes an account, a date with timezone if confirmed, and the content's approval or review state.",
        requires_account=True,
    ),
    "publication": Workflow(
        "Manual publication confirmation", "producer", ("calendar_planning",),
        "Record the owner's report of what was posted externally, including the account, URL or post ID, and time if supplied.",
        requires_account=True,
    ),
    "performance": Workflow(
        "Performance review", "analyst", ("performance_measurement",),
        "Each metric has a source, account and measurement period. Note missing data and separate interpretation.",
        requires_account=True,
    ),
    "reel": Workflow(
        "Reel editing from owner footage", "editor", ("script_and_caption",),
        "The submitted edit plan uses only the job's clips, follows the script and recipe, and renders to review.",
    ),
}


def _workflow(name: str) -> Workflow:
    try:
        return WORKFLOWS[name]
    except KeyError as exc:
        raise ValidationError(f"Unknown agency workflow '{name}'.") from exc


def list_workflows() -> list[dict[str, Any]]:
    return [
        {"id": name, "title": workflow.title, "agent": workflow.agent,
         "requires_brand": workflow.requires_brand, "requires_account": workflow.requires_account}
        for name, workflow in WORKFLOWS.items()
    ]


def _available_record(storage: StorageEngine, kind: str, record_id: str | None) -> dict[str, Any] | None:
    if not record_id:
        return None
    record = storage.read(kind, record_id)
    if record.get("deleted") or record.get("archived") or record.get("status") == "archived":
        raise ValidationError(f"{kind.title()} '{record_id}' is unavailable.")
    return record


def _scope(
    storage: StorageEngine, workflow: Workflow, *,
    brand_id: str | None, project_id: str | None, account_id: str | None,
) -> dict[str, Any]:
    if workflow.requires_brand and not any((brand_id, project_id, account_id)):
        active = storage.load_config()["system"]
        brand_id = active.get("active_brand_id") or None
        project_id = active.get("active_project_id") or None
    project = _available_record(storage, "project", project_id)
    account = _available_record(storage, "account", account_id)
    owners = {record["brand_id"] for record in (project, account) if record is not None}
    if brand_id:
        owners.add(brand_id)
    if len(owners) > 1:
        raise ValidationError("The selected account and project must belong to the selected brand.")
    if owners:
        brand_id = next(iter(owners))
    brand = _available_record(storage, "brand", brand_id)
    accounts = storage.list("account", brand_id=brand_id) if brand_id else []
    if account is None and workflow.requires_account:
        active_accounts = [record for record in accounts if record["status"] == "active"]
        if len(active_accounts) == 1:
            account = active_accounts[0]
    missing = []
    if workflow.requires_brand and brand is None:
        missing.append("brand")
    if workflow.requires_account and account is None:
        missing.append("account")
    return {
        "scope": {"brand_id": brand_id, "project_id": project_id, "account_id": account["id"] if account else None},
        "brand": brand, "project": project, "account": account,
        "available_accounts": [
            {"id": item["id"], "platform": item["platform"], "handle": item["handle"], "status": item["status"]}
            for item in accounts
        ],
        "missing_inputs": missing,
    }


def _documents(storage: StorageEngine, name: str, workflow: Workflow) -> list[dict[str, str]]:
    paths = [
        ("agent", f"agents/{workflow.agent}.md"),
        *[("skill", f"skills/{skill}.md") for skill in workflow.skills],
        ("workflow", f"workflows/agency/{name}.md"),
    ]
    docs = []
    for kind, relative in paths:
        path = safe_resolve(storage.root, relative)
        if path != storage.root / relative or not path.is_file():
            raise ValidationError(f"Missing agency instruction file '{relative}'.")
        docs.append({"kind": kind, "path": relative, "markdown": path.read_text(encoding="utf-8")})
    return docs


def _task_summary(record: dict[str, Any]) -> dict[str, Any]:
    return {key: record.get(key) for key in ("id", "title", "description", "status", "expected_deliverables")}


def build_brief(
    storage: StorageEngine, name: str, *,
    brand_id: str | None = None, project_id: str | None = None, account_id: str | None = None,
    goal: str = "", related_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Read applicable Markdown and limited workspace context without writing records."""
    workflow = _workflow(name)
    with storage.locked():
        context = _scope(storage, workflow, brand_id=brand_id, project_id=project_id, account_id=account_id)
        scope = context["scope"]
        brand, project, account = scope["brand_id"] or "", scope["project_id"], scope["account_id"]
        memory_goal = goal.strip() or workflow.title
        tasks = [
            {
                **_task_summary(record),
                "dependencies": [_task_summary(storage.read("task", item)) for item in record.get("dependencies", [])],
            }
            for record in storage.list("task", workflow=name)
            if in_scope(record, brand, project or "")
            and record.get("account_id") in (None, account)
            and record["status"] not in {"completed", "cancelled"}
        ]
        return {
            "workflow": name, "title": workflow.title, "agent": workflow.agent,
            **context, "pending_tasks": tasks,
            "memory_goal": memory_goal,
            "memories": get_compact_context(
                storage, brand_id=brand, project_id=project, account_id=account,
                query=memory_goal, related_ids=related_ids, limit=6,
            ),
            "documents": _documents(storage, name, workflow),
            "completion_criteria": workflow.completion_criteria,
        }


def queue_work(
    storage: StorageEngine, name: str, *, title: str, deliverables: list[str],
    description: str = "",
    brand_id: str | None = None, project_id: str | None = None, account_id: str | None = None,
    dependencies: list[str] | None = None,
) -> dict[str, Any]:
    """Queue a single scoped handoff through the existing task service."""
    workflow = _workflow(name)
    deliverables = [item.strip() for item in deliverables if item.strip()]
    if not deliverables:
        raise ValidationError("Supply a deliverable file path or record ID before queueing the task.")
    with storage.locked():
        context = _scope(storage, workflow, brand_id=brand_id, project_id=project_id, account_id=account_id)
        if context["missing_inputs"]:
            raise ValidationError(f"Select the required scope: {', '.join(context['missing_inputs'])}.")
        _documents(storage, name, workflow)
        for deliverable in deliverables:
            path = safe_resolve(storage.root, deliverable)
            if path == storage.root or path.is_relative_to(storage.root / "data"):
                raise ValidationError("Use entity IDs for records and workspace-relative paths for files outside data/.")
        return create_task(
            storage, title=title, description=description, **context["scope"], workflow=name, owner_agent=workflow.agent,
            expected_deliverables=deliverables, dependencies=dependencies,
            review_required=workflow.review_required, completion_criteria=workflow.completion_criteria,
        )
