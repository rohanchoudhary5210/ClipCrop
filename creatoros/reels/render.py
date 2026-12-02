"""Render a planned reel job with FFmpeg and attach the result to its content item."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from creatoros.errors import CreatorOSError
from creatoros.lifecycle import transition_content, update_content
from creatoros.reels import ReelError
from creatoros.reels.captions import build_ass, build_srt, captions_from_plan
from creatoros.reels.encode import pick_encoder, video_args
from creatoros.reels.effects import effects_status, run_fx, validate_effects, write_fx_plan
from creatoros.reels.jobs import check_plan, read_transcripts
from creatoros.reels.media import reel_folders
from creatoros.reels.recipe import regions
from creatoros.reels.settings import reel_settings
from creatoros.reels.tools import require_tool, run_tool
from creatoros.storage import StorageEngine, read_json, safe_resolve

GENERATED_FILL = "0x111111"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
# 'rendering' is allowed so a job whose process was killed mid-render can simply be rendered again.
RENDERABLE = {"planned", "rendering", "done", "failed"}
CLOSED_CONTENT = {"published", "analyzed", "archived", "cancelled"}
# Statuses that must step through the lifecycle to reach review.
_TO_REVIEW = {
    "idea": ["scripting", "review"], "research": ["scripting", "review"], "scripting": ["review"],
    "revision_requested": ["review"], "rejected": ["scripting", "review"],
}


def _even(value: float) -> int:
    return max(2, int(round(value / 2)) * 2)


def _cover(width: int, height: int) -> str:
    return f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"


def _finish(fps: int) -> str:
    # Last in every chain: zoom rounding can change SAR, and concat/vstack need identical SAR.
    return f"setsar=1,fps={fps},format=yuv420p"


DEFAULT_CODEC = ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p"]
MUSIC_FADE_SECONDS = 1.5


def _fade_out(total: float) -> str:
    start = total - MUSIC_FADE_SECONDS
    return f",afade=t=out:st={start:.3f}:d={MUSIC_FADE_SECONDS:.3f}" if start > 0 else ""


def codec_args(storage: StorageEngine, *, final: bool = True) -> list[str]:
    settings = reel_settings(storage)
    return video_args(pick_encoder(settings["encoder"]), settings["quality"], final=final)


def build_ffmpeg_args(
    root: Path, job: dict[str, Any], plan: dict[str, Any], recipe: dict[str, Any], ass_path: Path | None, out_path: Path,
    *, codec: list[str] | None = None,
) -> list[str]:
    parts = regions(recipe)
    body = parts["footage"]
    fps = recipe["fps"]
    clips = {clip["path"]: clip for clip in job["clips"]}
    total = sum(s["out"] - s["in"] for s in plan["segments"])
    args = [require_tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y"]
    graph: list[str] = []

    for index, segment in enumerate(plan["segments"]):
        args += ["-ss", f"{segment['in']:.3f}", "-to", f"{segment['out']:.3f}", "-i", str(root / segment["clip"])]
        chain = f"[{index}:v]setpts=PTS-STARTPTS,{_cover(body.w, body.h)}"
        zoom = segment.get("zoom", 1.0)
        if zoom > 1.0:
            chain += f",scale={_even(body.w * zoom)}:{_even(body.h * zoom)},crop={body.w}:{body.h}"
        graph.append(f"{chain},{_finish(fps)}[v{index}]")
        duration = segment["out"] - segment["in"]
        if clips[segment["clip"]]["has_audio"]:
            graph.append(f"[{index}:a]asetpts=PTS-STARTPTS,aformat=sample_rates=48000:channel_layouts=stereo,"
                         f"apad,atrim=duration={duration:.3f}[a{index}]")
        else:
            graph.append(f"aevalsrc=0:s=48000:c=stereo:d={duration:.3f}[a{index}]")
    count = len(plan["segments"])
    graph.append("".join(f"[v{i}][a{i}]" for i in range(count)) + f"concat=n={count}:v=1:a=1[body][raw]")
    # Even voice level across reels (-15 LUFS, the short-video norm); loudnorm resamples, so set 48 kHz back.
    graph.append("[raw]loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000[speech]")
    next_input = count

    video = "body"
    if "generated" in parts:
        gen = parts["generated"]
        region = job.get("region_media_path")
        if region and Path(region).suffix.lower() in IMAGE_SUFFIXES:
            args += ["-loop", "1", "-t", f"{total:.3f}", "-i", str(root / region)]
        elif region:
            args += ["-stream_loop", "-1", "-t", f"{total:.3f}", "-i", str(root / region)]
        else:
            args += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", f"color=c={GENERATED_FILL}:s={gen.w}x{gen.h}:r={fps}"]
        graph.append(f"[{next_input}:v]setpts=PTS-STARTPTS,{_cover(gen.w, gen.h)},{_finish(fps)},"
                     f"trim=duration={total:.3f}[gen]")
        next_input += 1
        order = "[gen][body]" if gen.y == 0 else "[body][gen]"
        graph.append(f"{order}vstack=inputs=2[stacked]")
        video = "stacked"
    if ass_path is not None:
        # FFmpeg runs with cwd = the captions folder, so no path escaping is needed (apostrophes, colons).
        graph.append(f"[{video}]subtitles=filename={ass_path.name}[vout]")
        video = "vout"

    audio = "speech"
    if job.get("music_path"):
        music = recipe["music"]
        args += ["-stream_loop", "-1", "-i", str(root / job["music_path"])]
        graph.append(f"[{next_input}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={music['volume']},"
                     f"atrim=duration={total:.3f}{_fade_out(total)}[bed]")
        if music["duck_under_speech"]:
            graph.append("[speech]asplit=2[voice][key]")
            graph.append("[bed][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked]")
            graph.append("[voice][ducked]amix=inputs=2:duration=first:normalize=0[mix]")
        else:
            graph.append("[speech][bed]amix=inputs=2:duration=first:normalize=0[mix]")
        audio = "mix"

    args += [
        "-filter_complex", ";".join(graph), "-map", f"[{video}]", "-map", f"[{audio}]",
        "-r", str(fps), *(codec or DEFAULT_CODEC),
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-t", f"{total:.3f}", str(out_path),
    ]
    return args


def finish_job(
    storage: StorageEngine, job: dict[str, Any], output_rel: str, *, effects_applied: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Attach the rendered reel (replacing an earlier render) and move the content to review.

    effects_applied records the effects baked into this file. A plain render passes None, which is how a new edit plan
    drops effects timed for the old one (the owner's list stays saved in 'effects').
    """
    prefix = f"assets/reels/{job['brand_id']}/export/{job['content_id']}-r"
    with storage.transaction("reel_render"):
        content = storage.read("content", job["content_id"])
        assets = [path for path in content.get("asset_paths", []) if not path.startswith(prefix)] + [output_rel]
        content = update_content(storage, content["id"], {"asset_paths": assets}, changed_by="reel_studio", note="Rendered reel")
        for status in _TO_REVIEW.get(content["status"], []):
            content = transition_content(storage, content["id"], status, actor="reel_studio")
        return storage.update("reel_job", job["id"], {
            "status": "done", "output_path": output_rel, "error": None,
            "content_revision_rendered": content.get("content_revision", 1),
            "effects_applied": effects_applied, "effects_error": None, "edit_error": None, "step": None,
        })


