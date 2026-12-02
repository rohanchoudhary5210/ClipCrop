"""Shared filesystem, JSON, logging, and timestamp utilities for CreatorOS."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


ENTITY_DIRS: dict[str, str] = {
    "brand": "brands",
    "account": "accounts",
    "project": "projects",
    "content": "content",
    "task": "tasks",
    "memory": "memories",
    "decision": "decisions",
    "session": "sessions",
}


def find_workspace_root(start: Path | None = None) -> Path:
    """Locate the CreatorOS workspace root containing config.json."""
    current = (start or Path(__file__).resolve().parent.parent).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "config.json").is_file():
            return candidate
    raise FileNotFoundError("Could not locate CreatorOS config.json in workspace hierarchy.")


def now_iso() -> str:
    """Return current local time as an ISO-8601 string with timezone offset."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load_json(path: Path) -> Any:
    """Read and parse a UTF-8 JSON file."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path: Path, payload: Any) -> None:
    """Write a JSON payload with stable formatting and UTF-8 encoding."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def load_config(root: Path) -> dict[str, Any]:
    """Load workspace config.json."""
    return load_json(root / "config.json")


def load_entities(root: Path, entity_type: str) -> dict[str, dict[str, Any]]:
    """Load all JSON records for an entity type, keyed by record ID."""
    folder = root / "data" / ENTITY_DIRS[entity_type]
    records: dict[str, dict[str, Any]] = {}
    if not folder.is_dir():
        return records
    for file_path in sorted(folder.glob("*.json")):
        data = load_json(file_path)
        record_id = data.get("id") or file_path.stem
        records[record_id] = data
    return records


def log_activity(root: Path, event: str, details: dict[str, Any] | None = None) -> None:
    """Append a structured JSONL audit event to logs/activity.jsonl."""
    log_path = root / "logs" / "activity.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": now_iso(),
        "event": event,
        "details": details or {},
    }
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
