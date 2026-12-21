"""Folder locations. Works both as .py and as a built .exe (files live next to the exe).

Layout of the ClipCrop folder:
  config.yaml, secrets.yaml      settings and keys
  data\\                          your script list + reel status
  tools\\ffmpeg  tools\\piper      downloaded engines
  docs\\                          guides and example scripts
  output\\ music\\ clips\\ fonts\\    your folders - each can be moved anywhere (Settings -> Folders)
Temporary files (work, thumbnails, stock-clip cache) live in %LOCALAPPDATA%\\ClipCrop, not here.
"""
import os
import shutil
import sys

if getattr(sys, "frozen", False):
    BASE = os.path.dirname(sys.executable)
else:
    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# bundled read-only files (logo etc.): inside the exe they are unpacked to a temp folder
RES = getattr(sys, "_MEIPASS", BASE)
ASSETS = os.path.join(RES, "assets")

CONFIG = os.path.join(BASE, "config.yaml")
SECRETS = os.path.join(BASE, "secrets.yaml")
DATA = os.path.join(BASE, "data")
LIBRARY = os.path.join(DATA, "library.json")
STATE = os.path.join(DATA, "state.json")
DOCS = os.path.join(BASE, "docs")
TOOLS = os.path.join(BASE, "tools")
STUDIO = os.path.join(BASE, "studio")  # one HyperFrames project per Studio reel
FFMPEG_DIR = os.path.join(TOOLS, "ffmpeg")
PIPER_DIR = os.path.join(TOOLS, "piper")

_local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
APPDATA = os.path.join(_local, "ClipCrop")
WORK = os.path.join(APPDATA, "work")
CACHE = os.path.join(APPDATA, "cache")
PEXELS_CLIPS = os.path.join(CACHE, "pexels")

# user folders: defaults inside the ClipCrop folder, changeable in Settings -> Folders
DEFAULT_FOLDERS = {"output": os.path.join(BASE, "output"), "music": os.path.join(BASE, "music"),
                   "clips": os.path.join(BASE, "clips"), "fonts": os.path.join(BASE, "fonts")}
OUTPUT, MUSIC, MY_CLIPS, FONTS = (DEFAULT_FOLDERS[k] for k in ("output", "music", "clips", "fonts"))


def folder(key, folders=None):
    """The folder to use for output / music / clips / fonts."""
    val = ((folders or {}).get(key) or "").strip()
    if not val:
        return DEFAULT_FOLDERS[key]
    val = os.path.expandvars(os.path.expanduser(val))
    return val if os.path.isabs(val) else os.path.join(BASE, val)


def apply(folders):
    """Switch the user folders to the ones in config['folders'] (empty = default)."""
    global OUTPUT, MUSIC, MY_CLIPS, FONTS
    OUTPUT, MUSIC, MY_CLIPS, FONTS = (folder(k, folders) for k in ("output", "music", "clips", "fonts"))
    for d in (OUTPUT, MUSIC, MY_CLIPS, FONTS):
        try:
            os.makedirs(d, exist_ok=True)
        except OSError:
            pass  # e.g. a USB drive that isn't plugged in


def _migrate():
    """Move files from the old layout (scripts/library.json, state.json, piper/, ffmpeg/, work/, cache/)."""
    moves = [(os.path.join(BASE, "scripts", "library.json"), LIBRARY), (os.path.join(BASE, "state.json"), STATE),
             (os.path.join(BASE, "piper"), PIPER_DIR), (os.path.join(BASE, "ffmpeg"), FFMPEG_DIR)]
    for old, new in moves:
        if os.path.exists(old) and not os.path.exists(new):
            try:
                os.makedirs(os.path.dirname(new), exist_ok=True)
                shutil.move(old, new)
            except OSError:
                pass
    for old in ("work", "cache", os.path.join("clips", "pexels")):  # temp folders now live in APPDATA
        p = os.path.join(BASE, old)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)


_migrate()
for _d in (DATA, WORK, CACHE, PEXELS_CLIPS):
    os.makedirs(_d, exist_ok=True)
apply({})
