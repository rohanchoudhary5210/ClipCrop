"""A Studio project: one HyperFrames folder per script, one scene file per script part.
studio/<date>-<id>/  index.html, voice.wav, timings.json, script.json, compositions/sceneNN.html"""
import contextlib
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import threading

from .. import ai_agent, captions, downloads, ff, library, paths, style
from .. import render as reel_render
from . import captions as captions_layer
from . import recording

WAIT = 20  # seconds a change waits for a running render before giving up
_busy = threading.RLock()  # a render and a scene length change must not touch the voice at the same time
changing = threading.Lock()  # held while ClipCrop changes a project's files, so a copy of them is never half old, half new


class Stopped(Exception):
    """Rohan stopped the render."""


class Job:
    """One render, so that Stop can end it. progress(percent) is called as it goes on."""

    def __init__(self, progress=lambda pct: None):
        self.progress = progress
        self.stopped, self.proc = False, None

    def started(self, proc):
        self.proc = proc
        if self.stopped:  # while it was starting
            ai_agent.stop(proc)

    def stop(self):
        self.stopped = True
        ai_agent.stop(self.proc)

    def check(self):
        if self.stopped:
            raise Stopped()


@contextlib.contextmanager
def not_rendering():
    """Hold off renders while the project's files change; ValueError if one is already running."""
    if not _busy.acquire(timeout=WAIT):
        raise ValueError("A render is running. Try again in a moment")
    try:
        with changing:
            yield
    finally:
        _busy.release()


def _scene_id(n):
    return f"scene{n:02d}"


def _num(x):
    return f"{x:g}"


