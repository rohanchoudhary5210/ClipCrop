"""Things ClipCrop can download when needed: FFmpeg (required), Piper offline voice engine, extra voices,
the raw-footage speech engine, and coded-animation tools (Manim, HyperFrames, Remotion)."""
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
    {"id": "manim", "name": "Manim (3Blue1Brown)", "size": "≈ 100 MB", "group": "Coded animations",
     "desc": "Maths, graphs and diagram animations written in Python. An AI writes the code (see AGENTS.md).",
     "unavailable": "Needs ClipCrop.bat" if getattr(sys, "frozen", False) else ""},
    {"id": "hyperframes", "name": "HyperFrames (HeyGen)", "size": "≈ 150 MB", "group": "Coded animations",
     "desc": "Text and UI motion written as HTML, rendered to video.",
     "unavailable": "" if shutil.which("npm") else "Needs Node.js"},
    {"id": "remotion", "name": "Remotion", "size": "≈ 300 MB", "group": "Coded animations",
     "desc": "Video designs written in React. Free for individuals and teams of up to 3 (see remotion.dev/license).",
     "unavailable": "" if shutil.which("npm") else "Needs Node.js"},
    {"id": "rapier", "name": "3D physics for Remotion (react-three-rapier)", "size": "≈ 60 MB", "needs": "remotion",
     "group": "Coded animations", "desc": "Falling, bouncing, colliding 3D objects inside Remotion videos.",
     "unavailable": "" if shutil.which("npm") else "Needs Node.js"},
    {"id": "librosa", "name": "librosa - music beats", "size": "≈ 60 MB", "group": "Coded animations",
     "desc": "Finds the beats in a music track, so animations can hit them.",
     "unavailable": "Needs ClipCrop.bat" if getattr(sys, "frozen", False) else ""},
    {"id": "opuscar", "name": "Lemo-Opuscar - 99 film styles", "size": "≈ 150 MB", "group": "Animation styles (for AI)",
     "desc": "Style recipes an AI follows to make films in code."},
    {"id": "pixelfx", "name": "pixelfx - 244 pixel art effects", "size": "≈ 15 MB", "group": "Animation styles (for AI)",
     "desc": "Small pixel-art effect programs, plus a skill to make new ones."},
    {"id": "shotcraft", "name": "video-shotcraft - shot recipes", "size": "≈ 55 MB", "group": "Animation styles (for AI)",
     "desc": "124 cinematic shot recipes for Remotion, with beat sync and sound design."},
    {"id": "ghosteditor", "name": "ghost-editor - editing skill, music and sounds", "size": "≈ 140 MB",
     "group": "Animation styles (for AI)", "desc": "Editing recipes, styles and templates an AI follows to edit videos."},
    {"id": "motionskills", "name": "motion-skills - 56 motion graphics skills", "size": "≈ 3 MB",
     "group": "Animation styles (for AI)", "desc": "Kinetic text, data-viz, explainers, Reels, WebGL and Manim skills."},
    {"id": "threejsskills", "name": "threejs-skills - 3D scene skills", "size": "< 1 MB",
     "group": "Animation styles (for AI)", "desc": "Skills for making 3D scenes with three.js."},
    {"id": "cinetic", "name": "cinetic - cinematic launch films", "size": "≈ 6 MB",
     "group": "Animation styles (for AI)", "desc": "Cinematic launch films and motion design made from code."},
    {"id": "motionmaxxing", "name": "motionmaxxing - motion design polish", "size": "≈ 26 MB",
     "group": "Animation styles (for AI)", "desc": "Taste rules that make AI-made videos look designer-made."},
]
# npm tools: id -> (folder in tools/, packages). rapier adds 3D packages to the Remotion folder.
NODE_PACKAGES = {"hyperframes": ("hyperframes", ["hyperframes@0.10.59"]),  # the version editor/ was made from
                 "remotion": ("remotion", ["remotion", "@remotion/cli", "@remotion/renderer", "@remotion/bundler",
                                           "react", "react-dom"]),
                 "rapier": ("remotion", ["@react-three/rapier", "@react-three/fiber", "three", "@remotion/three"])}
# id -> (pip packages, module to import). manimgl still imports pkg_resources (gone from setuptools 81) and
# its pydub needs audioop (gone from Python 3.13).
PIP_PACKAGES = {"manim": (["manimgl", "setuptools<81", "audioop-lts; python_version>='3.13'"], "manimlib"), "librosa": (["librosa"], "librosa")}
REPOS = {  # id -> (GitHub repo, branch), unpacked to tools/<id>
    "opuscar": ("lemomo-ai/lemo-opuscar", "main"), "pixelfx": ("patch-gg/pixelfx", "main"),
    "shotcraft": ("Vincentwei1021/video-shotcraft", "main"), "ghosteditor": ("kurbaitaev/ghost-editor", "main"),
    "motionskills": ("iart-ai/motion-skills", "master"), "threejsskills": ("CloudAI-X/threejs-skills", "main"),
    "cinetic": ("Leonxlnx/cinetic", "main"), "motionmaxxing": ("Tejashmakwana/motionmaxxing", "main")}


