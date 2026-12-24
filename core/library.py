"""Script library (scripts/library.json) and per-script status (state.json)."""
import datetime
import hashlib
import json
import os
import re

from . import paths


def _read(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


# ---------- scripts ----------

def load_scripts():
    return _read(paths.LIBRARY, [])


def save_scripts(items):
    _write(paths.LIBRARY, items)


def make_id(item):
    raw = item["hook"] + "|" + "|".join(item["lines"])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def clean_item(raw):
    """Validate one script dict. Returns (item, error)."""
    if not isinstance(raw, dict):
        return None, "not an object"
    hook = str(raw.get("hook", "")).strip()
    lines = raw.get("lines", [])
    if isinstance(lines, str):
        lines = [l for l in lines.split("\n")]
    lines = [str(l).strip() for l in lines if str(l).strip()]
    if not hook:
        return None, "missing hook"
    if not lines:
        return None, "missing lines"
    kws = raw.get("keywords", [])
    if isinstance(kws, str):
        kws = kws.split(",")
    kws = [str(k).strip() for k in kws if str(k).strip()]
    item = {
        "hook": hook,
        "lines": lines,
        "cta": str(raw.get("cta", "")).strip(),
        "keywords": kws,
        "caption": str(raw.get("caption", "")).strip(),
    }
    st = raw.get("style")
    if isinstance(st, dict):
        from .style import STYLE_KEYS
        item["style"] = {k: v for k, v in st.items() if k in STYLE_KEYS}
    return item, None


VOICE_ENV = "CLIPCROP_VOICE"  # set for the agent's commands: the voice Rohan picked, whatever the agent writes


def voice_style(voice):
    """The style keys for a voice picked by its id: an Edge voice, or the file of an offline one."""
    return {"tts_engine": "piper" if voice.endswith(".onnx") else "edge", "voice": voice}


def parse_pasted(text):
    """Accept the reply pasted from Claude/ChatGPT: strips ```json fences and extra text."""
    text = re.sub(r"```(?:json)?", "", text)
    start, end = text.find("["), text.rfind("]")
    obj = text.find("{")
    if obj != -1 and (start == -1 or obj < start):  # a single {...} reel (its "lines" list is inside it)
        start = -1
    if start == -1 or end == -1:
        start, end = text.find("{"), text.rfind("}")
        if start == -1:
            raise ValueError("No JSON found in the pasted text.")
        data = json.loads(text[start:end + 1])
        data = data.get("scripts", data.get("reels", [data])) if isinstance(data, dict) else data
    else:
        data = json.loads(text[start:end + 1])
    if not isinstance(data, list):
        raise ValueError("Expected a JSON list of scripts.")
    good, errors, his = [], [], os.environ.get(VOICE_ENV)
    for i, raw in enumerate(data, 1):
        item, err = clean_item(raw)
        if err:
            errors.append(f"#{i}: {err}")
        else:
            if his:
                item["style"] = dict(item.get("style") or {}, **voice_style(his))
            good.append(item)
    return good, errors


def import_items(items):
    """Add new scripts, skipping duplicates. Returns number added."""
    lib = load_scripts()
    have = {s["id"] for s in lib}
    added = 0
    for it in items:
        it = dict(it)
        it["id"] = make_id(it)
        if it["id"] in have:
            continue
        it["added"] = datetime.date.today().isoformat()
        lib.append(it)
        have.add(it["id"])
        added += 1
    save_scripts(lib)
    return added


def new_id(item):
    """A fresh id for a copy of a reel (the normal id comes from the text, so copies need their own)."""
    import uuid
    return make_id(item)[:6] + uuid.uuid4().hex[:4]


def save_one(item, sid=None):
    """Create or update one script (used by the Create page). Returns its id."""
    lib = load_scripts()
    if sid is None:
        sid = make_id(item)
    for s in lib:
        if s["id"] == sid:
            s.clear()
            s.update(dict(item, id=sid, added=s.get("added") or datetime.date.today().isoformat()))
            break
    else:
        lib.append(dict(item, id=sid, added=datetime.date.today().isoformat()))
    save_scripts(lib)
    return sid


def update_many(ids, fn):
    """Apply fn(script) to every script whose id is in ids."""
    lib = load_scripts()
    for s in lib:
        if s["id"] in ids:
            fn(s)
    save_scripts(lib)


def delete_many(ids):
    save_scripts([s for s in load_scripts() if s["id"] not in ids])
    st = load_state()
    for i in ids:
        st.pop(i, None)
    save_state(st)


def load_folder(folder):
    """Read every .json / .txt file in a folder. Returns (items, errors)."""
    items, errors = [], []
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith((".json", ".txt")):
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                good, errs = parse_pasted(f.read())
            items += good
            errors += [f"{name} {e}" for e in errs]
        except Exception as e:
            errors.append(f"{name}: {e}")
    return items, errors


# ---------- state ----------

def load_state():
    """What became of each script. Videos are stored with their full path: after ClipCrop's folder was moved or copied to
    another PC, a video that isn't there any more is looked up by name in the output folder."""
    state = _read(paths.STATE, {})
    for info in state.values():
        video = info.get("video") or ""
        here = os.path.join(paths.OUTPUT, os.path.basename(video))
        if video and not os.path.exists(video) and os.path.exists(here):
            info["video"] = here
    return state


def save_state(state):
    _write(paths.STATE, state)


def get_status(state, sid):
    return state.get(sid, {}).get("status", "new")


def set_state(sid, **kw):
    state = load_state()
    state.setdefault(sid, {}).update(kw)
    save_state(state)
