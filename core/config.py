"""Load and save config.yaml and secrets.yaml, with defaults for anything missing."""
import copy
import os

import yaml

from . import paths

DEFAULTS = {
    "page_name": "@YourPage",
    "tts_engine": "edge",            # edge (online) | piper (offline) | sapi (offline, Windows voice) | silent
    "piper_exe": "tools/piper/piper.exe",
    "piper_model": "tools/piper/en_US-ryan-medium.onnx",
    "piper_model_hi": "tools/piper/hi_IN-pratham-medium.onnx",  # offline Hindi (download it on the Downloads page)
    "voice": "en-US-GuyNeural",
    "voice_hi": "hi-IN-MadhurNeural",  # used automatically for Hindi (Devanagari) scripts
    "font_hi": "Nirmala UI",
    "voice_rate": "+8%",
    "visual_source": "mixed",        # pexels | mine | mixed | color
    "music_volume": 0.12,
    "font": "Arial Black",
    "caption_words_per_chunk": 3,
    "caption_uppercase": True,
    "caption_outline": 7,           # outline thickness 0-16
    "caption_box": False,           # True = words on a dark box
    "clip_fit": "fill",            # fill (crop to 9:16) | blur (whole clip on a blurred copy)
    "caption_size": 90,
    "caption_color": "FFFFFF",
    "highlight_color": "FFE600",
    "caption_y": 1250,
    "show_hook_text": True,
    "show_watermark": True,
    "zoom_amount": 0.08,
    "encoder": "auto",               # auto | libx264 | h264_nvenc
    "quality": "best",               # standard | high | best
    "fps": 30,
    "ai": {"agent": "", "model": "", "effort": ""},  # the last choice; "" = the AI tool's own setting
    "ai_voice": "",                  # the Edge voice of the reels the AI makes; "" = the AI chooses
    "upload": {
        "mode": "manual",            # schedule | publish_now | manual
        "post_times": ["13:00", "19:30"],
        "timezone_offset": "+05:30",
        "graph_version": "v21.0",
    },
}

DEFAULTS["folders"] = {"output": "", "music": "", "clips": "", "fonts": ""}  # "" = inside the ClipCrop folder

SECRET_DEFAULTS = {
    "pexels_api_key": "",
    "fb_page_id": "",
    "fb_page_token": "",
    "clcp_password": "",  # new .clcp files open only with this
}


def _merge(base, extra):
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _load(path, defaults):
    data = {}
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    return _merge(defaults, data)


def _fix_old(cfg):
    """Older versions kept Piper in piper/ - it now lives in tools/piper/."""
    for k in ("piper_exe", "piper_model", "piper_model_hi"):
        v = str(cfg.get(k) or "").replace("\\", "/")
        if v.startswith("piper/"):
            cfg[k] = "tools/" + v
    return cfg


def load_config():
    cfg = _fix_old(_load(paths.CONFIG, DEFAULTS))
    paths.apply(cfg.get("folders"))
    return cfg


def load_secrets():
    return _load(paths.SECRETS, SECRET_DEFAULTS)


def save_config(cfg):
    paths.apply(cfg.get("folders"))
    with open(paths.CONFIG, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, sort_keys=False, allow_unicode=True)


def save_secrets(sec):
    with open(paths.SECRETS, "w", encoding="utf-8") as f:
        yaml.safe_dump(sec, f, sort_keys=False)
