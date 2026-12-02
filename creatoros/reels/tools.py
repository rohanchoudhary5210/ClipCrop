"""Discovery and invocation of the external media tools Reel Studio relies on."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

from creatoros.errors import DegradedEnvironmentError
from creatoros.reels import ReelError

_INSTALL_HINT = "Install FFmpeg (for example `winget install Gyan.FFmpeg`) and reopen the terminal."


def find_tool(name: str) -> str | None:
    return shutil.which(name)


def require_tool(name: str) -> str:
    path = find_tool(name)
    if path is None:
        raise DegradedEnvironmentError(f"'{name}' was not found on PATH. {_INSTALL_HINT}")
    return path


def video_status() -> dict[str, bool]:
    return {
        "ffmpeg": find_tool("ffmpeg") is not None,
        "ffprobe": find_tool("ffprobe") is not None,
        "faster_whisper": importlib.util.find_spec("faster_whisper") is not None,
        "indic_transliteration": importlib.util.find_spec("indic_transliteration") is not None,
    }


def run_tool(args: list[str], *, timeout: float = 600, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False,
            cwd=cwd,
        )
    except subprocess.TimeoutExpired as exc:
        raise ReelError(f"'{args[0]}' timed out after {timeout:.0f}s.") from exc
    if result.returncode != 0:
        tail = "\n".join(result.stderr.strip().splitlines()[-20:])
        raise ReelError(f"'{args[0]}' failed (exit {result.returncode}):\n{tail}")
    return result
