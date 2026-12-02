"""Smoke test against the real local effects library (skipped unless effects/.venv is installed)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from creatoros.reels.media import probe
from creatoros.reels.render import render_effects, render_job
from creatoros.reels.tools import find_tool
from tests.test_reels_render import planned_job

LIBRARY = Path(__file__).resolve().parent.parent / "effects"
pytestmark = pytest.mark.skipif(
    find_tool("ffmpeg") is None or not (LIBRARY / ".venv").is_dir(), reason="needs FFmpeg and an installed effects library",
)


def test_real_moody_grade_keeps_length(reel_workspace):
    # A link keeps the multi-GB library in place; the workspace sees it as its own effects/ folder.
    link = reel_workspace.root / "effects"
    try:
        if sys.platform == "win32":
            import _winapi

            _winapi.CreateJunction(str(LIBRARY), str(link))  # junctions need no developer mode
        else:
            link.symlink_to(LIBRARY, target_is_directory=True)
    except OSError:
        pytest.skip("cannot link the effects library into the test workspace")
    try:
        job, _, _ = planned_job(reel_workspace)
        job = render_job(reel_workspace, job["id"])
        effects = [{"fx": "moody", "start": 0.0, "end": 1.0, "options": {"grade": "bw"}}]
        reel_workspace.update("reel_job", job["id"], {"effects": effects, "step": "effects", "status": "rendering"})
        done = render_effects(reel_workspace, job["id"])
    finally:
        os.unlink(link) if sys.platform != "win32" else os.rmdir(link)  # drop the link only; never walk into the library
    assert done["effects_error"] is None, done["effects_error"]
    out = reel_workspace.root / done["output_path"]
    base = reel_workspace.root / done["job_dir"] / "base.mp4"
    assert out.is_file() and abs(probe(out).duration - probe(base).duration) < 0.2
