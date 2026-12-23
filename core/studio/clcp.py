"""A .clcp file: one reel in one locked file, written next to every finished video. ClipCrop opens it again for editing,
here or on another PC.

"CLCP", a version byte (1, or 2 and 16 random bytes for a file with a password), 12 random bytes, then a zip of the
reel's files, encrypted (AES-GCM, so a changed file is noticed). Without a password the key is the one in this file: it
keeps other programs out, not somebody who takes ClipCrop itself apart.
A Studio reel is its project folder. A reel from New reel or Batch is script.json, media.json (which clip is where) and
media/.
A file is never trusted: names and paths in it are checked, and a Studio reel, which has code in it, stays away from the
AI until Rohan says who sent it is fine (locked/trust; the list is in data/, where the reel's code can't reach it)."""
import datetime
import glob
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import unicodedata
import zipfile

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .. import config, fonts, library, paths, style
from . import project, undo

MAGIC, PLAIN, PASSWORD = b"CLCP", 1, 2
KEY = bytes.fromhex("0242cb18876befd785719f94c765c74b4efb1e220d5f6361114628567ea612ee")
MAX_SIZE, MAX_FILES = 600_000_000, 2000  # of a whole reel, unpacked
TEXT = {".html", ".css", ".js", ".json", ".md", ".txt", ".svg"}
TYPES = TEXT | {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".3gp", ".mp3",
                ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".ttf", ".otf", ".ttc", ".woff", ".woff2", ".glb"}
_PART = re.compile(r'(?!\.)(?!(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$))[^\x00-\x1f<>:"|?*\\/]*[^\x00-\x1f<>:"|?*\\/. ]', re.I)
# files that give orders to a program or to the AI, instead of being part of the reel
_ORDERS = re.compile(r"(package(-lock)?|hyperframes(\.lock)?|[jt]sconfig)\.json|.*\.config\.\w+|(claude|agents|gemini)\.md", re.I)
# FFmpeg would open the files these name, whatever they are called
_PLAYLIST = re.compile(rb"(?:\xef\xbb\xbf)?\s*(#EXTM3U|ffconcat|<)")
_MPD = re.compile(rb"<MPD", re.I)
UNTRUSTED = ".untrusted"  # added to the names of notes (.md) in somebody else's reel: the AI reads studio\*\LOOK.md for any reel
DAMAGED = "This file is damaged or was changed, so it can't be opened"
TOO_BIG = f"this reel is too big for one file (over {MAX_SIZE // 1_000_000} MB)"


class Locked(ValueError):
    """The file has a password that wasn't given, or was wrong."""


def _belongs(name):
    parts = name.split("/")
    return (all(_PART.fullmatch(p) for p in parts) and os.path.splitext(name)[1].lower() in TYPES
            and not _ORDERS.fullmatch(parts[-1]))


def _script(raw):
    """The reel's script without anything that points to a file on the PC it came from."""
    data = json.loads(raw)
    item, error = library.clean_item(data)
    if error:
        raise ValueError(error)
    look = {k: v for k, v in item.get("style", {}).items() if not re.search(r"[\\/]", str(v))}
    return dict(item, style=look, id=str(data.get("id", "")))


def _is_playlist(name, data):
    if os.path.splitext(name)[1].lower() in TEXT:  # a page or a drawing starts with "<" too
        return bool(re.match(rb"\s*(#EXTM3U|ffconcat)", data) or _MPD.search(data))
    return bool(_PLAYLIST.match(data))


def _json(data):
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")


def _contents(folder):
    """(the reel's files as {name: bytes}, the names of files that can't go along)."""
    names = undo._files(folder)
    files = {}
    for name in filter(_belongs, names):
        with open(os.path.join(folder, name), "rb") as f:
            files[name] = f.read()
    files["script.json"] = _json(_script(files["script.json"]))
    return files, sorted(set(names) - set(files))


def beside(video, save_it, *what, log):
    """Save the .clcp file next to a finished video. A problem with it is only said: the video itself is done."""
    try:
        save_it(*what, video[:-4] + ".clcp", log=log)
    except Exception as e:  # noqa: BLE001
        log(f"The video is ready, but its .clcp file for editing couldn't be made: {e}")


def save(folder, path, log=print):
    """A Studio reel."""
    files, left = _contents(folder)
    _pack(files, path)
    log(f"Saved {path} (open it in ClipCrop to edit the reel)" + (f". Not in it: {', '.join(left)}" if left else ""))


def _pack(files, path):
    if sum(map(len, files.values())) > MAX_SIZE or len(files) > MAX_FILES:
        raise ValueError(TOO_BIG)
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        for name, data in files.items():  # clips and music don't get smaller, so that would only take time
            small = os.path.splitext(name)[1].lower() in TEXT | {".wav"}
            z.writestr(name, data, zipfile.ZIP_DEFLATED if small else zipfile.ZIP_STORED)
    _write(path, raw.getvalue(), config.load_secrets().get("clcp_password"))


