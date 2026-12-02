"""Reel Studio settings from config.json."""

from __future__ import annotations

import pytest

from creatoros.errors import ValidationError
from creatoros.reels.settings import REEL_DEFAULTS, reel_settings


def _with(storage, reels):
    config = storage.load_config()
    config["reels"] = reels
    storage.save_config(config)


def test_reel_settings_defaults(reel_workspace):
    assert reel_settings(reel_workspace) == REEL_DEFAULTS
    assert REEL_DEFAULTS["default_brain"] == "claude" and REEL_DEFAULTS["local_model"] == "qwen3:4b"


def test_reel_settings_override(reel_workspace):
    _with(reel_workspace, {"default_brain": "local", "local_model": "phi4-mini"})
    settings = reel_settings(reel_workspace)
    assert settings["default_brain"] == "local" and settings["local_model"] == "phi4-mini"
    assert settings["ollama_url"] == REEL_DEFAULTS["ollama_url"]


def test_reel_settings_rejects_remote_ollama(reel_workspace):
    _with(reel_workspace, {"ollama_url": "http://example.com:11434"})
    with pytest.raises(ValidationError, match="ollama_url"):
        reel_settings(reel_workspace)


def test_reel_settings_rejects_unknown_brain(reel_workspace):
    _with(reel_workspace, {"default_brain": "gpt"})
    with pytest.raises(ValidationError, match="default_brain"):
        reel_settings(reel_workspace)


def test_reel_settings_encoder_and_quality(reel_workspace):
    assert REEL_DEFAULTS["encoder"] == "auto" and REEL_DEFAULTS["quality"] == "high"
    _with(reel_workspace, {"encoder": "libx264", "quality": "best"})
    assert reel_settings(reel_workspace)["quality"] == "best"
    for bad in ({"encoder": "x265"}, {"quality": "ultra"}):
        _with(reel_workspace, bad)
        with pytest.raises(ValidationError, match=next(iter(bad))):
            reel_settings(reel_workspace)
