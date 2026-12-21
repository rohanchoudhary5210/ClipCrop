"""A Studio project: one HyperFrames folder per script, one scene file per script part.
studio/<date>-<id>/  index.html, voice.wav, timings.json, script.json, compositions/sceneNN.html"""
import datetime
import json
import os
import re
import subprocess

from .. import captions, downloads, ff, library, paths
from .. import render as reel_render


def _scene_id(n):
    return f"scene{n:02d}"


def _num(x):
    return f"{x:g}"


def write_index(folder, parts):
    """(Re)write index.html: the scenes back to back and the voice under them."""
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
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #000; }}
      #root {{ width: 100%; height: 100%; position: relative; }}
      .comp-layer {{ position: absolute; inset: 0; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{_num(total)}" data-width="1080" data-height="1920">
{layers}
      <audio id="voice" class="clip" src="voice.wav" data-start="0" data-duration="{_num(total)}" data-track-index="2"></audio>
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true }});
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
"""
    with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)


def _empty_scene(n, part):
    sid = _scene_id(n)
    text = part["text"].replace("&", "&amp;").replace("<", "&lt;")
    return f"""<template id="{sid}-template">
  <div data-composition-id="{sid}" data-width="1080" data-height="1920" data-duration="{_num(part["duration"])}">
    <div class="box"><p class="line">{text}</p></div>
    <style>
      [data-composition-id="{sid}"] .box {{ width: 100%; height: 100%; display: flex; align-items: center;
        justify-content: center; padding: 80px; background: #111; font-family: sans-serif; }}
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
    """The folder already made for this script id, if any."""
    if os.path.isdir(paths.STUDIO):
        for name in sorted(os.listdir(paths.STUDIO)):
            if name.endswith("-" + sid) and os.path.isdir(os.path.join(paths.STUDIO, name)):
                return os.path.join(paths.STUDIO, name)
    return None


def prepare(item, cfg, log=print):
    """Import the script (status 'studio'), make its voice + timings and an empty HyperFrames project.
    Returns the project folder. The same script again returns its existing folder."""
    sid = library.make_id(item)
    folder = _find(sid)
    if folder:
        log(f"Already prepared: {folder}")
        return folder
    library.import_items([item])
    library.set_state(sid, status="studio")
    script = dict(item, id=sid)
    folder = os.path.join(paths.STUDIO, f"{datetime.date.today().isoformat()}-{sid}")
    os.makedirs(os.path.join(folder, "compositions"), exist_ok=True)
    parts = reel_render.line_timings(script, cfg, {}, log=log, voice_out=os.path.join(folder, "voice.wav"))
    _write_json(os.path.join(folder, "timings.json"), parts)
    _write_json(os.path.join(folder, "script.json"), script)
    for p in parts:
        n = p["part"] + 1
        with open(os.path.join(folder, "compositions", _scene_id(n) + ".html"), "w", encoding="utf-8") as f:
            f.write(_empty_scene(n, p))
    write_index(folder, parts)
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


def hf_env():
    """HyperFrames sends usage stats unless told not to."""
    return dict(os.environ, HYPERFRAMES_NO_TELEMETRY="1")


def _sid(folder):
    return json.load(open(os.path.join(folder, "script.json"), encoding="utf-8"))["id"]


def render(folder, log=print):
    """Render the project with HyperFrames, then make a phone-ready MP4 in the output folder."""
    raw = os.path.join("renders", "out.mp4")
    log("Rendering the Studio reel (a few minutes)…")
    r = subprocess.run([downloads.node_tool("hyperframes"), "render", "--quiet", "-o", raw, "."], cwd=folder,
                       env=hf_env(), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError("HyperFrames render failed: " + ((r.stdout or "") + (r.stderr or ""))[-600:])
    out = os.path.join(paths.OUTPUT, f"{datetime.date.today().strftime('%Y%m%d')}_{_sid(folder)}.mp4")
    ff.run(["-i", os.path.join(folder, raw), "-c:v", "libx264", "-preset", "slow", "-crf", "22",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    log(f"Saved {out}")
    return out


def finish(folder, log=print):
    """Render, write the caption .txt and .srt next to the video, and mark the script made."""
    out = render(folder, log)
    script = json.load(open(os.path.join(folder, "script.json"), encoding="utf-8"))
    parts = json.load(open(os.path.join(folder, "timings.json"), encoding="utf-8"))
    with open(out[:-4] + ".txt", "w", encoding="utf-8") as f:
        f.write((script.get("caption") or script["hook"]) + "\n")
    words = [{"text": w["text"], "start": p["start"] + w["at"], "end": p["start"] + w["end"], "seg": p["part"]}
             for p in parts for w in p["words"]]
    captions.build_srt(words, [(p["start"], p["end"]) for p in parts], {}, out[:-4] + ".srt")
    library.set_state(script["id"], status="made", video=out, error="", duration=round(ff.duration(out), 1),
                      made_at=datetime.datetime.now().isoformat(timespec="seconds"))
    return out
