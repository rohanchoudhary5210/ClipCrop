"""Reel studio routes: list, create, cancel, retry, revise, stream reels."""

from __future__ import annotations

import mimetypes
import os
import re
import sys
import threading
import time
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import Field, StringConstraints

from creatoros.dashboard.auth import DashboardAuth
from creatoros.dashboard.routes import Input, RecordId, Revision, ScopeInput, _scope, _visible
from creatoros.reels.analyze import create_reel_type, update_reel_type
from creatoros.reels.brains import brain_status
from creatoros.reels.captions import retimed_words
from creatoros.reels.effects import effects_status
from creatoros.reels.handedit import ai_segments, save_hand_plan
from creatoros.reels.jobs import LENGTH_SLACK, open_job, read_transcripts
from creatoros.reels.timeline import build_xmeml
from creatoros.reels.media import reel_folders
from creatoros.reels.recipe import DEFAULT_RECIPE, merge_recipe
from creatoros.reels.render import check_effects_list, reel_duration
from creatoros.reels.runner import ReelRunner, queue_effects, request_revision, retry_job
from creatoros.reels.settings import reel_settings
from creatoros.storage import StorageEngine, read_json, safe_resolve

Brain = Literal["local", "claude", "antigravity"]
MediaPath = Annotated[str, StringConstraints(min_length=1, max_length=400)]
Instruction = Annotated[str, StringConstraints(max_length=2000)]
MEDIA_SUFFIXES = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".mp3", ".m4a", ".wav", ".aac", ".png", ".jpg", ".jpeg", ".webp"}
FOLDERS = ("raw", "style", "music", "library", "export")
CLOSED = {"published", "analyzed", "archived", "cancelled"}
DEDUP_SECONDS = 600
CHECK_NAME = re.compile(r"^[A-Za-z0-9_.-]+\.png$")


class TypeInput(ScopeInput):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    reference: MediaPath | None = None
    overrides: dict[str, Any] = Field(default_factory=dict)


class TypeEditInput(ScopeInput):
    revision: Revision
    overrides: dict[str, Any]


class JobInput(ScopeInput):
    content_id: RecordId
    reel_type_id: RecordId
    clips: Annotated[list[MediaPath], Field(min_length=1, max_length=30)]
    music: MediaPath | None = None
    region_media: MediaPath | None = None
    instruction: Instruction = ""
    brain: Brain
    request_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F-]{8,64}$")]


class BrainInput(ScopeInput):
    brain: Brain


class ReviseInput(BrainInput):
    instruction: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class EffectsInput(ScopeInput):
    effects: Annotated[list[dict[str, Any]], Field(max_length=20)]  # validate_effects checks each item


class CutInput(ScopeInput):
    segments: Annotated[list[dict[str, Any]], Field(max_length=200)]  # check_plan validates each segment


class FolderInput(ScopeInput):
    kind: Literal["raw", "style", "music", "library", "export"]


def _media(storage: StorageEngine, brand_id: str) -> dict[str, list[str]]:
    folders = reel_folders(storage, brand_id)
    return {
        kind: sorted(
            path.relative_to(storage.root).as_posix() for path in folders[kind].rglob("*")
            if path.is_file() and path.suffix.lower() in MEDIA_SUFFIXES and "_frames" not in path.parent.name
        )
        for kind in ("raw", "style", "music", "library")
    }


def _job_row(job: dict[str, Any], query: str) -> dict[str, Any]:
    url = f"/api/owner/reels/job/{job['id']}/video?{query}&r={job['revision']}" if job.get("output_path") else None
    # The previous reel stays visible while a hand cut or effects render replaces it.
    showing = job["status"] == "done" or job.get("step") in {"cut", "effects"}
    return {**job, "video_url": url if showing else None}


