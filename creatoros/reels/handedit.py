"""Hand-edited cuts: the owner's plan replaces the AI's, is checked like any plan, and renders without the brain."""

from __future__ import annotations

import shutil
from typing import Any

from creatoros.reels import ReelError
from creatoros.reels.jobs import add_revision, check_plan
from creatoros.reels.render import render_job
from creatoros.storage import StorageEngine, atomic_write_json, read_json, safe_resolve

HAND_EDIT_NOTE = ("The owner edited the cut by hand. Keep their choice of what stays and where it cuts "
                  "unless asked otherwise.")
CUT_INTERRUPTED = "Interrupted when ClipCrop stopped. Press Save & render again."
AI_PLAN = "ai_plan.json"


def save_hand_plan(storage: StorageEngine, job_id: str, segments: list[dict[str, Any]]) -> dict[str, Any]:
    """Check the owner's cut, keep the last AI plan as ai_plan.json, and queue a render that never re-plans."""
    job = storage.read("reel_job", job_id)
    job_dir = safe_resolve(storage.root, job["job_dir"])
    if job["status"] not in {"done", "failed"} or not job.get("plan_path") or not (job_dir / "transcripts.json").is_file():
        raise ReelError("Only a finished or failed job with a plan can be edited by hand.")
    plan = {"segments": segments, "captions": None}
    check_plan(storage, job, plan)  # raises before anything on disk changes
    current = safe_resolve(storage.root, job["plan_path"])
    if not (job_dir / AI_PLAN).is_file():
        shutil.copyfile(current, job_dir / AI_PLAN)
    atomic_write_json(current, plan)
    add_revision(storage, job_id, HAND_EDIT_NOTE)
    return storage.update("reel_job", job_id, {"status": "queued", "step": "cut", "edit_error": None, "error": None})


def ai_segments(storage: StorageEngine, job: dict[str, Any]) -> list[dict[str, Any]]:
    saved = safe_resolve(storage.root, f"{job['job_dir']}/{AI_PLAN}")
    return read_json(saved if saved.is_file() else safe_resolve(storage.root, job["plan_path"]))["segments"]


def render_cut(storage: StorageEngine, job_id: str) -> dict[str, Any]:
    """Render the hand plan. A failure keeps the previous reel; with none, the job stays on 'cut' so Retry re-renders."""
    try:
        return render_job(storage, job_id)
    except Exception as exc:  # noqa: BLE001
        message = str(exc) or type(exc).__name__
        if storage.read("reel_job", job_id).get("output_path"):
            return storage.update("reel_job", job_id, {
                "status": "done", "step": None, "error": None, "edit_error": f"The new cut was not rendered: {message}"})
        return storage.update("reel_job", job_id, {"status": "failed", "step": "cut", "error": message})
