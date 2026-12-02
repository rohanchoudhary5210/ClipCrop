"""Workspace media folders and FFmpeg-based measurements of clips."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import NamedTuple

from creatoros.errors import PathSecurityError
from creatoros.reels import ReelError
from creatoros.reels.tools import require_tool, run_tool
from creatoros.storage import StorageEngine, is_portable_path_component, safe_resolve

FOLDERS = ("raw", "style", "music", "library", "export", "jobs")
MAX_FRAMES = 12


class MediaInfo(NamedTuple):
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool


def reel_folders(storage: StorageEngine, brand_id: str) -> dict[str, Path]:
    if not is_portable_path_component(brand_id):
        raise PathSecurityError(f"Brand ID '{brand_id}' cannot be used as a folder name.")
    folders = {}
    for name in FOLDERS:
        relative = Path("assets") / "reels" / brand_id / name
        path = safe_resolve(storage.root, relative)
        if path != storage.root / relative:
            raise PathSecurityError(f"Aliased reel folder is not permitted: {relative}")
        path.mkdir(parents=True, exist_ok=True)
        folders[name] = path
    return folders


def _ffmpeg_measure(path: Path, filters: list[str]) -> str:
    args = [require_tool("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), *filters, "-f", "null", "-"]
    return run_tool(args).stderr


def probe(path: Path) -> MediaInfo:
    result = run_tool([
        require_tool("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path),
    ])
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ReelError(f"Could not read media information for '{path.name}'.") from exc
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic") != 1), None)
    if video is None:
        raise ReelError(f"'{path.name}' has no video stream.")
    num, _, den = (video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 0.0
    duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
    if duration <= 0:
        raise ReelError(f"'{path.name}' has no measurable duration.")
    return MediaInfo(
        duration=duration, width=int(video["width"]), height=int(video["height"]), fps=fps,
        has_audio=any(s.get("codec_type") == "audio" for s in streams),
    )


def detect_silences(path: Path, *, noise_db: float = -35.0, min_silence: float = 0.35) -> list[tuple[float, float]]:
    info = probe(path)
    if not info.has_audio:
        return [(0.0, info.duration)]
    log = _ffmpeg_measure(path, ["-vn", "-af", f"silencedetect=noise={noise_db}dB:d={min_silence}"])
    silences: list[tuple[float, float]] = []
    start: float | None = None
    for kind, value in re.findall(r"silence_(start|end): (-?[\d.]+)", log):
        if kind == "start":
            start = max(0.0, float(value))
        elif start is not None:
            silences.append((start, min(float(value), info.duration)))
            start = None
    if start is not None:
        silences.append((start, info.duration))
    return silences


def detect_cuts(path: Path, *, threshold: float = 0.3) -> list[float]:
    log = _ffmpeg_measure(path, ["-an", "-vf", f"select='gt(scene,{threshold})',showinfo"])
    return [float(t) for t in re.findall(r"pts_time:([\d.]+)", log)]


def extract_frames(path: Path, times: list[float], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    for moment in times[:MAX_FRAMES]:
        target = out_dir / f"frame_{int(round(moment * 1000))}.jpg"
        run_tool([
            require_tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{moment:.3f}", "-i", str(path),
            "-frames:v", "1", "-q:v", "3", str(target),
        ])
        frames.append(target)
    return frames
