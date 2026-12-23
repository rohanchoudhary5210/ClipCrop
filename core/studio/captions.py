"""The spoken words as a layer over a Studio reel: compositions/captions.html, in ClipCrop's caption look. It is part of the
project, so it shows in the Studio, can be restyled there, and is rendered with the rest."""
import json
import os
import re

from .. import config, style
from . import recording

ENV = "CLIPCROP_CAPTIONS"  # set for the agent's commands when Rohan wants captions: studio-prepare adds them
_LINE = '      <div id="captions-layer" class="comp-layer" style="pointer-events:none" data-track-kind="captions" data-composition-id="captions" ' \
        'data-composition-src="compositions/captions.html" data-start="0" data-duration="{total}" data-track-index="9"></div>\n'
_WORDS = re.compile(r"const GROUPS = .*; // the spoken words\n")


def ask_for(request):
    return (f"{request}\nCaptions are on: ClipCrop shows the spoken words at y 1040-1248 by itself. Keep text and anything "
            "important out of there, and don't write the sentences out a second time.")


def _paths(folder):
    return os.path.join(folder, "index.html"), os.path.join(folder, "compositions", "captions.html")


def on(folder):
    return 'id="captions-layer"' in open(_paths(folder)[0], encoding="utf-8").read()


def _groups(parts, per, faces=()):
    """[{start, end, words: [{t, at}]}], a few words at a time, never across two scenes. low: the letter size of a line that
    goes under his mouth, in a scene that his face fills."""
    out = []
    for n, p in enumerate(parts):
        full = n < len(faces) and faces[n] == "full"
        words = p["words"]
        for i in range(0, len(words), per):
            some = words[i:i + per]
            after = words[i + per]["at"] if i + per < len(words) else p["duration"]
            out.append({"start": round(p["start"] + some[0]["at"], 3),
                        "end": round(p["start"] + min(some[-1]["end"] + 0.25, after), 3),
                        "words": [{"t": w["text"], "at": round(p["start"] + w["at"], 3)} for w in some],
                        **({"low": min(72, int(800 / (0.8 * sum(len(w["text"]) for w in some) + 0.48 * len(some))))} if full else {})})
    return out


def _page(groups, total, cfg):
    font = str(cfg.get("font", "Arial Black")).replace('"', "")
    face = ""
    if re.search("[\u0900-\u097f]", _data(groups)):  # Devanagari: a Windows font, named so HyperFrames knows where it is
        face = f'      @font-face {{ font-family: "{font}"; src: local("{font}"), local("{font} Bold"); }}\n'
    color, hi = (str(cfg.get(k, d)).strip("#") for k, d in (("caption_color", "FFFFFF"), ("highlight_color", "FFE600")))
    stroke = 2 * max(0, min(int(cfg.get("caption_outline", 7) or 0), 16))
    upper = "uppercase" if cfg.get("caption_uppercase", True) else "none"
    size = min(int(cfg.get("caption_size", 90)), 84)  # two lines must fit above the apps' buttons
    return f"""<template id="captions-template">
  <div data-composition-id="captions" data-width="1080" data-height="1920" data-duration="{total}">
    <div class="caps"></div>
    <style>
{face}      [data-composition-id="captions"] .caps {{ position: absolute; left: 120px; width: 840px; bottom: 672px; }}
      [data-composition-id="captions"] .group {{ position: absolute; left: 0; right: 0; bottom: 0; visibility: hidden;
        text-align: center; font-family: "{font}", sans-serif; font-weight: 900; font-size: {size}px;
        line-height: 1.12; text-transform: {upper}; color: #{color}; -webkit-text-stroke: {stroke}px #000;
        paint-order: stroke fill; }}
      [data-composition-id="captions"] .low {{ bottom: -282px; white-space: nowrap; }}
      [data-composition-id="captions"] .word {{ display: inline-block; margin: 0 0.24em; pointer-events: auto; }}
    </style>
    <script>
      (function () {{
        const GROUPS = {_data(groups)}; // the spoken words
        const COLOR = "#{color}", HIGHLIGHT = "#{hi}";
        const box = document.querySelector('[data-composition-id="captions"] .caps');
        const tl = gsap.timeline({{ paused: true }});
        GROUPS.forEach((g) => {{
          const line = document.createElement("div");
          line.className = g.low ? "group low" : "group";
          if (g.low) line.style.fontSize = g.low + "px";
          const words = g.words.map((w) => {{
            const el = document.createElement("span");
            el.className = "word";
            el.textContent = w.t;
            line.appendChild(el);
            return el;
          }});
          box.appendChild(line);
          tl.set(line, {{ visibility: "visible" }}, g.start);
          tl.fromTo(line, {{ scale: 0.9 }}, {{ scale: 1, duration: 0.12, ease: "power2.out", immediateRender: false }}, g.start);
          g.words.forEach((w, i) => {{
            tl.set(words[i], {{ color: HIGHLIGHT, scale: 1.08 }}, w.at);
            if (i + 1 < words.length) tl.set(words[i], {{ color: COLOR, scale: 1 }}, g.words[i + 1].at);
          }});
          tl.set(line, {{ visibility: "hidden" }}, g.end);
        }});
        window.__timelines = window.__timelines || {{}};
        window.__timelines["captions"] = tl;
      }})();
    </script>
  </div>
</template>
"""