def render_job(storage: StorageEngine, job_id: str) -> dict[str, Any]:
    job = storage.read("reel_job", job_id)
    if job["status"] not in RENDERABLE or not job.get("plan_path"):
        raise ReelError(f"Job '{job_id}' needs an accepted edit plan before rendering (status: {job['status']}).")
    content = storage.read("content", job["content_id"])
    if content.get("deleted") or content["status"] in CLOSED_CONTENT:
        raise ReelError(f"Content '{content['id']}' is {content['status']}; a new render cannot be attached.")

    recipe = storage.read("reel_type", job["reel_type_id"])["recipe"]
    plan = read_json(safe_resolve(storage.root, job["plan_path"]))
    check_plan(storage, job, plan)  # the file may have changed since it was accepted
    job_dir = safe_resolve(storage.root, job["job_dir"])
    ass_path = _write_captions(storage, job, plan, recipe, job_dir)
    final, temp = _export_paths(storage, job, content)
    codec = codec_args(storage)
    storage.update("reel_job", job_id, {"status": "rendering", "error": None})
    final_rel = final.relative_to(storage.root).as_posix()
    try:
        run_tool(build_ffmpeg_args(storage.root, job, plan, recipe, ass_path, temp, codec=codec), timeout=1800, cwd=job_dir)
        os.replace(temp, final)
        _copy_srt(job_dir, final)
        return finish_job(storage, job, final_rel)
    except BaseException as exc:  # includes Ctrl+C: clean up and mark failed, never leave 'rendering'
        temp.unlink(missing_ok=True)
        try:
            attached = final_rel in storage.read("content", job["content_id"]).get("asset_paths", [])
        except CreatorOSError:
            attached = False
        if final.exists() and not attached:
            final.unlink()
        storage.update("reel_job", job_id, {"status": "failed", "error": str(exc) or type(exc).__name__})
        if isinstance(exc, (CreatorOSError, OSError)):
            raise ReelError(str(exc)) from exc
        raise