def make_reel_router(storage: StorageEngine, auth: DashboardAuth, runner: ReelRunner) -> APIRouter:
    router = APIRouter(prefix="/api")
    recent: dict[str, tuple[float, str]] = {}
    recent_lock = threading.Lock()

    def owner_read(request: Request) -> None:
        if auth.read_access(request):
            raise HTTPException(403, "This requires an owner session.")

    @router.get("/reels")
    def reels(request: Request, selectors: Annotated[ScopeInput, Depends()]):
        agent = auth.read_access(request)
        scope = _scope(storage, selectors, agent)
        brand = scope.require_brand()
        query = "&".join(f"{k}={v}" for k, v in (("brand_id", scope.brand_id), ("project_id", scope.project_id)) if v)
        jobs = sorted(storage.list("reel_job", brand_id=brand), key=lambda j: j["created_at"], reverse=True)
        scripts = [
            {"id": c["id"], "title": c["title"], "status": c["status"], "revision": c["revision"]}
            for c in storage.list("content", brand_id=brand)
            if scope.matches(c) and c["format"] == "short_video_script" and c["status"] not in CLOSED
        ]
        return {
            "types": sorted(storage.list("reel_type", brand_id=brand), key=lambda t: t["name"].lower()),
            "jobs": [_job_row(job, query) for job in jobs], "scripts": scripts, "media": _media(storage, brand),
            "brains": brain_status(storage), "default_brain": reel_settings(storage)["default_brain"],
            "tasks": [] if agent else runner.tasks(), "effects": effects_status(storage.root),
        }

    @router.post("/owner/reels/type", status_code=201)
    def create_type(request: Request, body: TypeInput):
        with auth.owner_mutation(request):
            brand = _scope(storage, body).require_brand()
            if body.reference:
                safe_resolve(storage.root, body.reference)
                return JSONResponse({"task_id": runner.analyze(brand, body.reference, body.name, body.overrides)}, 202)
            return create_reel_type(storage, brand, name=body.name, recipe=merge_recipe(DEFAULT_RECIPE, body.overrides))

    @router.post("/owner/reels/type/{type_id}")
    def edit_type(request: Request, type_id: RecordId, body: TypeEditInput):
        with auth.owner_mutation(request):
            _visible(storage, _scope(storage, body), "reel_type", type_id)
            return update_reel_type(storage, type_id, recipe_overrides=body.overrides, expected_revision=body.revision)

    @router.post("/owner/reels/job", status_code=201)
    def create_job(request: Request, body: JobInput):
        with auth.owner_mutation(request):
            scope = _scope(storage, body)
        # Probing the brain and up to 30 clips takes seconds: do it outside the workspace lock so the runner
        # thread's writes never time out behind it. open_job takes the lock itself when it writes the job.
        now = time.monotonic()
        with recent_lock:
            for key in [k for k, (at, _) in recent.items() if now - at > DEDUP_SECONDS]:
                del recent[key]
            if body.request_id in recent:
                return storage.read("reel_job", recent[body.request_id][1])
            status = brain_status(storage)[body.brain]
            if not status["available"]:
                raise HTTPException(409, status["detail"])
            job = open_job(
                storage, scope, content_id=body.content_id, reel_type_id=body.reel_type_id,
                clips=body.clips, music_path=body.music, region_media_path=body.region_media,
                instruction=body.instruction, brain=body.brain,
            )
            recent[body.request_id] = (now, job["id"])
        runner.enqueue(job["id"])
        return job

    @router.post("/owner/reels/job/{job_id}/cancel")
    def cancel(request: Request, job_id: RecordId, body: ScopeInput):
        with auth.owner_mutation(request):
            job = _visible(storage, _scope(storage, body), "reel_job", job_id)
            # A local/claude job passes through waiting_for_agent while the runner works on it; only a job left
            # for Antigravity or a chat agent is really waiting.
            waiting = job["status"] == "waiting_for_agent" and job.get("brain") not in {"local", "claude"}
            cancellable = waiting or (job["status"] == "queued" and runner.cancel(job_id))
            if not cancellable:
                raise HTTPException(409, "This job is running; wait for it to finish.")
            if job.get("step") == "effects":  # the previous reel stays; only the effects pass is dropped
                return storage.update("reel_job", job_id, {"status": "done", "step": None, "effects_error": "Cancelled by owner"})
            if job.get("step") == "cut" and job.get("output_path"):
                return storage.update("reel_job", job_id, {"status": "done", "step": None, "edit_error": "Cancelled by owner"})
            return storage.update("reel_job", job_id, {"status": "failed", "error": "Cancelled by owner"})

    @router.post("/owner/reels/job/{job_id}/retry")
    def retry(request: Request, job_id: RecordId, body: BrainInput):
        with auth.owner_mutation(request):
            _visible(storage, _scope(storage, body), "reel_job", job_id)
            status = brain_status(storage)[body.brain]
            if not status["available"]:
                raise HTTPException(409, status["detail"])
            job = retry_job(storage, job_id, body.brain)
            runner.enqueue(job_id)
            return job

    @router.post("/owner/reels/job/{job_id}/revise", status_code=202)
    def revise(request: Request, job_id: RecordId, body: ReviseInput):
        with auth.owner_mutation(request):
            job = _visible(storage, _scope(storage, body), "reel_job", job_id)
            if job["status"] not in {"done", "failed"}:
                raise HTTPException(409, "Wait for this job to finish before revising it.")
            status = brain_status(storage)[body.brain]
            if not status["available"]:
                raise HTTPException(409, status["detail"])
            job = request_revision(storage, job_id, body.instruction, body.brain)
            runner.enqueue(job_id)
            return JSONResponse(job, 202)

    def finished(job: dict[str, Any]) -> None:
        if job["status"] != "done" or not job.get("output_path"):
            raise HTTPException(409, "Only a finished reel can get effects.")

    @router.post("/owner/reels/job/{job_id}/effects")
    def save_effects(request: Request, job_id: RecordId, body: EffectsInput):
        with auth.owner_mutation(request):
            job = _visible(storage, _scope(storage, body), "reel_job", job_id)
            finished(job)
            return storage.update("reel_job", job_id, {"effects": check_effects_list(storage, job, body.effects)})

    @router.post("/owner/reels/job/{job_id}/effects/apply", status_code=202)
    def apply_effects(request: Request, job_id: RecordId, body: EffectsInput):
        with auth.owner_mutation(request):
            finished(_visible(storage, _scope(storage, body), "reel_job", job_id))
            status = effects_status(storage.root)
            if not status["available"]:
                raise HTTPException(409, status["detail"])
            job = queue_effects(storage, job_id, body.effects)
        runner.apply_effects(job_id)
        return JSONResponse(job, 202)

    @router.post("/owner/reels/job/{job_id}/effects/check", status_code=202)
    def check_effects(request: Request, job_id: RecordId, body: EffectsInput):
        with auth.owner_mutation(request):
            job = _visible(storage, _scope(storage, body), "reel_job", job_id)
            if not job.get("output_path"):
                raise HTTPException(409, "Only a finished reel can get effects.")
            status = effects_status(storage.root)
            if not status["available"]:
                raise HTTPException(409, status["detail"])
            check_effects_list(storage, job, body.effects)  # fail fast with the same message Apply would give
        return JSONResponse({"task_id": runner.check_effects(job_id, body.effects)}, 202)

    @router.get("/owner/reels/job/{job_id}/words")
    def words(request: Request, job_id: RecordId, selectors: Annotated[ScopeInput, Depends()]):
        owner_read(request)
        job = _visible(storage, _scope(storage, selectors), "reel_job", job_id)
        if not job.get("plan_path"):
            raise HTTPException(404, "This job has no plan yet.")
        plan = read_json(safe_resolve(storage.root, job["plan_path"]))
        if plan.get("captions"):
            items = [{"text": c["text"], "start": c["start"], "end": c["end"]} for c in plan["captions"]]
        else:
            items = [{"text": w.text, "start": w.start, "end": w.end} for w in retimed_words(plan, read_transcripts(storage, job))]
        return {"words": items, "duration": reel_duration(plan)}

    @router.get("/owner/reels/job/{job_id}/check/{name}")
    def check_image(request: Request, job_id: RecordId, name: str, selectors: Annotated[ScopeInput, Depends()]):
        owner_read(request)
        job = _visible(storage, _scope(storage, selectors), "reel_job", job_id)
        if not CHECK_NAME.fullmatch(name):
            raise HTTPException(404, "No such check frame.")
        checks = safe_resolve(storage.root, job["job_dir"]) / "checks"
        path = (checks / name).resolve()
        if path.parent != checks.resolve() or not path.is_file():
            raise HTTPException(404, "No such check frame.")
        return FileResponse(path, media_type="image/png")

    @router.get("/owner/reels/job/{job_id}/source")
    def source(request: Request, job_id: RecordId, selectors: Annotated[ScopeInput, Depends()]):
        owner_read(request)
        job = _visible(storage, _scope(storage, selectors), "reel_job", job_id)
        if not job.get("plan_path") or not safe_resolve(storage.root, f"{job['job_dir']}/transcripts.json").is_file():
            raise HTTPException(404, "This job has no plan to edit yet.")
        transcripts = read_transcripts(storage, job)
        clips = [{
            "index": index, "path": clip["path"], "name": clip["path"].rsplit("/", 1)[-1], "duration": clip["duration"],
            "has_audio": clip["has_audio"],
            "words": [{"text": w.text, "start": w.start, "end": w.end} for w in transcripts.get(clip["path"], {}).get("words", [])],
        } for index, clip in enumerate(job["clips"])]
        recipe = storage.read("reel_type", job["reel_type_id"])["recipe"]
        return {
            "clips": clips, "segments": read_json(safe_resolve(storage.root, job["plan_path"]))["segments"],
            "ai_segments": ai_segments(storage, job), "limit": recipe["target_seconds"]["max"] + LENGTH_SLACK,
        }

    @router.post("/owner/reels/job/{job_id}/cut", status_code=202)
    def save_cut(request: Request, job_id: RecordId, body: CutInput):
        with auth.owner_mutation(request):
            job = _visible(storage, _scope(storage, body), "reel_job", job_id)
            if job["status"] not in {"done", "failed"}:
                raise HTTPException(409, "Wait for this job to finish before editing its cut.")
            job = save_hand_plan(storage, job_id, body.segments)
        runner.enqueue(job_id)
        return JSONResponse(job, 202)

    @router.get("/owner/reels/job/{job_id}/clip/{index}")
    def clip_stream(request: Request, job_id: RecordId, index: int, selectors: Annotated[ScopeInput, Depends()]):
        owner_read(request)
        job = _visible(storage, _scope(storage, selectors), "reel_job", job_id)
        if not 0 <= index < len(job["clips"]):
            raise HTTPException(404, "No such clip in this job.")
        path = safe_resolve(storage.root, job["clips"][index]["path"])
        if not path.is_file():
            raise HTTPException(404, "The clip is missing from the workspace.")
        return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream")

    @router.get("/owner/reels/job/{job_id}/timeline.xml")
    def timeline(request: Request, job_id: RecordId, selectors: Annotated[ScopeInput, Depends()]):
        owner_read(request)
        job = _visible(storage, _scope(storage, selectors), "reel_job", job_id)
        if not job.get("plan_path"):
            raise HTTPException(404, "This job has no cut to export yet.")
        plan = read_json(safe_resolve(storage.root, job["plan_path"]))
        recipe = storage.read("reel_type", job["reel_type_id"])["recipe"]
        return Response(build_xmeml(storage.root, job, plan, recipe), media_type="application/xml",
                        headers={"Content-Disposition": f'attachment; filename="{job_id}.xml"'})

    @router.post("/owner/reels/folder")
    def open_folder(request: Request, body: FolderInput):
        with auth.owner_mutation(request):
            folder = reel_folders(storage, _scope(storage, body).require_brand())[body.kind]
            if sys.platform != "win32":
                raise HTTPException(501, f"Open {folder.relative_to(storage.root).as_posix()} in your file manager.")
            os.startfile(folder)  # noqa: S606 - a workspace folder chosen from a fixed list
            return {"opened": folder.relative_to(storage.root).as_posix()}

    @router.get("/owner/reels/job/{job_id}/video")
    def video(request: Request, job_id: RecordId, selectors: Annotated[ScopeInput, Depends()]):
        owner_read(request)
        job = _visible(storage, _scope(storage, selectors), "reel_job", job_id)
        if not job.get("output_path"):
            raise HTTPException(404, "This job has no rendered reel yet.")
        path = safe_resolve(storage.root, job["output_path"])
        if not path.is_file():
            raise HTTPException(404, "The rendered reel is missing from the workspace.")
        return FileResponse(path, media_type="video/mp4")

    return router
