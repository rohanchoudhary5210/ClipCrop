import os
import sys
import types

import pytest

from core import downloads, paths


def test_raw_item_is_listed():
    comp = next(c for c in downloads.COMPONENTS if c["id"] == "raw")
    assert comp["group"] == "Raw footage" and comp["size"] == "≈ 1.7 GB"


def test_installed_when_faster_whisper_importable(monkeypatch):
    monkeypatch.setattr(downloads.importlib.util, "find_spec", lambda name: object() if name == "faster_whisper" else None)
    assert downloads.installed("raw")
    monkeypatch.setattr(downloads.importlib.util, "find_spec", lambda name: None)
    assert not downloads.installed("raw")


def test_install_runs_pip_then_loads_the_model(monkeypatch):
    calls = []
    monkeypatch.setattr(downloads.subprocess, "run",
                        lambda cmd, **kw: calls.append(cmd) or types.SimpleNamespace(returncode=0, stdout="", stderr=""))
    downloads.install("raw")
    assert calls[0] == [sys.executable, "-m", "pip", "install", "-r", os.path.join(paths.BASE, "requirements-raw.txt")]
    assert calls[1][0] == sys.executable and "large-v3-turbo" in calls[1][-1]


def test_install_failure_shows_pip_output(monkeypatch):
    monkeypatch.setattr(downloads.subprocess, "run",
                        lambda cmd, **kw: types.SimpleNamespace(returncode=1, stdout="", stderr="No matching distribution"))
    with pytest.raises(RuntimeError, match="No matching distribution"):
        downloads.install("raw")


def test_frozen_exe_cannot_install(monkeypatch):
    monkeypatch.setattr(downloads.sys, "frozen", True, raising=False)
    with pytest.raises(RuntimeError, match="ClipCrop.bat"):
        downloads.install("raw")
