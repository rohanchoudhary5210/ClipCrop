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
  voices       - per part: the Edge voice that says it, when several people talk ("" = voice)
  pitches      - per part: how much higher or lower than normal that voice is, in Hz, e.g. 15 or -20
  say          - per part: the line as the voice should read it, e.g. in Devanagari, with as many words ("" = as written)
  tight        - false: keep the second of silence the Edge voice leaves after each line
"""
import copy
import os
import re

from . import paths, tts

STYLE_KEYS = ["font", "caption_size", "caption_color", "highlight_color", "caption_y",
              "caption_words_per_chunk", "caption_uppercase", "show_hook_text",
              "tts_engine", "voice", "voice_rate", "music", "music_volume",
              "visual_source", "backgrounds", "bg_starts", "zooms",
              "zoom_amts", "pauses", "rates", "voices", "pitches", "say", "tight", "cap_hide", "cap_ys", "caption_outline", "caption_box",
              "show_watermark", "fits", "clip_fit",
              "mode", "recording", "facecam", "facecam_offset", "layout", "raw_takes", "raw_heard", "raw_tidy", "face"]

POSITIONS = {"Top": 620, "Middle": 960, "Bottom": 1300}

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def is_hindi(script):
    text = " ".join([script.get("hook", "")] + list(script.get("lines", [])) + [script.get("cta", "")])
    return len(_DEVANAGARI.findall(text)) > 5


def speaks_hindi(voice):
    """Can this voice read Devanagari? The other Edge voices send no sound at all for it."""
    return str(voice).startswith("hi-") or "Multilingual" in str(voice) or "hi_IN" in str(voice)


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
    # what the voice has to read: a Hinglish reel can have its lines in Devanagari in "say"
    reads_hindi = is_hindi(script) or bool(_DEVANAGARI.search(" ".join(map(str, c.get("say") or []))))
    if reads_hindi:
        offline = next((m for m in (str(c.get("piper_model") or ""), cfg.get("piper_model_hi"))
                        if "hi_IN" in os.path.basename(m or "") and tts.on_this_pc(m)), None)
        if c.get("tts_engine") == "piper" and offline:
            c["piper_model"] = offline
        elif c.get("tts_engine") != "edge":
            if log:
                log(f"  Hindi script: switching voice {c.get('tts_engine')} -> edge (download an offline Hindi "
                    "voice on the Downloads page to stay offline)")
            c["tts_engine"] = "edge"
    if c.get("tts_engine") == "piper" and not tts.piper_ready(c):
        if log:
            log("  the offline voice (Piper) isn't installed: using the online Edge voice (see the Downloads page)")
        c["tts_engine"] = "edge"
        if str(c.get("voice", "")).endswith(".onnx"):
            c["voice"] = "en-US-GuyNeural"
    if reads_hindi and c.get("tts_engine") == "edge" and not speaks_hindi(c.get("voice", "")):
        c["voice"] = cfg.get("voice_hi") or "hi-IN-MadhurNeural"
    if is_hindi(script) and "font" not in st:
        c["font"] = cfg.get("font_hi") or "Nirmala UI"
    return c


def position_name(y):
    y = int(y or 0)
    return min(POSITIONS, key=lambda k: abs(POSITIONS[k] - y))
