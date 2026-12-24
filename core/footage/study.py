"""Study a style: take a video apart, so the AI can describe how it is made and keep that as a template."""
import datetime
import json
import os
import shutil
import uuid

import numpy as np

from .. import ff, paths
from . import beats, media, plan, templates

LONGEST = 180  # seconds; the rest of a longer video isn't looked at
W, H = 54, 96


def measure(video):
    f = media.probe(video)
    if f["photo"]:
        raise RuntimeError("Choose a video, not a photo.")
    rate = min(f["fps"], 30.0) or 30.0
    tone = media.TONE + "," if f["hdr"] else ""
    diff, light, sat, warm, black, white, before = [], [], [], [], [], [], None
    for p in media.raw(["-t", str(LONGEST), "-i", video, "-vf", f"{tone}fps={rate},scale={W}:{H}:flags=area,format=rgb24", "-f", "rawvideo", "-"], (H, W, 3)):
        p = p.astype(np.float32) / 255
        diff.append(0.0 if before is None else float(np.abs(p - before).mean()))
        before, grey = p, p.mean(2)
        light.append(grey.mean()), sat.append((p.max(2) - p.min(2)).mean()), warm.append((p[..., 0] - p[..., 2]).mean())
        black.append(np.percentile(grey, 3)), white.append(np.percentile(grey, 97))
    if not diff:
        raise RuntimeError(f"{os.path.basename(video)} can't be read as a video")
    length = len(diff) / rate
    edges = [0.0] + media.cuts(diff, rate, 0.08) + [length]
    shots = [{"at": round(a, 2), "seconds": round(b - a, 2), "movement": round(100 * float(np.mean(diff[int(a * rate) + 2:max(int(b * rate) - 1, int(a * rate) + 3)] or [0])), 1)}
             for a, b in zip(edges, edges[1:]) if b - a > 0.05]
    mean = lambda v: round(float(np.mean(v)), 2)
    got = {"w": f["w"], "h": f["h"], "seconds": round(length, 1), "all": f["seconds"], "shots": shots, "light": mean(light), "colour": mean(sat), "warmth": mean(warm),
           "black": mean(black), "white": mean(white), "bpm": None, "on_beat": None, "beats": []}
    if f["sound"]:
        try:
            b = beats.find(video)
        except RuntimeError:  # only talking, or silence
            return got
        times, beat = np.array(b["times"]), 60 / b["bpm"]
        off = [np.min(np.abs(times - t)) for t in edges[1:-1]]
        got.update(bpm=b["bpm"], on_beat=round(float(np.mean(np.array(off) < 0.09)), 2) if off else None,
                   beats=[max(round(s["seconds"] / beat * 2) / 2, 0.5) for s in shots])
        got["beats"] = [int(x) if x == int(x) else x for x in got["beats"]]
    return got


def look(video, log):
    """Take the video apart. Returns a folder with study.txt and pictures of every shot; the AI writes template.json into it."""
    log("Looking for the cuts, the rhythm and the colours…")
    got = measure(video)
    folder = os.path.join(paths.DATA, "studies", f"{datetime.datetime.now():%Y-%m-%d-%H%M%S}-{uuid.uuid4().hex[:4]}")
    os.makedirs(folder)
    shots = got["shots"]
    each = 1 if len(shots) > 36 else 2 if len(shots) > 8 else 4
    shown = shots if len(shots) <= 72 else shots[:36] + shots[-36:]
    with media.scratch() as tmp:
        times = [(shots.index(s) + 1, s["at"] + s["seconds"] * (i + 0.5) / each) for s in shown for i in range(each)]
        cells, size = [], 384
        pick = "+".join(f"(gte(t,{t:.3f})*lt(prev_t,{t:.3f}))" for _, t in times)
        ff.run(["-t", str(LONGEST), "-i", video, "-vf", f"select='{pick}',{media.fit(size)}" + ("," + media.TONE if media.probe(video)["hdr"] else ""),
                "-fps_mode", "passthrough", "-q:v", "3", os.path.join(tmp, "p%04d.jpg")])
        for (n, t), p in zip(times, sorted(os.listdir(tmp))):
            cells.append((os.path.join(tmp, p), f"shot {n} · {t:.1f}"))
        pages = media.sheets(cells, folder, "shots", cols=4, rows=3, size=size)
        shutil.copyfile(cells[min(len(cells) // 3, len(cells) - 1)][0], os.path.join(folder, "poster.jpg"))
    lens = sorted(s["seconds"] for s in shots)
    lines = [f"VIDEO: {got['w']}x{got['h']}, {got['all']:.1f} s" + (f" (only the first {LONGEST} s were looked at)" if got["all"] > LONGEST + 1 else ""),
             f"CUTS: {len(shots)} shots. The middle one is {lens[len(lens) // 2]:.1f} s long, the shortest {lens[0]:.1f}, the longest {lens[-1]:.1f}.",
             "Only hard cuts are found: a fade shows as one long shot that changes in the pictures."]
    if got["bpm"]:
        lines.append(f"MUSIC: {got['bpm']:.0f} beats a minute. " + (f"{got['on_beat']:.0%} of the cuts are on a beat (about "
                     f"{min(0.18 * got['bpm'] / 60, 1):.0%} would be by chance)." if got["on_beat"] is not None else ""))
        lines.append(f"LENGTHS IN BEATS, in order: {' '.join(map(str, got['beats']))}")
    else:
        lines.append("MUSIC: no beat was found.")
    lines += ["", "COLOUR, 0 to 1. It depends on what is filmed, so go by the pictures first. Eight unedited clips had: light 0.4-0.5, colour 0.05-0.2,",
              "warmth -0.2-0.2, black 0.05-0.2, white 0.7-1.0.",
              f"light {got['light']}, colour {got['colour']}, warmth {got['warmth']} (under 0 is blue), black {got['black']} (high = faded), white {got['white']}", "",
              "SHOTS: number, starts at, length, movement (0 = still, over 4 = a lot)"]
    lines += [f"{n}. {s['at']:.1f}  {s['seconds']:.1f} s  {s['movement']}" for n, s in enumerate(shots, 1)]
    lines += ["", f"PICTURES, marked \"shot · second\": {', '.join(os.path.basename(p) for p in pages)}"]
    with open(os.path.join(folder, "study.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return folder


def keep(folder):
    """The AI's template.json, checked and put with the other templates. Returns it."""
    try:
        with open(os.path.join(folder, "template.json"), encoding="utf-8-sig") as f:
            saved = templates.save(json.load(f))
    except OSError:
        raise plan.Wrong(f"there is no template.json in {folder} yet")
    except ValueError as e:  # also JSON that can't be read
        raise plan.Wrong(f"template.json: {e}")
    shutil.copyfile(os.path.join(folder, "poster.jpg"), os.path.join(templates._folder(), saved["id"] + ".jpg"))
    return saved
