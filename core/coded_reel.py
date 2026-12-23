"""Edit a coded (HyperFrames) reel project: change any on-screen text's words, position, size, colour or
visibility, preview one frame, and render the MP4. The scene files stay plain HTML, so code edits still work."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from html import unescape

from . import ff

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
# a <div>/<h1>/<p> holding no other such block: one piece of on-screen text (headline, subtitle, pill, row...)
_TEXT_DIV = re.compile(r'<(div|h[1-6]|p)\b([^>]*)>((?:(?!<(?:div|h[1-6]|p)\b)[\s\S])*?)</\1>')
_ATTR = re.compile(r'([\w-]+)\s*=\s*"([^"]*)"')
_CLIP_START = re.compile(r'<(?:div|video|audio)\b[^>]*class="clip[^"]*"[^>]*data-start="([\d.]+)"')
OURS = ("translate", "font-size", "color", "display")  # the inline style keys this editor writes


def _plain(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", " ", html))).strip()


def scenes(project):
    """[(file, start_seconds, duration)] in timeline order, read from the project's index.html."""
    idx = open(os.path.join(project, "index.html"), encoding="utf-8").read()
    out = []
    for tag in re.findall(r"<div\b[^>]*data-composition-src=[^>]*>", idx, re.S):
        a = dict(_ATTR.findall(tag))
        out.append((os.path.join(project, a["data-composition-src"]), float(a.get("data-start", 0)),
                    float(a.get("data-duration", 0))))
    return sorted(out, key=lambda s: s[1])


