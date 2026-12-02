"""Render a planned reel job with FFmpeg and attach the result to its content item."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from creatoros.errors import CreatorOSError
from creatoros.lifecycle import transition_content, update_content
from creatoros.reels import ReelError
from creatoros.reels.captions import build_ass, captions_from_plan
from creatoros.reels.jobs import check_plan, read_transcripts
from creatoros.reels.media import reel_folders
from creatoros.reels.recipe import regions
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


def build_ffmpeg_args(
    root: Path, job: dict[str, Any], plan: dict[str, Any], recipe: dict[str, Any], ass_path: Path | None, out_path: Path,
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
    graph.append("".join(f"[v{i}][a{i}]" for i in range(count)) + f"concat=n={count}:v=1:a=1[body][speech]")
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
                     f"atrim=duration={total:.3f}[bed]")
        if music["duck_under_speech"]:
            graph.append("[speech]asplit=2[voice][key]")
            graph.append("[bed][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked]")
            graph.append("[voice][ducked]amix=inputs=2:duration=first:normalize=0[mix]")
        else:
            graph.append("[speech][bed]amix=inputs=2:duration=first:normalize=0[mix]")
        audio = "mix"

    args += [
        "-filter_complex", ";".join(graph), "-map", f"[{video}]", "-map", f"[{audio}]",
        "-r", str(fps), "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-t", f"{total:.3f}", str(out_path),
    ]
    return args


def finish_job(storage: StorageEngine, job: dict[str, Any], output_rel: str) -> dict[str, Any]:
    """Attach the rendered reel (replacing an earlier render) and move the content to review."""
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
    ass_path = job_dir / "captions.ass"
    lines = captions_from_plan(plan, read_transcripts(storage, job), max_words=recipe["captions"]["max_words"])
    ass_path.write_text(build_ass(lines, recipe), encoding="utf-8")

    export = reel_folders(storage, job["brand_id"])["export"]
    name = f"{content['id']}-r{content.get('content_revision', 1) + 1}"
    final, temp = export / f"{name}.mp4", export / f"{name}.tmp.mp4"
    storage.update("reel_job", job_id, {"status": "rendering", "error": None})
    final_rel = final.relative_to(storage.root).as_posix()
    try:
        run_tool(build_ffmpeg_args(storage.root, job, plan, recipe, ass_path, temp), timeout=1800, cwd=job_dir)
        os.replace(temp, final)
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
