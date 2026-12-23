"""Turns a script into a finished 1080x1920 reel."""
import datetime
import os
import random
import shutil

from . import captions, ff, library, paths, style, tts, visuals

W, H = 1080, 1920
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".ogg", ".aac", ".flac")


def _segment_clip(vis, dur, idx, out, cfg, enc):
    fps = int(cfg.get("fps", 30))
    frames = max(int(dur * fps), 1)
    zoom = float(cfg.get("zoom_amount", 0.08))
    amts = cfg.get("zoom_amts") or []  # per part zoom strength (0..0.25), empty = reel default
    if idx < len(amts) and amts[idx] not in (None, ""):
        zoom = max(0.0, min(float(amts[idx]), 0.25))
    zooms = cfg.get("zooms") or []
    mode = zooms[idx] if idx < len(zooms) and zooms[idx] in ("in", "out", "off") else ("in" if idx % 2 == 0 else "out")
    if mode == "off":
        zoom = 0.0
    # zoom in or out across the part (by default they alternate so cuts feel alive)
    z = f"1+{zoom}*on/{frames}" if mode == "in" else f"1+{zoom}*(1-on/{frames})"
    q = cfg.get("quality", "best")
    # a bigger working image = smoother zoom (less pixel stepping) and a sharper result
    factor = {"standard": 1.25, "high": 1.5}.get(q, 1.75)
    big_w, big_h = int(W * factor) // 2 * 2, int(H * factor) // 2 * 2
    flags = ":flags=lanczos" if q != "standard" else ""
    fits = cfg.get("fits") or []
    fit = fits[idx] if idx < len(fits) and fits[idx] in ("fill", "blur") else cfg.get("clip_fit", "fill")
    zoom_tail = (f"fps={fps},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={fps},"
                 f"eq=brightness=-0.05:saturation=1.08,setsar=1,format=yuv420p")
    if fit == "blur" and vis["type"] != "color":
        # whole clip visible (e.g. a landscape video), on a blurred, darker copy of itself filling the frame
        chain = (f"split[a][b];[a]scale={big_w}:{big_h}:force_original_aspect_ratio=increase,crop={big_w}:{big_h},"
                 f"boxblur=40:4,eq=brightness=-0.12[bg];"
                 f"[b]scale={big_w}:{big_h}:force_original_aspect_ratio=decrease{flags}[fg];"
                 f"[bg][fg]overlay=(W-w)/2:(H-h)/2," + zoom_tail)
    else:
        chain = (f"scale={big_w}:{big_h}:force_original_aspect_ratio=increase{flags},crop={big_w}:{big_h},"
                 + zoom_tail)
    if vis["type"] == "video":
        ss = ["-ss", f"{float(vis.get('start') or 0):.2f}"] if vis.get("start") else []
        src = ["-stream_loop", "-1"] + ss + ["-i", vis["path"]]
    elif vis["type"] == "image":
        src = ["-loop", "1", "-framerate", str(fps), "-i", vis["path"]]
    else:
        src = ["-f", "lavfi", "-i", f"color=c={vis['color']}:s={W}x{H}:r={fps}"]
    args = src + ["-t", f"{dur:.3f}", "-vf", chain, "-an", "-frames:v", str(frames)] \
        + ff.video_codec_args(enc, final=False, q=q) + [out]
    ff.run(args)


def _pick_music(cfg, log):
    choice = str(cfg.get("music") or "").strip()
    if choice.lower() == "none":
        return None
    if choice:
        p = paths.full(choice)
        if os.path.exists(p):
            return p
        log(f"  music file not found ({choice}) - using a random track")
    music = [os.path.join(paths.MUSIC, m) for m in paths.files(paths.MUSIC) if m.lower().endswith(AUDIO_EXT)]
    return random.choice(music) if music else None


PER_PART = ("backgrounds", "bg_starts", "zooms", "pauses", "rates", "zoom_amts", "cap_ys", "cap_hide", "fits",
            "raw_takes", "voices", "pitches", "say")


