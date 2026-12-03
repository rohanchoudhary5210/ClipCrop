"""Small helpers around ffmpeg / ffprobe."""
import json
import os
import shutil
import subprocess
import sys

from . import paths

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0  # hide console windows on Windows


def find(name):
    exe = name + (".exe" if sys.platform == "win32" else "")
    local = os.path.join(paths.FFMPEG_DIR, exe)
    if os.path.exists(local):
        return local
    found = shutil.which(name)
    if found:
        return found
    # winget installs may not be on PATH until the PC restarts
    lad = os.environ.get("LOCALAPPDATA", "")
    if lad:
        link = os.path.join(lad, "Microsoft", "WinGet", "Links", exe)
        if os.path.exists(link):
            return link
        pk = os.path.join(lad, "Microsoft", "WinGet", "Packages")
        if os.path.isdir(pk):
            for d in os.listdir(pk):
                if "ffmpeg" in d.lower():
                    for root, _, files in os.walk(os.path.join(pk, d)):
                        if exe in files:
                            return os.path.join(root, exe)
    return None


def ffmpeg_path():
    p = find("ffmpeg")
    if not p:
        raise RuntimeError("FFmpeg not found. Install it (winget install ffmpeg) or put ffmpeg.exe in the 'ffmpeg' folder.")
    return p


def run(args, cwd=None):
    cmd = [ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y"] + args
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, creationflags=_NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError("FFmpeg failed:\n" + r.stderr[-1500:])
    return r


def duration(path):
    probe = find("ffprobe")
    if not probe:
        raise RuntimeError("ffprobe not found (comes with FFmpeg).")
    r = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
                       capture_output=True, text=True, creationflags=_NO_WINDOW)
    try:
        return float(json.loads(r.stdout)["format"]["duration"])
    except Exception:
        raise RuntimeError(f"Could not read duration of {path}")


_ENCODER = None


def pick_encoder(setting):
    """'auto' tries the GPU encoder (NVENC on GTX 1650) once and falls back to CPU."""
    global _ENCODER
    if setting in ("libx264", "h264_nvenc"):
        return setting
    if _ENCODER:
        return _ENCODER
    try:
        run(["-f", "lavfi", "-i", "color=black:s=256x256:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"])
        _ENCODER = "h264_nvenc"
    except Exception:
        _ENCODER = "libx264"
    return _ENCODER


# Quality presets. Lower cq/crf = better picture, bigger file. Intermediate clips are kept
# near-lossless so the picture doesn't degrade before the final encode.
QUALITY = {
    "standard": {"nv": ("p4", "23"), "x": ("veryfast", "23"), "audio": "128k", "inter": "18", "max": "12M"},
    "high":     {"nv": ("p6", "19"), "x": ("medium", "19"), "audio": "192k", "inter": "15", "max": "18M"},
    "best":     {"nv": ("p7", "16"), "x": ("slow", "16"), "audio": "320k", "inter": "12", "max": "25M"},
}


def quality(name):
    return QUALITY.get(name, QUALITY["best"])


def video_codec_args(encoder, final=True, q="best"):
    p = quality(q)
    if encoder == "h264_nvenc":
        if not final:
            return ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", p["inter"], "-b:v", "0",
                    "-pix_fmt", "yuv420p"]
        preset, cq = p["nv"]
        args = ["-c:v", "h264_nvenc", "-preset", preset, "-tune", "hq", "-rc", "vbr", "-cq", cq, "-b:v", "0",
                "-maxrate", p["max"], "-bufsize", "50M", "-profile:v", "high"]
        if q != "standard":
            args += ["-spatial-aq", "1", "-rc-lookahead", "20", "-bf", "3"]
        return args + ["-pix_fmt", "yuv420p"]
    if not final:
        return ["-c:v", "libx264", "-preset", "veryfast", "-crf", p["inter"], "-pix_fmt", "yuv420p"]
    preset, crf = p["x"]
    return ["-c:v", "libx264", "-preset", preset, "-crf", crf, "-maxrate", p["max"], "-bufsize", "50M",
            "-profile:v", "high", "-pix_fmt", "yuv420p"]
