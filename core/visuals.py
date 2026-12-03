"""Pick one visual (video or image) per segment: your own clips, Pexels stock, or a plain colour."""
import json
import os
import random
import re

import requests

from . import paths

VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".avi")
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")
COLORS = ["0x101820", "0x1b1b3a", "0x2d0b3a", "0x0b2d3a", "0x1a2a1a", "0x3a1b0b"]


def my_media():
    out = []
    for root, _, files in os.walk(paths.MY_CLIPS):
        for f in files:
            if f.lower().endswith(VIDEO_EXT + IMAGE_EXT):
                out.append(os.path.join(root, f))
    return out


def _pexels_search(query, key, log):
    safe = re.sub(r"[^a-z0-9]+", "_", query.lower()).strip("_") or "x"
    cache = os.path.join(paths.CACHE, f"pexels_{safe}.json")
    if os.path.exists(cache):
        with open(cache, "r", encoding="utf-8") as f:
            return json.load(f)
    r = requests.get("https://api.pexels.com/videos/search",
                     params={"query": query, "orientation": "portrait", "size": "medium", "per_page": 15},
                     headers={"Authorization": key}, timeout=30)
    if r.status_code != 200:
        log(f"  Pexels search failed for '{query}' ({r.status_code})")
        return []
    vids = []
    for v in r.json().get("videos", []):
        files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("height")]
        portrait = [f for f in files if f["height"] >= f["width"]] or files
        if not portrait:
            continue
        # closest to 1920 tall, but avoid huge 4K files
        best = min(portrait, key=lambda f: abs(f["height"] - 1920) + (5000 if f["height"] > 2600 else 0))
        vids.append({"id": v["id"], "url": best["link"]})
    with open(cache, "w", encoding="utf-8") as f:
        json.dump(vids, f)
    return vids


def _pexels_clip(query, key, used, log):
    vids = [v for v in _pexels_search(query, key, log) if v["id"] not in used]
    if not vids:
        return None
    v = random.choice(vids[:8])
    used.add(v["id"])
    path = os.path.join(paths.PEXELS_CLIPS, f"{v['id']}.mp4")
    if not os.path.exists(path):
        log(f"  downloading Pexels clip {v['id']} ({query})")
        with requests.get(v["url"], stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(path + ".part", "wb") as f:
                for chunk in r.iter_content(1 << 16):
                    f.write(chunk)
        os.replace(path + ".part", path)
    return path


def _abs(p):
    return p if not p or os.path.isabs(p) else os.path.join(paths.BASE, p)


def _media(p, start=0.0):
    return {"type": "image" if p.lower().endswith(IMAGE_EXT) else "video", "path": p, "start": float(start or 0)}


def pick(n_segments, keywords, cfg, secrets, log, files=None, starts=None):
    """Returns a list of visuals: {'type': 'video'|'image'|'color', 'path' or 'color', 'start'}.

    files: per-part background files (hook, lines..., ending). An empty entry means "use the default
    background" for that part. starts: where each clip starts, in seconds."""
    source = cfg.get("visual_source", "mixed")
    per = [(_abs(f) if f and os.path.exists(_abs(f)) else None) for f in (files or [])]
    starts = list(starts or [])
    start_of = lambda i: starts[i] if i < len(starts) and starts[i] else 0.0
    if source == "files" and per and all(per):
        # every chosen file is set: use them in order, repeating if there are fewer files than parts
        return [_media(per[i % len(per)], start_of(i % len(per))) for i in range(n_segments)]
    if source == "files":
        if not any(per):
            log("  no background files chosen - using your clips folder")
        source = "mine"
    key = secrets.get("pexels_api_key", "").strip()
    mine = my_media()
    random.shuffle(mine)
    kws = keywords or ["abstract background"]
    used, out = set(), []

    def from_mine(i):
        if not mine:
            return None
        return mine[i % len(mine)]

    for i in range(n_segments):
        if i < len(per) and per[i]:  # this part has its own clip
            out.append(_media(per[i], start_of(i)))
            continue
        path = None
        want_mine = source == "mine" or (source == "mixed" and i % 2 == 1)
        if source != "color":
            if want_mine:
                path = from_mine(i)
            if not path and source in ("pexels", "mixed") and key:
                try:
                    path = _pexels_clip(kws[i % len(kws)], key, used, log)
                except Exception as e:
                    log(f"  Pexels error: {e}")
            if not path and source != "pexels":
                path = from_mine(i)
        if path:
            kind = "image" if path.lower().endswith(IMAGE_EXT) else "video"
            out.append({"type": kind, "path": path})
        else:
            out.append({"type": "color", "color": random.choice(COLORS)})
    return out
