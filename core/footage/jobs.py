"""One video to edit from footage: data\\edits\\<id>\\ with job.json (what Rohan chose), footage.txt and pictures (what is in the
clips) and edit.json (the AI's plan)."""
import datetime
import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

from .. import paths
from . import beats, media, plan

SHAPES = {"9:16": (1080, 1920), "16:9": (1920, 1080)}


def root():
    return os.path.join(paths.DATA, "edits")


def load(folder):
    with open(os.path.join(folder, "job.json"), encoding="utf-8") as f:
        return json.load(f)


def save(folder, job):
    tmp = os.path.join(folder, "job.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=1)
    os.replace(tmp, tmp[:-4])


def every():
    """[(folder, job)], the newest first."""
    out = []
    for d in reversed(paths.files(root())):
        try:
            out.append((os.path.join(root(), d), load(os.path.join(root(), d))))
        except (OSError, ValueError):
            pass
    return out


def expand(chosen):
    """Files and folders as a list of videos and photos."""
    out = []
    for p in chosen:
        found = [os.path.join(d, f) for d, _, names in os.walk(p) for f in names] if os.path.isdir(p) else [p]
        out += [f for f in sorted(found) if f.lower().endswith(media.VIDEOS + media.PHOTOS)]
    return list(dict.fromkeys(os.path.abspath(f) for f in out))


def create(chosen, template, music, ask, shape, seconds, own_sound):
    """music: a file, "" (the AI chooses) or "none". seconds: how long it should be, None = as the template says. Returns the folder."""
    files = expand(chosen)
    if not files:
        raise ValueError("No videos or photos there.")
    now = datetime.datetime.now()
    folder = os.path.join(root(), f"{now:%Y-%m-%d-%H%M%S}-{uuid.uuid4().hex[:4]}")
    os.makedirs(folder)
    save(folder, {"made": now.strftime("%Y-%m-%d %H:%M"), "ask": ask, "template": template, "music": music, "shape": shape, "seconds": seconds,
                  "own_sound": own_sound, "files": files})
    return folder


def look(folder, log):
    """Measure every clip and write down what the AI has to know. Clips that can't be read are left out."""
    job = load(folder)
    log(f"Looking at {len(job['files'])} clip(s)…")
    found, done = [], 0

    def one(path):
        try:
            return path, media.facts(path)
        except (RuntimeError, OSError) as e:
            return path, e
    with ThreadPoolExecutor(3) as pool:  # three at a time: more only wait for the disk and the video decoder
        for path, f in pool.map(one, job["files"]):
            done += 1
            if isinstance(f, Exception):
                log(f"Left out: {f}")
                continue
            found.append((path, f))
            if done % 10 == 0:
                log(f"{done} of {len(job['files'])}")
    if not found:
        raise RuntimeError("None of these files can be read as a video or photo.")
    found.sort(key=lambda x: x[1]["when"])
    job["files"] = [p for p, _ in found]
    save(folder, job)
    cells = [(p, f"{n}" + ("" if f["photo"] else f" · {t:g}")) for n, (_, f) in enumerate(found, 1) for p, t in f["pictures"]]
    pages = media.sheets(cells, folder, "clips")
    w, h = SHAPES[job["shape"]]
    lines = [f"The finished video: {w} x {h}, {plan.FPS} pictures a second.", "",
             f"{len(found)} CLIPS, in the order they were filmed. Times are seconds from the start of a clip.",
             "slowest = the lowest speed that stays smooth. loud = its own sound in dB: under -45 is silence, over -30 is easy to hear.", ""]
    lines += [_line(n, p, f) for n, (p, f) in enumerate(found, 1)]
    lines += ["", f"PICTURES of them ({len(cells)}), marked \"clip · second\": " + ", ".join(os.path.basename(p) for p in pages), ""]
    if job["music"] == "none":
        lines.append('MUSIC: none. Give every length in "seconds".')
    elif job["music"]:
        lines.append(music(job["music"]))
    else:
        lines.append('MUSIC: you choose. Run "cli.py sounds", then "cli.py footage-music <file>" for its beats, and put the file in edit.json as "music".')
    with open(os.path.join(folder, "footage.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def _line(n, path, f):
    shape = "upright" if f["h"] > f["w"] else "wide" if f["w"] > f["h"] else "square"
    if f["photo"]:
        return f"{n}. {os.path.basename(path)}  photo, {shape} {f['w']}x{f['h']}, {f['when']}"
    sound = "no sound" if not f["sound"] or f["loud"] is None else f"loud {f['loud']} dB"
    at = {k: " ".join(f"{a:g}-{b:g}" for a, b in v) for k, v in media.spans(f).items()}
    parts = [f"{k}: {v}" for k, v in at.items() if v] + ([f"cuts inside at {' '.join(map(str, f['cuts']))}"] if f["cuts"] else [])
    return (f"{n}. {os.path.basename(path)}  {f['seconds']:.1f} s, {shape} {f['w']}x{f['h']}, {f['fps']:.0f} a second (slowest {plan.slowest(f):.2g}), "
            f"{sound}, {f['when']}\n     {'; '.join(parts)}")


def music(path):
    """The beats of a piece of music, in words."""
    b = beats.find(path)
    rows = [f"MUSIC: {os.path.basename(path)}, {b['seconds']:.0f} s, {b['bpm']:.0f} beats a minute: a beat is {60 / b['bpm']:.2f} s long.",
            "How loud it is (0-9), every 8 beats, as \"second loudness\":"]
    at = [f"{b['times'][i]:.1f} {round(9 * sum(b['loud'][i:i + 8]) / len(b['loud'][i:i + 8]))}" for i in range(0, len(b["times"]), 8)]
    rows += ["  " + "   ".join(at[i:i + 10]) for i in range(0, len(at), 10)]
    rows.append("The loudest part begins at " + ", ".join(f"{b['start'](n):.1f} for a video of {n} s" for n in (15, 30, 45, 60) if n < b["seconds"]) + "."
                if b["seconds"] > 15 else "It is short: start at 0.")
    return "\n".join(rows)


def clip(folder, n):
    """The file of clip n."""
    files = load(folder)["files"]
    if not 1 <= int(n) <= len(files):
        raise ValueError(f"there is no clip {n}, there are {len(files)}")
    return files[int(n) - 1]


def said(words):
    """What is said, one line up to each pause."""
    rows = []
    for w in words:
        if rows and w.start - rows[-1][-1].end < 0.5:
            rows[-1].append(w)
        else:
            rows.append([w])
    return "\n".join(f"{r[0].start:.1f}-{r[-1].end:.1f}  {' '.join(w.text for w in r)}" for r in rows) or "Nothing is said."