def _style(attrs):
    m = re.search(r'\bstyle="([^"]*)"', attrs)
    d = {}
    for part in (m.group(1) if m else "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            d[k.strip()] = v.replace("!important", "").strip()
    return d


def elements(scene_file, scene_start=0.0):
    """Every editable text in a scene: index, class, id, html, plain text, current edits, a good preview time."""
    src = open(scene_file, encoding="utf-8").read()
    body = src[src.find("</style>"):] if "</style>" in src else src
    off = len(src) - len(body)
    out = []
    for m in _TEXT_DIV.finditer(body):
        html = m.group(3)
        if not _plain(html):
            continue
        a = dict(_ATTR.findall(m.group(2)))
        starts = [float(s) for s in _CLIP_START.findall(body[:m.end(2) + 1])]  # its own clip or the one around it
        st = _style(m.group(2))
        dx, dy = (st.get("translate", "0px 0px").replace("px", "").split() + ["0"])[:2]
        out.append({"i": len(out), "pos": off + m.start(), "cls": a.get("class", ""), "id": a.get("id", ""),
                    "html": html.strip(), "text": _plain(html),
                    "dx": float(dx), "dy": float(dy), "size": st.get("font-size", "").replace("px", ""),
                    "color": st.get("color", ""), "hidden": st.get("display") == "none",
                    "at": round(scene_start + (starts[-1] if starts else 0) + 0.45, 2)})
    return out


def save_element(scene_file, i, html=None, dx=None, dy=None, size=None, color=None, hidden=None):
    """Change element i (from elements()). None = keep. size "" / color "" = back to the scene's own style.
    The first save of a scene keeps the untouched file as <scene>.html.orig (not .html, so Studio ignores it)."""
    el = next(e for e in elements(scene_file) if e["i"] == i)
    src = open(scene_file, encoding="utf-8").read()
    m = _TEXT_DIV.match(src, el["pos"])
    tag, attrs, inner = m.group(1), m.group(2), m.group(3)
    st = _style(attrs)
    if dx is not None or dy is not None:
        x = el["dx"] if dx is None else float(dx)
        y = el["dy"] if dy is None else float(dy)
        st.pop("translate", None)
        if x or y:
            st["translate"] = f"{x:g}px {y:g}px"
    if size is not None:
        st.pop("font-size", None)
        if str(size).strip():
            st["font-size"] = f"{float(size):g}px"
    if color is not None:
        st.pop("color", None)
        if color.strip():
            st["color"] = color.strip()
    if hidden is not None:
        st.pop("display", None)
        if hidden:
            st["display"] = "none"
    # !important so these win over the scene's class rules (some use !important themselves)
    css = "; ".join(f"{k}: {v}{' !important' if k in OURS else ''}" for k, v in st.items())
    attrs = re.sub(r'\s*\bstyle="[^"]*"', "", attrs) + (f' style="{css}"' if css else "")
    if html is not None:
        if not _plain(html):
            raise ValueError("Text can't be empty - tick Hide instead.")
        inner = html
        attrs = re.sub(r'\s*\bdata-var-text="[^"]*"', "", attrs)  # else index.html's variable would replace the text
    _write(scene_file, src[:m.start()] + f"<{tag}{attrs}>{inner}</{tag}>" + src[m.end():])


def restore_scene(scene_file):
    """Undo every edit made to this scene here (back to the .html.orig copy)."""
    orig = scene_file + ".orig"
    if os.path.exists(orig):
        shutil.copy2(orig, scene_file)
        os.remove(orig)


def _run(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=_NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError(f"{os.path.basename(cmd[0])} failed:\n" + (r.stderr or r.stdout)[-1500:])
    return r


def preview(project, hf, t, out_dir):
    """PNG of the whole reel at t seconds. Returns its path."""
    os.makedirs(out_dir, exist_ok=True)
    for p in glob.glob(os.path.join(out_dir, "*.png")):
        os.remove(p)
    _run([hf, "snapshot", "--at", f"{t:g}", "--no-end", "--keep", "-o", out_dir,
          "--elements", os.path.join(out_dir, "els.json"), "."], project)
    pngs = sorted(glob.glob(os.path.join(out_dir, "at-*.png")), key=os.path.getmtime)
    if not pngs:
        raise RuntimeError("Snapshot made no picture.")
    return pngs[-1]


def text_boxes(out_dir):
    """Where each text sits in the last preview: [(plain text, [x0, y0, x1, y1] as 0-1 of the frame)]."""
    try:
        f = json.load(open(os.path.join(out_dir, "els.json"), encoding="utf-8"))["frames"][-1]
    except (OSError, ValueError, KeyError, IndexError):
        return []
    return [(e["label"], e["box"]) for e in f["elements"] if e["kind"] == "block" and e.get("label")]


def same_text(a, b):
    return " ".join(unescape(a).split()).lower() == " ".join(unescape(b).split()).lower()


def render(project, hf, out_mp4, log=print, gpu=False):
    """Render the project and save a phone-ready MP4 (H.264 + faststart, audio copied).
    gpu: encode on the NVIDIA card (NVENC) - faster; falls back to CPU if NVENC isn't there."""
    raw = os.path.join(project, "renders", "clipcrop_raw.mp4")
    os.makedirs(os.path.dirname(raw), exist_ok=True)
    log("Rendering the coded reel (a few minutes)…")
    enc = ff.pick_encoder("auto") if gpu else "libx264"
    gpu = enc == "h264_nvenc"
    _run([hf, "render", "--quiet", "-o", raw, "--crf", "20", "."] + (["--gpu"] if gpu else []), project)
    log(f"Encoding for phones ({'GPU' if gpu else 'CPU'})…")
    v = ff.video_codec_args(enc, q="standard") if gpu else ["-c:v", "libx264", "-preset", "slow", "-crf", "22",
                                                         "-pix_fmt", "yuv420p"]
    ff.run(["-i", raw] + v + ["-movflags", "+faststart", "-c:a", "copy", out_mp4])
    log(f"Saved {out_mp4}")
    log(f"Saved its editable project: {save_project(project, out_mp4)}")
    return out_mp4


def save_project(project, out_mp4):
    """Copy the project next to the MP4 (reel.mp4 -> reel_project/) so this exact video can be
    edited and rendered again later. Load that folder in Coded reel to edit it."""
    dst = os.path.splitext(out_mp4)[0] + "_project"
    if os.path.abspath(dst) != os.path.abspath(project):
        shutil.copytree(project, dst, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("renders", "*.orig", "node_modules"))
    return dst


# ---- keyframes: GSAP tweens added to the scene's own timeline, each line tagged /* cc-kf */ ----
_KF_TAG = "/* cc-kf */"


_TL_REG = re.compile(r'^[ \t]*window\.__timelines\[[^\]]+\]\s*=\s*(\w+)\s*;', re.M)


def _script_at(src):
    """Where the scene's own inline script starts (skips <script src=...> library tags)."""
    m = re.search(r'<script(?![^>]*\bsrc=)[^>]*>', src)
    return m.start() if m else -1


def check(project):
    """Problems that would stop ClipCrop editing this project, as plain sentences ([] = all good)."""
    if not os.path.exists(os.path.join(project, "index.html")):
        return ["No index.html in this folder."]
    found = scenes(project)
    if not found:
        return ["index.html lists no scenes (data-composition-src)."]
    bad = []
    for f, start, _ in found:
        n = os.path.basename(f)
        if not os.path.exists(f):
            bad.append(f"{n}: file is missing.")
            continue
        src = open(f, encoding="utf-8").read()
        if not elements(f, start):
            bad.append(f"{n}: no editable text (is the text baked into an image or video?).")
        if not _TL_REG.search(src):
            bad.append(f"{n}: no 'window.__timelines[\"id\"] = tl;' line, so keyframes can't be added.")
        s = _script_at(src)
        if s < 0 or src.rfind("</div>", 0, s) < 0:
            bad.append(f"{n}: root <div> must close just before <script>, so drawings can't be added.")
        for a in re.findall(r'(?:src|href)="([^"]+)"', src):
            if not re.match(r'(https?:|data:|#)', a) and not os.path.exists(os.path.join(project, a)):
                bad.append(f"{n}: missing asset {a}")
    return bad


def _write(scene_file, src):
    orig = scene_file + ".orig"
    if not os.path.exists(orig):
        shutil.copy2(scene_file, orig)
    with open(scene_file, "w", encoding="utf-8") as f:
        f.write(src)


def _ensure_id(scene_file, i):
    """Element i's id, giving it one (cc-xxxxxx) if it has none, so a keyframe can point at it."""
    el = next(e for e in elements(scene_file) if e["i"] == i)
    if el["id"]:
        return el["id"]
    new_id = "cc-" + os.urandom(3).hex()
    src = open(scene_file, encoding="utf-8").read()
    m = _TEXT_DIV.match(src, el["pos"])
    _write(scene_file, src[:m.end(1)] + f' id="{new_id}"' + src[m.end(1):])
    return new_id


def add_keyframe(scene_file, i, t, dur=0.5, x=None, y=None, size=None, color=None, opacity=None):
    """From scene second t, animate element i over dur seconds to these values (None = leave as is).
    x / y are pixels added on top of its normal place."""
    props = {"x": x, "y": y, "fontSize": None if size in (None, "") else f"{float(size):g}px",
             "color": color or None, "opacity": opacity}
    props = {k: v for k, v in props.items() if v not in (None, "")}
    if not props:
        raise ValueError("Set at least one value to animate.")
    el_id = _ensure_id(scene_file, i)
    body = ", ".join(f"{k}: {v!r}" if isinstance(v, str) else f"{k}: {float(v):g}" for k, v in props.items())
    line = (f'    tl.to("#{el_id}", {{{body}, duration: {float(dur):g}, ease: "power2.inOut", '
            f'immediateRender: false}}, {float(t):g}); {_KF_TAG}\n')
    src = open(scene_file, encoding="utf-8").read()
    m = _TL_REG.search(src)
    if not m:
        raise RuntimeError("This scene has no window.__timelines[...] = tl; line to add keyframes to.")
    line = line.replace("    tl.to(", f"    {m.group(1)}.to(", 1)  # use the scene's own timeline variable
    _write(scene_file, src[:m.start()] + line + src[m.start():])


def keyframes(scene_file, el_id):
    """The keyframe lines this editor added for element el_id."""
    if not el_id:
        return []
    return [ln.strip() for ln in open(scene_file, encoding="utf-8").read().splitlines()
            if _KF_TAG in ln and f'"#{el_id}"' in ln]


def remove_line(scene_file, line):
    """Delete one keyframe line or overlay (exact text from keyframes() / overlays())."""
    src = open(scene_file, encoding="utf-8").read()
    lines = src.splitlines(keepends=True)
    keep = [ln for ln in lines if ln.strip() != line.strip()]
    if len(keep) != len(lines) - 1:
        raise ValueError("That item was not found once in the scene.")
    _write(scene_file, "".join(keep))


# ---- overlays: a drawing or picture shown on top of the frame for a few frames ----
def add_overlay(scene_file, t, dur, strokes=None, image=None, project=None):
    """Show a drawing (strokes = [(colour, width, [(x, y), ...]), ...] in 1080x1920 pixels) or a PNG
    (image = file path, copied into the project's assets/overlays) from scene second t for dur seconds."""
    if strokes:
        inner = "".join(f'<polyline points="{" ".join(f"{x:.0f},{y:.0f}" for x, y in pts)}" fill="none" '
                        f'stroke="{c}" stroke-width="{w:g}" stroke-linecap="round" stroke-linejoin="round"/>'
                        for c, w, pts in strokes if len(pts) > 1)
        inner = f'<svg viewBox="0 0 1080 1920" width="1080" height="1920">{inner}</svg>'
    elif image:
        os.makedirs(os.path.join(project, "assets", "overlays"), exist_ok=True)
        name = os.urandom(3).hex() + "_" + os.path.basename(image).replace(" ", "_")
        shutil.copy2(image, os.path.join(project, "assets", "overlays", name))
        inner = f'<img src="assets/overlays/{name}" style="width:1080px;height:1920px;object-fit:contain">'
    else:
        raise ValueError("Nothing to add - draw something or pick a picture.")
    line = (f'    <div id="cc-ov-{os.urandom(3).hex()}" class="clip cc-overlay" data-start="{float(t):g}" '
            f'data-duration="{float(dur):g}" data-track-index="9" style="position:absolute;left:0;top:0;'
            f'width:1080px;height:1920px;z-index:60;pointer-events:none">{inner}</div>\n')
    src = open(scene_file, encoding="utf-8").read()
    s = _script_at(src)
    root_end = src.rfind("</div>", 0, s)  # the scene root closes just before its script
    if s < 0 or root_end < 0:
        raise RuntimeError("Can't find where to put the overlay in this scene.")
    root_end = src.rfind("\n", 0, root_end) + 1
    _write(scene_file, src[:root_end] + line + src[root_end:])


def overlays(scene_file):
    """Overlay lines this editor added to the scene."""
    return [ln.strip() for ln in open(scene_file, encoding="utf-8").read().splitlines() if "cc-overlay" in ln
            and "<div" in ln]


if __name__ == "__main__":  # python -m core.coded_reel <project folder>
    problems = check(sys.argv[1])
    print("\n".join(problems) or "OK - every scene is editable in ClipCrop.")
    sys.exit(1 if problems else 0)
