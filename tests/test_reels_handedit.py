"""Hand-edited cuts: saved after the plan check, rendered without the brain, and safe across failures."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from creatoros.errors import ValidationError
from creatoros.reels import ReelError
from creatoros.reels.handedit import CUT_INTERRUPTED, HAND_EDIT_NOTE, ai_segments, render_cut, save_hand_plan
from creatoros.reels.jobs import submit_plan
from creatoros.reels.render import render_job
from creatoros.reels.runner import ReelRunner, retry_job, run_job
from creatoros.reels.tools import find_tool
from creatoros.storage import atomic_write_json
from tests.test_reels_render import planned_job

pytestmark = pytest.mark.skipif(find_tool("ffmpeg") is None, reason="FFmpeg not installed")


@pytest.fixture
def rendered(reel_workspace):
    job, _, _ = planned_job(reel_workspace)
    return reel_workspace, render_job(reel_workspace, job["id"])


def _plan(storage, job, name="edit_plan.json"):
    return json.loads((storage.root / job["job_dir"] / name).read_text(encoding="utf-8"))


def _trimmed(storage, job):
    segments = _plan(storage, job)["segments"]
    return [{**segments[0], "out": round(segments[0]["out"] - 0.5, 3)}, *segments[1:]]


def boom(*args, **kwargs):
    raise AssertionError("the brain must not be called")


def test_save_queues_cut_and_keeps_ai_plan(rendered):
    storage, job = rendered
    before = _plan(storage, job)
    segments = _trimmed(storage, job)
    saved = save_hand_plan(storage, job["id"], segments)
    assert saved["status"] == "queued" and saved["step"] == "cut" and saved["edit_error"] is None
    assert _plan(storage, job, "ai_plan.json") == before
    assert _plan(storage, job) == {"segments": segments, "captions": None}
    assert saved["revisions"][-1] == HAND_EDIT_NOTE


def test_second_save_keeps_first_ai_copy(rendered):
    storage, job = rendered
    before = _plan(storage, job)
    save_hand_plan(storage, job["id"], _trimmed(storage, job))
    storage.update("reel_job", job["id"], {"status": "done", "step": None})
    save_hand_plan(storage, job["id"], _trimmed(storage, job))
    assert _plan(storage, job, "ai_plan.json") == before


def test_bad_plan_changes_nothing(rendered):
    storage, job = rendered
    before, record = _plan(storage, job), storage.read("reel_job", job["id"])
    clip = before["segments"][0]["clip"]
    for segments in ([], [{"clip": clip, "in": 0.0, "out": 5.0}] * 14):
        with pytest.raises(ValidationError):
            save_hand_plan(storage, job["id"], segments)
    after = storage.read("reel_job", job["id"])
    assert _plan(storage, job) == before and after["status"] == "done" and after["revisions"] == record["revisions"]
    assert not (storage.root / job["job_dir"] / "ai_plan.json").exists()


def test_save_refuses_running_job(rendered):
    storage, job = rendered
    storage.update("reel_job", job["id"], {"status": "rendering"})
    with pytest.raises(ReelError):
        save_hand_plan(storage, job["id"], _trimmed(storage, job))


def test_cut_step_never_calls_planner(rendered):
    storage, job = rendered
    save_hand_plan(storage, job["id"], _trimmed(storage, job))
    done = run_job(storage, job["id"], planner=boom, renderer=boom, cut_renderer=render_cut)
    assert done["status"] == "done" and done["step"] is None and done["output_path"] != job["output_path"]


def test_cut_render_failure_keeps_previous_reel(rendered):
    storage, job = rendered
    save_hand_plan(storage, job["id"], _trimmed(storage, job))
    with patch("creatoros.reels.handedit.render_job", side_effect=ReelError("disk full")):
        result = run_job(storage, job["id"], planner=boom, renderer=boom)
    assert result["status"] == "done" and result["step"] is None and result["output_path"] == job["output_path"]
    assert "disk full" in result["edit_error"] and result["error"] is None


def test_cut_render_failure_without_reel_stays_on_cut(rendered):
    storage, job = rendered
    save_hand_plan(storage, job["id"], _trimmed(storage, job))
    storage.update("reel_job", job["id"], {"output_path": None})
    with patch("creatoros.reels.handedit.render_job", side_effect=ReelError("disk full")):
        result = run_job(storage, job["id"], planner=boom, renderer=boom)
    assert result["status"] == "failed" and result["step"] == "cut" and "disk full" in result["error"]


def test_recover_cut_step(rendered):
    storage, job = rendered
    storage.update("reel_job", job["id"], {"status": "rendering", "step": "cut"})
    runner = ReelRunner(storage)
    try:
        assert runner.recover() == [job["id"]]
    finally:
        runner.shutdown()
    record = storage.read("reel_job", job["id"])
    assert record["status"] == "done" and record["step"] is None and record["edit_error"] == CUT_INTERRUPTED


def test_submit_plan_clears_ai_copy(rendered):
    storage, job = rendered
    save_hand_plan(storage, job["id"], _trimmed(storage, job))
    storage.update("reel_job", job["id"], {"status": "done", "step": None})
    agent = _plan(storage, job, "ai_plan.json")
    agent["segments"][0]["out"] = round(agent["segments"][0]["out"] - 0.2, 3)
    atomic_write_json(storage.root / job["job_dir"] / "agent_plan.json", agent)
    submit_plan(storage, job["id"], f"{job['job_dir']}/agent_plan.json")
    assert not (storage.root / job["job_dir"] / "ai_plan.json").exists()
    assert ai_segments(storage, storage.read("reel_job", job["id"])) == agent["segments"]


def test_retry_keeps_cut_step(rendered):
    storage, job = rendered
    storage.update("reel_job", job["id"], {"status": "failed", "step": "cut"})
    assert retry_job(storage, job["id"], "claude")["step"] == "cut"


def test_successful_render_clears_old_edit_error(rendered):
    storage, job = rendered
    storage.update("reel_job", job["id"], {"edit_error": "The new cut was not rendered: disk full"})
    assert render_job(storage, job["id"])["edit_error"] is None
