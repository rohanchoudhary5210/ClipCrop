"""The styles a video can be edited in: the ready ones, and Rohan's own, taken from videos he liked (data\\templates)."""
import contextlib
import json
import os
import re

from .. import paths, winopen
from . import looks

WORDS = ("about", "order", "rhythm", "moves", "cuts", "speed", "sound", "music")  # guidance for the AI, in plain words

READY = [
    {"id": "beat-montage", "name": "Beat montage", "about": "Quick shots cut on the beat. Energy from the first second.",
     "shape": "9:16", "seconds": [15, 30], "beats": [1, 1, 2, 2, 1, 1, 2, 4],
     "story": ["Hook: the single best moment, 1-2 beats", "Quick look around: 6-10 different places or things, 1-2 beats each",
               "One breath: a wide view for 4 beats", "Faster again, people and details", "Last shot: the best view, held 4 beats"],
     "order": "By energy, not by time. Two shots after each other never come from the same clip.",
     "rhythm": "1-2 beats for most shots, one of 4 beats every 6-8 shots. The biggest moment sits where the music gets loud.",
     "moves": "Mostly none, the clips' own movement carries it. punch on a strong beat, at most every fourth shot.",
     "cuts": "Nearly always cut. At most two flash or zoom in the whole video.",
     "speed": "1. Speed up dull walking or driving to 1.5-2.", "look": "vivid", "text": {"style": "bold", "note": "Only the place at the start."},
     "sound": "Off.", "music": "Clear beat, 100-140 a minute, start shortly before it gets loud."},
    {"id": "cinematic", "name": "Cinematic", "about": "Like a film trailer: wide views, slow pushes, few words.",
     "shape": "9:16", "seconds": [25, 45], "beats": [8, 4, 4, 4, 2, 2, 4, 8],
     "story": ["Open wide: where are we, 6-8 beats", "Closer: hands, feet, details, light", "The way there", "The big view, exactly when the music opens up",
               "Quiet end: someone looking into the distance, fade to black"],
     "order": "As a story: arrive, discover, the high point, rest. Go from wide to close to wide.",
     "rhythm": "Slow at first (4-8 beats), quicker in the middle (2-4), slow at the end.",
     "moves": "in or out, slow, on nearly every still shot. Never two different directions after each other.",
     "cuts": "cut and fade. black between two parts, at most twice.", "speed": "0.5-0.8 where the clip was filmed at 50 pictures a second or more.",
     "look": "teal-orange", "text": {"style": "cinema", "note": "One title over the first or second shot, nothing else."},
     "sound": "A little (0.2-0.3) for waves, wind or a market in wide shots.", "music": "Slow build with a clear high point."},
    {"id": "slow-scenic", "name": "Slow scenic", "about": "Calm. Long looks at beautiful places, with their own sound.",
     "shape": "9:16", "seconds": [25, 50], "beats": [8, 8, 6, 8, 8, 8],
     "story": ["The calmest wide view", "Water, sky, trees, light: one thing in each shot", "A sign of life: a boat, a bird, someone walking",
               "The last light of the day"],
     "order": "By light: morning to evening.", "rhythm": "4-8 seconds a shot. Better six good shots than ten.",
     "moves": "in, out, left or right, very slow, or none when the camera moves itself.", "cuts": "fade nearly everywhere.",
     "speed": "As slow as each clip allows.", "look": "film", "text": {"style": "clean", "note": "The name of the place, small, once."},
     "sound": "On, 0.4-0.7: water, birds, wind. Not where somebody talks.", "music": "Piano, ambient or lofi, quiet."},
    {"id": "pov-hook", "name": "POV hook", "about": "\"POV: you finally went\". One line on screen, then the proof.",
     "shape": "9:16", "seconds": [8, 18], "beats": [4, 2, 2, 2, 2, 4],
     "story": ["Boring or waiting moment with the line on screen, 3-4 beats", "The change exactly on the loud beat: the view",
               "4-6 proofs, each better than the last", "End on the moment that makes people send it to a friend"],
     "order": "The surprise first, then it only gets better.", "rhythm": "The first shot long enough to read the line, then 2 beats each.",
     "moves": "punch on the change, otherwise none.", "cuts": "flash or zoom on the change, then cut.", "speed": "1, dip on the best action.",
     "look": "natural", "text": {"style": "clean", "note": "The POV line stays over the first shot, 5-9 words. After that no text."},
     "sound": "0.5 in the first shot, then off.", "music": "Starts quiet and gets loud after a few seconds: that is where the view comes."},
    {"id": "travel-diary", "name": "Travel diary", "about": "Day by day, with a small stamp for every day and place.",
     "shape": "9:16", "seconds": [30, 60], "beats": [4, 2, 2, 4, 2, 2, 4],
     "story": ["Best moment of the trip, 2-3 beats", "Leaving: bag, road, window", "Each day: its stamp over a wide view, then 3-5 small moments",
               "The people", "Going home, or the last evening"],
     "order": "Strictly in the order it was filmed. The table says when.", "rhythm": "Wide views 4 beats, small moments 2.",
     "moves": "in on photos and still shots.", "cuts": "cut within a day, slide or fade to the next day.", "speed": "Roads and walking 2-4, the rest 1.",
     "look": "warm", "text": {"style": "stamp", "note": "DAY 1 · PLACE at the start of each day, low, for one or two shots. Only days and places that are known."},
     "sound": "0.3-0.5 where something nice is heard, laughter most of all.", "music": "Light, guitar or lofi, 80-110 a minute."},
    {"id": "speed-ramp", "name": "Speed ramps", "about": "Every shot rushes in and lands in slow motion on the beat.",
     "shape": "9:16", "seconds": [12, 25], "beats": [4, 4, 4, 2, 2, 4, 4],
     "story": ["Something moving straight at the camera", "One action in each shot: jump, turn, wave, drive", "Two or three quick ones",
               "The strongest slow motion last"],
     "order": "By movement: the next shot goes on in the direction of the last.", "rhythm": "4 beats a shot, so the ramp can be felt.",
     "moves": "none, the speed is the effect.", "cuts": "cut, or blur and zoom between two fast parts.",
     "speed": "ramp fast-slow or dip on every shot with action, average speed 1.5-2.5. Needs clips filmed at 50 or more for real slow motion.",
     "look": "moody", "text": {"style": "bold", "note": "None, or one word."}, "sound": "Off.", "music": "Phonk, trap or drum and bass with hard hits."},
    {"id": "top-places", "name": "Top places", "about": "\"5 places in ...\": a numbered list people save.",
     "shape": "9:16", "seconds": [25, 45], "beats": [4, 2, 2, 4, 2, 2, 4, 2, 2],
     "story": ["What this list is, over the best view", "Each place: its number and name over a wide shot, then 1-3 closer shots",
               "The best place last", "End: which one first? (as text)"],
     "order": "By place. The best one last, the second best first.", "rhythm": "The shot with the name 4 beats, the others 2.",
     "moves": "in on the shot with the name.", "cuts": "slide or slide-up to the next place, cut within it.", "speed": "1-1.5.",
     "look": "vivid", "text": {"style": "bold", "note": "1. NAME at every new place. Only names from the request or readable in the clip."},
     "sound": "Off.", "music": "Friendly and even, 100-120 a minute."},
    {"id": "talking-vlog", "name": "Talking vlog", "about": "You talk, the pictures follow. For clips where something is said.",
     "shape": "16:9", "seconds": [45, 180], "beats": [8, 4, 8, 4, 4, 8],
     "story": ["The best sentence of the whole footage first", "Hello and what this is about", "Talking, with other clips in between", "What you think of it", "Goodbye"],
     "order": "In the order it was filmed, except the first sentence.",
     "rhythm": "Lengths in seconds, from the words (cli.py footage-hear): begin just before a sentence and end after its last word. Between two sentences "
               "one or two short pictures without talking.",
     "moves": "none while somebody talks.", "cuts": "cut.", "speed": "1 while somebody talks, 1.5-3 on the way somewhere.",
     "look": "natural", "text": {"style": "clean", "note": "Names of places, low."},
     "sound": "1 while somebody talks, 0.4 in between.", "music": "Very quiet (music_volume 0.3), no singing."},
]


