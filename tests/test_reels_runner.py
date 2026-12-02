"""Background reel pipeline: prepare → plan (one retry) → render, one job at a time."""

from __future__ import annotations

import threading
import time

import pytest

from creatoros.reels import ReelError
from creatoros.reels.brains import BrainUnavailable
from creatoros.reels.jobs import open_job
from creatoros.reels.runner import ReelRunner, request_revision, retry_job, revise_job, run_job
from creatoros.reels.tools import find_tool
from tests.test_reels_jobs import SCOPE, fake_transcriber, make_content, make_type, raw

pytestmark = pytest.mark.skipif(find_tool("ffmpeg") is None, reason="FFmpeg not installed")


@pytest.fixture
def queued(reel_workspace):
    content = make_content(reel_workspace)
    rtype = make_type(reel_workspace)
    talk = raw(reel_workspace, "talk.mp4", seconds=5, tone_segments=[(0, 1.5), (3, 4.2)])

    def make(brain="claude"):
        return open_job(reel_workspace, SCOPE, content_id=content["id"], reel_type_id=rtype["id"], clips=[talk], brain=brain)

    return reel_workspace, make, talk


def good_plan(talk):
    return {"segments": [{"clip": talk, "in": 0.0, "out": 1.5}], "captions": None}


def fake_render(storage, job_id):
    return storage.update("reel_job", job_id, {"status": "done", "output_path": "x.mp4"})


def pipeline(talk, planner=None, **overrides):
    return {"transcriber": fake_transcriber, "planner": planner or (lambda s, j, b, feedback="": good_plan(talk)),
            "renderer": fake_render, **overrides}


def test_run_job_claude_happy_path_renders(queued):
    storage, make, talk = queued
    job = make()
    done = run_job(storage, job["id"], **pipeline(talk))
    assert done["status"] == "done"
    assert (storage.root / job["job_dir"] / "agent_plan.json").is_file()


def test_run_job_retries_once_with_feedback(queued):
    storage, make, talk = queued
    calls = []

    def planner(s, j, brain, feedback=""):
        calls.append(feedback)
        return {"segments": [{"clip": talk, "in": 0, "out": 99}]} if len(calls) == 1 else good_plan(talk)

    assert run_job(storage, make()["id"], **pipeline(talk, planner))["status"] == "done"
    assert calls[0] == "" and "segment 0" in calls[1]


def test_run_job_fails_after_second_rejection(queued):
    storage, make, talk = queued

    def planner(s, j, brain, feedback=""):
        return {"segments": [{"clip": talk, "in": 0, "out": 99}]}

    failed = run_job(storage, make()["id"], **pipeline(talk, planner))
    assert failed["status"] == "failed" and "rejected twice" in failed["error"] and "claude" in failed["error"]


def test_run_job_unavailable_brain_fails_without_retry(queued):
    storage, make, talk = queued
    calls = []

    def planner(s, j, brain, feedback=""):
        calls.append(1)
        raise BrainUnavailable("Run `ollama pull qwen3:4b`.")

    failed = run_job(storage, make("local")["id"], **pipeline(talk, planner))
    assert failed["status"] == "failed" and "ollama pull" in failed["error"] and len(calls) == 1


def test_run_job_antigravity_hands_off_and_waits(queued):
    storage, make, talk = queued
    handed = []
    waiting = run_job(storage, make("antigravity")["id"], **pipeline(talk, handoff=lambda s, j: handed.append(j["id"])))
    assert waiting["status"] == "waiting_for_agent" and handed == [waiting["id"]]


def test_run_job_agent_stops_waiting(queued):
    storage, make, talk = queued
    assert run_job(storage, make("agent")["id"], **pipeline(talk))["status"] == "waiting_for_agent"


