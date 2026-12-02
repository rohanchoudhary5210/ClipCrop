"""Owner credential and portable verification for content approval grants."""

from __future__ import annotations

import base64
import getpass
import hashlib
import json
import re
import sys
import uuid
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any

from creatoros.errors import ApprovalRequiredError, DegradedEnvironmentError, PathSecurityError, ValidationError
from creatoros.storage import StorageEngine, atomic_write_bytes, safe_resolve, utc_now_iso

try:
    from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
except ImportError:
    serialization = None

OWNER_PUBLIC_KEY = "data/approval-owner.pem"
DELIVERABLE_FIELDS = (
    "brand_id", "account_id", "project_id", "series_id", "platform", "format",
    "title", "hook", "body", "caption", "cta", "asset_paths",
)


def _require_crypto() -> None:
    if serialization is None:
        raise DegradedEnvironmentError("Install the required 'cryptography' dependency to verify owner approval.")


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def content_revision(content: dict[str, Any]) -> int:
    return content.get("content_revision", 1)


def content_fingerprint(storage: StorageEngine, content: dict[str, Any]) -> tuple[str, list[dict[str, str]]]:
    """Hash the approved deliverables and return the captured asset fingerprints."""
    document = {field: content.get(field) for field in DELIVERABLE_FIELDS}
    asset_hashes = []
    for relative in content.get("asset_paths", []):
        path = safe_resolve(storage.root, relative)
        if path != storage.root / relative or not storage.file_exists(path):
            raise ValidationError(f"Approval requires a regular workspace asset at '{relative}'.")
        asset_hashes.append({"path": relative, "sha256": hashlib.sha256(storage.read_bytes(path)).hexdigest()})
    document["asset_hashes"] = asset_hashes
    document["content_id"] = content["id"]
    return hashlib.sha256(_canonical(document)).hexdigest(), asset_hashes


def content_hash(storage: StorageEngine, content: dict[str, Any]) -> str:
    """Hash the approved deliverables, destination and exact asset bytes."""
    return content_fingerprint(storage, content)[0]


def _public_bytes(private_key: Any) -> bytes:
    return private_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def _public_path(storage: StorageEngine) -> Path:
    path = safe_resolve(storage.root, OWNER_PUBLIC_KEY)
    if path != storage.root / OWNER_PUBLIC_KEY or path.is_symlink():
        raise PathSecurityError("The owner trust anchor must use its canonical workspace path.")
    return path


def _require_terminal() -> None:
    if sys.stdin is None or not sys.stdin.isatty() or sys.stderr is None or not sys.stderr.isatty():
        raise ApprovalRequiredError("Owner operations require an interactive terminal and the owner's encrypted private key.")


def _password(prompt: str) -> bytes:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            return getpass.getpass(prompt, stream=sys.stderr).encode("utf-8")
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning) as exc:
        raise ApprovalRequiredError("Owner passphrase entry was cancelled.") from exc


def _confirm(message: str, challenge: str, *alternatives: str) -> None:
    _require_terminal()
    choices = (challenge, *alternatives)
    prompt = " or ".join(f"'{choice}'" for choice in choices)
    print(f"{message}\nType {prompt} to confirm: ", end="", file=sys.stderr, flush=True)
    if sys.stdin.readline().strip() not in choices:
        raise ApprovalRequiredError("Owner confirmation did not match.")


def _key_path(storage: StorageEngine, path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if resolved.is_relative_to(storage.root) or path.is_symlink():
        raise ApprovalRequiredError("Keep the encrypted owner private key outside the workspace.")
    return resolved


def _load_private(path: Path, passphrase: bytes):
    try:
        key = serialization.load_pem_private_key(path.read_bytes(), password=passphrase)
    except (OSError, ValueError, TypeError, UnsupportedAlgorithm) as exc:
        raise ApprovalRequiredError("Unable to unlock the encrypted owner key.") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise ApprovalRequiredError("The owner key must be an encrypted Ed25519 private key.")
    return key


def initialize_owner(storage: StorageEngine, private_key_path: Path) -> dict[str, str]:
    """Enroll the first owner locally. Never replace an enrolled trust anchor."""
    _require_crypto()
    _require_terminal()
    path = _key_path(storage, private_key_path)
    with storage.locked():
        if storage.file_exists(_public_path(storage)):
            raise ApprovalRequiredError("An owner key is already enrolled for this workspace.")
    _confirm(f"Enroll the first owner for {storage.root}. Keep the private key at {path}.", "ENROLL OWNER", "EO")
    passphrase = _password("Owner key passphrase: ")
    if path.is_file():
        key = _load_private(path, passphrase)
    else:
        if len(passphrase) < 12 or _password("Repeat owner key passphrase: ") != passphrase:
            raise ApprovalRequiredError("Enter matching owner passphrases of at least 12 bytes.")
        key = Ed25519PrivateKey.generate()
        private_bytes = key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(passphrase),
        )
        atomic_write_bytes(path, private_bytes, overwrite=False)
    public_bytes = _public_bytes(key)
    fingerprint = hashlib.sha256(public_bytes).hexdigest()
    with storage.locked():
        storage.write_bytes(_public_path(storage), public_bytes, overwrite=False)
        storage.append_activity("owner_key_enrolled", {"fingerprint": fingerprint})
    return {"fingerprint": fingerprint}


