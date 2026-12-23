"""Turn a recording of the script into the reel's voice track (and, except for My voice, its video).

Returns the same pieces tts.make_voice gives faceless reels, so captions, music and encoding stay shared.
"""

import os

from core import ff
from core.raw import tidy
from core.raw.cache import words_for
from core.raw.transcribe import has_audio
from core.raw.match import caption_words, match_script, pick, span

W, H = 1080, 1920
TOP = 1152  # split layout: the screen gets the top 60%, the face cam the bottom 768 px
LAYOUTS = ("voice", "split", "screen", "me")
NOT_FOUND = "No script line was found in the recording. Check that you read this script."


def video_filter(layout: str, has_facecam: bool, fps: int = 30) -> str:
    """filter_complex producing [v] at 1080x1920. Input 0 is the recording, input 1 the face cam (split)."""
    # start_time, tpad: a cut between two frames of the recording must not make its piece a frame shorter than its sound
    tail = f"setsar=1,fps={fps}:start_time=0,tpad=stop_mode=clone:stop_duration=0.2,format=yuv420p[v]"
    fit_blur = ("split[a][b];[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=40:4,"
                "eq=brightness=-0.12[bg];[b]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];"
                "[bg][fg]overlay=(W-w)/2:(H-h)/2")
    if layout == "me":
        return f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},{tail}"
    if layout == "screen":
        return "[0:v]" + fit_blur.format(w=W, h=H) + "," + tail
    if layout == "split":
        if not has_facecam:
            raise RuntimeError("The Split layout needs a face cam file. Pick one, or choose Screen + face.")
        bottom = H - TOP
        # the screen stays whole (fitted on a blurred copy) so its text is readable; the face cam fills its box
        # and holds its last frame if it is shorter than the recording
        return ("[0:v]" + fit_blur.format(w=W, h=TOP) + "[top];"
                f"[1:v]scale={W}:{bottom}:force_original_aspect_ratio=increase,crop={W}:{bottom},"
                "tpad=stop_mode=clone:stop=-1[bot];[top][bot]vstack," + tail)
    raise ValueError(f"Unknown layout: {layout}")


def _choice(cfg: dict, i: int) -> dict:
    takes = cfg.get("raw_takes") or []
    got = takes[i] if i < len(takes) and isinstance(takes[i], dict) else {}
    return {"take": got.get("take"), "in": float(got.get("in") or 0), "out": float(got.get("out") or 0)}


def _in_reel(at: float, shown: list[tuple[float, float, float]]) -> float:
    """When a moment of the recording comes in the reel (a moment that was cut out: at the cut).
    shown: (start in the recording, start in the reel, length) of each stretch of the line."""
    for start, t, length in reversed(shown):
        if at >= start:
            return t + min(at - start, length)
    return shown[0][1]


def make_raw(script: dict, cfg: dict, work: str, log) -> tuple:
    """(voice_wav, seg_times, words, base_mp4 or None, kept part indices)."""
    recording = cfg.get("recording") or ""
    if not os.path.exists(recording):
        raise RuntimeError("Pick the recording of this script first.")
    layout = cfg.get("layout") or "voice"
    facecam = cfg.get("facecam") or ""
    has_cam = bool(facecam) and os.path.exists(facecam)
    vf = None if layout == "voice" else video_filter(layout, has_cam, int(cfg.get("fps", 30)))
    if vf and not has_audio(recording, "v"):
        raise RuntimeError("This recording has no picture (audio only). Choose the My voice layout, or pick the "
                           "video file.")
    heard = words_for(recording)
    parts = [script["hook"], *script.get("lines", []), *([script["cta"]] if script.get("cta") else [])]

    # what was heard for each part, where that is spelled differently from the script ("imel" for "Email")
    said = cfg.get("raw_heard") or parts
    if len(said) != len(parts):  # lines were added or removed since
        said = parts
    # a pause in a screen recording can be there to look at something
    loud = tidy.sounds(recording) if layout in ("voice", "me") and cfg.get("raw_tidy", True) else []
    pieces, kept, saved = [], [], 0.0
    for i, (part, takes) in enumerate(zip(parts, match_script(said, heard))):
        c = _choice(cfg, i)
        take = pick(takes, c["take"])
        if take is None:
            log(f"  ⚠ not found in the recording, left out: {part}")
            continue
        start, end = span(take, heard, c["in"], c["out"])
        cuts = tidy.spans(start, end, take, part, heard, loud) if loud else [(start, end)]
        if c["in"]:  # he set this edge himself
            cuts[0] = (start, cuts[0][1])
        if c["out"]:
            cuts[-1] = (cuts[-1][0], end)
        saved += end - start - sum(b - a for a, b in cuts)
        pieces.append((part, take, start, end, cuts))
        kept.append(i)
    if not pieces:
        raise RuntimeError(NOT_FOUND)
    if saved >= 0.1:
        log(f"  umms and long pauses cut out: {saved:.1f} s")

    enc = ff.pick_encoder(cfg.get("encoder", "auto"))
    q = cfg.get("quality", "best")
    cam_len = ff.duration(facecam) if vf and layout == "split" else 0.0
    offset = float(cfg.get("facecam_offset") or 0)
    seg_times, words, t, n = [], [], 0.0, 0
    fps = int(cfg.get("fps", 30))
    for part, take, start, end, cuts in pieces:
        begun, shown = t, []
        for a, b in cuts:
            dur = max(round((b - a) * fps), 1) / fps  # whole frames for audio too, or lips drift piece by piece
            args = ["-ss", f"{a:.3f}", "-t", f"{dur:.3f}", "-i", recording]
            if vf and layout == "split":
                cam_at = min(max(a + offset, 0.0), max(cam_len - 0.1, 0.0))  # past its end: hold the last frame
                args += ["-ss", f"{cam_at:.3f}", "-i", facecam]
            if vf:  # audio and video of a piece come from one input with the same timestamps, so they stay in sync
                args += ["-filter_complex", vf, "-map", "[v]", "-t", f"{dur:.3f}"] \
                    + ff.video_codec_args(enc, final=False, q=q) + [f"v{n}.mp4"]
            args += ["-map", "0:a:0", "-ac", "1", "-ar", "44100", "-t", f"{dur:.3f}", f"part{n}.wav"]
            ff.run(args, cwd=work)
            length = ff.duration(os.path.join(work, f"part{n}.wav"))
            shown.append((a, t, length))
            t += length
            n += 1
        said = begun
        for w in caption_words(part, take, heard):
            if w.end <= start or w.start >= end:  # nudged out of the take
                continue
            # a word whose whole time was in a cut (the speech engine's times aren't exact) is shown for a moment
            at = max(_in_reel(w.start, shown), said)
            said = min(max(_in_reel(w.end, shown), at + 0.04), t)
            if said > at:
                words.append({"text": w.text, "start": at, "end": said, "seg": len(seg_times)})
        seg_times.append((begun, t))

    count = n

    def join(name, pattern):
        with open(os.path.join(work, name + ".txt"), "w", encoding="utf-8") as f:
            f.writelines(f"file '{pattern.format(n)}'\n" for n in range(count))
        out = name + os.path.splitext(pattern)[1]
        ff.run(["-f", "concat", "-safe", "0", "-i", name + ".txt", "-c", "copy", out], cwd=work)
        return os.path.join(work, out)

    voice = join("voice", "part{}.wav")
    base = join("base", "v{}.mp4") if vf else None
    return voice, seg_times, words, base, kept