def _key(password, salt):
    """KEY when there is no password. scrypt is slow on purpose: guessing passwords takes far too long."""
    if not password:
        return KEY
    password = unicodedata.normalize("NFC", str(password).strip()).encode("utf-8")
    return hashlib.scrypt(password, salt=KEY + salt, n=2**15, r=8, p=1, maxmem=2**26, dklen=32)


def _write(path, raw, password=""):
    salt, nonce = secrets.token_bytes(16) if password else b"", secrets.token_bytes(12)
    head = MAGIC + bytes([PASSWORD if password else PLAIN]) + salt
    with open(path + ".new", "wb") as f:
        f.write(head + nonce + AESGCM(_key(password, salt)).encrypt(nonce, raw, head))
    os.replace(path + ".new", path)


def _unlock(data, password):
    if data[4] == PLAIN:
        head, tries = data[:5], [""]
    else:  # one made here opens with the password in Settings
        head, tries = data[:21], [p for p in (password, config.load_secrets().get("clcp_password")) if p]
    for p in tries:
        try:
            return AESGCM(_key(p, head[5:])).decrypt(data[len(head):len(head) + 12], data[len(head) + 12:], head)
        except InvalidTag:
            pass
    if data[4] == PLAIN:
        raise ValueError
    raise Locked("Wrong password. Try again:" if password else "This reel has a password. Type it to open the reel:")


