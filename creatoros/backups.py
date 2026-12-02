"""Portable ZIP backups with integrity checks and byte-preserving restore."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from creatoros import SCHEMA_VERSION
from creatoros.errors import BackupError, PathSecurityError
from creatoros.storage import StorageEngine, is_portable_path_component, safe_resolve, utc_now_iso

EXCLUDED_DIRS = {".venv", "venv", "__pycache__", ".pytest_cache", "node_modules", ".git", "backups", "logs", "build", "dist"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".tmp", ".lock"}
MANIFEST = "manifest.json"


def _backup_files(root: Path, scope: str):
    """Walk source files without descending into local environments or caches."""
    start = root / "data" if scope == "data" else root
    if start.is_symlink() or (start.exists() and start.resolve() != start):
        raise PathSecurityError(f"Aliased backup source: '{start}'.")
    for directory, folders, names in os.walk(start):
        base = Path(directory)
        folders[:] = sorted(
            name for name in folders if name not in EXCLUDED_DIRS and not name.endswith(".egg-info")
            and not (base == root and name == "effects")  # the separately licensed effects library install
        )
        for name in folders:
            folder = base / name
            if folder.is_symlink() or folder.resolve() != folder:
                raise PathSecurityError(f"Aliased backup source: '{folder}'.")
        for name in sorted(names):
            path = base / name
            if name == ".env" or name.startswith(".env.") or name.endswith(".secret.json") or path.suffix in EXCLUDED_SUFFIXES:
                continue
            yield path
    if scope == "data" and (root / "config.json").is_file():
        yield root / "config.json"


def _safe_member(name: str) -> None:
    if not all(map(is_portable_path_component, name.split("/"))):
        raise PathSecurityError(f"Unsafe ZIP member path: '{name}'.")


def create_backup(root: Path, *, scope: str = "data", reason: str = "manual") -> dict[str, Any]:
    """Commit a verified snapshot under the same lock as workspace writes."""
    if scope not in {"data", "workspace"}:
        raise BackupError(f"Invalid backup scope '{scope}'. Must be 'data' or 'workspace'.")
    storage = StorageEngine(root)
    root = storage.root
    with storage.locked():
        backups_dir = safe_resolve(root, "backups")
        backups_dir.mkdir(parents=True, exist_ok=True)
        max_keep = storage.load_config().get("governance", {}).get("max_backup_snapshots", 20)
        if type(max_keep) is not int or max_keep < 1:
            raise BackupError("max_backup_snapshots must be a positive integer.")
        created_at = utc_now_iso()
        stamp = created_at.replace(":", "").replace("-", "").removesuffix("Z")
        with tempfile.NamedTemporaryFile(dir=backups_dir, prefix=f".creatoros-{scope}-{stamp}-", suffix=".tmp", delete=False) as temp:
            tmp_zip = Path(temp.name)
        zip_path = tmp_zip.with_name(tmp_zip.name[1:-4] + ".zip")

        checksums: dict[str, str] = {}
        try:
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for path in _backup_files(root, scope):
                    name = path.relative_to(root).as_posix()
                    if path.is_symlink() or path.resolve() != path or not path.is_file():
                        raise PathSecurityError(f"Invalid backup source: '{path}'.")
                    if name.casefold() == MANIFEST:
                        raise BackupError(f"Workspace filename '{name}' is reserved for the ZIP manifest.")
                    data = path.read_bytes()
                    checksums[name] = hashlib.sha256(data).hexdigest()
                    archive.writestr(name, data)
                archive.writestr(MANIFEST, json.dumps({
                    "schema_version": SCHEMA_VERSION, "created_at": created_at, "scope": scope,
                    "reason": reason, "file_count": len(checksums), "checksums": checksums,
                }, indent=2) + "\n")
            verify_backup(tmp_zip)
            with tmp_zip.open("r+b") as handle:
                os.fsync(handle.fileno())
            tmp_zip.replace(zip_path)
        finally:
            tmp_zip.unlink(missing_ok=True)

        existing = sorted(
            (path for path in backups_dir.glob(f"creatoros-{scope}-*.zip") if path != zip_path),
            key=lambda path: path.stat().st_mtime_ns, reverse=True,
        )
        for path in existing[max_keep - 1:]:
            path.unlink(missing_ok=True)
        return {"path": zip_path.relative_to(root).as_posix(), "scope": scope, "file_count": len(checksums), "created_at": created_at}


def list_backups(root: Path) -> list[dict[str, Any]]:
    """List available backup archives in backups/."""
    root = root.resolve()
    backups_dir = safe_resolve(root, "backups")
    with StorageEngine(root).locked():
        return [
            {"name": path.name, "path": path.relative_to(root).as_posix(), "size_bytes": path.stat().st_size}
            for path in sorted(backups_dir.glob("*.zip"), key=lambda path: path.stat().st_mtime_ns, reverse=True)
        ]


@contextmanager
def _verified_archive(zip_path: Path):
    """Verify and consume one open ZIP so restore uses the bytes that were checked."""
    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            files: set[str] = set()
            folded: set[str] = set()
            for member in archive.infolist():
                name = member.filename
                _safe_member(name)
                if name.casefold() in folded or stat.S_ISLNK(member.external_attr >> 16):
                    raise BackupError(f"Duplicate or linked ZIP member: '{name}'.")
                folded.add(name.casefold())
                files.add(name)

            for name in files:
                if any(parent.as_posix().casefold() in folded for parent in Path(name).parents):
                    raise BackupError(f"Conflicting ZIP member paths: '{name}'.")
            if MANIFEST not in files:
                raise BackupError("Invalid backup: missing manifest.json.")
            manifest = json.loads(archive.read(MANIFEST))
            if not isinstance(manifest, dict):
                raise BackupError("Backup manifest must be a JSON object.")
            checksums = manifest.get("checksums")
            if (
                manifest.get("scope") not in ("data", "workspace") or not isinstance(checksums, dict)
                or files != set(checksums) | {MANIFEST} or MANIFEST in checksums
                or type(manifest.get("file_count")) is not int or manifest["file_count"] != len(checksums)
                or "config.json" not in checksums
            ):
                raise BackupError("Backup manifest does not match the archive contents or scope.")
            for name, digest in checksums.items():
                if manifest["scope"] == "data" and name != "config.json" and not name.startswith("data/"):
                    raise BackupError(f"Unexpected member in data backup: '{name}'.")
                if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
                    raise BackupError(f"Invalid SHA-256 entry for '{name}'.")
                if hashlib.sha256(archive.read(name)).hexdigest() != digest:
                    raise BackupError(f"Checksum mismatch: '{name}'.")
            yield archive, manifest
    except (zipfile.BadZipFile, json.JSONDecodeError, UnicodeError, FileNotFoundError, NotImplementedError) as exc:
        raise BackupError(f"Invalid or unreadable ZIP archive '{zip_path}': {exc}") from exc


def verify_backup(zip_path: Path) -> dict[str, Any]:
    """Verify every archive member and its manifest digest."""
    with _verified_archive(zip_path) as (_, manifest):
        return {"valid": True, **{key: manifest.get(key) for key in ("scope", "created_at", "file_count")}}


def _restore_plan(root: Path, names) -> tuple[dict[str, Path], list[str]]:
    destinations: dict[str, Path] = {}
    conflicts: list[str] = []
    if root.exists() and not root.is_dir():
        raise BackupError(f"Restore destination is not a directory: '{root}'.")
    for name in sorted(names):
        dest = root / name
        if safe_resolve(root, name) != dest or dest.is_symlink():
            raise PathSecurityError(f"Aliased restore destination: '{dest}'.")
        if any(parent.exists() and not parent.is_dir() for parent in dest.parents):
            raise BackupError(f"Restore path has a non-directory parent: '{dest}'.")
        if dest.exists():
            if not dest.is_file():
                raise BackupError(f"Restore path is not a regular file: '{dest}'.")
            conflicts.append(name)
        destinations[name] = dest
    return destinations, conflicts


def preview_restore(zip_path: Path, target_dir: Path) -> dict[str, Any]:
    """Report new files and conflicts without modifying the destination."""
    root = target_dir.resolve()
    with _verified_archive(zip_path) as (_, manifest):
        destinations, conflicts = _restore_plan(root, manifest["checksums"])
    existing = set(conflicts)
    return {"verified": True, "target_dir": str(root), "new_files": [name for name in destinations if name not in existing], "conflicts": conflicts}


def restore_backup(zip_path: Path, target_dir: Path, *, overwrite: bool = False) -> dict[str, Any]:
    """Restore exact bytes and roll back committed files on write errors."""
    storage = StorageEngine(target_dir)
    root = storage.root
    with _verified_archive(zip_path) as (archive, manifest):
        # Preflight before the lock can create a new target directory.
        _restore_plan(root, manifest["checksums"])
        try:
            with storage.transaction("backup_restore"):
                destinations, conflicts = _restore_plan(root, manifest["checksums"])
                if conflicts and not overwrite:
                    raise BackupError(f"Restore would overwrite {len(conflicts)} existing file(s). Use --overwrite or a clean target.")
                saved = set(conflicts)
                for name, dest in destinations.items():
                    storage.write_bytes(dest, archive.read(name), overwrite=name in saved)
        except (OSError, zipfile.BadZipFile) as exc:
            raise BackupError(f"Restore failed: {exc}") from exc
    return {"restored_count": len(destinations), "target_dir": str(root), "overwritten": len(conflicts)}