def write_index(folder, parts, music="", face=None, spot=None):
    """Write index.html: the scenes back to back, the voice under them, and music (an <audio> line) if given.
    face: the place of his face in each scene, for a reel with face.mp4. spot: where it is in that video (look_at)."""
    behind, front = recording.clips(parts, face) if face else ("", "")
    total = parts[-1]["end"] if parts else 0
    layers = "\n".join(
        f'      <div id="{_scene_id(p["part"] + 1)}-layer" class="comp-layer" data-composition-id="{_scene_id(p["part"] + 1)}" '
        f'data-composition-src="compositions/{_scene_id(p["part"] + 1)}.html" data-start="{_num(p["start"])}" '
        f'data-duration="{_num(p["duration"])}" data-track-index="1"></div>' for p in parts)
    html = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <script src="gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #000; }}
      #root {{ width: 100%; height: 100%; position: relative; }}
      .comp-layer {{ position: absolute; inset: 0; isolation: isolate; }}{recording.look(spot) if face else ''}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{_num(total)}" data-width="1080" data-height="1920">
{behind}{layers}
{front}      <audio id="voice" class="clip" src="voice.wav" data-start="0" data-duration="{_num(total)}" data-track-index="2"></audio>
{music}    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true }});
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
"""
    shutil.copyfile(os.path.join(os.path.dirname(__file__), "gsap.min.js"), os.path.join(folder, "gsap.min.js"))
    with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)


def _empty_scene(n, part, see_through=False):
    sid = _scene_id(n)
    text = part["text"].replace("&", "&amp;").replace("<", "&lt;")
    return f"""<template id="{sid}-template">
  <div data-composition-id="{sid}" data-width="1080" data-height="1920" data-duration="{_num(part["duration"])}">
    <div class="box"><p class="line">{text}</p></div>
    <style>
      [data-composition-id="{sid}"] .box {{ width: 100%; height: 100%; display: flex; align-items: center;
        justify-content: center; padding: 80px;{'' if see_through else ' background: #111;'} font-family: sans-serif; }}
      [data-composition-id="{sid}"] .line {{ color: #fff; font-size: 72px; font-weight: 700; text-align: center; }}
    </style>
    <script>
      (function () {{
        const tl = gsap.timeline({{ paused: true }});
        tl.from('[data-composition-id="{sid}"] .line', {{ opacity: 0, y: 40, duration: 0.4 }}, 0);
        window.__timelines = window.__timelines || {{}};
        window.__timelines["{sid}"] = tl;
      }})();
    </script>
  </div>
</template>
"""


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _find(sid):
    """The folder already made for this script id, if any. One without index.html failed halfway: it is made again."""
    if os.path.isdir(paths.STUDIO):
        for name in sorted(os.listdir(paths.STUDIO)):
            if name.endswith("-" + sid) and os.path.exists(os.path.join(paths.STUDIO, name, "index.html")):
                return os.path.join(paths.STUDIO, name)
    return None


def _hf(args, folder, timeout=None, job=None):
    cmd = [downloads.node_tool("hyperframes")] + args
    kw = dict(cwd=folder, env=hf_env(), text=True, encoding="utf-8", errors="replace",
              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if job is None:
        return subprocess.run(cmd, capture_output=True, timeout=timeout, **kw)
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
    job.started(proc)
    said, last = [], None
    for line in proc.stdout:
        m = re.match(r'@hf-progress .*"pct":(\d+)', line)
        if m and m[1] != last:
            last = m[1]
            job.progress(int(last))
        elif not m and not re.search("[\u2588\u2591]", line):  # nor the progress bar drawn for people
            said.append(line)
    return subprocess.CompletedProcess(cmd, proc.wait(), "".join(said), "")


def _add_music(folder, script, cfg, total, log):
    """Copy the reel's own music in. Returns its <audio> line for index.html ("" if the script names no music)."""
    choice = str((script.get("style") or {}).get("music") or "").strip()
    if not choice or choice.lower() == "none":
        return ""
    cfg = style.effective(script, cfg)
    track = reel_render._pick_music(cfg, log)
    if not track:
        return ""
    # every track equally loud, so one volume fits all; looped, with room for scenes Rohan lengthens
    name = "music.mp3"
    ff.run(["-stream_loop", "-1", "-i", track, "-t", f"{total + 30:.2f}", "-vn", "-af", "loudnorm=I=-11:TP=-1",
            "-ar", "44100", "-b:a", "192k", os.path.join(folder, name)])
    length = min(total, ff.duration(os.path.join(folder, name)))
    return (f'      <audio id="music" class="clip" src="{name}" data-start="0" data-duration="{_num(length)}" '
            f'data-volume="{_num(float(cfg.get("music_volume", 0.12)))}" data-fade-out="1" data-track-index="3"></audio>\n')


def _find_beats(folder, log):
    """Beat times for the agent to cut on (beats/*.json). A reel without them is still fine."""
    try:
        r = _hf(["beats", "."], folder, timeout=180)
        if r.returncode != 0:
            log("No beats found in the music: " + ((r.stdout or "") + (r.stderr or "")).strip()[-300:])
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"No beats found in the music: {e}")


def prepare(item, cfg, log=print):
    """Import the script (status 'studio'), make its voice + timings and an empty HyperFrames project.
    Returns the project folder. The same script again returns its existing folder."""
    his = os.environ.get(recording.ENV)
    if his:
        recording.check(item, his)
    item, sid = recording.with_recording(item, his) if his else (item, library.make_id(item))
    folder = _find(sid)
    if folder:
        from . import clcp  # it needs this module
        if clcp.locked(folder):
            raise ValueError("This reel is here already, from a file Rohan hasn't said he trusts. Only he can do that, in ClipCrop")
        log(f"Already prepared: {folder}")
        return folder
    if his:
        library.save_one(item, sid)  # under this recording's id
    else:
        library.import_items([item])
    library.set_state(sid, status="studio")
    script = dict(item, id=sid, style=dict(item.get("style") or {}, tight=True))  # see _remake_voice
    folder = os.path.join(paths.STUDIO, f"{datetime.date.today().isoformat()}-{sid}")
    os.makedirs(os.path.join(folder, "compositions"), exist_ok=True)
    face_file = os.path.join(folder, "face.mp4")
    parts = reel_render.line_timings(script, cfg, {}, log=log, voice_out=os.path.join(folder, "voice.wav"),
                                     **({"face_out": face_file} if his else {}))
    face = recording.places(script, parts) if os.path.exists(face_file) else None
    _write_json(os.path.join(folder, "timings.json"), parts)
    _write_json(os.path.join(folder, "script.json"), script)
    for at, p in enumerate(parts):
        n = p["part"] + 1
        with open(os.path.join(folder, "compositions", _scene_id(n) + ".html"), "w", encoding="utf-8") as f:
            f.write(_empty_scene(n, p, see_through=bool(face) and face[at] == "full"))
    music = _add_music(folder, script, cfg, parts[-1]["end"], log)
    write_index(folder, parts, music, face, recording.look_at(face_file) if face else None)
    if music:
        _find_beats(folder, log)
    if os.environ.get(captions_layer.ENV):
        captions_layer.put(folder, cfg)
    return folder


_LAYER = re.compile(r'data-composition-src="(compositions/scene(\d\d)\.html)"[^>]*?data-start="([\d.]+)"'
                    r'[^>]*?data-duration="([\d.]+)"')


def scenes(folder):
    """The scene boxes for the strip, from index.html (times) and timings.json (the spoken line)."""
    html = open(os.path.join(folder, "index.html"), encoding="utf-8").read()
    parts = json.load(open(os.path.join(folder, "timings.json"), encoding="utf-8"))
    text = {p["part"] + 1: p["text"] for p in parts}
    return [{"n": int(n), "file": f, "start": float(s), "duration": float(d), "text": text.get(int(n), "")}
            for f, n, s, d in _LAYER.findall(html)]


def _set_attr(html, where, **attrs):
    """Change data-* attributes of the first tag that contains `where`; the rest of the file stays as it is."""
    def change(m):
        tag = m.group(0)
        for k, v in attrs.items():
            tag = re.sub(rf'(\bdata-{k}=")[^"]*(")', rf"\g<1>{_num(v)}\g<2>", tag, count=1)
        return tag
    return re.sub(rf"<[^<>]*{re.escape(where)}[^<>]*>", change, html, count=1)


def _edit_file(path, change):
    html = open(path, encoding="utf-8", newline="").read()
    new = change(html)
    if new != html:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(new)


def extend_scene(folder, n, seconds, cfg, log=print):
    """Lengthen (or shorten back) scene n with a silent pause after its line, and move the later scenes along.
    Only times change in the files, so everything Rohan or the agent put there stays. Returns the new scenes."""
    with not_rendering():
        script = json.load(open(os.path.join(folder, "script.json"), encoding="utf-8"))
        old = json.load(open(os.path.join(folder, "timings.json"), encoding="utf-8"))
        _not_recorded(script, cfg)
        if n - 1 not in [p["part"] for p in old]:
            raise ValueError(f"no scene {n}")
        look = dict(script.get("style") or {})
        pauses = [x or 0 for x in look.get("pauses") or []]
        pauses += [0] * (max(p["part"] for p in old) + 1 - len(pauses))
        pauses[n - 1] = round(pauses[n - 1] + seconds, 2)
        if pauses[n - 1] < 0:
            raise ValueError("The scene can't be shorter than its line")
        script["style"] = dict(look, pauses=pauses)
        return _remake_voice(folder, script, old, cfg, log)


def change_line(folder, n, text, cfg, log=print):
    """Change what is said in scene n: new voice, times and captions. The scene's own design stays as it is.
    Returns the new scenes."""
    text = " ".join(text.split())
    if not text:
        raise ValueError("The line can't be empty")
    with not_rendering():
        script = json.load(open(os.path.join(folder, "script.json"), encoding="utf-8"))
        old = json.load(open(os.path.join(folder, "timings.json"), encoding="utf-8"))
        _not_recorded(script, cfg)
        if n - 1 not in [p["part"] for p in old]:
            raise ValueError(f"no scene {n}")
        lines = list(script["lines"])
        if n == 1:
            new = {"hook": text}
        elif n - 2 < len(lines):
            lines[n - 2] = text
            new = {"lines": lines}
        else:
            new = {"cta": text}
        say = list((script.get("style") or {}).get("say") or [])
        if n <= len(say):  # it was the old line's
            say[n - 1] = ""
            new["style"] = dict(script["style"], say=say)
        made = _remake_voice(folder, dict(script, **new), old, cfg, log)
        same_words_in_library(folder)
        return made


def same_words_in_library(folder):
    """The library (Batch page) shows the words this reel has now."""
    path = os.path.join(folder, "script.json")
    if os.path.exists(path):
        script = json.load(open(path, encoding="utf-8"))
        words = {k: script[k] for k in ("hook", "lines", "cta") if k in script}
        say = (script.get("style") or {}).get("say")
        if say:
            words["style"] = script["style"]
        library.update_many([script["id"]], lambda s: s.update(words))


def _not_recorded(script, cfg):
    if style.effective(script, cfg).get("mode") == "raw":
        raise ValueError("This reel uses your own recording, so its words and scene lengths can't be changed here")


def _remake_voice(folder, script, old, cfg, log):
    """Speak the script again and fit the project's times to it. Only times change in the HTML files, and nothing
    changes when the voice can't be made (e.g. no internet)."""
    # a reel from before the silence was cut keeps it: its scenes were animated for that length
    cfg = dict(cfg, tight=bool((script.get("style") or {}).get("voices")))
    parts = reel_render.line_timings(script, cfg, {}, log=log, voice_out=os.path.join(folder, "voice.wav"))
    _write_json(os.path.join(folder, "script.json"), script)
    _write_json(os.path.join(folder, "timings.json"), parts)
    total = parts[-1]["end"]

    def index(html):
        for p in parts:
            html = _set_attr(html, f'data-composition-src="compositions/{_scene_id(p["part"] + 1)}.html"',
                             start=p["start"], duration=p["duration"])
        html = _set_attr(html, 'data-composition-id="main"', duration=total)
        m = re.search(r'<audio id="music"[^>]*?src="(music\.\w+)"[^>]*?data-duration="([\d.]+)"', html)
        if m:  # music that ran to the end still does; a length Rohan set himself stays
            track = ff.duration(os.path.join(folder, m[1]))
            if m[2] == _num(min(old[-1]["end"], track)):
                html = _set_attr(html, 'id="music"', duration=min(total, track))
        return _set_attr(html, 'id="voice"', duration=total)

    _edit_file(os.path.join(folder, "index.html"), index)
    for p in parts:
        sid = _scene_id(p["part"] + 1)
        path = os.path.join(folder, "compositions", sid + ".html")
        if os.path.exists(path):
            _edit_file(path, lambda h: _set_attr(h, f'data-composition-id="{sid}"', duration=p["duration"]))
    if captions_layer.on(folder):
        captions_layer.put(folder, cfg)
    return scenes(folder)


MANY_SHAPES = 400  # in one scene file; far more than that makes every check, preview and render crawl


def look(folder):
    """One look at the whole reel for the agent that builds it: HyperFrames' check, and a sheet of pictures with four
    moments of every scene. Returns what to fix and where the pictures are."""
    lines = []
    for s in scenes(folder):
        path = os.path.join(folder, s["file"])
        n = len(re.findall(r"<[a-z]", open(path, encoding="utf-8").read())) if os.path.exists(path) else 0
        if n > MANY_SHAPES:
            lines.append(f"\u2717 {_scene_id(s['n'])} has {n} elements, which makes everything slow: save drawings that don't "
                         "move as assets/<name>.svg and show them with one <img>.")
    at = ",".join(_num(round(t, 2)) for s in scenes(folder) for t in
                  (s["start"] + 0.05, s["start"] + s["duration"] * 0.35, s["start"] + s["duration"] * 0.7,
                   s["start"] + s["duration"] - 0.1))
    pictures = os.path.join(".hyperframes", "look")

    def check():
        out = _hf(["check", "--no-cache", "--budget=60s"], folder, 90)
        found = ((out.stdout or "") + (out.stderr or "")).splitlines()
        warned = {}  # kind -> its lines: a reel can have fifty warnings of three kinds
        for i, line in enumerate(found):
            if re.match(r"\s*\u2717 ", line):
                lines.extend(x.strip()[:400] for x in found[i:i + 2])
            m = re.match(r"\s*\u26a0 (?:t=[\d., ]+s )?(\w+)", line)
            # ambiguous media start: how sounds inside a scene are written here, and it plays right
            if m and m[1] != "nested_media_start_basis_ambiguous":
                warned.setdefault(m[1], []).append(line)
        for kind, all_of_it in warned.items():
            on = [re.search(r'"([^"]{1,40})"', x) for x in all_of_it]
            texts = ", ".join(dict.fromkeys(x[1] for x in on if x))
            lines.append(f"\u26a0 {len(all_of_it)} x {kind}" + (f", on: {', '.join(texts.split(', ')[:6])}" if texts else ""))

    def photograph():
        _hf(["snapshot", f"--at={at}", "--no-end", f"--output={pictures}"], folder, 90)

    def guarded(job):
        try:
            job()
        except subprocess.TimeoutExpired:
            lines.append(f"\u2717 The {job.__name__} took too long: a scene is too heavy. Use fewer elements, blurs and filters.")

    jobs = [threading.Thread(target=guarded, args=(j,)) for j in (check, photograph)]
    for j in jobs:
        j.start()
    for j in jobs:
        j.join()
    d = os.path.join(folder, pictures)
    sheets = sorted(f for f in os.listdir(d) if f.startswith("contact-sheet")) if os.path.isdir(d) else []
    return "\n".join(lines[:60] or ["The check found nothing wrong."]) + "\nOpen these pictures and judge them yourself:\n" \
        + "\n".join(os.path.join(d, f) for f in sheets or ["(no pictures: see above)"])


def reels():
    """Every Studio project, last changed first: [{folder, id, hook, changed}]."""
    out = []
    for name in os.listdir(paths.STUDIO) if os.path.isdir(paths.STUDIO) else []:
        folder = os.path.join(paths.STUDIO, name)
        try:
            script = json.load(open(os.path.join(folder, "script.json"), encoding="utf-8"))
            changed = os.path.getmtime(os.path.join(folder, "index.html"))
            out.append({"folder": folder, "id": script["id"], "hook": script["hook"], "changed": changed})
        except (OSError, ValueError, KeyError):
            continue  # not a finished project folder
    return sorted(out, key=lambda r: r["changed"], reverse=True)


def hf_env():
    """HyperFrames sends usage stats unless told not to. And it runs in the reel's folder, where Windows would otherwise
    start a node.bat or node.exe lying there instead of Node.js."""
    return dict(os.environ, HYPERFRAMES_NO_TELEMETRY="1", NoDefaultCurrentDirectoryInExePath="1")


def selection(folder):
    """What Rohan has selected in this project's HyperFrames Studio, as short JSON ("" if nothing)."""
    r = _hf(["preview", "--selection", "--json", "."], folder, timeout=30)
    return r.stdout.strip()[:4000] if r.returncode == 0 else ""


def _sid(folder):
    """The reel's id. It names the video, so script.json (which a reel's own code can write) can't make it another one."""
    sid = json.load(open(os.path.join(folder, "script.json"), encoding="utf-8"))["id"]
    if not os.path.basename(folder).endswith("-" + sid):
        raise ValueError(f"The id in script.json ({sid}) doesn't belong to this reel's folder")
    return sid


def render(folder, log=print, job=None):
    """Render the project with HyperFrames, then make a phone-ready MP4 in the output folder. A video already there stays
    until the new one is whole."""
    job = job or Job()
    job.check()
    raw = os.path.join("renders", "out.mp4")
    log("Rendering the Studio reel (a few minutes)…")
    r = _hf(["render", "-o", raw, "."], folder, job=job)
    job.check()
    if r.returncode != 0:
        raise RuntimeError("HyperFrames render failed: " + ((r.stdout or "") + (r.stderr or ""))[-600:])
    out = os.path.join(paths.OUTPUT, f"{datetime.date.today().strftime('%Y%m%d')}_{_sid(folder)}.mp4")
    whole = os.path.join(folder, "renders", "phone.mp4")
    ff.run(["-i", os.path.join(folder, raw), "-c:v", "libx264", "-preset", "slow", "-crf", "22",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", whole])
    job.check()
    shutil.move(whole, out)
    log(f"Saved {out}")
    return out


def finish(folder, log=print, job=None):
    """Render, write the caption .txt and .srt next to the video, and mark the script made. Raises Stopped if job was stopped."""
    with _busy:
        return _finish(folder, log, job)


def _finish(folder, log, job):
    from . import clcp  # it needs this module
    _sid(folder)
    out = render(folder, log, job)
    script = json.load(open(os.path.join(folder, "script.json"), encoding="utf-8"))
    parts = json.load(open(os.path.join(folder, "timings.json"), encoding="utf-8"))
    with open(out[:-4] + ".txt", "w", encoding="utf-8") as f:
        f.write((script.get("caption") or script["hook"]) + "\n")
    words = [{"text": w["text"], "start": p["start"] + w["at"], "end": p["start"] + w["end"], "seg": p["part"]}
             for p in parts for w in p["words"]]
    captions.build_srt(words, [(p["start"], p["end"]) for p in parts], {}, out[:-4] + ".srt")
    library.set_state(script["id"], status="made", video=out, error="", duration=round(ff.duration(out), 1),
                      made_at=datetime.datetime.now().isoformat(timespec="seconds"))
    remove_check_photos(folder)
    clcp.beside(out, clcp.save, folder, log=log)
    return out


def remove_check_photos(folder):
    """The big pictures the AI took to check its work (up to 40 MB a look). Their small contact sheets stay."""
    for p in glob.glob(os.path.join(glob.escape(folder), ".hyperframes", "**", "frame-*-at-*s.png"), recursive=True):
        try:
            os.remove(p)
        except OSError:
            pass  # open somewhere: next time
