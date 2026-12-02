"""Video encoder choice: the GPU (NVENC) when it works, otherwise the CPU, at an owner-chosen quality."""

from __future__ import annotations

import functools

from creatoros.reels import ReelError
from creatoros.reels.tools import require_tool, run_tool

ENCODERS = ("auto", "libx264", "h264_nvenc")
# Lower crf/cq = better picture, bigger file. "max" caps bitrate spikes for upload.
QUALITY = {
    "standard": {"x264": ("veryfast", "23"), "nvenc": ("p4", "23"), "max": "12M"},
    "high": {"x264": ("medium", "19"), "nvenc": ("p6", "19"), "max": "18M"},
    "best": {"x264": ("slow", "16"), "nvenc": ("p7", "16"), "max": "25M"},
}
INTERMEDIATE_QUALITY = "12"  # near-lossless, for files that get encoded again (the effects base)


@functools.cache
def _nvenc_works() -> bool:
    try:
        run_tool([require_tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                  "color=black:s=256x256:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"], timeout=30)
        return True
    except ReelError:
        return False


def pick_encoder(setting: str) -> str:
    """'auto' tries NVENC once per process and falls back to libx264."""
    if setting != "auto":
        return setting
    return "h264_nvenc" if _nvenc_works() else "libx264"


def video_args(encoder: str, quality: str, *, final: bool = True) -> list[str]:
    preset = QUALITY[quality]
    if encoder == "h264_nvenc":
        speed, cq = preset["nvenc"] if final else ("p4", INTERMEDIATE_QUALITY)
        args = ["-c:v", "h264_nvenc", "-preset", speed, "-rc", "vbr", "-cq", cq, "-b:v", "0"]
    else:
        speed, crf = preset["x264"] if final else ("veryfast", INTERMEDIATE_QUALITY)
        args = ["-c:v", "libx264", "-preset", speed, "-crf", crf]
    if final:
        args += ["-maxrate", preset["max"], "-bufsize", "50M", "-profile:v", "high"]
    return args + ["-pix_fmt", "yuv420p"]