# --- effects: caption-less base -> effects library -> captions burned on top ----------------------------------------

def _write_captions(storage, job, plan, recipe, job_dir: Path) -> Path:
    ass_path = job_dir / "captions.ass"
    lines = captions_from_plan(plan, read_transcripts(storage, job), max_words=recipe["captions"]["max_words"])
    ass_path.write_text(build_ass(lines, recipe), encoding="utf-8")
    (job_dir / "captions.srt").write_text(build_srt(lines), encoding="utf-8")
    return ass_path


def _copy_srt(job_dir: Path, final: Path) -> None:
    """Upload-ready subtitles beside the exported reel; a sidecar, not part of the approved asset."""
    final.with_suffix(".srt").write_bytes((job_dir / "captions.srt").read_bytes())


def _export_paths(storage, job, content) -> tuple[Path, Path]:
    export = reel_folders(storage, job["brand_id"])["export"]
    name = f"{content['id']}-r{content.get('content_revision', 1) + 1}"
    return export / f"{name}.mp4", export / f"{name}.tmp.mp4"


def reel_duration(plan: dict[str, Any]) -> float:
    return sum(segment["out"] - segment["in"] for segment in plan["segments"])


def ensure_base(storage: StorageEngine, job: dict[str, Any]) -> Path:
    """The reel without captions, rendered once per plan, recipe and media; reused while they are unchanged."""
    recipe = storage.read("reel_type", job["reel_type_id"])["recipe"]
    plan_bytes = safe_resolve(storage.root, job["plan_path"]).read_bytes()
    plan = json.loads(plan_bytes)
    check_plan(storage, job, plan)
    key = hashlib.sha256(plan_bytes + json.dumps(
        [recipe, job.get("music_path"), job.get("region_media_path")], sort_keys=True).encode()).hexdigest()
    job_dir = safe_resolve(storage.root, job["job_dir"])
    base, stamp = job_dir / "base.mp4", job_dir / "base.json"
    if base.is_file() and stamp.is_file() and read_json(stamp).get("key") == key:
        return base
    temp = job_dir / "base.tmp.mp4"
    try:
        run_tool(build_ffmpeg_args(storage.root, job, plan, recipe, None, temp, codec=codec_args(storage, final=False)),
                 timeout=1800, cwd=job_dir)
        os.replace(temp, base)
    finally:
        temp.unlink(missing_ok=True)
    stamp.write_text(json.dumps({"key": key}), encoding="utf-8")
    return base


def _burn_captions_args(src: Path, ass_path: Path, out: Path, codec: list[str] | None = None) -> list[str]:
    return [
        require_tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
        "-vf", f"subtitles=filename={ass_path.name}", *(codec or DEFAULT_CODEC), "-c:a", "copy", "-movflags", "+faststart", str(out),
    ]


