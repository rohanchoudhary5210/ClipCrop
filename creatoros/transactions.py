"""Recoverable transactions over CreatorOS workspace files."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

from creatoros.errors import ConcurrencyError, PathSecurityError, TransactionRecoveryRequired, ValidationError
from creatoros.storage import StorageEngine, atomic_write_bytes, atomic_write_json, is_portable_path_component, read_json, safe_resolve, utc_now_iso

JOURNAL_DIR = "logs/.transactions"
_VALID_ID = re.compile(r"txn-[0-9a-f]{32}")


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _seal(record: dict[str, Any]) -> str:
    return _digest(json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii"))


def _fsync_directory(directory: Path) -> None:
    if os.name != "nt":
        descriptor = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _flush_parents(root: Path, directory: Path) -> None:
    while directory.is_relative_to(root):
        _fsync_directory(directory)
        if directory == root:
            break
        directory = directory.parent


def _journal_path(root: Path, txid: str) -> Path:
    if not _VALID_ID.fullmatch(txid):
        raise ValidationError(f"Invalid transaction ID '{txid}'.")
    return _journal_directory(root) / f"{txid}.json"


def _journal_directory(root: Path) -> Path:
    path = safe_resolve(root, JOURNAL_DIR)
    if path != root / JOURNAL_DIR or (path.exists() and not path.is_dir()):
        raise PathSecurityError("The journal must use its canonical workspace directory.")
    return path


def _target(root: Path, relative: str) -> Path:
    parts = relative.split("/")
    folded = [part.casefold() for part in parts]
    if (
        not all(map(is_portable_path_component, parts))
        or folded == ["logs"]
        or folded[:2] in (["logs", ".locks"], ["logs", ".transactions"])
    ):
        raise PathSecurityError(f"Invalid transaction target '{relative}'.")
    path = root.joinpath(*parts)
    if safe_resolve(root, relative) != path or path.is_symlink() or (path.exists() and not path.is_file()):
        raise PathSecurityError(f"Transaction requires a regular, unaliased path '{relative}'.")
    return path


def _file_bytes(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _revision(data: bytes | None) -> int | None:
    if data is not None:
        try:
            value = json.loads(data)
        except (ValueError, UnicodeError):
            return None
        if isinstance(value, dict) and type(value.get("revision")) is int:
            return value["revision"]
    return None


def _state(data: bytes | None) -> dict[str, Any] | None:
    if data is None:
        return None
    return {"sha256": _digest(data), "bytes": base64.b64encode(data).decode("ascii")}


def _decode(state: dict[str, Any] | None) -> bytes | None:
    if state is None:
        return None
    data = base64.b64decode(state["bytes"], validate=True)
    if _digest(data) != state["sha256"]:
        raise ValueError("File image checksum mismatch.")
    return data


def _read_entry(root: Path, path: Path) -> dict[str, Any]:
    try:
        if path.is_symlink() or path != _journal_path(root, path.stem):
            raise ValueError("Journal filename is invalid.")
        envelope = read_json(path)
        record = envelope["record"]
        if (
            not isinstance(record, dict) or _seal(record) != envelope["sha256"]
            or record["version"] != 1 or record["id"] != path.stem
            or record["state"] not in {"prepared", "committed", "rolled_back"}
            or not isinstance(record["changes"], list)
        ):
            raise ValueError("Journal integrity check failed.")
        for change in record["changes"]:
            if not isinstance(change["path"], str) or (
                change["expected_revision"] is not None and type(change["expected_revision"]) is not int
            ):
                raise ValueError("Invalid journal path or expected revision.")
            for image in (change["before"], change["after"]):
                if image is not None and not re.fullmatch(r"[0-9a-f]{64}", image["sha256"]):
                    raise ValueError("Invalid journal file digest.")
        return record
    except (OSError, ValueError, KeyError, TypeError, ValidationError, PathSecurityError) as exc:
        raise TransactionRecoveryRequired(f"Unreadable transaction journal '{path.name}': {exc}") from exc


def list_transactions(root: Path) -> list[dict[str, Any]]:
    records = []
    for path in sorted(_journal_directory(root).glob("*.json")):
        try:
            record = _read_entry(root, path)
            records.append({
                "id": record["id"], "state": record["state"], "operation": record.get("operation"),
                "affected_paths": len(record["changes"]), "prepared_at": record.get("prepared_at"),
            })
        except TransactionRecoveryRequired as exc:
            records.append({"id": path.stem, "state": "corrupt", "error": str(exc)})
    return records


def require_clear(root: Path) -> None:
    blocked = [record for record in list_transactions(root) if record["state"] in {"prepared", "corrupt"}]
    if blocked:
        ids = ", ".join(record["id"] for record in blocked)
        raise TransactionRecoveryRequired(
            f"Workspace requires transaction recovery ({ids}). Run 'creatoros transaction list' and 'creatoros transaction recover'."
        )


def inspect_transaction(root: Path, txid: str) -> dict[str, Any]:
    path = _journal_path(root, txid)
    if not path.is_file():
        raise ValidationError(f"Unknown transaction '{txid}'.")
    record = _read_entry(root, path)
    # Inspect metadata without printing full file images or embedded content.
    return {**record, "changes": [_change_summary(change) for change in record["changes"]]}


def _change_summary(change: dict[str, Any]) -> dict[str, Any]:
    return {
        "path": change["path"], "expected_revision": change["expected_revision"],
        "before": {"sha256": change["before"]["sha256"]} if change["before"] is not None else None,
        "after": {"sha256": change["after"]["sha256"]} if change["after"] is not None else None,
    }


def _write_journal(root: Path, record: dict[str, Any]) -> None:
    path = _journal_path(root, record["id"])
    atomic_write_json(path, {"record": record, "sha256": _seal(record)})
    _flush_parents(root, path.parent)


def _finish(root: Path, record: dict[str, Any], state: str) -> None:
    _write_journal(root, {
        **record, "state": state, "finished_at": utc_now_iso(),
        "changes": [_change_summary(change) for change in record["changes"]],
    })


def _apply(root: Path, relative: str, expected: bytes | None, intended: bytes | None) -> None:
    path = _target(root, relative)
    if _file_bytes(path) != expected:
        raise ConcurrencyError(f"Transaction conflict at '{relative}'.")
    if intended is None:
        path.unlink()
    else:
        atomic_write_bytes(path, intended, overwrite=expected is not None)
    _flush_parents(root, path.parent)


def _rollback(root: Path, record: dict[str, Any]) -> None:
    planned = []
    seen: set[str] = set()
    try:
        for change in record["changes"]:
            relative = change["path"]
            if relative.casefold() in seen:
                raise ValueError(f"Duplicate path '{relative}'.")
            seen.add(relative.casefold())
            before, after = _decode(change["before"]), _decode(change["after"])
            if before == after or _revision(before) != change["expected_revision"]:
                raise ValueError(f"Invalid recorded state for '{relative}'.")
            actual = _file_bytes(_target(root, relative))
            if actual != before and actual != after:
                raise ConcurrencyError(f"Unrelated changes at '{relative}'. No recovery writes were started.")
            if actual != before:
                planned.append((relative, actual, before))
        if not seen:
            raise ValueError("Missing prepared changes.")
    except (OSError, ValueError, KeyError, TypeError, PathSecurityError, ConcurrencyError) as exc:
        raise TransactionRecoveryRequired(f"Cannot recover '{record['id']}': {exc}") from exc

    for relative, actual, before in reversed(planned):
        _apply(root, relative, actual, before)
    _finish(root, record, "rolled_back")


def recover_transactions(root: Path, txid: str | None = None) -> list[dict[str, Any]]:
    storage = StorageEngine(root)
    with storage.locked(recovery=True):
        return _recover_locked(storage.root, txid)


def _recover_locked(root: Path, txid: str | None) -> list[dict[str, Any]]:
    records = list_transactions(root)
    if txid is not None:
        path = _journal_path(root, txid)
        if not path.is_file():
            raise ValidationError(f"Unknown transaction '{txid}'.")
        records = [record for record in records if record["id"] == txid]
    if any(record["state"] == "corrupt" for record in records):
        raise TransactionRecoveryRequired("A journal is corrupt. Preserve the workspace and use a verified backup or repair the journal offline.")
    pending = [record for record in records if record["state"] == "prepared"]
    if len(pending) > 1:
        raise TransactionRecoveryRequired("Multiple prepared transactions are present. Review the journals before recovering.")
    for record in pending:
        full = _read_entry(root, _journal_path(root, record["id"]))
        _rollback(root, full)
    return [inspect_transaction(root, record["id"]) for record in (pending if txid is None else records)]


class WorkspaceTransaction:
    """Stage paths under the workspace lock and persist exact before/after images."""

    def __init__(self, root: Path, operation: str):
        self.root = root
        self.operation = operation
        self.staged: dict[Path, bytes | None] = {}
        self.original: dict[Path, bytes | None] = {}
        self.activity: list[dict[str, Any]] = []
        self.aborted = False

    def stage(self, path: Path, value: bytes | None, *, overwrite: bool = True) -> None:
        relative = path.relative_to(self.root).as_posix()
        _target(self.root, relative)
        if path not in self.original:
            self.original[path] = _file_bytes(path)
        if not overwrite and self.staged.get(path, self.original[path]) is not None:
            raise FileExistsError(str(path))
        self.staged[path] = value

    def commit(self) -> None:
        if self.aborted:
            raise TransactionRecoveryRequired("A nested operation failed before transaction preparation. No records were written.")
        changes = []
        seen: set[str] = set()
        for path, intended in self.staged.items():
            original = self.original[path]
            if original == intended:
                continue
            relative = path.relative_to(self.root).as_posix()
            if relative.casefold() in seen:
                raise PathSecurityError(f"Transaction contains case-equivalent paths at '{relative}'.")
            seen.add(relative.casefold())
            if _file_bytes(_target(self.root, relative)) != original:
                raise ConcurrencyError(f"Transaction conflict at '{relative}' before preparation.")
            changes.append({
                "path": relative, "expected_revision": _revision(original),
                "before": _state(original), "after": _state(intended),
            })
        if not changes:
            return
        record = {
            "version": 1, "id": f"txn-{uuid.uuid4().hex}", "state": "prepared",
            "operation": self.operation, "prepared_at": utc_now_iso(), "changes": changes,
        }
        _write_journal(self.root, record)
        try:
            for change in changes:
                _apply(self.root, change["path"], _decode(change["before"]), _decode(change["after"]))
            for change in changes:
                if _file_bytes(_target(self.root, change["path"])) != _decode(change["after"]):
                    raise ConcurrencyError(f"Transaction conflict at '{change['path']}' before commit.")
        except (OSError, ConcurrencyError, PathSecurityError):
            _rollback(self.root, record)
            raise
        _finish(self.root, record, "committed")
