"""Rohan's own recording as a Studio reel's voice, and his face when it is a video. The face is plain video clips in
index.html, so the editor moves, resizes and hides them like any other clip."""
import os
import statistics
import subprocess
import tempfile

ENV = "CLIPCROP_RECORDING"  # set for the agent's commands: studio-prepare uses this file as the voice
KEEP_PAUSES = "CLIPCROP_KEEP_PAUSES"  # set too when his umms and pauses must stay
PLACES = {"full": "face-big", "half": "face-half", "corner": "face-card"}


def look_at(video):
    """Where his face is in the video: (x, y, shape), its middle as parts of the width and height, and width / height.
    None when no face is found (or not on Windows)."""
    from .. import ff
    found = {}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            ff.run(["-i", video, "-vf", f"fps={8 / max(ff.duration(video), 1):.4f},scale=-2:640", os.path.join(tmp, "%d.png")])
            out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                  os.path.join(os.path.dirname(os.path.abspath(__file__)), "faces.ps1"), tmp],
                                 capture_output=True, text=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        for line in out.splitlines():
            n, x, y, w, h, width, height = map(int, line.split())
            if w > found.get(n, (0,))[0]:  # the biggest face of each picture
                found[n] = w, (x + w / 2) / width, (y + h / 2) / height, width / height
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        return None  # the usual places are used
    return tuple(statistics.median(f[i] for f in found.values()) for i in (1, 2, 3)) if len(found) >= 3 else None


def _aim(spot, w, h, usual):
    """The object-position that brings the middle of his face to the middle of a w x h box."""
    if not spot:
        return usual
    x, y, shape = spot
    tall = max(w / shape, h)  # the video's height when it covers the box
    part = lambda at, size, box: 50 if size - box < 1 else min(max((at * size - box / 2) / (size - box) * 100, 0), 100)
    return f"{part(x, tall * shape, w):.0f}% {part(y, tall, h):.0f}%"


def look(spot=None):
    """The CSS of the three places, with his face in the middle of each."""
    return f"""
      .face-big {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; object-fit: cover;
        object-position: {_aim(spot, 1080, 1920, "50% 50%")}; }}
      .face-half {{ position: absolute; left: 0; top: 960px; width: 1080px; height: 960px; object-fit: cover;
        object-position: {_aim(spot, 1080, 960, "50% 20%")}; }}
      .face-card {{ position: absolute; left: 120px; top: 1268px; width: 340px; height: 340px; object-fit: cover;
        object-position: {_aim(spot, 340, 340, "50% 25%")}; border-radius: 36px; }}"""


def _has_picture(path):
    from ..raw.transcribe import has_audio
    return has_audio(path, "v")


def ask_for(request, path):
    """The request with what he says in the recording. Hearing it takes a minute or two the first time."""
    from ..raw.cache import words_for
    said = " ".join(w.text for w in words_for(path))
    text = (f"{request}\nRohan recorded himself for this, so make exactly one reel, in his words. ClipCrop heard:\n\"{said}\"\n"
            "Write the script JSON from that: hook, lines (one sentence or thought each) and cta, in the order he says them. "
            "Keep his words: only correct what was misheard, and leave out false starts and earlier tries of a line he "
            "repeats (the last one is used) and umms. In style, add \"raw_heard\": one text per part (hook, each line, cta), copied letter "
            "by letter from what ClipCrop heard, mistakes included: that is how it finds the part. ClipCrop puts his voice in by itself: no voice, mode or recording in style, and "
            "don't run cli.py timings.")
    if _has_picture(path):
        text += ("\nHe is in the picture too. In style, add \"face\": the place of his face in each part (hook, each line, cta), one of:\n"
                 "- \"full\": his face fills the screen behind your scene. Keep that scene's background transparent, with only a "
                 "few big words or small graphics, clear of his face, at the top. Captions are lower here, at y 1420-1530. For the first and the last part, and when he says something "
                 "personal or surprising.\n"
                 "- \"half\": his face is the lower half (y 960-1920) and your scene shows above it, in y 0-960. When he explains "
                 "something you show.\n"
                 "- \"corner\": he is in a card at x 120-460, y 1268-1608, and your scene has the rest. Keep everything important "
                 "out of there. When your graphic needs the room.\n"
                 "Change the place from scene to scene, so the reel stays lively. ClipCrop puts these clips in: don't change them.")
    return text


def check(item, path):
    """ValueError when a part of the script can't be found in the recording: it would be missing from the reel."""
    from ..raw.cache import words_for
    from ..raw.match import match_script
    parts = [item["hook"], *item["lines"], *([item["cta"]] if item.get("cta") else [])]
    said = (item.get("style") or {}).get("raw_heard") or parts
    if len(said) != len(parts):
        raise ValueError(f"raw_heard has {len(said)} texts, but the script has {len(parts)} parts (hook, lines, cta)")
    face = (item.get("style") or {}).get("face")
    if face is not None and not (isinstance(face, list) and len(face) == len(parts) and all(isinstance(x, str) and x in PLACES for x in face)):
        raise ValueError(f"face in style must be a list with full, half or corner for each of the {len(parts)} parts (hook, lines, cta)")
    words = words_for(path)
    lost = [p for p, takes in zip(parts, match_script(said, words)) if not takes]
    if lost:
        raise ValueError("Not found in the recording: " + " | ".join(lost) + "\nCopy these parts' raw_heard exactly from what "
                         "was heard: " + " ".join(w.text for w in words))


def with_recording(item, path):
    """The script, spoken by the recording. Its id also comes from the file, so saying the same words again in a new
    recording makes a new reel."""
    from .. import library
    look = dict(item.get("style") or {}, mode="raw", recording=path, layout="me" if _has_picture(path) else "voice")
    keep = "|keep pauses" if os.environ.get(KEEP_PAUSES) else ""
    if keep:
        look["raw_tidy"] = False
    sid = library.make_id(dict(item, hook=f"{item['hook']}|{path}|{os.stat(path).st_mtime_ns}{keep}"))
    return dict(item, style=look), sid


def places(script, parts):
    """Where his face is in each scene: as the script says, or big at both ends and changing between."""
    said = (script.get("style") or {}).get("face")
    if said:
        return [said[p["part"]] for p in parts]
    return ["full" if n in (0, len(parts) - 1) else ("corner", "half")[n % 2] for n in range(len(parts))]


def clips(parts, where):
    """(behind the scenes, in front of them): his face as video clips, one for each stretch of scenes in the same place."""
    behind, front, runs = "", "", []
    for p, place in zip(parts, where):
        if runs and runs[-1][0] == place:
            runs[-1][2] = p["end"]
        else:
            runs.append([place, p["start"], p["end"]])
    for n, (place, start, end) in enumerate(runs, 1):
        big = place == "full"
        clip = (f'      <video id="face-{n}" class="clip {PLACES[place]}" src="face.mp4" data-start="{start:g}" '
                f'data-duration="{end - start:.6g}" data-media-start="{start:g}" data-track-index="{0 if big else 8}" muted playsinline></video>\n')
        behind, front = (behind + clip, front) if big else (behind, front + clip)
    return behind, front