def render_effects(storage: StorageEngine, job_id: str, *, fx=run_fx) -> dict[str, Any]:
    """Apply the job's saved effects under its captions and attach the result. A failure keeps the previous reel."""
    job = storage.read("reel_job", job_id)
    effects = job.get("effects") or []
    if not effects:  # an empty list restores the plain reel; a failure still keeps the previous one
        try:
            return render_job(storage, job_id)
        except Exception as exc:  # noqa: BLE001
            return storage.update("reel_job", job_id, {
                "status": "done", "step": None, "error": None, "effects_error": f"Effects were not removed: {exc}"})
    job_dir = safe_resolve(storage.root, job["job_dir"])
    fx_out = job_dir / "fx.mp4"
    final = temp = None
    try:
        content = storage.read("content", job["content_id"])
        if content.get("deleted") or content["status"] in CLOSED_CONTENT:
            raise ReelError(f"Content '{content['id']}' is {content['status']}; a new render cannot be attached.")
        status = effects_status(storage.root)
        if not status["available"]:
            raise ReelError(status["detail"])
        recipe = storage.read("reel_type", job["reel_type_id"])["recipe"]
        plan = read_json(safe_resolve(storage.root, job["plan_path"]))
        effects = validate_effects({item["name"]: item for item in status["items"]}, effects, reel_duration(plan))
        base = ensure_base(storage, job)
        plan_path = job_dir / "effects_plan.json"
        write_fx_plan(plan_path, effects, reel_folders(storage, job["brand_id"])["library"])
        fx(storage.root, plan_path, base, fx_out, width=recipe["width"])
        ass_path = _write_captions(storage, job, plan, recipe, job_dir)
        final, temp = _export_paths(storage, job, content)
        run_tool(_burn_captions_args(fx_out, ass_path, temp, codec_args(storage)), timeout=1800, cwd=job_dir)
        os.replace(temp, final)
        _copy_srt(job_dir, final)
        return finish_job(storage, job, final.relative_to(storage.root).as_posix(), effects_applied=effects)
    except BaseException as exc:  # includes Ctrl+C: keep the previous reel and never leave the job mid-step
        if temp is not None:
            temp.unlink(missing_ok=True)
        if final is not None and final.exists():
            rel = final.relative_to(storage.root).as_posix()
            if rel not in storage.read("content", job["content_id"]).get("asset_paths", []):
                final.unlink()
        message = f"Effects were not applied: {exc}" if str(exc) else f"Effects were not applied: {type(exc).__name__}"
        failed = storage.update("reel_job", job_id, {"status": "done", "step": None, "effects_error": message})
        if not isinstance(exc, Exception):
            raise
        return failed
    finally:
        with contextlib.suppress(OSError):  # a killed fx.py can leave its ffmpeg holding the file on Windows
            fx_out.unlink(missing_ok=True)


def _catalog(storage: StorageEngine) -> dict[str, dict[str, Any]]:
    status = effects_status(storage.root)
    if not status["available"]:
        raise ReelError(status["detail"])
    return {item["name"]: item for item in status["items"]}


def check_effects_list(storage: StorageEngine, job: dict[str, Any], effects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate an owner's effect list against the installed library and this job's reel length."""
    plan = read_json(safe_resolve(storage.root, job["plan_path"]))
    return validate_effects(_catalog(storage), effects, reel_duration(plan))


def check_frames(storage: StorageEngine, job_id: str, effects: list[dict[str, Any]], *, fx=run_fx) -> list[str]:
    """Still frames at the middle of each effect, with the captions drawn on as the final reel will have them.

    Returns file names inside the job's checks/ folder; the previous set is replaced.
    """
    job = storage.read("reel_job", job_id)
    effects = check_effects_list(storage, job, effects)
    if not effects:
        raise ReelError("Add at least one effect to preview.")
    recipe = storage.read("reel_type", job["reel_type_id"])["recipe"]
    plan = read_json(safe_resolve(storage.root, job["plan_path"]))
    job_dir = safe_resolve(storage.root, job["job_dir"])
    checks = job_dir / "checks"
    checks.mkdir(exist_ok=True)
    for old in checks.glob("*.png"):
        old.unlink()
    base = ensure_base(storage, job)
    plan_path = checks / "check_plan.json"
    write_fx_plan(plan_path, effects, reel_folders(storage, job["brand_id"])["library"])
    times = sorted({round((e["start"] + e["end"]) / 2, 2) for e in effects})
    stills = fx(storage.root, plan_path, base, checks / "raw.png", width=recipe["width"], still=times)
    ass_path = _write_captions(storage, job, plan, recipe, job_dir)
    names = []
    for index, still in enumerate(stills):
        moment = float(still.stem.rsplit("_", 1)[1]) if len(stills) > 1 else times[0]
        name = f"check_{moment:.2f}.png"
        # Play the still as a short clip so the captions filter sees the right timestamp, then keep that frame.
        run_tool([
            require_tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-loop", "1",
            "-framerate", str(recipe["fps"]), "-t", f"{moment + 0.2:.3f}", "-i", str(still),
            "-vf", f"subtitles=filename={ass_path.name},select='gte(t\\,{moment:.3f})'",
            "-frames:v", "1", "-update", "1", str(checks / name),
        ], timeout=60, cwd=job_dir)
        still.unlink(missing_ok=True)
        names.append(name)
    plan_path.unlink(missing_ok=True)
    return names
