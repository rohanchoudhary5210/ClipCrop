"""Reel jobs: gather inputs, brief an agent, accept its edit plan."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from creatoros.errors import ValidationError
from creatoros.production import ProductionScope
from creatoros.reels import ReelError
from creatoros.reels.analyze import workspace_relative
from creatoros.reels.media import detect_silences, probe, reel_folders
from creatoros.reels.transcribe import Word, romanize_words, transcribe
from creatoros.schemas import ensure_jsonschema_available
from creatoros.storage import StorageEngine, atomic_write_json, generate_id, read_json, safe_resolve

PAD_SECONDS = 0.08
MIN_SEGMENT_SECONDS = 0.3
DURATION_SLACK = 0.05
LENGTH_SLACK = 5.0
_NO_RESUBMIT = {"transcribing", "rendering"}


def _resolve_media(storage: StorageEngine, brand_id: str, reference: str, label: str) -> tuple[str, Path]:
    path = safe_resolve(storage.root, reference) if not Path(reference).is_absolute() else Path(reference).resolve()
    relative = workspace_relative(storage, path, hint=f"assets/reels/{brand_id}/")
    parts = relative.split("/")
    if parts[:2] == ["assets", "reels"] and len(parts) > 2 and parts[2] != brand_id:
        raise ValidationError(f"{label} '{relative}' belongs to brand '{parts[2]}', not '{brand_id}'.")
    if not path.is_file():
        raise ValidationError(f"{label} '{relative}' does not exist.")
    return relative, path


def _speech_regions(duration: float, silences: list[tuple[float, float]]) -> list[tuple[float, float]]:
    regions, cursor = [], 0.0
    for start, end in sorted(silences):
        if start > cursor:
            regions.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < duration:
        regions.append((cursor, duration))
    return regions


def baseline_plan(job: dict[str, Any], recipe: dict[str, Any], transcripts: dict[str, Any]) -> dict[str, Any]:
    """Every speech region of every clip with audio, in order, silences removed."""
    zoom, every = recipe["zoom"]["punch_in"], recipe["zoom"]["every_n_segments"]
    segments = []
    for clip in job["clips"]:
        if not clip["has_audio"]:
            continue
        for start, end in _speech_regions(clip["duration"], transcripts[clip["path"]]["silences"]):
            start, end = max(0.0, start - PAD_SECONDS), min(clip["duration"], end + PAD_SECONDS)
            if end - start < MIN_SEGMENT_SECONDS:
                continue
            segments.append({
                "clip": clip["path"], "in": round(start, 3), "out": round(end, 3),
                "zoom": zoom if (len(segments) + 1) % every == 0 else 1.0,
            })
    return {"segments": segments, "captions": None}


def read_transcripts(storage: StorageEngine, job: dict[str, Any]) -> dict[str, Any]:
    raw = read_json(safe_resolve(storage.root, f"{job['job_dir']}/transcripts.json"))
    return {
        path: {**entry, "words": [Word(*w) for w in entry["words"]], "silences": [tuple(s) for s in entry["silences"]]}
        for path, entry in raw.items()
    }


def _brief(job: dict[str, Any], content: dict[str, Any], recipe: dict[str, Any], transcripts: dict[str, Any]) -> str:
    lines = [
        f"# Reel job {job['id']}", "",
        "You are editing a vertical reel from the owner's own footage. Choose the best take of each scripted line,",
        "drop fillers, false starts and retakes, keep the hook within `hook_seconds`, and keep the total within",
        "`target_seconds`. Do not invent footage. Captions are built from the transcript unless you supply them.", "",
        "## Script", f"- Hook: {content.get('hook') or '(none)'}", f"- Body:\n\n{content.get('body', '')}\n",
        f"- Caption: {content.get('caption') or '(none)'}", f"- CTA: {content.get('cta') or '(none)'}", "",
        "## Owner instruction", job.get("instruction") or "(none)", "",
        *(["## Revision requests (newest last; apply all of them)", *[f"- {r}" for r in job["revisions"]], ""]
          if job.get("revisions") else []),
        "## Recipe", "```json", json.dumps(recipe, indent=2), "```", "",
        "## Clips and transcripts (times in seconds within each clip)",
    ]
    for clip in job["clips"]:
        entry = transcripts[clip["path"]]
        lines.append(f"\n### `{clip['path']}` · {clip['duration']:.2f}s · {clip['width']}x{clip['height']}"
                     f"{'' if clip['has_audio'] else ' · no audio (B-roll)'}")
        lines += [f"- {w.start:.2f}–{w.end:.2f} {w.text}" for w in entry["words"]] or ["- (no speech)"]
        if entry["silences"]:
            lines.append("- silences: " + ", ".join(f"{a:.2f}–{b:.2f}" for a, b in entry["silences"]))
    lines += [
        "", "## Your output",
        f"1. Start from `{job['job_dir']}/baseline_plan.json` (speech only, silences removed).",
        f"2. Write your plan as JSON matching `schemas/edit_plan.schema.json` to `{job['job_dir']}/agent_plan.json`"
        " (not `edit_plan.json`, which is the accepted copy).",
        f"3. Run `creatoros reel job submit-plan {job['id']} --plan {job['job_dir']}/agent_plan.json`."
        " Fix and resubmit on errors.",
        f"4. Run `creatoros reel job render {job['id']}` and report the output path to the owner.",
    ]
    return "\n".join(lines) + "\n"


def open_job(
    storage: StorageEngine, scope: ProductionScope, *, content_id: str, reel_type_id: str, clips: list[str],
    music_path: str | None = None, region_media_path: str | None = None, instruction: str = "", brain: str = "agent",
) -> dict[str, Any]:
    """Validate every input and create the job in 'queued'. Fast: no transcription."""
    brand_id = scope.require_brand()
    content = storage.read("content", content_id)
    reel_type = storage.read("reel_type", reel_type_id)
    for label, record in (("Content", content), ("Reel type", reel_type)):
        if record["brand_id"] != brand_id or record.get("deleted"):
            raise ValidationError(f"{label} '{record['id']}' is not available for brand '{brand_id}'.")
    if content["format"] != "short_video_script":
        raise ValidationError(f"Content '{content_id}' must have format 'short_video_script', not '{content['format']}'.")
    if not clips:
        raise ValidationError("Add at least one clip.")
    if region_media_path and reel_type["recipe"]["layout"]["kind"] != "split":
        raise ValidationError("This reel type has no generated region; use a split layout or drop --region-media.")

    clip_records, seen = [], set()
    for reference in clips:
        relative, path = _resolve_media(storage, brand_id, reference, "Clip")
        if relative in seen:
            raise ValidationError(f"Clip '{relative}' is listed twice.")
        seen.add(relative)
        info = probe(path)
        clip_records.append({"path": relative, "duration": round(info.duration, 3), "has_audio": info.has_audio,
                             "width": info.width, "height": info.height})
    music = _resolve_media(storage, brand_id, music_path, "Music")[0] if music_path else None
    region = _resolve_media(storage, brand_id, region_media_path, "Region media")[0] if region_media_path else None

    job_id = generate_id("rjob")
    job_dir = reel_folders(storage, brand_id)["jobs"] / job_id
    return storage.create("reel_job", {
        "id": job_id, "brand_id": brand_id, "content_id": content_id, "reel_type_id": reel_type_id,
        "status": "queued", "brain": brain, "clips": clip_records, "music_path": music, "region_media_path": region,
        "instruction": instruction, "revisions": [], "job_dir": job_dir.relative_to(storage.root).as_posix(),
        "plan_path": None, "output_path": None, "error": None,
    })


def _write_brief(storage: StorageEngine, job: dict[str, Any], transcripts: dict[str, Any]) -> None:
    content = storage.read("content", job["content_id"])
    recipe = storage.read("reel_type", job["reel_type_id"])["recipe"]
    path = safe_resolve(storage.root, f"{job['job_dir']}/brief.md")
    path.write_text(_brief(job, content, recipe, transcripts), encoding="utf-8")


def prepare_job(storage: StorageEngine, job_id: str, *, transcriber: Callable = transcribe) -> dict[str, Any]:
    """Transcribe the clips and write transcripts, baseline plan and brief; ends in 'waiting_for_agent'."""
    job = storage.update("reel_job", job_id, {"status": "transcribing", "error": None})
    try:
        transcripts = {}
        for clip in job["clips"]:
            path = safe_resolve(storage.root, clip["path"])
            language, words = transcriber(path, info=probe(path))
            transcripts[clip["path"]] = {
                "language": language, "words": romanize_words(words), "silences": detect_silences(path),
            }
        job_dir = safe_resolve(storage.root, job["job_dir"])
        job_dir.mkdir(parents=True, exist_ok=True)
        atomic_write_json(job_dir / "transcripts.json", {
            path: {**entry, "words": [list(w) for w in entry["words"]], "silences": [list(s) for s in entry["silences"]]}
            for path, entry in transcripts.items()
        })
        recipe = storage.read("reel_type", job["reel_type_id"])["recipe"]
        atomic_write_json(job_dir / "baseline_plan.json", baseline_plan(job, recipe, transcripts))
        _write_brief(storage, job, transcripts)
    except BaseException as exc:  # includes Ctrl+C: never leave a job stuck in 'transcribing'
        storage.update("reel_job", job_id, {"status": "failed", "error": str(exc) or type(exc).__name__})
        raise
    return storage.update("reel_job", job_id, {"status": "waiting_for_agent"})


def create_job(
    storage: StorageEngine, scope: ProductionScope, *, content_id: str, reel_type_id: str, clips: list[str],
    music_path: str | None = None, region_media_path: str | None = None, instruction: str = "",
    transcriber: Callable = transcribe,
) -> dict[str, Any]:
    job = open_job(storage, scope, content_id=content_id, reel_type_id=reel_type_id, clips=clips,
                   music_path=music_path, region_media_path=region_media_path, instruction=instruction)
    return prepare_job(storage, job["id"], transcriber=transcriber)


def add_revision(storage: StorageEngine, job_id: str, instruction: str) -> dict[str, Any]:
    """Record an owner revision request and add it to the job's brief."""
    instruction = instruction.strip()
    if not instruction:
        raise ValidationError("Describe what to change.")
    current = storage.read("reel_job", job_id)
    job = storage.update("reel_job", job_id, {"revisions": [*current.get("revisions", []), instruction]})
    _write_brief(storage, job, read_transcripts(storage, job))
    return job


