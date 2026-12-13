"""Things ClipCrop can download when needed: FFmpeg (required), Piper offline voice engine, extra voices."""
import importlib.util
import os
import shutil
import socket
import subprocess
import sys
import zipfile

import requests

from . import ff, paths

FFMPEG_URLS = ["https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",  # main (~115 MB)
               "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"]  # backup
PIPER_URL = "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip"
# pinned: newer voice files don't work with this piper.exe
VOICES_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/e7229f7d33a1"

VOICES = {  # model name -> (display name, language, description). All checked to work with this piper.exe.
    "en_US-ryan-medium": ("Ryan", "en", "English (US) · male"),
    "en_US-amy-medium": ("Amy", "en", "English (US) · female"),
    "en_US-lessac-medium": ("Lessac", "en", "English (US) · female"),
    "en_US-kristin-medium": ("Kristin", "en", "English (US) · female"),
    "en_US-hfc_female-medium": ("HFC Female", "en", "English (US) · female"),
    "en_US-joe-medium": ("Joe", "en", "English (US) · male"),
    "en_US-john-medium": ("John", "en", "English (US) · male"),
    "en_US-bryce-medium": ("Bryce", "en", "English (US) · male"),
    "en_US-norman-medium": ("Norman", "en", "English (US) · male"),
    "en_US-hfc_male-medium": ("HFC Male", "en", "English (US) · male"),
    "en_US-kusal-medium": ("Kusal", "en", "English (US) · male"),
    "en_US-reza_ibrahim-medium": ("Reza", "en", "English (US) · male"),
    "en_US-sam-medium": ("Sam", "en", "English (US)"),
    "en_GB-alan-medium": ("Alan", "en", "English (UK) · male"),
    "en_GB-northern_english_male-medium": ("Northern", "en", "English (UK, northern) · male"),
    "en_GB-cori-medium": ("Cori", "en", "English (UK) · female"),
    "en_GB-jenny_dioco-medium": ("Jenny", "en", "English (UK) · female"),
    "en_GB-alba-medium": ("Alba", "en", "English (Scottish) · female"),
    "hi_IN-pratham-medium": ("Pratham", "hi", "Hindi · male"),
    "hi_IN-rohan-medium": ("Rohan", "hi", "Hindi · male"),
    "hi_IN-priyamvada-medium": ("Priyamvada", "hi", "Hindi · female"),
}

COMPONENTS = [
    {"id": "ffmpeg", "name": "FFmpeg - video engine", "size": "≈ 115 MB", "required": True, "group": "Required",
     "desc": "Needed to make any video. Installed by the first-time setup, or download it here."},
    {"id": "piper", "name": "Offline voice engine (Piper)", "size": "≈ 85 MB", "group": "Offline voice engine",
     "desc": "Make voiceovers without internet. Includes the voice Ryan (English, male)."},
] + [{"id": "voice:" + k, "name": v[0], "size": "≈ 63 MB", "needs": "piper",
      "group": "Hindi voices (offline)" if v[1] == "hi" else "English voices (offline)",
      "desc": v[2] + (" - used automatically for Hindi scripts" if v[1] == "hi" else "")}
     for k, v in VOICES.items() if k != "en_US-ryan-medium"] + [
    {"id": "raw", "name": "Raw footage (speech engine + model)", "size": "≈ 1.7 GB", "group": "Raw footage",
     "desc": "Lets ClipCrop find each script line in your own recording (New reel → Raw footage).",
     "unavailable": "Needs ClipCrop.bat" if getattr(sys, "frozen", False) else ""},
]


def online(host="github.com", timeout=4):
    try:
        socket.create_connection((host, 443), timeout=timeout).close()
        return True
    except OSError:
        return False


def voice_path(name):
    return os.path.join(paths.PIPER_DIR, name + ".onnx")


def installed(cid):
    if cid == "ffmpeg":
        return bool(ff.find("ffmpeg") and ff.find("ffprobe"))
    if cid == "piper":
        return os.path.exists(os.path.join(paths.PIPER_DIR, "piper.exe")) and os.path.exists(
            voice_path("en_US-ryan-medium"))
    if cid.startswith("voice:"):
        return os.path.exists(voice_path(cid[6:])) and os.path.exists(voice_path(cid[6:]) + ".json")
    if cid == "raw":
        importlib.invalidate_caches()  # see a package pip installed while ClipCrop was running
        return importlib.util.find_spec("faster_whisper") is not None
    return False


def installed_voices(lang=None):
    """[(model name, display name, description)] for every .onnx voice in the piper folder."""
    out = []
    if os.path.isdir(paths.PIPER_DIR):
        for f in sorted(os.listdir(paths.PIPER_DIR)):
            if f.endswith(".onnx") and os.path.exists(os.path.join(paths.PIPER_DIR, f + ".json")):
                name = f[:-5]
                disp, lg, desc = VOICES.get(name, (name, name[:2], name))
                if lang is None or lg == lang:
                    out.append((name, disp, desc))
    return out


