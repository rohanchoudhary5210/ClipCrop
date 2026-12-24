"""Folder locations. Works both as .py and as a built .exe (files live next to the exe).

Layout of the ClipCrop folder (an installed ClipCrop keeps all of this except docs\\ in C:\\Users\\<name>\\ClipCrop, see HOME):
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

# The user's own files. The installer leaves a file called "installed" next to the program: Windows doesn't let a program
# write there, and an update replaces that folder.
INSTALLED = os.path.exists(os.path.join(BASE, "installed"))
HOME = os.path.join(os.path.expanduser("~"), "ClipCrop") if INSTALLED else BASE

# bundled read-only files (logo etc.): inside the exe they are unpacked to a temp folder
RES = getattr(sys, "_MEIPASS", BASE)
ASSETS = os.path.join(RES, "assets")

CONFIG = os.path.join(HOME, "config.yaml")
SECRETS = os.path.join(HOME, "secrets.yaml")
DATA = os.path.join(HOME, "data")
LIBRARY = os.path.join(DATA, "library.json")
STATE = os.path.join(DATA, "state.json")
DOCS = os.path.join(BASE, "docs")
TOOLS = os.path.join(HOME, "tools")
STUDIO = os.path.join(HOME, "studio")  # one HyperFrames project per Studio reel
SOUNDS = os.path.join(HOME, "sounds")  # sound effects for Studio reels
FFMPEG_DIR = os.path.join(TOOLS, "ffmpeg")
PIPER_DIR = os.path.join(TOOLS, "piper")

_local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
APPDATA = os.path.join(_local, "ClipCrop")
WORK = os.path.join(APPDATA, "work")
CACHE = os.path.join(APPDATA, "cache")
PEXELS_CLIPS = os.path.join(CACHE, "pexels")

# user folders: defaults inside the ClipCrop folder, changeable in Settings -> Folders
DEFAULT_FOLDERS = {"output": os.path.join(HOME, "output"), "music": os.path.join(HOME, "music"),
                   "clips": os.path.join(HOME, "clips"), "fonts": os.path.join(HOME, "fonts")}
OUTPUT, MUSIC, MY_CLIPS, FONTS = (DEFAULT_FOLDERS[k] for k in ("output", "music", "clips", "fonts"))


def rel(p):
    """Store paths inside HOME as relative (so the folder can be moved), others as absolute."""
    try:
        r = os.path.relpath(p, HOME)
        return p if r.startswith("..") else r.replace("\\", "/")
    except ValueError:  # another drive
        return p


def full(p):
    return p if not p or os.path.isabs(p) else os.path.join(HOME, p)


def folder(key, folders=None):
    """The folder to use for output / music / clips / fonts."""
    val = ((folders or {}).get(key) or "").strip()
    if not val:
        return DEFAULT_FOLDERS[key]
    val = os.path.expandvars(os.path.expanduser(val))
    return full(val)


def apply(folders):
    """Switch the user folders to the ones in config['folders'] (empty = default)."""
    global OUTPUT, MUSIC, MY_CLIPS, FONTS
    OUTPUT, MUSIC, MY_CLIPS, FONTS = (folder(k, folders) for k in ("output", "music", "clips", "fonts"))
    for d in (OUTPUT, MUSIC, MY_CLIPS, FONTS):
        try:
            os.makedirs(d, exist_ok=True)
        except OSError:
            pass  # e.g. a USB drive that isn't plugged in


def files(d):
    """The names in a user folder; none when it isn't there, e.g. on a drive that isn't plugged in."""
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


def for_the_ai():
    """The AI works in HOME. An installed ClipCrop puts its instructions and cli.py there too."""
    if HOME == BASE:
        return
    python = sys.executable.replace("pythonw.exe", "python.exe")
    python = f'"{python}"' if " " in python else python
    guides = [os.path.join(d, f) for d, _, names in os.walk(os.path.join(DOCS, "studio")) for f in names if not f.endswith(".pyc")]
    for src in [os.path.join(BASE, f) for f in ("AGENTS.md", "CLAUDE.md", "GEMINI.md")] + guides:
        dest = os.path.join(HOME, os.path.relpath(src, BASE))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if not src.endswith(".md"):
            shutil.copyfile(src, dest)
            continue
        with open(src, encoding="utf-8") as f:
            text = f.read().replace(".venv\\Scripts\\python", python)
        with open(dest, "w", encoding="utf-8") as f:
            f.write(text)
    with open(os.path.join(HOME, "cli.py"), "w", encoding="utf-8") as f:
        f.write(f"import runpy, sys\nsys.path.insert(0, {BASE!r})\nrunpy.run_path({os.path.join(BASE, 'cli.py')!r}, run_name='__main__')\n")


def _migrate():
    """Move files from the old layout (scripts/library.json, state.json, piper/, ffmpeg/, work/, cache/)."""
    moves = [(os.path.join(HOME, "scripts", "library.json"), LIBRARY), (os.path.join(HOME, "state.json"), STATE),
             (os.path.join(HOME, "piper"), PIPER_DIR), (os.path.join(HOME, "ffmpeg"), FFMPEG_DIR)]
    for old, new in moves:
        if os.path.exists(old) and not os.path.exists(new):
            try:
                os.makedirs(os.path.dirname(new), exist_ok=True)
                shutil.move(old, new)
            except OSError:
                pass
    for old in ("work", "cache", os.path.join("clips", "pexels")):  # temp folders now live in APPDATA
        p = os.path.join(HOME, old)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)


_migrate()
for _d in (DATA, WORK, CACHE, PEXELS_CLIPS):
    os.makedirs(_d, exist_ok=True)
apply({})
