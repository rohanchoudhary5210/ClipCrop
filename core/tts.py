"""Voiceover. Makes one audio file per segment and returns word timings for captions.

Engines:
  edge   - Microsoft Edge voices (free, needs internet, best quality, exact word timings)
  piper  - fully offline neural voice (needs piper.exe + a .onnx voice model)
  sapi   - fully offline Windows built-in voice (needs pyttsx3)
  silent - no voice, for testing layouts
"""
import asyncio
import os
import re
import subprocess

from . import ff, paths

GAP = 0.18  # pause between segments (seconds)


def _estimate_words(text, dur, start=0.0):
    """Spread words across the segment by character length (used when engine gives no timings)."""
    words = text.split()
    if not words:
        return []
    weights = [len(w) + 2 for w in words]
    total = sum(weights)
    usable = max(dur - 0.1, 0.3)
    out, t = [], start + 0.05
    for w, wt in zip(words, weights):
        d = usable * wt / total
        out.append({"text": w, "start": t, "end": t + d})
        t += d
    return out


# ---------- engines ----------

def _edge(text, out_mp3, voice, rate):
    import edge_tts

    async def go():
        try:
            com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
        except TypeError:  # older edge-tts
            com = edge_tts.Communicate(text, voice, rate=rate)
        words = []
        with open(out_mp3, "wb") as f:
            async for ch in com.stream():
                if ch["type"] == "audio":
                    f.write(ch["data"])
                elif ch["type"] == "WordBoundary":
                    s = ch["offset"] / 1e7
                    words.append({"text": ch["text"], "start": s, "end": s + ch["duration"] / 1e7})
        return words

    return asyncio.run(go())


def _piper(text, out_wav, exe, model, rate=0):
    if not os.path.exists(exe):
        raise RuntimeError(f"Piper not found at {exe}. Download it (see README) or switch tts_engine.")
    if not os.path.exists(model):
        raise RuntimeError(f"Piper voice model not found at {model}.")
    speed = ["--length_scale", f"{1 / (1 + rate / 100):.3f}"] if rate else []  # +20% speed = shorter
    r = subprocess.run([exe, "--model", model, "--output_file", out_wav] + speed, input=text.encode("utf-8"),
                       capture_output=True, creationflags=ff._NO_WINDOW)
    if r.returncode != 0 or not os.path.exists(out_wav):
        raise RuntimeError("Piper failed: " + r.stderr.decode("utf-8", "ignore")[-500:])
    return []


def _sapi(text, out_wav, rate=0):
    try:
        import pyttsx3
    except ImportError:
        raise RuntimeError("pyttsx3 not installed. Run: pip install pyttsx3")
    eng = pyttsx3.init()
    eng.setProperty("rate", int(185 * (1 + rate / 100)))
    eng.save_to_file(text, out_wav)
    eng.runAndWait()
    return []


def _silent(text, out_wav):
    dur = max(1.2, len(text.split()) / 2.7 + 0.3)
    ff.run(["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=mono", "-t", f"{dur:.2f}", out_wav])
    return []


def _abs(base, p):
    full = p if os.path.isabs(p) else os.path.join(base, p)
    if not os.path.exists(full):  # older path (piper/...) -> look in tools/piper
        alt = os.path.join(paths.PIPER_DIR, os.path.basename(p))
        if os.path.exists(alt):
            return alt
    return full


def _rate_int(r):
    try:
        return int(str(r).replace("%", "").replace("+", ""))
    except ValueError:
        return 0


# ---------- main ----------

def make_voice(segments, workdir, cfg, base_dir):
    """segments: list of text. Returns (voice_wav_path, seg_times[(start,end)], words[{text,start,end,seg}])."""
    engine = cfg.get("tts_engine", "edge")
    pauses, rates = cfg.get("pauses") or [], cfg.get("rates") or []
    base_rate = _rate_int(cfg.get("voice_rate", "+0%"))
    parts, seg_times, words = [], [], []
    t = 0.0
    for i, text in enumerate(segments):
        spoken = re.sub(r"\s+", " ", text).strip()
        # per-part voice speed (in % added to the reel's speed) and extra pause after the part
        rate = base_rate + (int(rates[i]) if i < len(rates) and rates[i] else 0)
        gap = GAP + (float(pauses[i]) if i < len(pauses) and pauses[i] else 0.0)
        if engine == "edge":
            raw = os.path.join(workdir, f"seg{i}.mp3")
            w = _edge(spoken, raw, cfg["voice"], f"{rate:+d}%")
        elif engine == "piper":
            raw = os.path.join(workdir, f"seg{i}.wav")
            w = _piper(spoken, raw, _abs(base_dir, cfg["piper_exe"]), _abs(base_dir, cfg["piper_model"]), rate)
        elif engine == "sapi":
            raw = os.path.join(workdir, f"seg{i}.wav")
            w = _sapi(spoken, raw, rate)
        else:
            raw = os.path.join(workdir, f"seg{i}.wav")
            w = _silent(spoken, raw)

        # normalise every part to the same wav format so they join cleanly
        part = os.path.join(workdir, f"part{i}.wav")
        ff.run(["-i", raw, "-af", f"apad=pad_dur={gap:.2f}", "-ar", "44100", "-ac", "1", part])
        dur = ff.duration(part)
        speech_dur = dur - gap
        if not w:
            w = _estimate_words(spoken, speech_dur)
        for x in w:
            words.append({"text": x["text"], "start": t + x["start"], "end": t + x["end"], "seg": i})
        seg_times.append((t, t + dur))
        parts.append(part)
        t += dur

    listfile = os.path.join(workdir, "parts.txt")
    with open(listfile, "w", encoding="utf-8") as f:
        for p in parts:
            f.write(f"file '{os.path.basename(p)}'\n")
    voice = os.path.join(workdir, "voice.wav")
    ff.run(["-f", "concat", "-safe", "0", "-i", "parts.txt", "-c", "copy", "voice.wav"], cwd=workdir)
    return voice, seg_times, words


def test_voice(cfg, base_dir, workdir, text="Hi! This is how your reels will sound. Follow for more."):
    """Make a short sample with the current settings. Returns the wav path."""
    os.makedirs(workdir, exist_ok=True)
    voice, _, _ = make_voice([text], workdir, cfg, base_dir)
    return voice
