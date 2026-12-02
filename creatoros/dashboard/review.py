"""Owner-only projections of stored revisions and safe workspace assets."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path
from typing import Any

from creatoros.errors import ConcurrencyError, RecordNotFoundError, ValidationError
from creatoros.storage import StorageEngine, safe_resolve

COPY_FIELDS = ("title", "hook", "body", "caption", "cta", "asset_paths")
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
TEXT_TYPES = {".txt", ".md", ".csv", ".json"}
VIDEO_TYPES = {".mp4": "video/mp4"}


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def video_asset(storage: StorageEngine, item: dict[str, Any], index: int) -> Path:
    """The MP4 at this content item's asset index, for streaming (never read into memory)."""
    paths = item.get("asset_paths", [])
    if not 0 <= index < len(paths):
        raise RecordNotFoundError("The selected asset is unavailable on this content item.")
    path = workspace_asset(storage, paths[index])
    if path.suffix.lower() not in VIDEO_TYPES:
        raise ValidationError("This asset is not a video.")
    return path


def version_history(storage: StorageEngine, item: dict[str, Any]) -> list[dict[str, Any]]:
    rows = storage.list("content_revision", content_id=item["id"], brand_id=item["brand_id"])
    return [
        {
            "revision": row["content_revision_number"], "created_at": row["created_at"],
            "copy": {field: row["snapshot"].get(field, [] if field == "asset_paths" else "") for field in COPY_FIELDS},
        }
        for row in sorted(rows, key=lambda row: row["content_revision_number"], reverse=True)
        if row["content_revision_number"] < item["revision"]
        and row["snapshot"].get("project_id", item.get("project_id")) == item.get("project_id")
        and row["snapshot"].get("account_id") in (None, item.get("account_id"))
    ][:25]


def workspace_asset(storage: StorageEngine, relative: str) -> Path:
    path = safe_resolve(storage.root, relative)
    if path != storage.root / relative or not path.is_relative_to(storage.root / "assets") or not path.is_file():
        raise ValidationError("Use a regular file inside this workspace's assets folder.")
    return path


def _image_matches(suffix: str, data: bytes) -> bool:
    if suffix == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if suffix in {".jpg", ".jpeg"}:
        return data.startswith(b"\xff\xd8\xff")
    if suffix == ".gif":
        return data.startswith((b"GIF87a", b"GIF89a"))
    return data.startswith(b"RIFF") and data[8:12] == b"WEBP"


def preview_asset(
    storage: StorageEngine, item: dict[str, Any], index: int, *, expected_hash: str | None = None,
) -> dict[str, str]:
    paths = item.get("asset_paths", [])
    if not 0 <= index < len(paths):
        raise RecordNotFoundError("The selected asset is unavailable on this content item.")
    path = workspace_asset(storage, paths[index])
    suffix = path.suffix.lower()
    if suffix in VIDEO_TYPES:
        try:
            digest = _file_sha256(path)
        except OSError as exc:
            raise RecordNotFoundError("The asset could not be read from the workspace.") from exc
        if expected_hash is not None and digest != expected_hash:
            raise ConcurrencyError("The asset changed after review opened. Start a fresh review.")
        return {"video": f"owner/content/{item['id']}/video/{index}", "sha256": digest}
    mime = IMAGE_TYPES.get(suffix)
    if not mime and suffix not in TEXT_TYPES:
        raise ValidationError("Preview supports PNG, JPEG, GIF, WebP and UTF-8 text. Open other formats in the workspace.")
    limit = 5 * 1024 * 1024 if mime else 256 * 1024
    try:
        with path.open("rb") as handle:
            data = handle.read(limit + 1)
    except OSError as exc:
        raise RecordNotFoundError("The asset could not be read from the workspace.") from exc
    if len(data) > limit:
        raise ValidationError("This file is too large for an inline preview. Open it in the workspace.")
    digest = hashlib.sha256(data).hexdigest()
    if expected_hash is not None and digest != expected_hash:
        raise ConcurrencyError("The asset changed after review opened. Start a fresh review.")
    if mime:
        if not _image_matches(suffix, data):
            raise ValidationError("The file contents do not match its image type.")
        return {"image": f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}", "sha256": digest}
    try:
        text = data.decode("utf-8-sig")
        if "\0" in text:
            raise ValueError("NUL in text")
    except ValueError as exc:
        raise ValidationError("The asset is not UTF-8 text.") from exc
    return {"text": text, "sha256": digest}