def make_preview(script, idx, cfg, secrets, log=print):
    """Quick preview: only part idx (0 = hook), Standard quality, saved in the temp folder - nothing is added
    to your output folder or reel list. Returns the video path."""
    parts = [script["hook"]] + list(script.get("lines", [])) + ([script["cta"]] if script.get("cta") else [])
    idx = max(0, min(idx, len(parts) - 1))
    st = dict(script.get("style") or {})
    for k in PER_PART:  # keep only this part's per-part settings
        if isinstance(st.get(k), list):
            st[k] = [st[k][idx]] if idx < len(st[k]) else []
    if idx != 0:
        st["show_hook_text"] = False
    sub = {"id": "preview", "hook": parts[idx], "lines": [], "cta": "", "keywords": script.get("keywords", []),
           "caption": "", "style": st}
    out_dir = os.path.join(paths.CACHE, "previews")
    os.makedirs(out_dir, exist_ok=True)
    return make_reel(sub, dict(cfg, quality="standard"), secrets, log, out_dir=out_dir, record=False)


def line_timings(script, cfg, secrets, log=print, voice_out=None, face_out=None):
    """Make the reel's voice only and return when each part plays, so a coded animation can be made to fit it:
    [{part, text, start, end, duration, words: [{text, at, end}]}] (word times are from the part's start).
    A part's background clip plays for exactly `duration` seconds in the finished reel.
    voice_out: also copy the voice to this path. face_out: and his own video, cut to match it, if he recorded one."""
    sid = script["id"]
    cfg = style.effective(script, cfg, log)
    segments = [script["hook"]] + list(script["lines"]) + ([script["cta"]] if script.get("cta") else [])
    work = os.path.join(paths.WORK, sid + "-timing")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    kept = list(range(len(segments)))
    if cfg.get("mode") == "raw":
        from .raw import render as raw_render
        voice, seg_times, words, base, kept = raw_render.make_raw(script, cfg, work, log)
        if base and face_out:  # small enough for the browser, with a key frame every second to jump to
            ff.run(["-i", base, "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-g", "30", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", face_out])
        if voice_out:  # phones record quietly, and the music's volume is set for a normal voice
            even = os.path.join(work, "even.wav")
            ff.run(["-i", voice, "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "44100", "-ac", "1", even])
            voice = even
    else:
        voice, seg_times, words = tts.make_voice(segments, work, cfg, paths.HOME)
    if voice_out:  # a Studio project keeps the exact voice these timings came from
        os.makedirs(os.path.dirname(voice_out), exist_ok=True)
        shutil.copyfile(voice, voice_out)
    out = []
    for n, (i, (s, e)) in enumerate(zip(kept, seg_times)):
        out.append({"part": i, "text": segments[i], "start": round(s, 3), "end": round(e, 3),
                    "duration": round(e - s, 3),
                    "words": [{"text": w["text"], "at": round(w["start"] - s, 3), "end": round(w["end"] - s, 3)}
                              for w in words if w.get("seg") == n]})
    return out


def make_reel(script, cfg, secrets, log=print, out_dir=None, record=True):
    sid = script["id"]
    cfg = style.effective(script, cfg, log)
    segments = [script["hook"]] + list(script["lines"]) + ([script["cta"]] if script.get("cta") else [])
    work = os.path.join(paths.WORK, sid)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    enc = ff.pick_encoder(cfg.get("encoder", "auto"))

    base, kept = None, range(len(segments))
    if cfg.get("mode") == "raw":  # your recording is the voice (and, except for My voice, the video)
        from .raw import render as raw_render

        log(f"[{sid}] your recording ({cfg.get('layout') or 'voice'})...")
        voice, seg_times, words, base, kept = raw_render.make_raw(script, cfg, work, log)
        segments = [segments[i] for i in kept]
        for k in PER_PART:  # per-part settings follow their part when a line wasn't found
            if isinstance(cfg.get(k), list):
                cfg[k] = [cfg[k][i] if i < len(cfg[k]) else None for i in kept]
    else:
        log(f"[{sid}] voice ({cfg.get('tts_engine')})...")
        voice, seg_times, words = tts.make_voice(segments, work, cfg, paths.HOME)
    total = ff.duration(voice)
    if total > 89:
        log(f"  warning: reel is {total:.0f}s (Facebook reels max 90s). Shorten the script.")

    if base is None:
        log(f"[{sid}] visuals ({cfg.get('visual_source')})...")
        vis = visuals.pick(len(segments), script.get("keywords"), cfg, secrets, log, files=cfg.get("backgrounds"),
                           starts=cfg.get("bg_starts"))

        log(f"[{sid}] cutting {len(segments)} segments (encoder: {enc}, quality: {cfg.get('quality', 'best')})...")
        listfile = os.path.join(work, "video.txt")
        with open(listfile, "w", encoding="utf-8") as f:
            for i, ((s, e), v) in enumerate(zip(seg_times, vis)):
                out = os.path.join(work, f"v{i}.mp4")
                _segment_clip(v, e - s, i, out, cfg, enc)
                f.write(f"file 'v{i}.mp4'\n")
        ff.run(["-f", "concat", "-safe", "0", "-i", "video.txt", "-c", "copy", "base.mp4"], cwd=work)

    log(f"[{sid}] captions + music...")
    captions.build(words, seg_times, script["hook"], total, cfg, os.path.join(work, "subs.ass"))
    # absolute path (works when the fonts folder is on another drive); ':' must be escaped for FFmpeg
    fontsdir = paths.FONTS.replace("\\", "/").replace(":", "\\:").replace("'", "")

    track = _pick_music(cfg, log)
    stamp = datetime.date.today().strftime("%Y%m%d")
    out_mp4 = os.path.join(out_dir or paths.OUTPUT, f"{stamp}_{sid}.mp4")

    args = ["-i", "base.mp4", "-i", "voice.wav"]
    vf = f"[0:v]ass=subs.ass:fontsdir='{fontsdir}'[v]"
    voice_f = "[1:a]loudnorm=I=-15:TP=-1.5:LRA=11,aresample=44100[vo]"
    if track:
        log(f"  music: {os.path.basename(track)}")
        args += ["-stream_loop", "-1", "-i", track]
        vol = float(cfg.get("music_volume", 0.12))
        fade_st = max(total - 1.5, 0)
        af = (f"{voice_f};[2:a]aresample=44100,volume={vol},afade=t=out:st={fade_st:.2f}:d=1.5[m];"
              f"[vo][m]amix=inputs=2:duration=first:normalize=0[a]")
    else:
        log("  no music - voice only")
        af = voice_f.replace("[vo]", "[a]")
    q = cfg.get("quality", "best")
    args += ["-filter_complex", f"{vf};{af}", "-map", "[v]", "-map", "[a]"]
    tail = ["-r", str(cfg.get("fps", 30)), "-c:a", "aac", "-b:a", ff.quality(q)["audio"], "-ar", "48000",
            "-t", f"{total:.3f}", "-movflags", "+faststart", out_mp4]
    try:
        ff.run(args + ff.video_codec_args(enc, final=True, q=q) + tail, cwd=work)
    except RuntimeError:
        if enc != "h264_nvenc":
            raise
        log("  GPU encoder couldn't use these quality settings - finishing on the CPU instead")
        ff.run(args + ff.video_codec_args("libx264", final=True, q=q) + tail, cwd=work)

    shutil.rmtree(work, ignore_errors=True)
    if not record:  # quick preview: no caption file, no reel-list entry
        log(f"[{sid}] done -> {os.path.basename(out_mp4)} ({total:.1f}s)")
        return out_mp4
    caption = script.get("caption") or script["hook"]
    with open(out_mp4[:-4] + ".txt", "w", encoding="utf-8") as f:
        f.write(caption + "\n")
    captions.build_srt(words, seg_times, cfg, out_mp4[:-4] + ".srt")  # subtitles for YouTube / Facebook
    library.set_state(sid, status="made", video=out_mp4, error="", duration=round(total, 1),
                      voice=cfg.get("voice") if cfg.get("tts_engine") == "edge" else cfg.get("tts_engine"),
                      music=os.path.basename(track) if track else "",
                      made_at=datetime.datetime.now().isoformat(timespec="seconds"))
    from .studio import clcp  # it needs this module
    clcp.beside(out_mp4, clcp.save_frames, script, cfg, {
        "backgrounds": {} if base else {i: v["path"] for i, v in zip(kept, vis) if v.get("path")}, "music": track,
        "recording": cfg.get("recording") if cfg.get("mode") == "raw" else "",
        "facecam": cfg.get("facecam") if cfg.get("mode") == "raw" and cfg.get("layout") == "split" else ""}, log=log)
    log(f"[{sid}] done -> {os.path.basename(out_mp4)} ({total:.1f}s)")
    return out_mp4