def confirm_owner(
    storage: StorageEngine, private_key_path: Path | None, message: str, challenge: str,
):
    _require_crypto()
    _require_terminal()
    if private_key_path is None:
        raise ApprovalRequiredError("Supply the enrolled owner's encrypted private key.")
    key = unlock_owner_key(storage, private_key_path, _password("Owner key passphrase: "))
    _confirm(message, challenge)
    return key


def unlock_owner_key(storage: StorageEngine, private_key_path: Path, passphrase: bytes):
    """Unlock an external credential and verify it against the workspace trust anchor."""
    _require_crypto()
    path = _key_path(storage, private_key_path)
    key = _load_private(path, passphrase)
    with storage.locked():
        assert_owner_key(storage, key)
    return key


def assert_owner_key(storage: StorageEngine, key: Any) -> None:
    _require_crypto()
    try:
        anchor = storage.read_bytes(_public_path(storage))
    except FileNotFoundError as exc:
        raise ApprovalRequiredError("Enroll an owner key before approving content.") from exc
    if anchor != _public_bytes(key):
        raise ApprovalRequiredError("The private key does not match the enrolled workspace owner.")


def _signed_fields(content_id: str, approval: dict[str, Any]) -> dict[str, Any]:
    fields = ("grant_id", "approved_revision", "content_hash", "approved_at", "approved_by", "notes")
    return {"purpose": "creatoros.content-approval.v1", "content_id": content_id, **{
        field: approval[field] for field in fields
    }}


def sign_approval(
    storage: StorageEngine, key: Any, content: dict[str, Any], digest: str, label: str, notes: str,
) -> dict[str, Any]:
    assert_owner_key(storage, key)
    evidence = {
        "approved": True,
        "grant_id": f"apv-{uuid.uuid4().hex}",
        "approved_by": label,
        "approved_at": utc_now_iso(),
        "approved_revision": content_revision(content),
        "content_hash": digest,
        "authorization_source": "owner_signature",
        "notes": notes,
    }
    evidence["signature"] = base64.b64encode(key.sign(_canonical(_signed_fields(content["id"], evidence)))).decode("ascii")
    return evidence


def verify_grant(storage: StorageEngine, content_id: str, approval: dict[str, Any]) -> bool:
    _require_crypto()
    if (
        not isinstance(approval, dict) or approval.get("approved") is not True
        or approval.get("authorization_source") != "owner_signature"
        or not re.fullmatch(r"apv-[0-9a-f]{32}", str(approval.get("grant_id", "")))
        or not re.fullmatch(r"[0-9a-f]{64}", str(approval.get("content_hash", "")))
        or type(approval.get("approved_revision")) is not int or approval["approved_revision"] < 1
        or not isinstance(approval.get("approved_by"), str) or not approval["approved_by"].strip()
        or not isinstance(approval.get("approved_at"), str) or not isinstance(approval.get("notes"), str)
    ):
        return False
    try:
        if datetime.fromisoformat(approval["approved_at"].upper()).utcoffset() is None:
            return False
        key = serialization.load_pem_public_key(storage.read_bytes(_public_path(storage)))
        if not isinstance(key, Ed25519PublicKey):
            return False
        signature = base64.b64decode(approval["signature"], validate=True)
        key.verify(signature, _canonical(_signed_fields(content_id, approval)))
    except (OSError, KeyError, ValueError, TypeError, InvalidSignature, UnsupportedAlgorithm, PathSecurityError):
        return False
    return True


def has_current_approval(
    storage: StorageEngine, content: dict[str, Any], events: dict[str, dict[str, Any]] | None = None,
) -> bool:
    evidence = content.get("approval")
    if not isinstance(evidence, dict) or evidence.get("approved_revision") != content_revision(content):
        return False
    if not verify_grant(storage, content["id"], evidence):
        return False
    if events is None:
        events = {event["id"]: event for event in storage.list("approval_event", include_archived=True, include_deleted=True)}
    grant = events.get(evidence["grant_id"])
    if not grant or grant.get("event") != "granted" or grant.get("content_id") != content["id"] or grant.get("approval") != evidence:
        return False
    if any(event.get("event") == "revoked" and event.get("grant_id") == grant["id"] for event in events.values()):
        return False
    try:
        return evidence["content_hash"] == content_hash(storage, content)
    except (OSError, PathSecurityError, ValidationError):
        return False