def _download(url, dest, progress, label, part=(0.0, 1.0), tries=6):
    """Stream url -> dest with progress(fraction 0..1, text). A stalled download (no data for 30 s)
    is retried and resumed from where it stopped."""
    import time
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    if os.path.exists(tmp):
        os.remove(tmp)
    total, last_err = 0, None
    for attempt in range(tries):
        have = os.path.getsize(tmp) if os.path.exists(tmp) else 0
        headers = {"Range": f"bytes={have}-"} if have else {}
        try:
            with requests.get(url, stream=True, timeout=(15, 30), headers=headers) as r:
                if r.status_code == 416:  # already complete
                    break
                r.raise_for_status()
                if have and r.status_code != 206:  # server ignored the resume - start again
                    have = 0
                size = int(r.headers.get("content-length") or 0)
                total = have + size if size else total
                done = have
                with open(tmp, "ab" if have else "wb") as f:
                    for chunk in r.iter_content(1 << 18):
                        f.write(chunk)
                        done += len(chunk)
                        if total:
                            frac = part[0] + (part[1] - part[0]) * done / total
                            note = f"  (retry {attempt})" if attempt else ""
                            progress(frac, f"{label}  {done / 1e6:.0f} / {total / 1e6:.0f} MB{note}")
            if not total or os.path.getsize(tmp) >= total:
                break
        except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as e:
            last_err = e
            progress(part[0], f"{label}  - connection slow, retrying ({attempt + 1}/{tries})…")
            time.sleep(3)
    else:
        raise last_err or RuntimeError("download failed")
    os.replace(tmp, dest)


def install(cid, progress=lambda f, t: None):
    tmpdir = os.path.join(paths.CACHE, "downloads")
    os.makedirs(tmpdir, exist_ok=True)
    if cid == "ffmpeg":
        z = os.path.join(tmpdir, "ffmpeg.zip")
        for i, url in enumerate(FFMPEG_URLS):
            try:
                _download(url, z, progress, "Downloading FFmpeg" + (" (backup server)" if i else ""), (0, 0.95))
                break
            except Exception:
                if i == len(FFMPEG_URLS) - 1:
                    raise
        progress(0.96, "Unpacking FFmpeg…")
        os.makedirs(paths.FFMPEG_DIR, exist_ok=True)
        with zipfile.ZipFile(z) as zf:
            for m in zf.namelist():
                base = os.path.basename(m)
                if m.replace("\\", "/").split("/")[-2:-1] == ["bin"] and base in ("ffmpeg.exe", "ffprobe.exe"):
                    with zf.open(m) as src, open(os.path.join(paths.FFMPEG_DIR, base), "wb") as dst:
                        shutil.copyfileobj(src, dst)
        os.remove(z)
        ff._ENCODER = None
    elif cid == "piper":
        z = os.path.join(tmpdir, "piper.zip")
        if not os.path.exists(os.path.join(paths.PIPER_DIR, "piper.exe")):
            _download(PIPER_URL, z, progress, "Downloading voice engine", (0, 0.25))
            progress(0.26, "Unpacking…")
            with zipfile.ZipFile(z) as zf:
                zf.extractall(paths.BASE)  # the zip contains a piper/ folder
            os.remove(z)
        _voice("en_US-ryan-medium", progress, (0.27, 1.0))
    elif cid.startswith("voice:"):
        _voice(cid[6:], progress, (0, 1.0))
    elif cid == "raw":
        _install_raw(progress)
    else:
        raise ValueError(cid)
    progress(1.0, "Done")


def _voice(name, progress, part):
    lang = name.split("-")[0]
    url = f"{VOICES_URL}/{lang.split('_')[0]}/{lang}/{name.split('-')[1]}/{name.split('-')[2]}/{name}"
    _download(url + ".onnx.json", voice_path(name) + ".json", lambda f, t: None, "")
    _download(url + ".onnx", voice_path(name), progress, f"Downloading voice {VOICES.get(name, (name,))[0]}", part)


def _install_raw(progress):
    """pip-install the speech engine into ClipCrop's own Python, then load the model once so it downloads."""
    if getattr(sys, "frozen", False):
        raise RuntimeError("Raw footage needs the ClipCrop.bat version of ClipCrop (the .exe can't add Python packages).")
    from .raw.transcribe import DEFAULT_MODEL

    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    steps = [
        (0.02, "Installing the speech engine…",
         [sys.executable, "-m", "pip", "install", "-r", os.path.join(paths.BASE, "requirements-raw.txt")]),
        (0.4, "Downloading the speech model (≈ 1.6 GB). This can take a while…",
         [sys.executable, "-c", "from faster_whisper import WhisperModel; "
                                f"WhisperModel({DEFAULT_MODEL!r}, device='cpu', compute_type='int8')"]),
    ]
    for frac, text, cmd in steps:
        progress(frac, text)
        r = subprocess.run(cmd, capture_output=True, text=True, creationflags=no_window)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout or "failed").strip()[-600:])
