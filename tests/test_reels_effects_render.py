"""Effects render pipeline: caption-less base -> effects library -> captions burned on top -> attached for review."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from creatoros.reels.effects import effects_status
from creatoros.reels.render import render_effects, render_job
from creatoros.reels.tools import find_tool
from tests import fake_effects
from tests.conftest import build_reel_workspace
from tests.test_reels_render import planned_job

pytestmark = pytest.mark.skipif(find_tool("ffmpeg") is None, reason="FFmpeg not installed")
SPOT = [{"fx": "spotlight", "start": 0.2, "end": 1.0, "text": "PAISA", "options": {"color": "#ffcc00"}}]


@pytest.fixture
def done_job(reel_workspace):
    fake_effects.make(reel_workspace.root)
    job, content, talk = planned_job(reel_workspace)
    job = render_job(reel_workspace, job["id"])
    return reel_workspace, job


def with_effects(storage, job, effects):
    return storage.update("reel_job", job["id"], {"effects": effects, "step": "effects", "status": "rendering"})


def test_render_effects_attaches_new_file_and_records_applied(done_job):
    storage, job = done_job
    before = job["output_path"]
    with_effects(storage, job, SPOT)
    result = render_effects(storage, job["id"])
    assert result["status"] == "done" and result["step"] is None and result["effects_error"] is None
    assert result["output_path"] != before and (storage.root / result["output_path"]).is_file()
    assert result["effects_applied"] == SPOT and result["effects"] == SPOT
    content = storage.read("content", job["content_id"])
    assert result["output_path"] in content["asset_paths"] and before not in content["asset_paths"]
    assert content["status"] == "review"
    job_dir = storage.root / job["job_dir"]
    plan = json.loads((job_dir / "effects_plan.json").read_text(encoding="ascii"))
    assert plan["effects"][0]["fx"] == "spotlight" and plan["effects"][0]["color"] == "#ffcc00"
    assert not (job_dir / "fx.mp4").exists()


def test_base_is_reused_until_plan_changes(done_job):
    storage, job = done_job
    with_effects(storage, job, SPOT)
    render_effects(storage, job["id"])
    base = storage.root / job["job_dir"] / "base.mp4"
    first = base.stat().st_mtime_ns
    with_effects(storage, job, SPOT)
    render_effects(storage, job["id"])
    assert base.stat().st_mtime_ns == first
    plan_file = storage.root / job["plan_path"]
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    plan["segments"] = plan["segments"][:1]
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    with_effects(storage, job, [{**SPOT[0], "start": 0.1, "end": 0.5}])
    render_effects(storage, job["id"])
    assert base.stat().st_mtime_ns != first


def test_fx_failure_keeps_previous_reel(done_job):
    storage, job = done_job
    before = job["output_path"]
    status = effects_status(storage.root)
    boom = {**status, "items": [*status["items"], {"name": "boom", "description": "fails", "options": ["x", "y"]}]}
    with_effects(storage, job, [{"fx": "boom", "start": 0.1, "end": 0.5, "options": {}}])
    with patch("creatoros.reels.render.effects_status", return_value=boom):
        result = render_effects(storage, job["id"])
    assert result["status"] == "done" and result["step"] is None and "exit" in result["effects_error"]
    assert result["output_path"] == before and (storage.root / before).is_file()
    assert before in storage.read("content", job["content_id"])["asset_paths"]
    export = storage.root / "assets/reels/brand-fixture/export"
    assert not list(export.glob("*.tmp.mp4")) and not (storage.root / job["job_dir"] / "fx.mp4").exists()


def test_invalid_saved_effects_fail_softly(done_job):
    storage, job = done_job
    with_effects(storage, job, [{"fx": "spotlight", "start": 0.5, "end": 999, "options": {}}])
    result = render_effects(storage, job["id"])
    assert result["status"] == "done" and "Effect 1" in result["effects_error"] and result["output_path"] == job["output_path"]


def test_render_job_clears_effects_applied(done_job):
    storage, job = done_job
    with_effects(storage, job, SPOT)
    render_effects(storage, job["id"])
    rerendered = render_job(storage, job["id"])
    assert rerendered["effects_applied"] is None and rerendered["effects"] == SPOT


def test_space_and_apostrophe_workspace(tmp_path):
    storage = build_reel_workspace(tmp_path / "Reel's studio x")
    fake_effects.make(storage.root)
    job, _, _ = planned_job(storage)
    job = render_job(storage, job["id"])
    with_effects(storage, job, SPOT)
    result = render_effects(storage, job["id"])
    assert result["effects_error"] is None and result["effects_applied"] == SPOT


def test_empty_apply_failure_stays_done_and_clears_step(done_job):
    from creatoros.reels import ReelError

    storage, job = done_job
    with_effects(storage, job, [])
    with patch("creatoros.reels.render.render_job", side_effect=ReelError("disk full")):
        result = render_effects(storage, job["id"])
    assert result["status"] == "done" and result["step"] is None and "disk full" in result["effects_error"]
    assert result["output_path"] == job["output_path"]


def test_locked_fx_output_does_not_fail_the_job(done_job):
    from pathlib import Path

    storage, job = done_job
    with_effects(storage, job, SPOT)
    real_unlink = Path.unlink

    def locked(self, missing_ok=False):
        if self.name == "fx.mp4":
            raise PermissionError("in use by another process")
        return real_unlink(self, missing_ok=missing_ok)

    def failing_fx(root, plan, src, dst, **kw):
        dst.write_bytes(b"partial")
        raise TimeoutError("fx.py timed out")

    with patch.object(Path, "unlink", locked):
        result = render_effects(storage, job["id"], fx=failing_fx)
    assert result["status"] == "done" and "timed out" in result["effects_error"]
