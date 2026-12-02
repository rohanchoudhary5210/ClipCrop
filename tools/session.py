"""Session startup and completion workflow CLI (delegates to creatoros.sessions)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from creatoros.errors import CreatorOSError
from creatoros.sessions import end_session, start_session
from creatoros.storage import StorageEngine, find_workspace_root


def build_startup_context(root: Path) -> dict[str, Any]:
    """Assemble active brand, project, tasks, content, memories, decisions, and instructions."""
    return start_session(StorageEngine(root))


def complete_session(
    root: Path,
    summary: str,
    next_actions: list[str],
    feedback: str = "",
) -> dict[str, Any]:
    """Validate workspace, persist session & handover records, sync docs, and backup."""
    res = end_session(
        StorageEngine(root),
        summary=summary,
        next_actions=next_actions,
        feedback=feedback,
    )
    backup_path = res["backup"]["path"] if res.get("backup") else None
    return {"session": res["session"], "backup": backup_path}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ClipCrop session lifecycle manager.")
    parser.add_argument("--root", type=Path, default=None, help="Workspace root directory")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("start", help="Load and display session startup context")
    end_p = sub.add_parser("end", help="Save session summary, next actions, and backup")
    end_p.add_argument("--summary", required=True)
    end_p.add_argument("--next", default="")
    end_p.add_argument("--feedback", default="")

    args = parser.parse_args(argv)
    root = find_workspace_root(args.root)

    if args.command == "start":
        ctx = build_startup_context(root)
        print(f"ClipCrop session {ctx['current_session']['id']} (brand={ctx['system'].get('active_brand_id') or 'none'})")
        return 0
    if args.command == "end":
        next_list = [part.strip() for part in args.next.split(",") if part.strip()]
        try:
            res = complete_session(root, args.summary, next_list, args.feedback)
        except (CreatorOSError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        print(f"Session saved: {res['session']['id']}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
