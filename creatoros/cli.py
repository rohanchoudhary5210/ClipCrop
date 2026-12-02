"""Unified CreatorOS CLI (`python -m creatoros ...`)."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

from creatoros import SCHEMA_VERSION, __version__
from creatoros.agency import WORKFLOWS, build_brief, list_workflows, queue_work
from creatoros.approval import initialize_owner
from creatoros.backups import create_backup, list_backups, preview_restore, restore_backup, verify_backup
from creatoros.context import check_active_scope, in_scope, switch_context
from creatoros.docs_sync import sync_tasks_doc
from creatoros.errors import CreatorOSError, ValidationError
from creatoros.reels.cli import add_reel_parser, run_reel
from creatoros.reels.tools import video_status
from creatoros.lifecycle import (
    LIFECYCLE_TRANSITIONS,
    approve_content_human,
    create_content,
    revoke_content_human,
    search_content,
    transition_content,
    update_content,
)
from creatoros.memory import MEMORY_SCOPES, add_memory, get_compact_context, remember_user_feedback, resolve_memory_scope, search_memories
from creatoros.migrations import migrate_workspace
from creatoros.production import (
    METRICS, ProductionScope, archive_account, cancel_calendar, confirm_calendar, create_idea, draft_idea, list_calendar,
    list_records as list_production_records, plan_calendar, record_performance, record_publication,
    record_research, resolve_production_scope, review_research, select_idea,
)
from creatoros.schemas import ENTITY_SPECS, assert_valid_record, check_referential_integrity, load_schema
from creatoros.sessions import end_session, save_handover, start_session
from creatoros.storage import WORKSPACE_TEMPLATE, StorageEngine, find_workspace_root, read_json, safe_resolve
from creatoros.transactions import inspect_transaction, list_transactions, recover_transactions
from creatoros.tasks import complete_task, create_task, update_task


def _emit(payload: Any, as_json: bool, human_fn: Any = None) -> None:
    if as_json:
        print(json.dumps(payload, indent=2))
    elif human_fn is not None:
        human_fn(payload)
    else:
        print(json.dumps(payload, indent=2, ensure_ascii=False))


def _doctor(root: Path) -> dict[str, Any]:
    deps = {
        "jsonschema": importlib.util.find_spec("jsonschema") is not None,
        "filelock": importlib.util.find_spec("filelock") is not None,
        "cryptography": importlib.util.find_spec("cryptography") is not None,
        "pytest": importlib.util.find_spec("pytest") is not None,
    }
    degraded = [k for k in ("jsonschema", "filelock", "cryptography") if not deps[k]]
    config_ok = (root / "config.json").is_file()
    config_error = None
    if config_ok:
        try:
            config = read_json(root / "config.json")
            if not isinstance(config, dict) or not isinstance(config.get("system"), dict):
                config_error = "config.json must contain a system object."
        except (ValidationError, OSError) as exc:
            config_error = str(exc)
    schema_errors = []
    if deps["jsonschema"]:
        for kind in (*ENTITY_SPECS, "handover"):
            try:
                load_schema(root, kind)
            except ValidationError as exc:
                schema_errors.append(str(exc))
    schemas_ok = deps["jsonschema"] and not schema_errors
    recovery = []
    if deps["filelock"]:
        with StorageEngine(root).locked(recovery=True):
            recovery = [entry["id"] for entry in list_transactions(root) if entry["state"] in {"prepared", "corrupt"}]
    return {
        "creatoros_version": __version__,
        "schema_version": SCHEMA_VERSION,
        "python_version": sys.version.split()[0],
        "workspace_root": str(root),
        "dependencies": deps,
        "degraded": bool(degraded),
        "degraded_reasons": [f"Missing required dependency '{d}'" for d in degraded],
        "config_present": config_ok,
        "config_error": config_error,
        "schemas_complete": schemas_ok,
        "schema_errors": schema_errors,
        "transaction_recovery_required": recovery,
        "video": video_status(),
        "healthy": not degraded and config_ok and config_error is None and schemas_ok and not recovery,
    }


def _init_clean_workspace(root: Path, *, force: bool = False) -> dict[str, Any]:
    storage = StorageEngine(root)
    with storage.locked():
        data_dir = safe_resolve(root, "data")
        handover = safe_resolve(root, "data/handover.json")
        checkpoints = safe_resolve(root, "data/handovers")
        folders = [safe_resolve(root, Path("data") / spec.data_dir) for spec in ENTITY_SPECS.values()]
        if any(folder.parent != data_dir or folder.name != spec.data_dir for folder, spec in zip(folders, ENTITY_SPECS.values())):
            raise ValidationError("Entity directories must use their canonical workspace paths.")
        existing = [path for folder in folders for path in folder.glob("*.json")]
        existing.extend(checkpoints.glob("*.json"))
        if handover.exists():
            existing.append(handover)
        if existing and not force:
            raise ValidationError("Workspace already contains data or a handover. Pass --force to back it up before clearing it.")
        if not storage.file_exists(safe_resolve(root, "config.json")) and not force and not (data_dir / "approval-owner.pem").exists():
            cfg = storage.read_json(safe_resolve(root, WORKSPACE_TEMPLATE))
            if not isinstance(cfg, dict) or not isinstance(cfg.get("system"), dict):
                raise ValidationError(f"{WORKSPACE_TEMPLATE} must contain a system object.")
        else:
            cfg = storage.load_config()
        if force:
            create_backup(root, scope="data", reason="pre-clean-init")
        for folder in folders:
            folder.mkdir(parents=True, exist_ok=True)
        with storage.transaction("workspace_init"):
            for path in existing:
                storage.delete_file(path)
            cfg["system"].update(active_brand_id="", active_project_id="", schema_version=SCHEMA_VERSION)
            storage.save_config(cfg)
            storage.append_activity("workspace_initialized", {"force": force})
    return {"initialized": True, "workspace_root": str(root)}


def _load_demo_workspace(root: Path) -> dict[str, Any]:
    demo_data = safe_resolve(root, Path("demo") / "data")
    if not demo_data.is_dir():
        raise ValidationError("Demo data directory 'demo/data' not found.")
    storage = StorageEngine(root)
    with storage.transaction("demo_load"):
        loaded = storage.load_all_entities()
        config = storage.load_config()
        pending = {}
        for kind, spec in ENTITY_SPECS.items():
            for source in sorted((demo_data / spec.data_dir).glob("*.json")):
                record = read_json(source)
                assert_valid_record(root, kind, record)
                if record["id"] != source.stem or record.get("is_demo") is not True:
                    raise ValidationError(f"Invalid demo record '{source.name}'.")
                destination = safe_resolve(root, Path("data") / spec.data_dir / source.name)
                existing = loaded[kind].get(record["id"])
                if existing is not None:
                    if existing != record:
                        raise ValidationError(f"Demo would overwrite existing {kind} '{record['id']}'.")
                    continue
                pending[destination] = source.read_bytes()
                loaded[kind][record["id"]] = record
        errors = check_referential_integrity(loaded, storage=storage)
        if errors:
            raise ValidationError("\n".join(errors))
        for destination, data in pending.items():
            storage.write_bytes(destination, data, overwrite=False)
        if not config["system"].get("active_brand_id"):
            switch_context(storage, brand_id="brand-default", project_id="proj-creatoros-launch")
        storage.append_activity("demo_loaded", {"files_copied": len(pending)})
    return {"demo_loaded": True, "files_copied": len(pending)}


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", type=Path, default=argparse.SUPPRESS, help="Workspace root directory")
    common.add_argument("--json", action="store_true", dest="as_json", default=argparse.SUPPRESS, help="Output machine-readable JSON")

    parser = argparse.ArgumentParser(
        prog="creatoros",
        description="ClipCrop local-first content agency CLI",
        parents=[common],
    )
    sub = parser.add_subparsers(dest="group", required=True)

    # Top-level commands
    sub.add_parser("status", parents=[common], help="Show active workspace status")
    sub.add_parser("doctor", parents=[common], help="Check environment, dependencies, and schemas")
    sub.add_parser("validate", parents=[common], help="Validate all data files and referential integrity")
    sub.add_parser("migrate", parents=[common], help="Migrate v1 records to v2.0.0 with automatic backup")

    # context
    ctx_p = sub.add_parser("context", parents=[common], help="Inspect or switch active brand/project")
    ctx_sub = ctx_p.add_subparsers(dest="action", required=True)
    ctx_sub.add_parser("show", parents=[common], help="Show active brand and project")
    ctx_sw = ctx_sub.add_parser("switch", parents=[common], help="Switch active brand and/or project")
    ctx_sw.add_argument("--brand", default=None)
    ctx_sw.add_argument("--project", default=None)

    # profile (brands)
    prof_p = sub.add_parser("profile", parents=[common], help="Manage brand profiles")
    prof_sub = prof_p.add_subparsers(dest="action", required=True)
    prof_list = prof_sub.add_parser("list", parents=[common], help="List brand profiles")
    prof_list.add_argument("--status", default=None)
    prof_cr = prof_sub.add_parser("create", parents=[common], help="Create a brand profile")
    prof_cr.add_argument("--id", default=None)
    prof_cr.add_argument("--name", required=True)
    prof_cr.add_argument("--tagline", default="")
    prof_cr.add_argument("--audience", default="General audience")
    prof_cr.add_argument("--pillars", default="", help="Comma-separated content pillars")
    prof_cr.add_argument("--tone", default="clear,practical", help="Comma-separated tone descriptors")
    prof_up = prof_sub.add_parser("update", parents=[common], help="Update a brand profile")
    prof_up.add_argument("brand_id")
    prof_up.add_argument("--name", default=None)
    prof_up.add_argument("--tagline", default=None)
    prof_up.add_argument("--audience", default=None)
    prof_up.add_argument("--status", default=None)
    prof_up.add_argument("--pillars", help="Replace the comma-separated content pillars")
    prof_up.add_argument("--tone", help="Replace the comma-separated tone descriptors")
    for profile_parser in (prof_cr, prof_up):
        profile_parser.add_argument("--style-rule", action="append", help="Voice rule, repeatable")
        profile_parser.add_argument("--avoid-phrase", action="append", help="Phrase to avoid, repeatable")
        profile_parser.add_argument("--sample-hook", action="append", help="Approved voice example, repeatable")

    # account
    acc_p = sub.add_parser("account", parents=[common], help="Manage social media accounts")
    acc_sub = acc_p.add_subparsers(dest="action", required=True)
    acc_list = acc_sub.add_parser("list", parents=[common], help="List accounts")
    acc_list.add_argument("--brand", default=None)
    acc_list.add_argument("--status", default=None)
    acc_cr = acc_sub.add_parser("create", parents=[common], help="Create an account")
    acc_cr.add_argument("--id", default=None)
    acc_cr.add_argument("--brand", required=True)
    acc_cr.add_argument("--platform", required=True)
    acc_cr.add_argument("--handle", required=True)
    acc_cr.add_argument("--display-name", default="")
    acc_cr.add_argument("--posting-cadence", default=None, help="Confirmed posting cadence")
    acc_cr.add_argument("--max-chars", type=int, default=None, help="Confirmed character limit")
    acc_cr.add_argument("--hashtag-limit", type=int, default=None, help="Confirmed hashtag limit")
    acc_archive = acc_sub.add_parser("archive", parents=[common], help="Archive an account and retain its history")
    acc_archive.add_argument("account_id")
    acc_archive.add_argument("--brand", required=True)
    acc_archive.add_argument("--expected-revision", type=int)

    # project
    proj_p = sub.add_parser("project", parents=[common], help="Manage projects")
    proj_sub = proj_p.add_subparsers(dest="action", required=True)
    proj_list = proj_sub.add_parser("list", parents=[common], help="List projects")
    proj_list.add_argument("--brand", default=None)
    proj_list.add_argument("--status", default=None)
    proj_cr = proj_sub.add_parser("create", parents=[common], help="Create a project")
    proj_cr.add_argument("--id", default=None)
    proj_cr.add_argument("--brand", required=True)
    proj_cr.add_argument("--name", required=True)
    proj_cr.add_argument("--goal", default="")

    # idea
    idea_p = sub.add_parser("idea", parents=[common], help="Manage content ideas")
    idea_sub = idea_p.add_subparsers(dest="action", required=True)
    idea_list = idea_sub.add_parser("list", parents=[common], help="List ideas")
    idea_list.add_argument("--brand", default=None)
    idea_list.add_argument("--project", default=None)
    idea_list.add_argument("--status", default=None)
    idea_cr = idea_sub.add_parser("create", parents=[common], help="Capture a new idea")
    idea_cr.add_argument("--brand", required=True)
    idea_cr.add_argument("--project", default=None)
    idea_cr.add_argument("--title", required=True)
    idea_cr.add_argument("--angle", default="")
    idea_cr.add_argument("--pillar", default=None)
    idea_cr.add_argument("--platforms", default="x")
    idea_sel = idea_sub.add_parser("select", parents=[common], help="Select an idea and link reviewed research")
    idea_sel.add_argument("idea_id")
    idea_sel.add_argument("--note", required=True)
    idea_sel.add_argument("--research", action="append", help="Reviewed research ID, repeatable")
    idea_sel.add_argument("--expected-revision", type=int)
    idea_draft = idea_sub.add_parser("draft", parents=[common], help="Save supplied copy for a selected idea")
    idea_draft.add_argument("idea_id")
    idea_draft.add_argument("--title")
    idea_draft.add_argument("--format", default="post")
    idea_draft.add_argument("--hook", default="")
    idea_draft.add_argument("--cta", default="")
    body = idea_draft.add_mutually_exclusive_group(required=True)
    body.add_argument("--body")
    body.add_argument("--body-file", help="Workspace-relative UTF-8 script or post file")
    caption = idea_draft.add_mutually_exclusive_group()
    caption.add_argument("--caption", default="")
    caption.add_argument("--caption-file", help="Workspace-relative UTF-8 caption file")

    add_reel_parser(sub, common)

    research_p = sub.add_parser("research", parents=[common], help="Capture and review sourced research")
    research_sub = research_p.add_subparsers(dest="action", required=True)
    research_list = research_sub.add_parser("list", parents=[common])
    research_add = research_sub.add_parser("record", parents=[common])
    research_add.add_argument("--topic", required=True)
    research_add.add_argument("--summary", required=True)
    research_add.add_argument("--evidence", action="append", nargs=2, metavar=("SOURCE", "CLAIM"), required=True)
    research_review = research_sub.add_parser("review", parents=[common])
    research_review.add_argument("research_id")
    research_review.add_argument("--outcome", required=True, choices=("reviewed", "needs_evidence"))
    research_review.add_argument("--note", required=True)
    research_review.add_argument("--evidence", action="append", nargs=2, metavar=("SOURCE", "CLAIM"),
                                 help="Replace the claim-level evidence, repeatable")
    research_review.add_argument("--expected-revision", type=int)

    calendar_p = sub.add_parser("calendar", parents=[common], help="Manage local content calendar slots")
    calendar_sub = calendar_p.add_subparsers(dest="action", required=True)
    cal_list = calendar_sub.add_parser("list", parents=[common])
    cal_list.add_argument("--since", help="Inclusive start with an offset")
    cal_list.add_argument("--until", help="Exclusive end with an offset")
    cal_plan = calendar_sub.add_parser("plan", parents=[common])
    cal_plan.add_argument("content_id")
    cal_plan.add_argument("--at", required=True, help="Planned ISO-8601 timestamp with an offset")
    cal_plan.add_argument("--note", default="")
    cal_confirm = calendar_sub.add_parser("confirm", parents=[common])
    cal_cancel = calendar_sub.add_parser("cancel", parents=[common])
    for slot_action in (cal_confirm, cal_cancel):
        slot_action.add_argument("event_id")
        slot_action.add_argument("--expected-revision", type=int)
    cal_cancel.add_argument("--note", required=True)

    publication_p = sub.add_parser("publication", parents=[common], help="Record external posting reported by the owner")
    publication_sub = publication_p.add_subparsers(dest="action", required=True)
    pub_list = publication_sub.add_parser("list", parents=[common])
    pub_record = publication_sub.add_parser("record", parents=[common])
    pub_record.add_argument("content_id")
    pub_record.add_argument("--owner-report", required=True, help="Short excerpt or paraphrase supplied by the owner")
    pub_record.add_argument("--url")
    pub_record.add_argument("--post-id")
    pub_record.add_argument("--published-at")
    pub_record.add_argument("--reported-revision", type=int)

    analytics_p = sub.add_parser("analytics", parents=[common], help="Capture sourced performance counts")
    analytics_sub = analytics_p.add_subparsers(dest="action", required=True)
    analytics_list = analytics_sub.add_parser("list", parents=[common])
    analytics_record = analytics_sub.add_parser("record", parents=[common])
    analytics_record.add_argument("report_id")
    analytics_record.add_argument("--source", required=True)
    analytics_record.add_argument("--captured-at", required=True)
    analytics_record.add_argument("--window-start", required=True)
    analytics_record.add_argument("--window-end", required=True)
    analytics_record.add_argument("--metric", action="append", required=True, help="NAME=COUNT, repeatable")

    for scoped_parser in (
        idea_sel, idea_draft, research_list, research_add, research_review, cal_list, cal_plan,
        cal_confirm, cal_cancel, pub_list, pub_record, analytics_list, analytics_record,
    ):
        scoped_parser.add_argument("--brand")
        scoped_parser.add_argument("--project")
        scoped_parser.add_argument("--account")

    # content
    cnt_p = sub.add_parser("content", parents=[common], help="Manage content items & lifecycle")
    cnt_sub = cnt_p.add_subparsers(dest="action", required=True)
    cnt_list = cnt_sub.add_parser("list", parents=[common], help="List content items")
    cnt_list.add_argument("--brand", default=None)
    cnt_list.add_argument("--project", default=None)
    cnt_list.add_argument("--account", default=None)
    cnt_list.add_argument("--status", default=None)

    cnt_cr = cnt_sub.add_parser("create", parents=[common], help="Create a content item")
    cnt_cr.add_argument("--brand", required=True)
    cnt_cr.add_argument("--account", required=True)
    cnt_cr.add_argument("--project", default=None)
    cnt_cr.add_argument("--title", required=True)
    cnt_cr.add_argument("--platform", required=True)
    cnt_cr.add_argument("--format", default="post")
    cnt_cr.add_argument("--hook", default="")
    cnt_cr.add_argument("--body", default="")
    cnt_cr.add_argument("--caption", default="")
    cnt_cr.add_argument("--cta", default="")
    cnt_cr.add_argument("--tags", default="")

    cnt_up = cnt_sub.add_parser("update", parents=[common], help="Update content deliverables")
    cnt_up.add_argument("content_id")
    cnt_up.add_argument("--title", default=None)
    cnt_up.add_argument("--hook", default=None)
    cnt_up.add_argument("--body", default=None)
    cnt_up.add_argument("--caption", default=None)
    cnt_up.add_argument("--cta", default=None)
    cnt_up.add_argument("--scheduled-for", default=None)
    cnt_up.add_argument("--note", default="CLI update")
    cnt_up.add_argument("--expected-revision", type=int, default=None)

    cnt_sr = cnt_sub.add_parser("search", parents=[common], help="Search content items")
    cnt_sr.add_argument("query", nargs="?", default="")
    cnt_sr.add_argument("--brand", default=None)
    cnt_sr.add_argument("--project", default=None)
    cnt_sr.add_argument("--account", default=None)
    cnt_sr.add_argument("--status", default=None)

    cnt_tr = cnt_sub.add_parser("transition", parents=[common], help="Transition content status")
    cnt_tr.add_argument("content_id")
    cnt_tr.add_argument("target_status", choices=sorted(LIFECYCLE_TRANSITIONS.keys()))
    cnt_tr.add_argument("--expected-revision", type=int, default=None)

    cnt_ap = cnt_sub.add_parser("approve", parents=[common], help="Human interactive content approval")
    cnt_ap.add_argument("content_id")
    cnt_ap.add_argument("--by", required=True, help="Human approver name")
    cnt_ap.add_argument("--notes", default="")
    cnt_ap.add_argument("--key", required=True, type=Path, help="Encrypted owner private key outside the workspace")
    cnt_revoke = cnt_sub.add_parser("revoke", parents=[common], help="Owner withdrawal of content approval")
    cnt_revoke.add_argument("content_id")
    cnt_revoke.add_argument("--by", required=True, help="Owner display label")
    cnt_revoke.add_argument("--key", required=True, type=Path)

    approval_p = sub.add_parser("approval", parents=[common], help="Manage local owner enrollment")
    approval_sub = approval_p.add_subparsers(dest="action", required=True)
    owner_init = approval_sub.add_parser("enroll-owner", parents=[common], help="Enroll the first owner interactively")
    owner_init.add_argument("--key", required=True, type=Path, help="Encrypted private key path outside the workspace")

    agency_p = sub.add_parser("agency", parents=[common], help="Load roles and queue content workflow tasks")
    agency_sub = agency_p.add_subparsers(dest="action", required=True)
    agency_sub.add_parser("list", parents=[common], help="List available agency workflows")
    agency_brief = agency_sub.add_parser("brief", parents=[common], help="Load scoped context and Markdown instructions")
    agency_queue = agency_sub.add_parser("queue", parents=[common], help="Create a single workflow task")
    for agency_action in (agency_brief, agency_queue):
        agency_action.add_argument("workflow", choices=WORKFLOWS)
        agency_action.add_argument("--brand", help="Explicit brand ID")
        agency_action.add_argument("--project", help="Explicit project ID")
        agency_action.add_argument("--account", help="Explicit destination account ID")
    agency_queue.add_argument("--title", required=True)
    agency_queue.add_argument("--description", default="", help="Handoff context for the next chat")
    agency_queue.add_argument("--deliverable", action="append", required=True, help="Workspace file path or entity ID, repeatable")
    agency_queue.add_argument("--depends-on", action="append", help="Existing task ID, repeatable")
    agency_brief.add_argument("--goal", default="", help="Use the current goal to rank relevant memories")
    agency_brief.add_argument("--related-id", action="append", help="Record ID relevant to the goal, repeatable")

    # task
    tsk_p = sub.add_parser("task", parents=[common], help="Manage tasks")
    tsk_sub = tsk_p.add_subparsers(dest="action", required=True)
    tsk_list = tsk_sub.add_parser("list", parents=[common], help="List tasks")
    tsk_list.add_argument("--brand", default=None)
    tsk_list.add_argument("--project", default=None)
    tsk_list.add_argument("--status", default=None)
    tsk_cr = tsk_sub.add_parser("create", parents=[common], help="Create a task")
    tsk_cr.add_argument("--title", required=True)
    tsk_cr.add_argument("--description", default="")
    tsk_cr.add_argument("--brand", default=None)
    tsk_cr.add_argument("--project", default=None)
    tsk_cr.add_argument("--priority", default="medium")
    tsk_cr.add_argument("--agent", default=None)
    tsk_cr.add_argument("--deps", default="", help="Comma-separated dependency task IDs")
    tsk_cr.add_argument("--deliverables", default="", help="Comma-separated deliverable paths/IDs")
    tsk_cr.add_argument("--due", default=None)
    tsk_cr.add_argument("--review-required", action="store_true")
    tsk_cr.add_argument("--completion-criteria", default="")
    tsk_up = tsk_sub.add_parser("update", parents=[common], help="Update a task")
    tsk_up.add_argument("task_id")
    tsk_up.add_argument("--title", default=None)
    tsk_up.add_argument("--description", default=None)
    tsk_up.add_argument("--status", default=None)
    tsk_up.add_argument("--priority", default=None)
    tsk_up.add_argument("--agent", default=None)
    tsk_up.add_argument("--deps", default=None)
    tsk_up.add_argument("--deliverables", default=None)
    tsk_up.add_argument("--due", default=None)
    tsk_up.add_argument("--review-required", action=argparse.BooleanOptionalAction, default=None)
    tsk_up.add_argument("--completion-criteria", default=None)
    tsk_up.add_argument("--expected-revision", type=int, default=None)
    tsk_up.add_argument("--note", default="")
    tsk_cmp = tsk_sub.add_parser("complete", parents=[common], help="Complete a task (verifies deliverables)")
    tsk_cmp.add_argument("task_id")
    tsk_cmp.add_argument("--note", default="")
    tsk_cmp.add_argument("--expected-revision", type=int, default=None)

    # memory
    mem_p = sub.add_parser("memory", parents=[common], help="Manage scoped memories")
    mem_sub = mem_p.add_subparsers(dest="action", required=True)
    mem_list = mem_sub.add_parser("list", parents=[common], help="List memories")
    mem_list.add_argument("--scope", choices=MEMORY_SCOPES)
    mem_list.add_argument("--kind", default=None)
    mem_add = mem_sub.add_parser("add", parents=[common], help="Add a memory")
    mem_add.add_argument("--kind", default="learning", choices=["preference", "fact", "observation", "feedback", "decision", "learning"])
    mem_add.add_argument("--provenance", default="cli_session")
    mem_add.add_argument("--confidence", type=float, default=0.9)
    mem_remember = mem_sub.add_parser("remember", parents=[common], help="Save a user-confirmed preference or feedback")
    mem_remember.add_argument("--kind", default="preference", choices=("preference", "feedback"))
    mem_remember.add_argument("--evidence", required=True, help="Short excerpt or paraphrase of the user's confirmation")
    mem_remember.add_argument("--source-ref", help="Optional source reference")
    mem_remember.add_argument("--replaces", help="Correct an active memory in the same scope")
    for save_parser in (mem_add, mem_remember):
        save_parser.add_argument("--summary", required=True)
        save_parser.add_argument("--scope", default="brand", choices=MEMORY_SCOPES)
        save_parser.add_argument("--tags", default="")
        save_parser.add_argument("--related-id", action="append", help="Related record ID, repeatable")
    mem_sr = mem_sub.add_parser("search", parents=[common], help="Search memories")
    mem_sr.add_argument("query", nargs="?", default="")
    mem_sr.add_argument("--kind", default=None)
    mem_sr.add_argument("--tag", default=None)
    mem_ctx = mem_sub.add_parser("context", parents=[common], help="Show applicable, ranked memories and their evidence")
    mem_ctx.add_argument("--goal", default="")
    mem_ctx.add_argument("--related-id", action="append", help="Record ID relevant to the goal, repeatable")
    mem_ctx.add_argument("--limit", type=int, default=8)
    for scoped_parser in (mem_list, mem_add, mem_remember, mem_sr, mem_ctx):
        scoped_parser.add_argument("--brand")
        scoped_parser.add_argument("--project")
        scoped_parser.add_argument("--account")
    mem_ar = mem_sub.add_parser("archive", parents=[common], help="Archive a memory")
    mem_ar.add_argument("memory_id")
    mem_ar.add_argument("--account", help="Required when archiving an account-scoped memory")

    # session
    sess_p = sub.add_parser("session", parents=[common], help="Session lifecycle & handover")
    sess_sub = sess_p.add_subparsers(dest="action", required=True)
    sess_sub.add_parser("start", parents=[common], help="Start session and load context")
    sess_ho = sess_sub.add_parser("handover", parents=[common], help="Immediately save handover checkpoint")
    sess_ho.add_argument("--objective", default="")
    sess_ho.add_argument("--next", default=None, help="Comma-separated next actions")
    sess_ho.add_argument("--done", action="append", help="Completed work item, repeatable")
    sess_ho.add_argument("--decision", action="append", help="Decision or ADR reference, repeatable")
    sess_ho.add_argument("--changed", action="append", help="Changed record or file reference, repeatable")
    sess_ho.add_argument("--blocker", action="append", help="Open blocker, repeatable")
    sess_end = sess_sub.add_parser("end", parents=[common], help="End session, validate, sync docs, and backup")
    sess_end.add_argument("--summary", required=True)
    sess_end.add_argument("--next", default="")
    sess_end.add_argument("--objective", default="")
    sess_end.add_argument("--feedback", default="")

    # backup
    bak_p = sub.add_parser("backup", parents=[common], help="Create, verify, preview, and restore backups")
    bak_sub = bak_p.add_subparsers(dest="action", required=True)
    bak_cr = bak_sub.add_parser("create", parents=[common], help="Create backup archive")
    bak_cr.add_argument("--scope", default="data", choices=["data", "workspace"])
    bak_sub.add_parser("list", parents=[common], help="List backup archives")
    bak_vf = bak_sub.add_parser("verify", parents=[common], help="Verify backup integrity & checksums")
    bak_vf.add_argument("archive", type=Path)
    bak_rs = bak_sub.add_parser("restore", parents=[common], help="Preview or restore a backup")
    bak_rs.add_argument("archive", type=Path)
    bak_rs.add_argument("--target", type=Path, required=True)
    bak_rs.add_argument("--preview", action="store_true")
    bak_rs.add_argument("--overwrite", action="store_true")

    tx_p = sub.add_parser("transaction", parents=[common], help="Inspect and recover workspace transactions")
    tx_sub = tx_p.add_subparsers(dest="action", required=True)
    tx_sub.add_parser("list", parents=[common])
    tx_inspect = tx_sub.add_parser("inspect", parents=[common])
    tx_inspect.add_argument("transaction_id")
    tx_recover = tx_sub.add_parser("recover", parents=[common])
    tx_recover.add_argument("transaction_id", nargs="?")

    # docs, workspace, demo
    docs_p = sub.add_parser("docs", parents=[common], help="Documentation sync utilities")
    docs_sub = docs_p.add_subparsers(dest="action", required=True)
    docs_sub.add_parser("sync", parents=[common], help="Regenerate docs/TASKS.md from data/tasks/")

    ws_p = sub.add_parser("workspace", parents=[common], help="Workspace initialization")
    ws_sub = ws_p.add_subparsers(dest="action", required=True)
    ws_init = ws_sub.add_parser("init", parents=[common], help="Initialize a clean user workspace")
    ws_init.add_argument("--force", action="store_true")

    demo_p = sub.add_parser("demo", parents=[common], help="Demo data management")
    demo_sub = demo_p.add_subparsers(dest="action", required=True)
    demo_sub.add_parser("load", parents=[common], help="Load isolated demo records into data/")

    return parser


def _split_csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()] if value else []


def _voice_updates(args: argparse.Namespace) -> dict[str, list[str]]:
    fields = {
        "style_rules": args.style_rule, "avoid_phrases": args.avoid_phrase, "sample_hooks": args.sample_hook,
    }
    voice = {key: [item.strip() for item in values if item.strip()] for key, values in fields.items() if values is not None}
    if args.tone is not None:
        voice["tone"] = _split_csv(args.tone)
    return voice


def _print_agency_brief(brief: dict[str, Any]) -> None:
    print(f"# {brief['title']}")
    print(" | ".join(brief["scope"][f"{kind}_id"] or f"No {kind} selected" for kind in ("brand", "project", "account")))
    if brief["missing_inputs"]:
        print("Select " + ", ".join(brief["missing_inputs"]))
        for account in brief["available_accounts"]:
            print(f"  {account['id']} | {account['platform']} | {account['handle']}")
    if brief["memories"]:
        print("\n## Relevant memories")
        _print_memory_context(brief["memories"])
    for document in brief["documents"]:
        print()
        print(document["markdown"].strip())
    print()
    print("## Completion criteria")
    print(brief["completion_criteria"])


def _print_memory_context(items: list[dict[str, Any]]) -> None:
    if not items:
        print("No relevant memories found.")
    for item in items:
        print(f"{item['id']} | {item['scope']} | {item['summary']}")
        reason = item["retrieval"]["reason"]
        details = item["retrieval"]["matched_related_ids"] or item["retrieval"]["matched_terms"]
        print(f"  {reason}" + (f" ({', '.join(details)})" if details else ""))
        print(f"  Provenance {item['provenance']}")
        if item["confirmation"]:
            print(f"  Confirmation {item['confirmation']['evidence']}")
            if item["confirmation"].get("source_ref"):
                print(f"  Source {item['confirmation']['source_ref']}")


def _metric_counts(values: list[str]) -> dict[str, int]:
    result = {}
    for item in values:
        name, separator, value = item.partition("=")
        name = name.strip()
        if not separator or name not in METRICS or name in result:
            raise ValidationError(f"Provide each metric once as NAME=COUNT. Supported metrics: {', '.join(METRICS)}.")
        try:
            result[name] = int(value)
        except ValueError as exc:
            raise ValidationError(f"Metric '{name}' requires a whole count.") from exc
    return result


def _production_command(storage: StorageEngine, args: argparse.Namespace) -> Any:
    with storage.locked():
        scope = resolve_production_scope(
            storage, brand_id=args.brand, project_id=args.project, account_id=getattr(args, "account", None),
        )
        action = args.action
        if args.group == "idea":
            if action == "list":
                return [item for item in list_production_records(storage, scope, "idea") if args.status is None or item["status"] == args.status]
            if action == "select":
                return select_idea(
                    storage, scope, args.idea_id, note=args.note, research_ids=args.research,
                    expected_revision=args.expected_revision,
                )
            body = safe_resolve(storage.root, args.body_file).read_text(encoding="utf-8") if args.body_file else args.body
            caption = safe_resolve(storage.root, args.caption_file).read_text(encoding="utf-8") if args.caption_file else args.caption
            return draft_idea(storage, scope, args.idea_id, body=body, title=args.title, content_format=args.format,
                              hook=args.hook, caption=caption, cta=args.cta)
        if args.group == "research":
            if action == "list":
                return list_production_records(storage, scope, "research")
            if action == "record":
                return record_research(storage, scope, topic=args.topic, summary=args.summary, evidence=args.evidence)
            return review_research(storage, scope, args.research_id, outcome=args.outcome, note=args.note,
                                   evidence=args.evidence, expected_revision=args.expected_revision)
        if args.group == "calendar":
            if action == "list":
                return list_calendar(storage, scope, since=args.since, until=args.until)
            if action == "plan":
                return plan_calendar(storage, scope, args.content_id, at=args.at, note=args.note)
            if action == "confirm":
                return confirm_calendar(storage, scope, args.event_id, expected_revision=args.expected_revision)
            return cancel_calendar(storage, scope, args.event_id, note=args.note, expected_revision=args.expected_revision)
        if args.group == "publication":
            if action == "list":
                return list_production_records(storage, scope, "publication_report")
            return record_publication(storage, scope, args.content_id, owner_report=args.owner_report, url=args.url,
                                      post_id=args.post_id, published_at=args.published_at, reported_revision=args.reported_revision)
        if action == "list":
            return list_production_records(storage, scope, "analytics")
        return record_performance(storage, scope, args.report_id, source=args.source, captured_at=args.captured_at,
                                  window_start=args.window_start, window_end=args.window_end, metrics=_metric_counts(args.metric))


def _query_scope(storage: StorageEngine, args: argparse.Namespace) -> tuple[str, str | None]:
    account_id = getattr(args, "account", None)
    requested = [
        item for item in (
            args.brand,
            storage.read("project", args.project)["brand_id"] if args.project else None,
            storage.read("account", account_id)["brand_id"] if account_id else None,
        ) if item is not None
    ]
    if requested:
        if len(set(requested)) != 1:
            raise ValidationError("Brand, project, and account filters must belong to the same brand.")
        return requested[0], args.project
    active = storage.load_config()["system"]
    return active.get("active_brand_id") or "", active.get("active_project_id") or ""


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    as_json = getattr(args, "as_json", False)
    explicit_root = getattr(args, "root", None)

    try:
        if args.group == "transaction" and explicit_root is not None:
            root = explicit_root.resolve()
            if not root.is_dir():
                raise FileNotFoundError(f"Workspace directory not found at '{root}'.")
        elif args.group == "backup" and args.action in {"verify", "restore"} and explicit_root is None:
            root = Path.cwd()
        else:
            root = find_workspace_root(explicit_root, allow_template=args.group == "workspace")
        storage = StorageEngine(root)

        if args.group == "transaction":
            with storage.locked(recovery=True):
                if args.action == "list":
                    result = list_transactions(root)
                elif args.action == "inspect":
                    result = inspect_transaction(root, args.transaction_id)
                else:
                    result = recover_transactions(root, args.transaction_id)
            _emit(result, as_json)
            return 0

        if args.group == "approval":
            _emit(initialize_owner(storage, args.key), as_json)
            return 0

        if args.group == "reel":
            _emit(run_reel(storage, args), as_json)
            return 0

        if args.group == "agency":
            if args.action == "list":
                _emit(list_workflows(), as_json, lambda rows: [
                    print(f"{row['id']} | {row['title']} | {row['agent']}") for row in rows
                ])
                return 0
            scope = {"brand_id": args.brand, "project_id": args.project, "account_id": args.account}
            if args.action == "brief":
                _emit(build_brief(storage, args.workflow, goal=args.goal, related_ids=args.related_id, **scope), as_json, _print_agency_brief)
            else:
                task = queue_work(
                    storage, args.workflow, title=args.title, description=args.description, deliverables=args.deliverable,
                    dependencies=args.depends_on, **scope,
                )
                _emit(task, as_json, lambda row: print(f"Queued {row['id']} | {row['owner_agent']} | {row['title']}"))
            return 0

        if args.group in {"research", "calendar", "publication", "analytics"} or (
            args.group == "idea" and args.action != "create"
        ):
            result = _production_command(storage, args)
            if args.group == "idea" and args.action == "list":
                _emit(result, as_json, lambda rows: [
                    print(f"{r['id']} | {r['brand_id']} | {r['status']} | {r['title']}") for r in rows
                ] or (not rows and print("No ideas found.")))
            else:
                _emit(result, as_json)
            return 0

        if args.group == "doctor":
            info = _doctor(root)
            _emit(info, as_json, lambda d: print(
                f"Doctor: healthy={d['healthy']} | python={d['python_version']} | deps={d['dependencies']} "
                f"| pending recovery={d['transaction_recovery_required']}"
            ))
            return 0 if info["healthy"] else 1

        if args.group == "status":
            cfg = storage.load_config()["system"]
            counts = {k: len(storage.list(k)) for k in ("brand", "account", "project", "idea", "content", "task", "memory")}
            payload = {"version": __version__, "schema_version": cfg.get("schema_version"), "active_brand_id": cfg.get("active_brand_id"), "active_project_id": cfg.get("active_project_id"), "counts": counts}
            _emit(payload, as_json, lambda d: print(f"ClipCrop v{d['version']} | brand={d['active_brand_id'] or 'none'} | project={d['active_project_id'] or 'none'} | counts={d['counts']}"))
            return 0

        if args.group == "validate":
            errors = storage.validate_all()
            payload = {"valid": not errors, "errors": errors}
            if errors:
                _emit(payload, as_json, lambda d: print("Validation FAILED:\n" + "\n".join(f"  - {e}" for e in d["errors"])))
                return 1
            _emit(payload, as_json, lambda _: print("Validation PASSED."))
            return 0

        if args.group == "migrate":
            res = migrate_workspace(root)
            _emit(res, as_json, lambda d: print(f"Migrated {d['migrated_count']} file(s) to schema {d['schema_version']}."))
            return 0

        if args.group == "context":
            cfg = storage.load_config()
            if args.action == "show":
                res = {"active_brand_id": cfg["system"].get("active_brand_id"), "active_project_id": cfg["system"].get("active_project_id")}
                _emit(res, as_json, lambda d: print(f"brand={d['active_brand_id']} | project={d['active_project_id']}"))
                return 0
            if args.action == "switch":
                res = switch_context(storage, brand_id=args.brand, project_id=args.project)
                _emit(res, as_json, lambda d: print(f"Switched context: brand={d['active_brand_id']} | project={d['active_project_id']}"))
                return 0

        if args.group == "profile":
            if args.action == "list":
                items = storage.list("brand", status=args.status)
                _emit(items, as_json, lambda rows: [print(f"{r['id']} | {r['status']} | {r['name']}") for r in rows] or (not rows and print("No brands found.")))
                return 0
            if args.action == "create":
                rec = storage.create("brand", {
                    "id": args.id,
                    "name": args.name,
                    "tagline": args.tagline,
                    "target_audience": args.audience,
                    "pillars": _split_csv(args.pillars) or ["General"],
                    "voice": {"style_rules": [], "avoid_phrases": [], "sample_hooks": [], **_voice_updates(args)},
                    "status": "active",
                })
                _emit(rec, as_json, lambda r: print(f"Created brand {r['id']} ({r['name']})."))
                return 0
            if args.action == "update":
                updates = {k: v for k, v in {"name": args.name, "tagline": args.tagline, "target_audience": args.audience, "status": args.status}.items() if v is not None}
                if args.pillars is not None:
                    updates["pillars"] = _split_csv(args.pillars)
                voice_updates = _voice_updates(args)

                def edit_profile(record: dict[str, Any]) -> dict[str, Any]:
                    record.update(updates)
                    if voice_updates:
                        record["voice"].update(voice_updates)
                    return record

                rec = storage.update("brand", args.brand_id, edit_profile)
                _emit(rec, as_json, lambda r: print(f"Updated brand {r['id']} (rev {r['revision']})."))
                return 0

        if args.group == "account":
            if args.action == "list":
                items = storage.list("account", brand_id=args.brand, status=args.status, include_archived=args.status == "archived")
                _emit(items, as_json, lambda rows: [print(f"{r['id']} | {r['brand_id']} | {r['platform']}:{r['handle']} | {r['status']}") for r in rows] or (not rows and print("No accounts found.")))
                return 0
            if args.action == "archive":
                rec = archive_account(storage, args.account_id, brand_id=args.brand, expected_revision=args.expected_revision)
                _emit(rec, as_json, lambda r: print(f"Archived account {r['id']} ({r['platform']}:{r['handle']})."))
                return 0
            if args.action == "create":
                if not storage.exists("brand", args.brand):
                    raise ValidationError(f"Unknown brand '{args.brand}'.")
                account = {
                    "id": args.id,
                    "brand_id": args.brand,
                    "platform": args.platform,
                    "handle": args.handle,
                    "display_name": args.display_name or args.handle,
                    "status": "active",
                }
                if args.posting_cadence is not None:
                    account["posting_cadence"] = args.posting_cadence
                constraints = {
                    key: getattr(args, key) for key in ("max_chars", "hashtag_limit") if getattr(args, key) is not None
                }
                if constraints:
                    account["constraints"] = constraints
                rec = storage.create("account", account)
                _emit(rec, as_json, lambda r: print(f"Created account {r['id']} ({r['platform']}:{r['handle']})."))
                return 0

        if args.group == "project":
            if args.action == "list":
                items = storage.list("project", brand_id=args.brand, status=args.status)
                _emit(items, as_json, lambda rows: [print(f"{r['id']} | {r['brand_id']} | {r['status']} | {r['name']}") for r in rows] or (not rows and print("No projects found.")))
                return 0
            if args.action == "create":
                if not storage.exists("brand", args.brand):
                    raise ValidationError(f"Unknown brand '{args.brand}'.")
                rec = storage.create("project", {"id": args.id, "brand_id": args.brand, "name": args.name, "goal": args.goal, "target_platforms": [], "status": "active"})
                _emit(rec, as_json, lambda r: print(f"Created project {r['id']} ({r['name']})."))
                return 0

        if args.group == "idea":
            if args.action == "create":
                if not storage.exists("brand", args.brand):
                    raise ValidationError(f"Unknown brand '{args.brand}'.")
                rec = create_idea(
                    storage, ProductionScope(args.brand, args.project), title=args.title, angle=args.angle,
                    target_platforms=_split_csv(args.platforms), pillar=args.pillar,
                )
                _emit(rec, as_json, lambda r: print(f"Created idea {r['id']} ({r['title']})."))
                return 0

        if args.group == "content":
            if args.action in {"list", "search"}:
                with storage.locked():
                    brand, project = _query_scope(storage, args)
                    items = search_content(
                        storage, query=getattr(args, "query", ""), brand_id=brand,
                        project_id=project or None, account_id=args.account, status=args.status,
                    )
                    if project == "":
                        items = [item for item in items if not item.get("project_id")]
                _emit(items, as_json, lambda rows: [print(f"{r['id']} | {r['platform']} | {r['status']} | rev={r['revision']} | {r['title']}") for r in rows] or (not rows and print("No matching content.")))
                return 0
            if args.action == "create":
                rec = create_content(
                    storage, brand_id=args.brand, account_id=args.account, project_id=args.project,
                    title=args.title, platform=args.platform, content_format=args.format, hook=args.hook,
                    body=args.body, caption=args.caption, cta=args.cta, tags=_split_csv(args.tags),
                )
                _emit(rec, as_json, lambda r: print(f"Created content {r['id']} (status={r['status']}, rev={r['revision']})."))
                return 0
            if args.action == "update":
                updates = {
                    key: getattr(args, key) for key in ("title", "hook", "body", "caption", "cta", "scheduled_for")
                    if getattr(args, key) is not None
                }
                with storage.locked():
                    check_active_scope(storage, "content", args.content_id)
                    rec = update_content(storage, args.content_id, updates, expected_revision=args.expected_revision, note=args.note)
                _emit(rec, as_json, lambda r: print(f"Updated {r['id']} (status={r['status']}, rev={r['revision']}, approved={r['approval']['approved']})."))
                return 0
            if args.action == "transition":
                with storage.locked():
                    check_active_scope(storage, "content", args.content_id)
                    rec = transition_content(storage, args.content_id, args.target_status, expected_revision=args.expected_revision)
                _emit(rec, as_json, lambda r: print(f"Transitioned {r['id']} -> {r['status']}."))
                return 0
            if args.action == "approve":
                check_active_scope(storage, "content", args.content_id)
                rec = approve_content_human(storage, args.content_id, approver_name=args.by, notes=args.notes, owner_key=args.key)
                _emit(rec, as_json, lambda r: print(f"Approved {r['id']} deliverable revision {r['content_revision']}."))
                return 0
            if args.action == "revoke":
                check_active_scope(storage, "content", args.content_id)
                rec = revoke_content_human(storage, args.content_id, owner_key=args.key, actor=args.by)
                _emit(rec, as_json, lambda r: print(f"Revoked approval for {r['id']}."))
                return 0

        if args.group == "task":
            if args.action == "list":
                with storage.locked():
                    brand, project = _query_scope(storage, args)
                    if args.brand or args.project:
                        items = storage.list("task", brand_id=brand, project_id=project, status=args.status)
                    else:
                        items = [
                            task for task in storage.list("task", status=args.status)
                            if in_scope(task, brand, project or "")
                        ]
                _emit(items, as_json, lambda rows: [print(f"{r['id']} | {r['priority']} | {r['status']} | {r['title']}") for r in rows] or (not rows and print("No tasks found.")))
                return 0
            if args.action == "create":
                with storage.locked():
                    brand = _query_scope(storage, args)[0] if args.project else args.brand
                    rec = create_task(
                        storage, title=args.title, description=args.description, brand_id=brand,
                        project_id=args.project, priority=args.priority, owner_agent=args.agent,
                        dependencies=_split_csv(args.deps), expected_deliverables=_split_csv(args.deliverables),
                        due_date=args.due, review_required=args.review_required, completion_criteria=args.completion_criteria,
                    )
                _emit(rec, as_json, lambda r: print(f"Created task {r['id']} ({r['status']})."))
                return 0
            if args.action == "update":
                updates = {
                    key: value for key, value in {
                        "title": args.title, "description": args.description, "status": args.status,
                        "priority": args.priority, "owner_agent": args.agent, "due_date": args.due,
                        "review_required": args.review_required, "completion_criteria": args.completion_criteria,
                        "dependencies": _split_csv(args.deps) if args.deps is not None else None,
                        "expected_deliverables": _split_csv(args.deliverables) if args.deliverables is not None else None,
                    }.items() if value is not None
                }
                with storage.locked():
                    check_active_scope(storage, "task", args.task_id)
                    rec = update_task(storage, args.task_id, updates, note=args.note, expected_revision=args.expected_revision)
                _emit(rec, as_json, lambda r: print(f"Updated task {r['id']} ({r['status']})."))
                return 0
            if args.action == "complete":
                with storage.locked():
                    check_active_scope(storage, "task", args.task_id)
                    rec = complete_task(storage, args.task_id, note=args.note, expected_revision=args.expected_revision)
                _emit(rec, as_json, lambda r: print(f"Completed task {r['id']}."))
                return 0

        if args.group == "memory":
            if args.action == "archive":
                with storage.locked():
                    check_active_scope(storage, "memory", args.memory_id)
                    current = storage.read("memory", args.memory_id)
                    if (current.get("account_id") or None) != args.account:
                        raise ValidationError("Match the memory's account using --account before archiving it.")
                    rec = storage.archive("memory", args.memory_id)
                _emit(rec, as_json, lambda r: print(f"Archived memory {r['id']}."))
                return 0

            selected = {"brand_id": args.brand, "project_id": args.project, "account_id": args.account}
            if args.action in {"list", "search", "context"}:
                with storage.locked():
                    brand, project, account = resolve_memory_scope(storage, **selected)
                    if args.action == "context":
                        items = get_compact_context(
                            storage, brand_id=brand, project_id=project, account_id=account,
                            query=args.goal, related_ids=args.related_id, limit=args.limit,
                        )
                        _emit(items, as_json, _print_memory_context)
                    else:
                        items = search_memories(
                            storage, query=getattr(args, "query", ""), brand_id=brand, project_id=project,
                            account_id=account, scope=getattr(args, "scope", None), kind=args.kind, tag=getattr(args, "tag", None),
                        )
                        _emit(items, as_json, lambda rows: [print(f"{r['id']} | {r['scope']}:{r['kind']} | {r['summary']}") for r in rows] or (not rows and print("No memories found.")))
                return 0
            if args.action in {"add", "remember"}:
                with storage.locked():
                    if args.scope != "global":
                        brand, project, _ = resolve_memory_scope(storage, **selected)
                        selected["brand_id"] = brand or None
                        if args.scope in {"project", "account"}:
                            selected["project_id"] = project
                    payload = {
                        **selected, "scope": args.scope, "summary": args.summary, "kind": args.kind,
                        "tags": _split_csv(args.tags), "related_ids": args.related_id,
                    }
                    if args.action == "remember":
                        rec = remember_user_feedback(
                            storage, **payload, evidence=args.evidence, source_ref=args.source_ref, replaces_id=args.replaces,
                        )
                    else:
                        rec = add_memory(storage, **payload, provenance=args.provenance, confidence=args.confidence)
                _emit(rec, as_json, lambda r: print(f"Saved memory {r['id']} ({r['scope']}:{r['kind']})."))
                return 0

        if args.group == "session":
            if args.action == "start":
                ctx = start_session(storage)
                _emit(ctx, as_json, lambda d: print(
                    f"Session {d['current_session']['id']} | brand={d['system'].get('active_brand_id') or 'none'} "
                    f"| tasks={len(d['pending_tasks'])} | memories={len(d['memories'])}"
                ))
                return 0
            if args.action == "handover":
                ho = save_handover(
                    storage, objective=args.objective, completed_work=args.done, important_decisions=args.decision,
                    changed_records=args.changed, blockers=args.blocker,
                    next_actions=_split_csv(args.next) if args.next is not None else None,
                )
                _emit(ho, as_json, lambda d: print(f"Handover saved at {d['updated_at']}."))
                return 0
            if args.action == "end":
                res = end_session(storage, summary=args.summary, next_actions=_split_csv(args.next), objective=args.objective, feedback=args.feedback)
                _emit(res, as_json, lambda d: print(f"Session {d['session']['id']} completed."))
                return 0

        if args.group == "backup":
            if args.action == "create":
                res = create_backup(root, scope=args.scope)
                _emit(res, as_json, lambda d: print(f"Backup created: {d['path']} ({d['file_count']} files)"))
                return 0
            if args.action == "list":
                items = list_backups(root)
                _emit(items, as_json, lambda rows: [print(f"{r['name']} ({r['size_bytes']} bytes)") for r in rows] or (not rows and print("No backups found.")))
                return 0
            if args.action == "verify":
                res = verify_backup(args.archive)
                _emit(res, as_json, lambda d: print(f"Backup verified: scope={d['scope']}, files={d['file_count']}"))
                return 0
            if args.action == "restore":
                if args.preview:
                    res = preview_restore(args.archive, args.target)
                    _emit(res, as_json, lambda d: print(f"Preview: {len(d['new_files'])} new, {len(d['conflicts'])} conflicts"))
                else:
                    res = restore_backup(args.archive, args.target, overwrite=args.overwrite)
                    _emit(res, as_json, lambda d: print(f"Restored {d['restored_count']} file(s) to {d['target_dir']}"))
                return 0

        if args.group == "docs" and args.action == "sync":
            out = sync_tasks_doc(root)
            _emit({"synced": out.relative_to(root).as_posix()}, as_json, lambda d: print(f"Synced {d['synced']}"))
            return 0

        if args.group == "workspace" and args.action == "init":
            res = _init_clean_workspace(root, force=args.force)
            _emit(res, as_json, lambda d: print(f"Initialized clean workspace at {d['workspace_root']}"))
            return 0

        if args.group == "demo" and args.action == "load":
            res = _load_demo_workspace(root)
            _emit(res, as_json, lambda d: print(f"Loaded {d['files_copied']} demo file(s) into data/."))
            return 0

        return 1
    except (CreatorOSError, OSError, ValueError) as exc:
        if as_json:
            print(json.dumps({"error": type(exc).__name__, "message": str(exc)}, indent=2))
        else:
            print(f"Error [{type(exc).__name__}]: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
