"""Reel Studio settings stored in config.json under "reels"."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from creatoros.errors import ValidationError
from creatoros.reels.encode import ENCODERS, QUALITY
from creatoros.storage import StorageEngine

ALL_BRAINS = ("local", "claude", "antigravity", "agent")
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
REEL_DEFAULTS: dict[str, Any] = {
    "default_brain": "claude",
    "local_model": "qwen3:4b",
    "claude_model": None,
    "ollama_url": "http://127.0.0.1:11434",
    "encoder": "auto",
    "quality": "high",
}


def reel_settings(storage: StorageEngine) -> dict[str, Any]:
    configured = storage.load_config().get("reels") or {}
    if not isinstance(configured, dict):
        raise ValidationError("config.json reels must be an object.")
    settings = {**REEL_DEFAULTS, **{k: v for k, v in configured.items() if k in REEL_DEFAULTS}}
    if settings["default_brain"] not in ALL_BRAINS:
        raise ValidationError(f"config.json reels.default_brain must be one of {', '.join(ALL_BRAINS)}.")
    if settings["encoder"] not in ENCODERS:
        raise ValidationError(f"config.json reels.encoder must be one of {', '.join(ENCODERS)}.")
    if settings["quality"] not in QUALITY:
        raise ValidationError(f"config.json reels.quality must be one of {', '.join(QUALITY)}.")
    url = urlsplit(str(settings["ollama_url"]))
    if url.scheme not in {"http", "https"} or url.hostname not in LOOPBACK_HOSTS:
        raise ValidationError("config.json reels.ollama_url must point at this computer (127.0.0.1 or localhost).")
    settings["ollama_url"] = str(settings["ollama_url"]).rstrip("/")
    return settings