def _folder():
    return os.path.join(paths.DATA, "templates")


def check(t):
    """t, or ValueError with what is missing."""
    if not isinstance(t, dict):
        raise ValueError("a template is one object")
    for k in ("name",) + WORDS:
        if not isinstance(t.get(k), str) or not t[k].strip():
            raise ValueError(f"{k} is missing: write it as text")
    if not isinstance(t.get("story"), list) or not t["story"] or not all(isinstance(s, str) for s in t["story"]):
        raise ValueError("story is missing: a list with one line for each part of the video")
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0
    if not isinstance(t.get("beats"), list) or not t["beats"] or not all(number(b) for b in t["beats"]):
        raise ValueError("beats is missing: the lengths of a typical row of shots, such as [2, 2, 4]")
    if not isinstance(t.get("seconds"), list) or len(t["seconds"]) != 2 or not all(number(s) for s in t["seconds"]):
        raise ValueError("seconds is missing: the shortest and longest video, such as [15, 30]")
    if t.get("shape") not in ("9:16", "16:9"):
        raise ValueError('shape must be "9:16" or "16:9"')
    looks.numbers(t.get("look"))
    if not isinstance(t.get("text"), dict) or t["text"].get("style") not in looks.TEXTS or not isinstance(t["text"].get("note"), str):
        raise ValueError(f'text is missing: {{"style": one of {", ".join(looks.TEXTS)}, "note": what is written and when}}')
    return t


