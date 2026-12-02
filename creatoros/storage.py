"""Reliable, atomic, locked, schema-validated JSON storage engine for CreatorOS."""

from __future__ import annotations

import json
import os
import re
import secrets
import tempfile
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock, local
from typing import Any, Callable
from weakref import WeakValueDictionary

from creatoros import SCHEMA_VERSION
from creatoros.errors import (
    ConcurrencyError,
    CreatorOSError,
    DegradedEnvironmentError,
    DuplicateRecordError,
    PathSecurityError,
    RecordNotFoundError,
    ValidationError,
)
from creatoros.schemas import (
    APPROVAL_GATED_STATUSES,
    ENTITY_SPECS,
    assert_valid_record,
    check_referential_integrity,
    ensure_jsonschema_available,
    load_schema,
)

try:
    from filelock import FileLock, Timeout
except ImportError:  # pragma: no cover - tested via explicit degraded check
    FileLock = None  # type: ignore[assignment,misc]

_lock_factory_guard = Lock()
_workspace_locks: WeakValueDictionary[str, Any] = WeakValueDictionary()
_transaction_context = local()
_windows_devices = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])", re.IGNORECASE)
WORKSPACE_TEMPLATE = "config.example.json"


def is_portable_path_component(name: str) -> bool:
    return bool(name) and not (
        name.endswith((" ", "."))
        or any(ord(char) < 32 or char in '<>:"/\\|?*' for char in name)
        or _windows_devices.fullmatch(name.split(".")[0].rstrip())
    )

def ensure_filelock_available() -> None:
    """Fail loudly if filelock is not installed in the active environment."""
    if FileLock is None:
        raise DegradedEnvironmentError(
            "DEGRADED ENVIRONMENT: 'filelock' is not installed. "
            "Cross-platform file locking is unavailable. Run scripts/setup.ps1 or install into .venv."
        )


def utc_now_iso() -> str:
    """Return current UTC time as an ISO-8601 string with Z suffix."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_id(prefix: str) -> str:
    """Generate a stable, collision-resistant ID with UTC date and random hex suffix."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = secrets.token_hex(3)
    return f"{prefix}-{stamp}-{suffix}"


def find_workspace_root(start: Path | None = None, *, allow_template: bool = False) -> Path:
    """Locate a workspace or a fresh checkout when initializing."""
    def has_config(candidate: Path) -> bool:
        return (candidate / "config.json").is_file() or (
            allow_template and (candidate / WORKSPACE_TEMPLATE).is_file() and (candidate / "schemas").is_dir()
        )

    def is_workspace(candidate: Path) -> bool:
        return has_config(candidate) or any((candidate / "logs" / ".transactions").glob("*.json"))

    if start is not None:
        root = start.resolve()
        if not is_workspace(root):
            raise FileNotFoundError(f"CreatorOS config.json not found at explicit root '{root}'.")
        return root
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if is_workspace(candidate):
            return candidate
    fallback = Path(__file__).resolve().parent.parent
    if has_config(fallback):
        return fallback
    raise FileNotFoundError("Could not locate CreatorOS config.json in workspace hierarchy.")


def _plain_resolve(path: Path) -> Path:
    """resolve(), minus the Windows '\\\\?\\' long-path prefix it can return while another thread holds the file open."""
    resolved = path.resolve()
    text = str(resolved)
    if text.startswith("\\\\?\\UNC\\"):
        return Path("\\\\" + text[8:])
    if text.startswith("\\\\?\\"):
        return Path(text[4:])
    return resolved


def safe_resolve(root: Path, relative_path: str | Path) -> Path:
    """Resolve a workspace-relative path and block any path traversal outside root."""
    rel = Path(relative_path)
    if rel.anchor or re.match(r"^[A-Za-z]:", str(rel)):
        raise PathSecurityError(f"Absolute paths are not permitted: {relative_path}")
    if ".." in str(rel).replace("\\", "/").split("/"):
        raise PathSecurityError(f"Parent path segments are not permitted: {relative_path}")
    root_resolved = _plain_resolve(root)
    target = _plain_resolve(root_resolved / rel)
    try:
        target.relative_to(root_resolved)
    except ValueError as exc:
        raise PathSecurityError(f"Path traversal blocked: '{relative_path}' escapes workspace root.") from exc
    return target


