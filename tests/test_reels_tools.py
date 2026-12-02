"""Reel Studio external tool discovery and doctor reporting."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from creatoros.cli import main
from creatoros.errors import DegradedEnvironmentError
from creatoros.reels import ReelError
from creatoros.reels.tools import find_tool, require_tool, run_tool, video_status

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent


def test_find_tool_missing_returns_none():
    with patch("creatoros.reels.tools.shutil.which", return_value=None):
        assert find_tool("ffmpeg") is None


def test_require_tool_missing_raises_degraded():
    with patch("creatoros.reels.tools.shutil.which", return_value=None):
        with pytest.raises(DegradedEnvironmentError, match="ffmpeg"):
            require_tool("ffmpeg")


@pytest.mark.skipif(find_tool("ffprobe") is None, reason="ffprobe not installed")
def test_run_tool_failure_raises_reel_error_with_stderr_tail(tmp_path: Path):
    with pytest.raises(ReelError) as caught:
        run_tool([require_tool("ffprobe"), str(tmp_path / "missing.mp4")])
    assert "missing.mp4" in str(caught.value)


def test_video_status_keys():
    assert set(video_status()) == {"ffmpeg", "ffprobe", "faster_whisper", "indic_transliteration"}


def test_doctor_reports_video_keys(capsys):
    assert main(["--root", str(WORKSPACE_ROOT), "--json", "doctor"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert set(info["video"]) == {"ffmpeg", "ffprobe", "faster_whisper", "indic_transliteration"}


def test_safe_resolve_accepts_windows_long_path_prefix(tmp_path, monkeypatch):
    """Windows can return a long-path-prefixed path from resolve() while another thread holds a file open."""
    import pathlib

    from creatoros.storage import safe_resolve

    original = pathlib.Path.resolve

    def prefixed(self, strict=False):
        result = original(self, strict=strict)
        return pathlib.Path(r"\\?" + "\\" + str(result)) if result.name == "workspace.lock" else result

    monkeypatch.setattr(pathlib.Path, "resolve", prefixed)
    assert safe_resolve(tmp_path, "logs/.locks/workspace.lock") == tmp_path.resolve() / "logs/.locks/workspace.lock"