def _wait(storage, job_id, statuses, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = storage.read("reel_job", job_id)
        if job["status"] in statuses:
            return job
        time.sleep(0.05)
    raise AssertionError(f"job stayed {storage.read('reel_job', job_id)['status']}")


def test_planner_exception_never_escapes_runner(queued):
    storage, make, talk = queued
    first, second = make(), make()
    state = {"n": 0}

    def planner(s, j, brain, feedback=""):
        state["n"] += 1
        if j["id"] == first["id"]:
            raise RuntimeError("kaboom")
        return good_plan(talk)

    runner = ReelRunner(storage, **pipeline(talk, planner))
    try:
        runner.enqueue(first["id"])
        runner.enqueue(second["id"])
        assert "kaboom" in _wait(storage, first["id"], {"failed"})["error"]
        assert _wait(storage, second["id"], {"done"})["status"] == "done"
    finally:
        runner.shutdown()


def test_jobs_run_one_at_a_time_in_order(queued):
    storage, make, talk = queued
    jobs = [make() for _ in range(3)]
    log, lock = [], threading.Lock()

    def planner(s, j, brain, feedback=""):
        with lock:
            log.append(("start", j["id"]))
        time.sleep(0.1)
        with lock:
            log.append(("end", j["id"]))
        return good_plan(talk)

    runner = ReelRunner(storage, **pipeline(talk, planner))
    try:
        for job in jobs:
            runner.enqueue(job["id"])
        for job in jobs:
            _wait(storage, job["id"], {"done"})
    finally:
        runner.shutdown()
    assert log == [(kind, job["id"]) for job in jobs for kind in ("start", "end")]


def test_recover_marks_interrupted_jobs_failed(queued):
    storage, make, talk = queued
    stuck = [make() for _ in range(3)]
    for job, status in zip(stuck, ("queued", "transcribing", "planning")):
        storage.update("reel_job", job["id"], {"status": status})
    for status in ("rendering", "planned", "waiting_for_agent"):  # mid-pipeline for a brain the runner drives
        job = make("claude")
        storage.update("reel_job", job["id"], {"status": status})
        stuck.append(job)
    untouched = make("antigravity")  # its own agent renders it, outside the dashboard
    storage.update("reel_job", untouched["id"], {"status": "rendering"})
    waiting = make("antigravity")
    storage.update("reel_job", waiting["id"], {"status": "waiting_for_agent"})
    runner = ReelRunner(storage, **pipeline(talk))
    try:
        assert sorted(runner.recover()) == sorted(job["id"] for job in stuck)
    finally:
        runner.shutdown()
    for job in stuck:
        record = storage.read("reel_job", job["id"])
        assert record["status"] == "failed" and "Press Retry" in record["error"]
    assert storage.read("reel_job", untouched["id"])["status"] == "rendering"
    assert storage.read("reel_job", waiting["id"])["status"] == "waiting_for_agent"


def test_retry_after_recover_completes(queued):
    storage, make, talk = queued
    job = make()
    storage.update("reel_job", job["id"], {"status": "failed", "error": "Interrupted"})
    retried = retry_job(storage, job["id"], "local")
    assert retried["status"] == "queued" and retried["brain"] == "local"
    assert run_job(storage, job["id"], **pipeline(talk))["status"] == "done"


def test_retry_only_from_failed(queued):
    storage, make, talk = queued
    with pytest.raises(ReelError, match="failed"):
        retry_job(storage, make()["id"], "claude")


def test_revise_job_passes_instruction_and_previous_plan(queued):
    storage, make, talk = queued
    job = run_job(storage, make()["id"], **pipeline(talk))
    prompts = []

    def planner(s, j, brain, feedback=""):
        from creatoros.reels.brains import plan_prompt
        prompts.append(plan_prompt(s, j, feedback=feedback))
        return good_plan(talk)

    revised = revise_job(storage, job["id"], "Make the hook shorter", "claude", **pipeline(talk, planner))
    assert revised["status"] == "done" and revised["revisions"] == ["Make the hook shorter"]
    assert "Make the hook shorter" in prompts[0] and "Current accepted plan" in prompts[0]


def test_analyze_task_creates_reel_type(queued, monkeypatch):
    storage, make, talk = queued
    from tests.reels_media import make_clip

    make_clip(storage.root / "assets/reels/brand-fixture/style/ref.mp4", seconds=4, size=(1080, 1920),
              tone_segments=[(0, 3)], cuts_at=[2])
    runner = ReelRunner(storage, **pipeline(talk))
    try:
        task_id = runner.analyze("brand-fixture", "assets/reels/brand-fixture/style/ref.mp4", "Copied", {})
        deadline = time.monotonic() + 30
        while runner.task(task_id)["status"] == "running" and time.monotonic() < deadline:
            time.sleep(0.05)
        task = runner.task(task_id)
    finally:
        runner.shutdown()
    assert task["status"] == "done", task
    assert storage.read("reel_type", task["result_id"])["name"] == "Copied"


def test_retry_of_prepared_job_is_queued_and_cancel_stops_it(queued):
    storage, make, talk = queued
    job = run_job(storage, make()["id"], **pipeline(talk))
    storage.update("reel_job", job["id"], {"status": "failed", "error": "x"})
    assert retry_job(storage, job["id"], "claude")["status"] == "queued"
    storage.update("reel_job", job["id"], {"status": "failed", "error": "Cancelled by owner"})
    calls = []
    result = run_job(storage, job["id"], **pipeline(talk, lambda s, j, b, feedback="": calls.append(1) or good_plan(talk)))
    assert result["status"] == "failed" and result["error"] == "Cancelled by owner" and calls == []


def test_retry_of_prepared_job_skips_transcription(queued):
    storage, make, talk = queued
    job = run_job(storage, make()["id"], **pipeline(talk))
    storage.update("reel_job", job["id"], {"status": "failed", "error": "x"})
    retry_job(storage, job["id"], "claude")

    def no_transcribe(*a, **k):
        raise AssertionError("transcribed again")

    assert run_job(storage, job["id"], **pipeline(talk, transcriber=no_transcribe))["status"] == "done"


def test_request_revision_queues_synchronously(queued):
    storage, make, talk = queued
    job = run_job(storage, make()["id"], **pipeline(talk))
    pending = request_revision(storage, job["id"], "Bigger captions", "local")
    assert pending["status"] == "queued" and pending["brain"] == "local" and pending["revisions"] == ["Bigger captions"]
    with pytest.raises(ReelError, match="finished or failed"):
        request_revision(storage, job["id"], "Again", "local")
    assert run_job(storage, job["id"], **pipeline(talk))["status"] == "done"


def test_render_refused_before_rendering_marks_job_failed(queued):
    storage, make, talk = queued

    def refuse(storage, job_id):
        raise ReelError("The script was archived.")

    failed = run_job(storage, make()["id"], **pipeline(talk, renderer=refuse))
    assert failed["status"] == "failed" and "archived" in failed["error"]


# --- effects -------------------------------------------------------------------------------------------------------

SPOT = [{"fx": "spotlight", "start": 0.2, "end": 1.0, "text": "PAISA", "options": {}}]


@pytest.fixture
def rendered(reel_workspace):
    from creatoros.reels.render import render_job
    from tests import fake_effects
    from tests.test_reels_render import planned_job

    fake_effects.make(reel_workspace.root)
    job, _, _ = planned_job(reel_workspace)
    return reel_workspace, render_job(reel_workspace, job["id"])


def test_queue_effects_requires_done_and_sets_step(rendered):
    from creatoros.errors import ValidationError
    from creatoros.reels.runner import queue_effects

    storage, job = rendered
    queued_job = queue_effects(storage, job["id"], SPOT)
    assert queued_job["status"] == "queued" and queued_job["step"] == "effects" and queued_job["effects"] == SPOT
    with pytest.raises(ReelError, match="finished reel"):
        queue_effects(storage, job["id"], SPOT)
    storage.update("reel_job", job["id"], {"status": "done", "step": None})
    with pytest.raises(ValidationError, match="Effect 1"):
        queue_effects(storage, job["id"], [{**SPOT[0], "end": 999}])


def test_apply_effects_runs_and_finishes(rendered):
    from creatoros.reels.runner import queue_effects

    storage, job = rendered
    queue_effects(storage, job["id"], SPOT)
    runner = ReelRunner(storage)
    try:
        runner.apply_effects(job["id"])
        done = _wait(storage, job["id"], {"done"}, timeout=120)
    finally:
        runner.shutdown()
    assert done["effects_applied"] == SPOT and done["step"] is None and done["output_path"] != job["output_path"]


def test_recover_effects_step_returns_done_for_any_brain(rendered):
    from creatoros.reels.runner import EFFECTS_INTERRUPTED

    storage, job = rendered
    assert EFFECTS_INTERRUPTED == "Interrupted when ClipCrop stopped. Press Apply effects again."
    for brain, status in (("antigravity", "rendering"), ("claude", "queued")):
        storage.update("reel_job", job["id"], {"status": status, "step": "effects", "brain": brain})
        runner = ReelRunner(storage)
        try:
            assert runner.recover() == [job["id"]]
        finally:
            runner.shutdown()
        record = storage.read("reel_job", job["id"])
        assert record["status"] == "done" and record["step"] is None and record["effects_error"] == EFFECTS_INTERRUPTED
        assert record["output_path"] == job["output_path"]


def test_revise_after_effects_renders_plain(rendered):
    from creatoros.reels.render import render_effects
    from creatoros.reels.runner import queue_effects

    storage, job = rendered
    queue_effects(storage, job["id"], SPOT)
    storage.update("reel_job", job["id"], {"status": "rendering"})
    with_fx = render_effects(storage, job["id"])
    request_revision(storage, job["id"], "Shorter hook", "claude")
    talk = job["clips"][0]["path"]
    from creatoros.reels.render import render_job

    plain = run_job(storage, job["id"], transcriber=fake_transcriber, renderer=render_job,
                    planner=lambda s, j, b, feedback="": good_plan(talk))
    assert plain["status"] == "done" and plain["effects_applied"] is None and plain["effects"] == SPOT
    assert plain["output_path"] != with_fx["output_path"]
    assert storage.read("content", job["content_id"])["asset_paths"][-1] == plain["output_path"]


def test_check_effects_task_lists_pngs(rendered):
    storage, job = rendered
    runner = ReelRunner(storage)
    try:
        task_id = runner.check_effects(job["id"], SPOT + [{"fx": "moody", "start": 1.0, "end": 2.0, "options": {}}])
        deadline = time.monotonic() + 120
        while runner.task(task_id)["status"] == "running" and time.monotonic() < deadline:
            time.sleep(0.1)
        task = runner.task(task_id)
    finally:
        runner.shutdown()
    assert task["status"] == "done", task
    checks = storage.root / job["job_dir"] / "checks"
    assert len(task["images"]) == 2 and all((checks / name).is_file() for name in task["images"])
    assert storage.read("reel_job", job["id"])["status"] == "done"  # checking never changes the job



def test_revise_and_retry_clear_a_stale_effects_step(rendered):
    storage, job = rendered
    storage.update("reel_job", job["id"], {"step": "effects"})
    assert request_revision(storage, job["id"], "Shorter hook", "claude")["step"] is None
    storage.update("reel_job", job["id"], {"status": "failed", "step": "effects"})
    from creatoros.reels.runner import retry_job

    assert retry_job(storage, job["id"], "claude")["step"] is None
