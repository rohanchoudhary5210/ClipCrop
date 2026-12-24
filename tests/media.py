"""Generate small synthetic clips for raw-footage tests with FFmpeg's lavfi sources (nothing is downloaded)."""

from __future__ import annotations

from pathlib import Path

import subprocess

from core import ff


def run_tool(args):
    subprocess.run(args, check=True, capture_output=True)


def require_tool(name):
    return ff.find(name)

# Alternate dark and light so every colour change is a strong luma change for scene detection.
_COLORS = ["navy", "white", "black", "yellow", "darkred", "lightgrey"]


def make_clip(
    path: Path, *, seconds: float, size: tuple[int, int] = (1280, 720),
    tone_segments: list[tuple[float, float]] | None = None, cuts_at: list[float] | None = None,
) -> Path:
    """Write an MP4 whose colour changes at each `cuts_at` time and whose audio is a tone inside `tone_segments`.

    `tone_segments=None` produces a clip with no audio stream.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    w, h = size
    bounds = [0.0, *sorted(cuts_at or []), seconds]
    args = [require_tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y"]
    for index, (start, end) in enumerate(zip(bounds, bounds[1:])):
        args += ["-f", "lavfi", "-i", f"color=c={_COLORS[index % len(_COLORS)]}:s={w}x{h}:r=30:d={end - start:.3f}"]
    pieces = len(bounds) - 1
    graph = "".join(f"[{i}:v]" for i in range(pieces)) + f"concat=n={pieces}:v=1:a=0[v]"
    if tone_segments is not None:
        gate = "+".join(f"between(t,{a},{b})" for a, b in tone_segments) or "0"
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={seconds}"]
        graph += f";[{pieces}:a]volume='{gate}':eval=frame[a]"
    args += ["-filter_complex", graph, "-map", "[v]"]
    if tone_segments is not None:
        args += ["-map", "[a]", "-c:a", "aac"]
    args += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-t", f"{seconds}", str(path)]
    run_tool(args)
    return path


def make_image(path: Path, *, size: tuple[int, int] = (800, 800), color: str = "white") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    run_tool([require_tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
              "-i", f"color=c={color}:s={size[0]}x{size[1]}", "-frames:v", "1", str(path)])
    return path