def atomic_write_json(target: Path, payload: Any) -> None:
    """Serialize strict, readable JSON before replacing the destination."""
    atomic_write_bytes(target, json_bytes(payload))


def json_bytes(payload: Any) -> bytes:
    return (json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def atomic_write_bytes(target: Path, data: bytes, *, overwrite: bool = True) -> None:
    """Commit bytes via a sibling temporary file, with optional exclusive creation."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=target.parent,
            prefix=".write-",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        if overwrite:
            os.replace(tmp_path, target)
        elif os.name == "nt":
            os.rename(tmp_path, target)
        else:
            os.link(tmp_path, target)
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def read_json(path: Path) -> Any:
    """Read and parse a UTF-8 JSON file, raising ValidationError on corruption."""
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle, parse_constant=_reject_nonfinite)
    except (ValueError, UnicodeError) as exc:
        raise ValidationError(f"Corrupted JSON in '{path}': {exc}") from exc


def _reject_nonfinite(value: str) -> Any:
    raise ValueError(f"'{value}' is not a JSON number")


class StorageEngine:
    """Centralized, locked, schema-validated persistence layer for CreatorOS."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    @contextmanager
    def locked(self, *, recovery: bool = False):
        """Serialize cooperating readers and writers, including cross-record checks."""
        ensure_filelock_available()
        path = safe_resolve(self.root, "logs/.locks/workspace.lock")
        if path != self.root / "logs/.locks/workspace.lock":
            raise PathSecurityError("The workspace lock must use its canonical path.")
        path.parent.mkdir(parents=True, exist_ok=True)
        with _lock_factory_guard:
            key = os.path.normcase(str(path))
            lock = _workspace_locks.get(key)
            if lock is None:
                lock = FileLock(str(path), timeout=10)
                _workspace_locks[key] = lock
        try:
            nested = lock.is_locked
            with lock:
                if not nested and not recovery:
                    from creatoros.transactions import require_clear

                    require_clear(self.root)
                yield
        except Timeout as exc:
            raise ConcurrencyError("Workspace lock timed out. Retry after the current operation finishes.") from exc

    @property
    def _transaction(self):
        active = getattr(_transaction_context, "active", {})
        return active.get(self.root)

    @contextmanager
    def transaction(self, operation: str):
        """Stage all related writes and commit them under one workspace lock."""
        from creatoros.transactions import WorkspaceTransaction

        with self.locked():
            existing = self._transaction
            if existing is not None:
                try:
                    yield
                except BaseException:
                    existing.aborted = True
                    raise
                return

            active = getattr(_transaction_context, "active", None)
            if active is None:
                active = _transaction_context.active = {}
            transaction = WorkspaceTransaction(self.root, operation)
            active[self.root] = transaction
            try:
                yield
                transaction.commit()
            finally:
                del active[self.root]
            for entry in transaction.activity:
                self._write_activity(entry)

    def read_bytes(self, path: Path) -> bytes:
        transaction = self._transaction
        if transaction is not None and path in transaction.staged:
            data = transaction.staged[path]
            if data is None:
                raise FileNotFoundError(str(path))
            return data
        return path.read_bytes()

    def read_json(self, path: Path) -> Any:
        try:
            return json.loads(self.read_bytes(path).decode("utf-8"), parse_constant=_reject_nonfinite)
        except ValueError as exc:
            raise ValidationError(f"Corrupted JSON in '{path}': {exc}") from exc

    def file_exists(self, path: Path) -> bool:
        transaction = self._transaction
        if transaction is not None and path in transaction.staged:
            return transaction.staged[path] is not None
        return path.is_file()

    def json_paths(self, folder: Path) -> list[Path]:
        paths = set(folder.glob("*.json"))
        transaction = self._transaction
        if transaction is not None:
            paths.update(path for path in transaction.staged if path.parent == folder and path.suffix == ".json")
        return sorted(path for path in paths if self.file_exists(path) or path.is_symlink())

    def write_bytes(self, path: Path, data: bytes, *, overwrite: bool = True) -> None:
        with self.locked():
            transaction = self._transaction
            if transaction is not None:
                transaction.stage(path, data, overwrite=overwrite)
            else:
                atomic_write_bytes(path, data, overwrite=overwrite)

    def write_json(self, path: Path, value: Any) -> None:
        self.write_bytes(path, json_bytes(value))

    def delete_file(self, path: Path) -> None:
        with self.locked():
            transaction = self._transaction
            if transaction is not None:
                transaction.stage(path, None)
            else:
                path.unlink()

    def _record_path(self, entity_type: str, record_id: str) -> Path:
        if entity_type not in ENTITY_SPECS:
            raise ValidationError(f"Unknown entity type: '{entity_type}'")
        if not isinstance(record_id, str) or not is_portable_path_component(record_id):
            raise PathSecurityError(f"Invalid record ID '{record_id}'.")
        spec = ENTITY_SPECS[entity_type]
        relative = Path("data") / spec.data_dir / f"{record_id}.json"
        path = self.root / relative
        if safe_resolve(self.root, relative) != path or path.is_symlink():
            raise PathSecurityError(f"Aliased record path is not permitted: {relative}")
        return path

    def load_config(self) -> dict[str, Any]:
        with self.locked():
            config = self.read_json(safe_resolve(self.root, "config.json"))
            if not isinstance(config, dict) or not isinstance(config.get("system"), dict):
                raise ValidationError("config.json must contain a system object.")
            for field in ("active_brand_id", "active_project_id"):
                if field in config["system"] and not isinstance(config["system"][field], str):
                    raise ValidationError(f"config.json system.{field} must be a string.")
            return config

    def save_config(self, config: dict[str, Any]) -> None:
        with self.locked():
            self.write_json(safe_resolve(self.root, "config.json"), config)

    def append_activity(self, event: str, details: dict[str, Any] | None = None, actor: str = "system") -> None:
        entry = {
            "timestamp": utc_now_iso(),
            "event": event,
            "actor": actor,
            "details": details or {},
        }
        with self.locked():
            transaction = self._transaction
            if transaction is not None:
                transaction.activity.append(entry)
            else:
                self._write_activity(entry)

    def _write_activity(self, entry: dict[str, Any]) -> None:
        log_path = safe_resolve(self.root, Path("logs") / "activity.jsonl")
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
            handle.flush()

    def exists(self, entity_type: str, record_id: str) -> bool:
        return self.file_exists(self._record_path(entity_type, record_id))

    def read(self, entity_type: str, record_id: str) -> dict[str, Any]:
        path = self._record_path(entity_type, record_id)
        with self.locked():
            if not self.file_exists(path):
                raise RecordNotFoundError(f"{entity_type} '{record_id}' not found.")
            return self._read_record_file(path, record_id)

    def _read_record_file(self, path: Path, record_id: str) -> dict[str, Any]:
        if path.is_symlink() or path.resolve() != path:
            raise PathSecurityError(f"Record file must be physically inside its entity directory: {path}")
        record = self.read_json(path)
        if not isinstance(record, dict) or record.get("id") != record_id:
            raise ValidationError(f"{path}: expected a JSON object with id '{record_id}'.")
        if not is_portable_path_component(record_id):
            raise ValidationError(f"{path}: record id is not a portable filename.")
        return record

    def list(
        self,
        entity_type: str,
        *,
        include_archived: bool = False,
        include_deleted: bool = False,
        **filters: Any,
    ) -> list[dict[str, Any]]:
        if entity_type not in ENTITY_SPECS:
            raise ValidationError(f"Unknown entity type: '{entity_type}'")
        relative = Path("data") / ENTITY_SPECS[entity_type].data_dir
        folder = safe_resolve(self.root, relative)
        if folder != self.root / relative:
            raise PathSecurityError(f"Aliased entity directory is not permitted: {relative}")
        results: list[dict[str, Any]] = []
        with self.locked():
            for file_path in self.json_paths(folder):
                record = self._read_record_file(file_path, file_path.stem)
                if not include_deleted and record.get("deleted") is True:
                    continue
                if not include_archived and (record.get("archived") is True or record.get("status") == "archived"):
                    continue
                if any(record.get(k) != v for k, v in filters.items() if v is not None):
                    continue
                results.append(record)
        return results

    def load_all_entities(self) -> dict[str, dict[str, dict[str, Any]]]:
        """Load all registered entity files, keyed by entity type and ID."""
        with self.locked():
            return {
                kind: {record["id"]: record for record in self.list(kind, include_archived=True, include_deleted=True)}
                for kind in ENTITY_SPECS
            }

    def _validate_change(self, entity_type: str, payload: dict[str, Any]) -> None:
        assert_valid_record(self.root, entity_type, payload)
        loaded = self.load_all_entities()
        if any(key != payload["id"] and key.casefold() == payload["id"].casefold() for key in loaded[entity_type]):
            raise DuplicateRecordError(f"Case-insensitive duplicate {entity_type} ID '{payload['id']}'.")
        loaded[entity_type][payload["id"]] = payload
        errors = check_referential_integrity(loaded, storage=self)
        if errors:
            raise ValidationError("\n".join(errors))

    def create(
        self, entity_type: str, record: dict[str, Any], *, actor: str = "system",
        _content_workflow: bool = False,
    ) -> dict[str, Any]:
        """Create a new record with generated ID (if omitted), schema_version, revision=1, and validation."""
        if entity_type not in ENTITY_SPECS:
            raise ValidationError(f"Unknown entity type: '{entity_type}'")
        spec = ENTITY_SPECS[entity_type]
        payload = dict(record)
        if not payload.get("id"):
            payload["id"] = generate_id(spec.id_prefix)
        record_id = payload["id"]
        path = self._record_path(entity_type, record_id)

        now = utc_now_iso()
        payload.setdefault("schema_version", SCHEMA_VERSION)
        payload["revision"] = 1
        payload.setdefault("created_at", now)
        if "updated_at" in payload or entity_type not in {"memory", "decision", "agent_activity", "content_revision"}:
            payload["updated_at"] = now
        payload.setdefault("archived", False)
        payload.setdefault("deleted", False)

        with self.locked():
            if entity_type == "approval_event" and not _content_workflow:
                raise ValidationError("Approval events are written by the content lifecycle.")
            if entity_type == "content" and (
                payload.get("status") in tuple(APPROVAL_GATED_STATUSES)
                or (isinstance(payload.get("approval"), dict) and payload["approval"].get("approved"))
            ):
                raise ValidationError("New content must enter the human approval workflow.")
            if self.file_exists(path):
                raise DuplicateRecordError(f"{entity_type} '{record_id}' already exists.")
            self._validate_change(entity_type, payload)
            if entity_type == "task" and payload["status"] == "completed":
                from creatoros.tasks import check_completion

                check_completion(self, payload)
            self.write_json(path, payload)
            try:
                self.append_activity(f"{entity_type}_created", {"id": record_id}, actor=actor)
            except (OSError, ValueError, CreatorOSError):
                self.delete_file(path)
                raise
        return payload

    def update(
        self,
        entity_type: str,
        record_id: str,
        mutator: Callable[[dict[str, Any]], dict[str, Any]] | dict[str, Any],
        *,
        expected_revision: int | None = None,
        actor: str = "system",
        _content_workflow: bool = False,
    ) -> dict[str, Any]:
        """Atomically update an existing record with optimistic concurrency and schema validation."""
        path = self._record_path(entity_type, record_id)
        with self.locked():
            if entity_type == "approval_event":
                raise ValidationError("Approval events are immutable in the storage API.")
            if not self.file_exists(path):
                raise RecordNotFoundError(f"{entity_type} '{record_id}' not found.")
            current = self._read_record_file(path, record_id)
            current_rev = int(current.get("revision", 1))
            if expected_revision is not None and current_rev != expected_revision:
                raise ConcurrencyError(
                    f"Revision conflict on {entity_type} '{record_id}': "
                    f"expected revision {expected_revision}, found {current_rev}."
                )

            draft = deepcopy(current)
            draft["revision"] = current_rev + 1
            updated = mutator(draft) if callable(mutator) else {**draft, **mutator}
            updated["id"] = record_id
            updated["schema_version"] = SCHEMA_VERSION
            updated["revision"] = current_rev + 1
            if "updated_at" in updated or entity_type not in {"memory", "decision", "agent_activity", "content_revision"}:
                updated["updated_at"] = utc_now_iso()

            if entity_type == "content":
                if updated.get("status") == "published" and current.get("status") != "published":
                    raise ValidationError("Publishing is unavailable in the local content workflow.")
                if not _content_workflow:
                    raise ValidationError("Use the content lifecycle API to update content.")
            self._validate_change(entity_type, updated)
            if entity_type == "task" and updated["status"] == "completed" and any(
                current.get(key) != updated.get(key) for key in ("status", "dependencies", "expected_deliverables")
            ):
                from creatoros.tasks import check_completion

                check_completion(self, updated, previous_status=current["status"])
            self.write_json(path, updated)

            self.append_activity(
                f"{entity_type}_updated",
                {"id": record_id, "revision": updated["revision"]},
                actor=actor,
            )
        return updated

    def soft_delete(self, entity_type: str, record_id: str, *, reason: str = "", actor: str = "system") -> dict[str, Any]:
        """Soft-delete a record without removing its file."""
        def _mark(rec: dict[str, Any]) -> dict[str, Any]:
            rec["deleted"] = True
            rec["deleted_at"] = utc_now_iso()
            if reason:
                rec["delete_reason"] = reason
            return rec

        if entity_type == "content":
            from creatoros.lifecycle import delete_content

            return delete_content(self, record_id, reason=reason, actor=actor)
        return self.update(entity_type, record_id, _mark, actor=actor)

    def archive(
        self, entity_type: str, record_id: str, *, actor: str = "system", expected_revision: int | None = None,
    ) -> dict[str, Any]:
        """Archive a record."""
        if entity_type == "content":
            from creatoros.lifecycle import transition_content

            return transition_content(self, record_id, "archived", actor=actor, expected_revision=expected_revision)

        def _mark(rec: dict[str, Any]) -> dict[str, Any]:
            rec["archived"] = True
            rec["archived_at"] = utc_now_iso()
            if "status" in rec and entity_type in {"brand", "account", "project", "idea", "series"}:
                rec["status"] = "archived"
            return rec

        return self.update(entity_type, record_id, _mark, actor=actor, expected_revision=expected_revision)

    def validate_all(self) -> list[str]:
        """Validate every record in data/ against schemas/ and check referential integrity."""
        with self.locked():
            return self._validate_all()

    def _validate_all(self) -> list[str]:
        ensure_jsonschema_available()
        errors: list[str] = []
        loaded: dict[str, dict[str, dict[str, Any]]] = {}

        for entity_type, spec in ENTITY_SPECS.items():
            relative = Path("data") / spec.data_dir
            bucket: dict[str, dict[str, Any]] = {}
            try:
                folder = safe_resolve(self.root, relative)
                if folder != self.root / relative:
                    raise PathSecurityError(f"Aliased entity directory is not permitted: {relative}")
                load_schema(self.root, entity_type)
            except (PathSecurityError, ValidationError) as exc:
                errors.append(str(exc))
                loaded[entity_type] = bucket
                continue
            folded_ids: set[str] = set()
            for file_path in self.json_paths(folder):
                try:
                    record = self._read_record_file(file_path, file_path.stem)
                    assert_valid_record(self.root, entity_type, record)
                except (ValidationError, PathSecurityError) as exc:
                    errors.append(f"{file_path.relative_to(self.root)}: {exc}")
                    continue
                folded_id = record["id"].casefold()
                if folded_id in folded_ids:
                    errors.append(f"Case-insensitive duplicate {entity_type} ID '{record['id']}'.")
                folded_ids.add(folded_id)
                bucket[record["id"]] = record
            loaded[entity_type] = bucket

        try:
            load_schema(self.root, "handover")
            checkpoints = [safe_resolve(self.root, "data/handover.json")]
            checkpoints.extend(self.json_paths(safe_resolve(self.root, "data/handovers")))
            loaded["handover"] = {}
            for path in checkpoints:
                if self.file_exists(path):
                    checkpoint = self.read_json(path)
                    assert_valid_record(self.root, "handover", checkpoint)
                    loaded["handover"][path.relative_to(self.root).as_posix()] = checkpoint
            system = self.load_config()["system"]
            if system.get("schema_version") != SCHEMA_VERSION:
                errors.append(f"config.json: expected schema version '{SCHEMA_VERSION}'. Run migrate for v1 data.")
            loaded["workspace"] = {"config.json": system}
        except (ValidationError, PathSecurityError, OSError) as exc:
            errors.append(str(exc))

        if not errors:
            errors.extend(check_referential_integrity(loaded, storage=self))
        return errors
