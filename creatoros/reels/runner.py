"""Run reel jobs in the background: prepare → plan with the chosen brain (one retry) → render. One at a time."""

from __future__ import annotations

import logging
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable

from creatoros.errors import ValidationError
from creatoros.reels import ReelError
from creatoros.reels import transcribe as transcription
from creatoros.reels.analyze import analyze_reference, create_reel_type
from creatoros.reels.brains import BrainUnavailable, handoff_antigravity, make_plan
from creatoros.reels.jobs import add_revision, prepare_job, submit_plan
from creatoros.reels.recipe import merge_recipe
from creatoros.reels.render import render_job
from creatoros.reels.settings import ALL_BRAINS
from creatoros.storage import StorageEngine, atomic_write_json, safe_resolve

INTERRUPTED = "Interrupted when ClipCrop stopped. Press Retry."
_INTERRUPTIBLE = {"queued", "transcribing", "planning"}
_PLANNING_BRAINS = {"local", "claude"}
# Only the runner moves local/claude jobs through these; Antigravity or a chat agent renders in its own process.
_RUNNER_DRIVEN = {"waiting_for_agent", "planned", "rendering"}
_log = logging.getLogger(__name__)


def _log_failure(future: Future) -> None:
    if not future.cancelled() and future.exception() is not None:
        _log.error("Reel runner task failed", exc_info=future.exception())


def _fail(storage: StorageEngine, job_id: str, message: str) -> dict[str, Any]:
    return storage.update("reel_job", job_id, {"status": "failed", "error": message})


def _plan_and_render(storage, job_id, brain, planner, renderer) -> dict[str, Any]:
    job = storage.update("reel_job", job_id, {"status": "planning", "brain": brain, "error": None})
    plan_rel = f"{job['job_dir']}/agent_plan.json"
    feedback, errors = "", []
    for _attempt in range(2):
        try:
            plan = planner(storage, job, brain, feedback=feedback)
            atomic_write_json(safe_resolve(storage.root, plan_rel), plan)
            submit_plan(storage, job_id, plan_rel)
            break
        except BrainUnavailable as exc:
            return _fail(storage, job_id, str(exc))
        except (ValidationError, ReelError) as exc:
            errors.append(str(exc))
            feedback = str(exc)
            storage.update("reel_job", job_id, {"status": "planning"})
            job = storage.read("reel_job", job_id)
    else:
        return _fail(storage, job_id, f"The {brain} brain's plan was rejected twice:\n" + "\n---\n".join(errors))
    try:
        return renderer(storage, job_id)
    except ReelError as exc:
        job = storage.read("reel_job", job_id)
        # render_job marks failures it hits while rendering; a refusal before that leaves the job 'planned'.
        return job if job["status"] == "failed" else _fail(storage, job_id, str(exc))


def _continue(storage, job_id, brain, *, planner, handoff, renderer) -> dict[str, Any]:
    if brain in _PLANNING_BRAINS:
        return _plan_and_render(storage, job_id, brain, planner, renderer)
    job = storage.update("reel_job", job_id, {"status": "waiting_for_agent", "brain": brain, "error": None})
    if brain == "antigravity":
        try:
            handoff(storage, job)
        except ReelError as exc:
            return _fail(storage, job_id, str(exc))
    return storage.read("reel_job", job_id)


def _prepared(storage: StorageEngine, job: dict[str, Any]) -> bool:
    return safe_resolve(storage.root, f"{job['job_dir']}/transcripts.json").is_file()


def run_job(
    storage: StorageEngine, job_id: str, *, transcriber: Callable | None = None, planner: Callable = make_plan,
    handoff: Callable = handoff_antigravity, renderer: Callable = render_job,
) -> dict[str, Any]:
    """Advance a queued job as far as its brain allows. Job errors end in 'failed'; this returns the record."""
    try:
        job = storage.read("reel_job", job_id)
        if job["status"] != "queued":  # cancelled (or otherwise moved on) while it waited in the queue
            return job
        if not _prepared(storage, job):
            try:
                job = prepare_job(storage, job_id, transcriber=transcriber or transcription.transcribe)
            except Exception:  # noqa: BLE001 - prepare_job already recorded the failure
                return storage.read("reel_job", job_id)
        return _continue(storage, job_id, job.get("brain", "agent"), planner=planner, handoff=handoff, renderer=renderer)
    except Exception as exc:  # noqa: BLE001 - a background job must never take the runner down
        return _fail(storage, job_id, str(exc) or type(exc).__name__)