def _data(groups):
    return json.dumps(groups, ensure_ascii=False).replace("</", "<\\/")  # a word can't end the script


def put(folder, cfg=None):
    """Show captions. When they exist already, only the words and times change: a look Rohan gave them stays."""
    index, page = _paths(folder)
    parts = json.load(open(os.path.join(folder, "timings.json"), encoding="utf-8"))
    script = json.load(open(os.path.join(folder, "script.json"), encoding="utf-8"))
    cfg = style.effective(script, cfg or config.load_config())
    total = f"{parts[-1]['end']:g}"
    faces = recording.places(script, parts) if os.path.exists(os.path.join(folder, "face.mp4")) else ()
    groups = _groups(parts, max(1, int(cfg.get("caption_words_per_chunk", 3))), faces)
    old = open(page, encoding="utf-8").read() if os.path.exists(page) else ""
    if _WORDS.search(old):
        new = _WORDS.sub(lambda m: f"const GROUPS = {_data(groups)}; // the spoken words\n", old)
        new = re.sub(r'(data-composition-id="captions"[^>]*data-duration=")[^"]*', rf"\g<1>{total}", new, count=1)
    else:
        new = _page(groups, total, cfg)
    if new != old:
        with open(page, "w", encoding="utf-8", newline="") as f:
            f.write(new)
    html = open(index, encoding="utf-8", newline="").read()
    clean = re.sub(r'[ \t]*<div id="captions-layer"[^>]*></div>\r?\n?', "", html)
    # reels made before 23 Dec 2026: a z-index inside a scene must not lift it over the captions
    clean = clean.replace(".comp-layer { position: absolute; inset: 0; }", ".comp-layer { position: absolute; inset: 0; isolation: isolate; }")
    at = clean.index("<audio") if "<audio" in clean else clean.rindex("</div>")
    at = clean.rindex("\n", 0, at) + 1
    shown = clean[:at] + _LINE.format(total=total) + clean[at:]
    if shown != html:
        with open(index, "w", encoding="utf-8", newline="") as f:
            f.write(shown)


def take_off(folder):
    """Hide captions. Their file stays, so switching them on again brings back their look."""
    index, _ = _paths(folder)
    html = open(index, encoding="utf-8", newline="").read()
    with open(index, "w", encoding="utf-8", newline="") as f:
        f.write(re.sub(r'[ \t]*<div id="captions-layer"[^>]*></div>\r?\n?', "", html))