def _read(path, password=None):
    """The files in a .clcp file as {name: bytes}. ValueError says what is wrong with it."""
    if os.path.getsize(path) > MAX_SIZE:
        raise ValueError("This file is too big for a reel")
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != MAGIC or len(data) < 5:
        raise ValueError("This isn't a ClipCrop reel (.clcp file)")
    if data[4] not in (PLAIN, PASSWORD):
        raise ValueError("This file was made with a newer ClipCrop. Update ClipCrop to open it")
    try:
        z = zipfile.ZipFile(io.BytesIO(_unlock(data, password)))
        inside = z.infolist()
        if sum(i.file_size for i in inside) > MAX_SIZE or len(inside) > MAX_FILES:
            raise OverflowError
        names = [i.filename for i in inside]
        if not all(map(_belongs, names)) or len({n.lower() for n in names}) < len(names):
            raise ValueError
        files = {n: z.read(n) for n in names}
        if any(_is_playlist(n, d) for n, d in files.items()):
            raise ValueError
        return files
    except Locked:
        raise
    except OverflowError:
        raise ValueError("This file is too big for a reel") from None
    except (ValueError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
        raise ValueError(DAMAGED) from None


def open_file(path, password=None):
    """Put the reel in a .clcp file among the ones here. Returns the project folder of a Studio reel, or the script id of
    one from New reel or Batch. What is here already stays as it is: a changed version comes in beside it.
    Locked when it needs a (different) password, ValueError when it can't be opened."""
    files = _read(path, password)
    try:
        script = _script(files["script.json"])
        if not re.fullmatch("[0-9a-f]{10}", script["id"]):
            script["id"] = library.new_id(script)
        if "media.json" in files:
            script, media = _frames(files, script)
    except (KeyError, ValueError, TypeError, AttributeError):
        raise ValueError(DAMAGED) from None
    return _add_frames(files, script, media) if "media.json" in files else _add_project(files, script)


def _add_project(files, script):
    sid = script["id"]
    mine = project._find(sid)
    reel = lambda d: {n: x for n, x in d.items() if not n.lower().endswith(".md")}
    if mine and reel(_contents(mine)[0]) == reel(files):
        return mine
    words = lambda s: [s["hook"], s["lines"], s.get("cta", "")]
    known = {s["id"]: s for s in library.load_scripts()}
    place = os.path.join(paths.STUDIO, datetime.date.today().isoformat() + "-")
    if mine or os.path.exists(place + sid) or sid in known and words(known[sid]) != words(script):
        sid = library.new_id(script)
    folder = place + sid
    files["script.json"] = _json(dict(script, id=sid))
    os.makedirs(folder)
    try:
        _set_locked(folder, True)
        # index.html last: without it this isn't a reel yet
        for name in sorted(files, key=lambda n: (n == "index.html", n == "script.json")):
            to = os.path.join(folder, name + (UNTRUSTED if name.lower().endswith(".md") else ""))
            os.makedirs(os.path.dirname(to), exist_ok=True)
            with open(to, "wb") as f:
                f.write(files[name])
        if not project.scenes(folder):
            raise ValueError
    except Exception as e:  # noqa: BLE001 - whatever is wrong with it, nothing of it stays
        shutil.rmtree(folder, ignore_errors=True)
        trust(folder)
        raise ValueError(f"Couldn't save the reel: {e}" if isinstance(e, OSError) else DAMAGED) from e
    if sid not in known:
        library.save_one({k: v for k, v in script.items() if k != "id"}, sid)
        library.set_state(sid, status="studio")
    return folder


# ---- reels from New reel and Batch ----

_WORDS = ("hook", "lines", "cta", "keywords", "caption", "style")


def _mark(script):
    """Tells whether a script here is still the one a file was made from."""
    return hashlib.sha1(json.dumps([script.get(k) for k in _WORDS], sort_keys=True).encode("utf-8")).hexdigest()


def save_frames(script, cfg, used, path, log=print):
    """script and cfg as they were rendered. used: the files in the video, {"backgrounds": {part: path}, "music",
    "recording", "facecam"}."""
    look = {k: cfg[k] for k in style.STYLE_KEYS if k in cfg}  # his Settings too: another PC has its own
    own = script.get("style") or {}
    look.update({k: own.get(k) for k in project.reel_render.PER_PART})
    look = {k: v for k, v in look.items() if v is not None}
    look["music"] = "none"  # unless a track goes along, below
    names = {}

    def put(src, name):
        if src not in names:
            names[src] = f"media/{name}{os.path.splitext(src)[1].lower()}"
        return names[src]

    parts = 1 + len(script["lines"]) + bool(script.get("cta"))
    shown = used["backgrounds"]
    media = {"mark": _mark(script), "backgrounds": [put(shown[i], f"bg{len(names) + 1}") if i in shown else "" for i in range(parts)]}
    look["bg_starts"] = [s if shown.get(i) else 0 for i, s in enumerate(own.get("bg_starts") or [])]
    font = next((p for p in (os.path.join(paths.FONTS, f) for f in paths.files(paths.FONTS) if f.lower().endswith(fonts.EXT))
                 if fonts.family(p) == cfg.get("font")), None)
    for k, src in (("music", used["music"]), ("recording", used["recording"]), ("facecam", used["facecam"]), ("font", font)):
        if src:
            media[k] = put(paths.full(src), k)
    if sum(map(os.path.getsize, names)) > MAX_SIZE:
        raise ValueError(TOO_BIG)
    files = {"media.json": _json(media), "script.json": _json(_script(_json(dict(script, style=look))))}
    for src, name in names.items():
        if not _belongs(name):
            raise ValueError(f"a {os.path.splitext(src)[1]} file can't go in it")
        with open(src, "rb") as f:
            files[name] = f.read()
    _pack(files, path)
    log(f"Saved {path} (open it in ClipCrop to edit the reel)"
        + (". It has your whole recording in it, retakes too" if used["recording"] else ""))


def _frames(files, script):
    """(script, media) of a file made by save_frames, checked: media names only files that are in it."""
    media = json.loads(files["media.json"])
    clips = media.get("backgrounds") or []
    one = {k: media[k] for k in ("music", "recording", "facecam", "font") if k in media}
    if not isinstance(clips, list) or not all(re.fullmatch("media/[^/]+", n) and n in files and os.path.splitext(n)[1].lower() not in TEXT
                                              for n in [*one.values(), *filter(None, clips)]) \
            or not one.get("font", ".ttf").endswith(fonts.EXT):
        raise ValueError
    return script, {"mark": media.get("mark"), "clips": clips if any(clips) else [], "one": one}


def _add_frames(files, script, media):
    place = lambda sid: os.path.join(paths.DATA, "opened", sid)
    font = media["one"].pop("font", None)

    def item(sid):
        at = lambda n: n and os.path.join(place(sid), os.path.basename(n))  # whole paths: a recording's is used as it is
        look = dict(script["style"], **{k: at(n) for k, n in media["one"].items()})
        if media["clips"]:
            look["backgrounds"] = [at(n) for n in media["clips"]]
        return dict({k: script[k] for k in _WORDS if k in script}, style=look)

    sid = script["id"]
    mine = next((s for s in library.load_scripts() if s["id"] == sid), None)
    if mine and _mark(mine) in (media["mark"], _mark(item(sid))):
        return sid
    if mine or os.path.exists(place(sid)):
        sid = library.new_id(script)
    os.makedirs(place(sid))
    try:
        for name in {n for n in [*media["clips"], *media["one"].values()] if n}:
            with open(os.path.join(place(sid), os.path.basename(name)), "wb") as f:
                f.write(files[name])
        name = re.sub(r"[^\w -]", "", str(script["style"].get("font", "")))
        if font and name:
            to = os.path.join(paths.FONTS, name + os.path.splitext(font)[1])
            if not os.path.exists(to):
                with open(to, "wb") as f:
                    f.write(files[font])
        library.save_one(item(sid), sid)
    except OSError as e:
        shutil.rmtree(place(sid), ignore_errors=True)
        raise ValueError(f"Couldn't save the reel: {e}") from e
    return sid


# ---- which reels came from somebody else ----

def _list():
    return os.path.join(paths.DATA, "untrusted.json")


def _set_locked(folder, on):
    names = set(library._read(_list(), [])) - {os.path.basename(folder)}
    library._write(_list(), sorted(names | ({os.path.basename(folder)} if on else set())))


def locked(folder):
    """True while the AI and the Library are off for this reel."""
    return os.path.basename(folder) in library._read(_list(), [])


def trust(folder):
    for path in glob.glob(os.path.join(glob.escape(folder), "**", "*.md" + UNTRUSTED), recursive=True):
        os.replace(path, path[:-len(UNTRUSTED)])
    _set_locked(folder, False)