def node_tool(cid):
    """The command a Node tool installs, e.g. tools/remotion/node_modules/.bin/remotion.cmd."""
    exe = cid + (".cmd" if os.name == "nt" else "")
    return os.path.join(paths.TOOLS, cid, "node_modules", ".bin", exe)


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
    if cid in PIP_PACKAGES:
        importlib.invalidate_caches()
        return importlib.util.find_spec(PIP_PACKAGES[cid][1]) is not None
    if cid == "rapier":
        return os.path.isdir(os.path.join(paths.TOOLS, "remotion", "node_modules", "@react-three", "rapier"))
    if cid in NODE_PACKAGES:
        return os.path.exists(node_tool(cid))
    if cid in REPOS:
        return os.path.exists(os.path.join(paths.TOOLS, cid, "README.md"))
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
                zf.extractall(paths.TOOLS)  # the zip contains a piper/ folder
            os.remove(z)
        _voice("en_US-ryan-medium", progress, (0.27, 1.0))
    elif cid.startswith("voice:"):
        _voice(cid[6:], progress, (0, 1.0))
    elif cid == "raw":
        _install_raw(progress)
    elif cid in PIP_PACKAGES:
        if getattr(sys, "frozen", False):
            raise RuntimeError("This needs the ClipCrop.bat version of ClipCrop (the .exe can't add Python packages).")
        _run([(0.05, f"Installing {cid}…", [sys.executable, "-m", "pip", "install"] + PIP_PACKAGES[cid][0])], progress)
    elif cid in REPOS:
        z = os.path.join(tmpdir, cid + ".zip")
        _download("https://codeload.github.com/{}/zip/refs/heads/{}".format(*REPOS[cid]), z, progress,
                  f"Downloading {cid}", (0, 0.9))
        progress(0.92, "Unpacking…")
        dest = os.path.join(paths.TOOLS, cid)
        shutil.rmtree(dest, ignore_errors=True)
        with zipfile.ZipFile(z) as zf:
            for m in zf.infolist():
                m.filename = m.filename.partition("/")[2]  # drop the "<repo>-main/" folder
                if m.filename and not m.is_dir():
                    zf.extract(m, dest)  # it leaves out any ".."
        os.remove(z)
        if cid == "ghosteditor" and not getattr(sys, "frozen", False):  # its music and sounds aren't in the zip
            get = [sys.executable, os.path.join("scripts", "library_restore.py"), "--licensed-only"]
            for frac, what in ((0.93, "music"), (0.97, "sfx")):
                try:
                    _run([(frac, f"Downloading {what}…", get + [f"--{what}-only"], dest)], progress)
                except (RuntimeError, OSError):
                    pass  # the rest of the library works without them
    elif cid in NODE_PACKAGES:
        npm = shutil.which("npm")
        if not npm:
            raise RuntimeError("This needs Node.js. Install it from nodejs.org, restart ClipCrop, then try again.")
        folder, pkgs = NODE_PACKAGES[cid]
        steps = [(0.05, "Installing " + cid + "…", [npm, "install", "--prefix", os.path.join(paths.TOOLS, folder)] + pkgs)]
        if cid == "remotion":  # remotion renders with its own headless Chrome
            steps.append((0.6, "Downloading Remotion's browser…", [node_tool(cid), "browser", "ensure"],
                          os.path.join(paths.TOOLS, folder)))
        _run(steps, progress)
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

    steps = [
        (0.02, "Installing the speech engine…",
         [sys.executable, "-m", "pip", "install", "-r", os.path.join(paths.BASE, "requirements-raw.txt")]),
        (0.4, "Downloading the speech model (≈ 1.6 GB). This can take a while…",
         [sys.executable, "-c", "from faster_whisper import WhisperModel; "
                                f"WhisperModel({DEFAULT_MODEL!r}, device='cpu', compute_type='int8')"]),
    ]
    _run(steps, progress)


def _run(steps, progress):
    """Run [(progress fraction, text, command[, folder to run in])] in order; a failing command raises with its
    last output."""
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for frac, text, cmd, *cwd in steps:
        progress(frac, text)
        r = subprocess.run(cmd, capture_output=True, text=True, creationflags=no_window, cwd=cwd[0] if cwd else None)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout or "failed").strip()[-600:])
