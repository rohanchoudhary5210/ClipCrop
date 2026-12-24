"""The music and sound effects an AI can use in a Studio reel: Rohan's own folders first, then the installed libraries."""
import json
import os

from .. import paths, render


def without(request):
    """The request for a reel with only the voice."""
    return f"{request}\nNo music and no sound effects in this one: only the voice."


def _own(folder):
    files = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    return [(os.path.join(folder, f), "Rohan's own") for f in files if f.lower().endswith(render.AUDIO_EXT)]


def _ghost(kind):
    """ghost-editor keeps a manifest that says what each sound is for; not every file in it is downloaded."""
    folder = os.path.join(paths.TOOLS, "ghosteditor", "library", kind)
    try:
        items = json.load(open(os.path.join(folder, "manifest.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for d in items.values():
        path = os.path.join(folder, d.get("file", ""))
        if os.path.isfile(path):
            words = ", ".join(d.get("mood") or [d.get("role", "")] + (d.get("tags") or []))
            out.append((path, words + (f" ({d['duration']:.{0 if kind == 'music' else 1}f} s)" if d.get("duration") else "")))
    return sorted(out, key=lambda x: x[1])


def music():
    """[(file, what it is like)]"""
    return _own(paths.MUSIC) + _ghost("music") + [(p, "beat, " + os.path.basename(p)[:-4].replace("-", " "))
                                                  for p, _ in _own(os.path.join(paths.TOOLS, "shotcraft", "assets", "audio", "bgm"))]


def listing():
    shot = os.path.join(paths.TOOLS, "shotcraft")
    groups = {"MUSIC (put one in the script's style: \"music\")": music(),
              "SOUND EFFECTS (copy into the project's assets)": _own(paths.SOUNDS) + _ghost("sfx")
              + [(p, os.path.basename(p)[:-4].replace("-", " "))
                 for p, _ in _own(os.path.join(shot, "template", "public", "audio"))]}
    lines = []
    for title, items in groups.items():
        lines += [title] + [f"  {os.path.relpath(p, paths.HOME)}  -  {about}" for p, about in items] + ([] if items else ["  none"])
    return "\n".join(lines)
