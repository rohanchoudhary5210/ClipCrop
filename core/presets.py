"""Saved styles ("presets"): a named look - voice, music, captions, background - you can apply in one click.
Stored in data/styles.json. Per-part settings (clips, pauses...) are never part of a saved style."""
import json
import os

from . import paths

FILE = os.path.join(paths.DATA, "styles.json")
PER_PART = ("backgrounds", "bg_starts", "zooms", "pauses", "rates", "zoom_amts", "cap_ys", "cap_hide", "fits",
            "voices", "pitches", "say")
RAW = ("mode", "recording", "layout", "facecam", "facecam_offset", "raw_takes", "raw_heard", "raw_tidy", "face")  # belong to one recording, not a look


def load():
    try:
        with open(FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(data):
    tmp = FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, FILE)


def look_only(style):
    return {k: v for k, v in (style or {}).items() if k not in PER_PART and k not in RAW}


def save(name, style):
    data = load()
    data[name] = look_only(style)
    _write(data)


def delete(name):
    data = load()
    if data.pop(name, None) is not None:
        _write(data)


def names():
    return sorted(load(), key=str.lower)
