"""Regenerate docs/TASKS.md from machine-readable data/tasks/*.json records."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from creatoros.storage import StorageEngine, safe_resolve, utc_now_iso


def render_tasks_markdown(tasks: list[dict[str, Any]]) -> str:
    """Render a clean Markdown task board from machine-readable task records."""
    lines = [
        "# CreatorOS — Tasks",
        "",
        "> **Auto-generated from `data/tasks/*.json`**. Do not edit manually; run `python -m creatoros docs sync`.",
        f"> Last synced: `{utc_now_iso()}`",
        "",
    ]
    groups = [
        ("Active & In Progress", {"in_progress", "assigned", "review"}),
        ("Backlog & Blocked", {"backlog", "blocked"}),
        ("Completed", {"completed"}),
        ("Cancelled", {"cancelled"}),
    ]
    for heading, statuses in groups:
        matched = [t for t in tasks if t.get("status") in statuses]
        lines.append(f"## {heading} ({len(matched)})")
        if not matched:
            lines.append("- _None_")
        else:
            for t in matched:
                check = "x" if t.get("status") == "completed" else " "
                owner = f" @{t['owner_agent']}" if t.get("owner_agent") else ""
                brand = f" [{t['brand_id']}]" if t.get("brand_id") else ""
                lines.append(
                    f"- [{check}] `{t['id']}` ({t.get('priority', 'medium')}, {t.get('status')}){brand}{owner}: {t['title']}"
                )
        lines.append("")
    return "\n".join(lines)


def sync_tasks_doc(root: Path) -> Path:
    """Write rendered docs/TASKS.md from current task records."""
    storage = StorageEngine(root)
    with storage.locked():
        tasks = storage.list("task", include_archived=False)
        target = safe_resolve(root, Path("docs") / "TASKS.md")
        storage.write_bytes(target, render_tasks_markdown(tasks).encode("utf-8"))
        storage.append_activity("docs_tasks_synced", {"task_count": len(tasks)})
    return target