def request_revision(storage: StorageEngine, job_id: str, instruction: str, brain: str) -> dict[str, Any]:
    """Record a revision and queue the job at once, so the page shows it queued and offers no second Revise."""
    if brain not in ALL_BRAINS:
        raise ValidationError(f"Unknown brain '{brain}'.")
    job = storage.read("reel_job", job_id)
    if job["status"] not in {"done", "failed"} or not _prepared(storage, job):
        raise ReelError("Only a finished or failed job with transcripts can be revised.")
    add_revision(storage, job_id, instruction)
    return storage.update("reel_job", job_id, {"status": "queued", "brain": brain, "error": None})


def revise_job(storage: StorageEngine, job_id: str, instruction: str, brain: str, **pipeline: Any) -> dict[str, Any]:
    request_revision(storage, job_id, instruction, brain)
    return run_job(storage, job_id, **pipeline)


def retry_job(storage: StorageEngine, job_id: str, brain: str) -> dict[str, Any]:
    """Queue a failed job again; run_job keeps its transcripts when they exist."""
    if brain not in ALL_BRAINS:
        raise ValidationError(f"Unknown brain '{brain}'.")
    job = storage.read("reel_job", job_id)
    if job["status"] != "failed":
        raise ReelError(f"Only failed jobs can be retried (this one is {job['status']}).")
    return storage.update("reel_job", job_id, {"status": "queued", "brain": brain, "error": None})


class ReelRunner:
    """A single background worker, so only one model or render uses the GPU at a time."""

    def __init__(self, storage: StorageEngine, **pipeline: Any) -> None:
        self.storage = storage
        self.pipeline = pipeline
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reel")
        self._lock = threading.Lock()
        self._futures: dict[str, Future] = {}
        self._tasks: dict[str, dict[str, Any]] = {}

    def _submit(self, key: str, fn: Callable, *args: Any) -> None:
        with self._lock:
            future = self._pool.submit(fn, *args)
            self._futures[key] = future
        future.add_done_callback(_log_failure)

    def enqueue(self, job_id: str) -> None:
        self._submit(job_id, lambda: run_job(self.storage, job_id, **self.pipeline))

    def cancel(self, job_id: str) -> bool:
        """Cancel a job that is queued here but not started. Returns False if it is running or unknown."""
        with self._lock:
            future = self._futures.get(job_id)
        return bool(future and future.cancel())

    def analyze(self, brand_id: str, reference: str, name: str, overrides: dict[str, Any]) -> str:
        task_id = f"task-{uuid.uuid4().hex[:12]}"
        task = {"id": task_id, "kind": "reel_type_from_reference", "name": name, "status": "running",
                "result_id": None, "error": None}
        with self._lock:
            self._tasks[task_id] = task

        def work() -> None:
            try:
                transcriber = self.pipeline.get("transcriber") or transcription.transcribe
                analysis = analyze_reference(self.storage, brand_id, safe_resolve(self.storage.root, reference),
                                             transcriber=transcriber)
                created = create_reel_type(
                    self.storage, brand_id, name=name, recipe=merge_recipe(analysis["suggested_recipe"], overrides),
                    reference_paths=[reference], measured=analysis["measured"],
                )
                task.update(status="done", result_id=created["id"])
            except Exception as exc:  # noqa: BLE001
                task.update(status="failed", error=str(exc) or type(exc).__name__)
        self._submit(task_id, work)
        return task_id

    def task(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            return dict(self._tasks[task_id])

    def tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(task) for task in self._tasks.values()]

    def recover(self) -> list[str]:
        """After a restart, jobs that were mid-step cannot resume: mark them failed so Retry is offered."""
        stuck = [
            job["id"] for job in self.storage.list("reel_job")
            if job["status"] in _INTERRUPTIBLE
            or (job["status"] in _RUNNER_DRIVEN and job.get("brain") in _PLANNING_BRAINS)
        ]
        for job_id in stuck:
            _fail(self.storage, job_id, INTERRUPTED)
        return stuck

    def shutdown(self, *, wait: bool = True) -> None:
        self._pool.shutdown(wait=wait, cancel_futures=not wait)
