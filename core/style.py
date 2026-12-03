"""Per-reel style: a script may carry its own "style" dict that overrides the default settings.

Style keys (all optional):
  font, caption_size, caption_color, highlight_color, caption_y, caption_words_per_chunk,
  caption_uppercase, show_hook_text, tts_engine, voice, voice_rate,
  music        - path to an audio file, "none" for no music, "" / missing = random from music folder
  music_volume - 0..1
  visual_source- files | mixed | pexels | mine | color
  backgrounds  - list of video/image paths, one per part (hook, lines..., ending); "" = default background
  bg_starts    - per part: where its clip starts, in seconds
  zooms        - per part: "in", "out" or "off" (missing = alternate in/out)
"""
import copy
import os
import re

from . import paths

STYLE_KEYS = ["font", "caption_size", "caption_color", "highlight_color", "caption_y",
              "caption_words_per_chunk", "caption_uppercase", "show_hook_text",
              "tts_engine", "voice", "voice_rate", "music", "music_volume",
              "visual_source", "backgrounds", "bg_starts", "zooms",
              "zoom_amts", "pauses", "rates", "cap_hide", "cap_ys", "caption_outline", "caption_box",
              "show_watermark", "fits", "clip_fit",
              "mode", "recording", "facecam", "facecam_offset", "layout", "raw_takes"]

POSITIONS = {"Top": 620, "Middle": 960, "Bottom": 1300}

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def is_hindi(script):
    text = " ".join([script.get("hook", "")] + list(script.get("lines", [])) + [script.get("cta", "")])
    return len(_DEVANAGARI.findall(text)) > 5


def effective(script, cfg, log=None):
    """Default settings + the script's own style + automatic Hindi voice/font."""
    c = copy.deepcopy(cfg)
    st = script.get("style") or {}
    for k, v in st.items():
        if k in STYLE_KEYS and v not in (None, ""):
            c[k] = v
    if c.get("tts_engine") == "piper" and str(c.get("voice", "")).endswith(".onnx"):
        c["piper_model"] = c["voice"]  # this reel picked its own offline voice
        c["voice"] = cfg.get("voice", "en-US-GuyNeural")
    if is_hindi(script):
        hi_model = cfg.get("piper_model_hi") or ""
        hi_path = hi_model if os.path.isabs(hi_model) else os.path.join(paths.BASE, hi_model)
        if c.get("tts_engine") == "piper" and hi_model and os.path.exists(hi_path):
            if "hi_IN" not in os.path.basename(str(c.get("piper_model", ""))):
                c["piper_model"] = hi_model  # offline Hindi voice
        elif c.get("tts_engine") != "edge":
            if log:
                log(f"  Hindi script: switching voice {c.get('tts_engine')} -> edge (download an offline Hindi "
                    "voice on the Downloads page to stay offline)")
            c["tts_engine"] = "edge"
        if c.get("tts_engine") == "edge" and not str(c.get("voice", "")).startswith("hi-"):
            c["voice"] = cfg.get("voice_hi") or "hi-IN-MadhurNeural"
        if "font" not in st:
            c["font"] = cfg.get("font_hi") or "Nirmala UI"
    return c


def position_name(y):
    y = int(y or 0)
    return min(POSITIONS, key=lambda k: abs(POSITIONS[k] - y))