def ready():
    return [dict(t) for t in READY]


def mine():
    out = []
    for f in paths.files(_folder()):
        if f.endswith(".json"):
            try:
                with open(os.path.join(_folder(), f), encoding="utf-8") as h:
                    out.append(dict(check(json.load(h)), id=f[:-5], mine=True))
            except (OSError, ValueError):
                pass  # half written or changed by hand: the others still show
    return out


def every():
    """His own first."""
    return mine() + ready()


def get(id_):
    return next(t for t in every() if t["id"] == id_)


def picture(t):
    """A picture of the video a style was taken from, or None."""
    p = os.path.join(_folder(), t["id"] + ".jpg")
    return p if t.get("mine") and os.path.exists(p) else None


def save(t, id_=None):
    """Keep a studied style, or (id_) what he changed in one of his own. Returns it with its id."""
    t = {k: v for k, v in check(t).items() if k not in ("id", "mine")}
    base = re.sub(r"[^a-z0-9]+", "-", t["name"].lower()).strip("-")[:40] or "style"
    taken = {x["id"] for x in every()} | {f.rsplit(".", 1)[0] for f in paths.files(_folder())}
    id_ = id_ or next(i for i in [base] + [f"{base}-{n}" for n in range(2, 1000)] if i not in taken)
    os.makedirs(_folder(), exist_ok=True)
    file = os.path.join(_folder(), id_ + ".json")
    with open(file + ".tmp", "w", encoding="utf-8") as f:
        json.dump(t, f, ensure_ascii=False, indent=1)
    os.replace(file + ".tmp", file)  # a full disk doesn't cost him the old one
    return dict(t, id=id_, mine=True)


def delete(id_):
    """One of his own goes to the Recycle Bin. KeyError for a ready one."""
    if id_ not in {t["id"] for t in mine()}:
        raise KeyError(id_)
    winopen.recycle(os.path.join(_folder(), id_ + ".json"))
    with contextlib.suppress(OSError):  # no picture, or it is being shown: without its template it shows nowhere
        winopen.recycle(os.path.join(_folder(), id_ + ".jpg"))