def _validate_plan(storage: StorageEngine, job: dict[str, Any], plan: Any) -> tuple[list[str], float]:
    """Return (errors, total seconds)."""
    ensure_jsonschema_available()
    from jsonschema import Draft202012Validator

    schema = read_json(storage.root / "schemas" / "edit_plan.schema.json")
    errors = [
        f"{'.'.join(str(p) for p in err.path) or 'plan'}: {err.message}"
        for err in Draft202012Validator(schema).iter_errors(plan)
    ]
    if errors:
        return errors, 0.0
    clips = {clip["path"]: clip for clip in job["clips"]}
    total = 0.0
    for index, segment in enumerate(plan["segments"]):
        clip = clips.get(segment["clip"])
        if clip is None:
            errors.append(f"segment {index}: clip '{segment['clip']}' is not one of this job's clips")
            continue
        if segment["in"] >= segment["out"]:
            errors.append(f"segment {index}: in ({segment['in']}) must be before out ({segment['out']})")
        if segment["out"] > clip["duration"] + DURATION_SLACK:
            errors.append(f"segment {index}: out ({segment['out']}) is past the clip's end ({clip['duration']})")
        total += max(0.0, segment["out"] - segment["in"])
    return errors, total


def check_plan(storage: StorageEngine, job: dict[str, Any], plan: Any) -> None:
    """Raise ValidationError naming each problem with an edit plan for this job."""
    errors, total = _validate_plan(storage, job, plan)
    if not errors:
        limit = storage.read("reel_type", job["reel_type_id"])["recipe"]["target_seconds"]["max"] + LENGTH_SLACK
        if total > limit:
            errors.append(f"plan is {total:.1f}s long; the reel type allows at most {limit:.0f}s")
    if errors:
        raise ValidationError("The edit plan was rejected:\n" + "\n".join(f"  - {e}" for e in errors))


def submit_plan(storage: StorageEngine, job_id: str, plan_path: str) -> dict[str, Any]:
    job = storage.read("reel_job", job_id)
    if job["status"] in _NO_RESUBMIT:
        raise ReelError(f"Job '{job_id}' is {job['status']}; wait for it to finish.")
    _, path = _resolve_media(storage, job["brand_id"], plan_path, "Plan")
    try:
        plan = read_json(path)
    except ValidationError as exc:
        raise ValidationError(f"Plan file is not valid JSON: {exc}") from exc
    check_plan(storage, job, plan)
    plan.setdefault("captions", None)
    target = safe_resolve(storage.root, f"{job['job_dir']}/edit_plan.json")
    atomic_write_json(target, plan)
    target.with_name("ai_plan.json").unlink(missing_ok=True)  # this plan is now the AI cut a hand edit resets to
    return storage.update("reel_job", job_id, {
        "status": "planned", "plan_path": target.relative_to(storage.root).as_posix(), "error": None,
    })
