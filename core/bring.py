"""The reels, settings and downloads of an older ClipCrop folder, copied into this one: an installed ClipCrop starts empty.
The older folder stays as it is, and nothing that is here already is replaced."""
import json
import os
import shutil

from . import library, paths

FOLDERS = ("data", "studio", "output", "music", "clips", "fonts", "sounds", "inbox", "tools")
SPARE = 1e9  # bytes that stay free on the disk


def bring(old, progress=lambda fraction, text: None):
    """Returns how many scripts are new here."""
    old = os.path.normpath(old)
    if not os.path.isfile(os.path.join(old, "data", "library.json")):
        raise ValueError("That isn't a ClipCrop folder. Choose the one with the folders data, output and studio in it.")
    if os.path.exists(paths.DATA) and os.path.samefile(os.path.join(old, "data"), paths.DATA):
        raise ValueError("That is the folder this ClipCrop uses already.")
    mine, state = library.load_scripts(), library.load_state()
    todo = [os.path.join(old, f) for f in ("config.yaml", "secrets.yaml")]
    for name in FOLDERS:
        todo += [os.path.join(d, f) for d, _, names in os.walk(os.path.join(old, name)) for f in names
                 if "__pycache__" not in d and not d.startswith(os.path.join(old, "data", "footage"))]  # working files, up to a gigabyte
    merged = [os.path.join(old, "data", f) for f in ("library.json", "state.json")]
    first = not mine  # nothing was made here yet: only the settings of the first start are in the way
    todo = [(p, os.path.join(paths.HOME, os.path.relpath(p, old))) for p in todo if p not in merged and os.path.exists(p)]
    todo = [(p, to) for p, to in todo if not os.path.exists(to) or (first and to == paths.CONFIG)]
    total = sum(os.path.getsize(p) for p, _ in todo)
    free = shutil.disk_usage(paths.HOME)[2]
    if total + SPARE > free:
        raise ValueError(f"This needs {(total + SPARE) / 1e9:.1f} GB, but only {free / 1e9:.1f} GB is free on this disk.")
    done = 0
    for p, to in todo:
        os.makedirs(os.path.dirname(to), exist_ok=True)
        shutil.copy2(p, to)
        done += os.path.getsize(p)
        progress(done / max(total, 1), f"Copied {done / 1e6:.0f} of {total / 1e6:.0f} MB")
    known = {s["id"] for s in mine}
    new = [s for s in _here(old, merged[0], []) if s["id"] not in known]
    library.save_scripts(mine + new)  # last: a copy that broke off halfway can simply be started again
    library.save_state(_here(old, merged[1], {}) | state)
    return len(new)


def _here(old, path, default):
    """One of its lists. Files in the older folder are now the copies in this one."""
    text = json.dumps(library._read(path, default))
    return json.loads(text.replace(json.dumps(old + os.sep)[1:-1], json.dumps(paths.HOME + os.sep)[1:-1]))
