"""Content lifecycle and human-approval-gate CLI (delegates to creatoros.lifecycle)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from creatoros.context import check_active_scope, in_scope
from creatoros.errors import ApprovalRequiredError, LifecycleError
from creatoros.lifecycle import LIFECYCLE_TRANSITIONS, approve_content_human, transition_content
from creatoros.storage import StorageEngine, find_workspace_root


def approve_content(
    root: Path,
    content_id: str,
    approver: str,
    notes: str = "",
    owner_key: Path | None = None,
) -> dict[str, Any]:
    """Record explicit human approval on a content item."""
    storage = StorageEngine(root)
    check_active_scope(storage, "content", content_id)
    return approve_content_human(
        storage,
        content_id,
        approver_name=approver,
        notes=notes,
        owner_key=owner_key,
    )


def set_content_status(root: Path, content_id: str, new_status: str) -> dict[str, Any]:
    """Transition content status while enforcing the mandatory human-approval gate."""
    try:
        storage = StorageEngine(root)
        with storage.locked():
            check_active_scope(storage, "content", content_id)
            return transition_content(storage, content_id, new_status)
    except ApprovalRequiredError as exc:
        raise PermissionError(str(exc)) from exc
    except LifecycleError as exc:
        raise PermissionError(str(exc)) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage CreatorOS content items and approvals.")
    parser.add_argument("--root", type=Path, default=None, help="Workspace root directory")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List content items for the active brand")

    approve_p = sub.add_parser("approve", help="Record human approval for a content item")
    approve_p.add_argument("content_id")
    approve_p.add_argument("--by", required=True, help="Human approver name")
    approve_p.add_argument("--notes", default="", help="Optional approval notes")
    approve_p.add_argument("--key", type=Path, required=True, help="Encrypted owner private key")

    status_p = sub.add_parser("status", help="Transition a content item's status")
    status_p.add_argument("content_id")
    status_p.add_argument("new_status", choices=sorted(LIFECYCLE_TRANSITIONS.keys()))

    args = parser.parse_args(argv)
    root = find_workspace_root(args.root)
    storage = StorageEngine(root)

    if args.command == "list":
        context = storage.load_config()["system"]
        brand = context.get("active_brand_id") or ""
        project = context.get("active_project_id") or ""
        for item in storage.list("content", brand_id=brand):
            if not in_scope(item, brand, project):
                continue
            approved = item.get("approval", {}).get("approved", False)
            print(f"{item['id']} | {item['platform']} | {item['status']} | approved={approved} | {item['title']}")
        return 0

    if args.command == "approve":
        item = approve_content(root, args.content_id, args.by, args.notes, owner_key=args.key)
        print(f"Approved {item['id']} (status={item['status']}, by={item['approval']['approved_by']}).")
        return 0

    if args.command == "status":
        item = set_content_status(root, args.content_id, args.new_status)
        print(f"Updated {item['id']} -> status={item['status']}.")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
