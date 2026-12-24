"""The AI's plan for a video (edit.json), checked and turned into exact frames. docs\\studio\\FOOTAGE.md explains it to the AI."""
import math

import numpy as np

from . import looks

FPS = 30
MOVES = ("none", "in", "out", "left", "right", "up", "down", "punch")
CUTS = {"cut": None, "fade": ("fade", 12), "black": ("fadeblack", 16), "flash": ("fadewhite", 8), "slide": ("smoothleft", 9),
        "slide-up": ("smoothup", 9), "blur": ("hblur", 10), "zoom": ("zoomin", 10), "circle": ("circleopen", 14)}  # FFmpeg's name, frames
RAMPS = ("fast-slow", "slow-fast", "dip")  # dip: slow in the middle
FITS = ("fill", "blur")
SHOT = {"clip", "from", "beats", "seconds", "speed", "ramp", "move", "cut", "fit", "focus", "steady", "sound", "text", "hold", "place",
        "text_style", "why"}


class Wrong(ValueError):
    """What is wrong with the plan, one line for each thing, for the AI to put right."""


def slowest(clip):
    """Slower than this the same picture would be shown twice."""
    return min(1.0, max(0.2, 24 / clip["fps"])) if clip["fps"] else 0.2


def source_time(shot, t):
    """How far into the clip's part the shot is after t seconds."""
    length = shot["frames"] / FPS
    u, a = min(t / length, 1), shot["swing"]
    wave = {"fast-slow": math.sin(math.pi * u) / math.pi, "slow-fast": -math.sin(math.pi * u) / math.pi,
            "dip": math.sin(2 * math.pi * u) / (2 * math.pi)}.get(shot["ramp"], 0)
    return length * shot["speed"] * (u + a * wave)


def _number(shot, key, low, high, default):
    v = shot.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high:
        raise ValueError(f"{key} must be a number from {low:g} to {high:g}")
    return v


def _choice(shot, key, allowed, default):
    v = shot.get(key) or default
    if v not in allowed:
        raise ValueError(f"{key} must be one of: {', '.join(a for a in allowed if a)}")
    return v


def _shot(raw, clips):
    """Everything about a shot except its length."""
    if not isinstance(raw, dict):
        raise ValueError("this isn't an object")
    if set(raw) - SHOT:
        raise ValueError(f"unknown: {', '.join(sorted(set(raw) - SHOT))}")
    clip = next((c for c in clips if c["n"] == raw.get("clip")), None)
    if clip is None:
        raise ValueError(f"there is no clip {raw.get('clip')}")
    speed, ramp = _number(raw, "speed", 0.2, 8, 1), _choice(raw, "ramp", RAMPS + (None,), None)
    low = slowest(clip)
    if speed < low - 0.001 and not clip["photo"]:
        raise ValueError(f"clip {clip['n']} was filmed at {clip['fps']:.0f} pictures a second: {low:.2g} is the slowest that stays smooth")
    return {"clip": clip, "from": _number(raw, "from", 0, 1e6, 0), "speed": speed, "ramp": ramp,
            "swing": min(0.7, 1 - low / speed) if ramp else 0, "move": _choice(raw, "move", MOVES, "none"),
            "cut": _choice(raw, "cut", CUTS, "cut"), "fit": _choice(raw, "fit", FITS, "fill"), "focus": _number(raw, "focus", 0, 1, 0.5),
            "steady": bool(raw.get("steady")), "sound": _number(raw, "sound", 0, 1, 0)}


def shots(plan, clips, beats):
    """beats: the times of the music's beats, or None without music. Raises Wrong. Returns the video in frames:
    {"music_start", "frames", "shots", "texts", "notes"}; notes are worth a look but not wrong."""
    listed = plan.get("shots") if isinstance(plan, dict) else None
    if not isinstance(listed, list) or not listed:
        raise Wrong('the plan needs "shots": a list with at least one shot')
    wrong, notes, out, texts = [], [], [], []
    first = 0
    if beats is not None:
        try:
            first = int(np.argmin(np.abs(np.asarray(beats) - _number(plan, "music_start", 0, 1e6, 0))))
        except ValueError as e:
            wrong.append(str(e))
    at = lambda beat: float(np.interp(beat, range(len(beats)), beats)) - beats[first]
    now, done = 0.0, 0  # seconds, frames
    for i, raw in enumerate(listed, 1):
        try:
            shot = _shot(raw, clips)
            if "beats" in raw:
                if beats is None:
                    raise ValueError('there is no music, so give "seconds" and not "beats"')
                beat = float(np.interp(now + beats[first], beats, range(len(beats)))) + _number(raw, "beats", 0.5, 64, 1)
                beat = round(beat * 2) / 2  # after a shot in seconds: back on the grid
                if beat > len(beats) - 1:
                    raise ValueError(f"the music ends before this shot does ({beats[-1]:.0f} s). Start the music earlier or use fewer beats")
                now = at(beat)
            elif "seconds" in raw:
                now += _number(raw, "seconds", 0.1, 600, 1)
                if beats is not None and now + beats[first] > beats[-1]:
                    raise ValueError(f"the music ends before this shot does ({beats[-1]:.0f} s)")
            else:
                raise ValueError('give its length: "beats" or "seconds"')
            shot["frames"] = max(round(now * FPS) - done, 2)
            shot["start"], done = done, done + max(round(now * FPS) - done, 2)
            shot["need"] = shot["frames"] / FPS * shot["speed"]
            clip = shot["clip"]
            if not clip["photo"] and shot["from"] + shot["need"] > clip["seconds"] + 0.1:
                raise ValueError(f"clip {clip['n']} is {clip['seconds']:.1f} s long, but this shot needs it from {shot['from']:.1f} "
                                 f"to {shot['from'] + shot['need']:.1f} s")
            for j, old in enumerate(out, 1):
                both = min(old["from"] + old["need"], shot["from"] + shot["need"]) - max(old["from"], shot["from"])
                if old["clip"] is clip and not clip["photo"] and both > 0.3:
                    notes.append(f"shot {i} shows the same moment of clip {clip['n']} as shot {j}")
            if str(raw.get("text") or "").strip():
                texts.append({"text": str(raw["text"]).strip()[:200], "shot": i, "start": shot["start"], "hold": int(_number(raw, "hold", 1, 99, 1)),
                              "style": _choice(raw, "text_style", tuple(looks.TEXTS) + (None,), None), "place": _choice(raw, "place", looks.PLACES, "middle")})
            out.append(shot)
        except ValueError as e:
            wrong.append(f"shot {i}: {e}")
    if wrong:
        raise Wrong("\n".join(wrong))
    for t in texts:
        last = out[min(t["shot"] - 1 + t.pop("hold"), len(out)) - 1]
        t["end"] = last["start"] + last["frames"]
    for a, b in zip(texts, texts[1:]):
        a["end"] = min(a["end"], b["start"])
    return {"music_start": beats[first] if beats is not None else 0, "frames": done, "shots": out, "texts": texts, "notes": notes}
