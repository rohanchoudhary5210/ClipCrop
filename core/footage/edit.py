"""Makes the video of a plan (edit.json): every shot on its own, then text, look and sound over all of them."""
import hashlib
import json
import math
import os
import re
import shutil
import wave
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .. import config, ff, paths
from . import beats, jobs, looks, media, plan

FPS, RATE = plan.FPS, 48000
BIT = RATE // FPS  # sound for one picture
FAST = ["-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "15", "-pix_fmt", "yuv420p", "-video_track_timescale", "30000"]
ZOOM = 0.08
SAME = "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709:chroma_location=left"  # every shot says the same (a photo
# wouldn't): where that changes FFmpeg begins to count anew, and pictures get lost


def make(folder, log=print):
    """{"video", "seconds", "pictures" (of every shot in the finished video), "notes"}. Raises plan.Wrong if the plan can't work."""
    job = jobs.load(folder)
    size = jobs.SHAPES[job["shape"]]
    try:
        with open(os.path.join(folder, "edit.json"), encoding="utf-8-sig") as f:
            todo = json.load(f)
    except OSError:
        raise plan.Wrong(f"there is no edit.json in {folder} yet")
    except ValueError as e:
        raise plan.Wrong(f"edit.json isn't valid JSON: {e}")
    if not isinstance(todo, dict):
        raise plan.Wrong('edit.json must be one object with "shots" in it')
    style = todo.get("text_style") or job["template"]["text"]["style"]
    if style not in looks.TEXTS:
        raise plan.Wrong(f"text_style must be one of {', '.join(looks.TEXTS)}")
    try:
        colour = looks.colour(todo.get("look") or job["template"]["look"], plan._number(todo, "look_strength", 0, 1.5, 1))
        volume = plan._number(todo, "music_volume", 0, 1, 0.9)
    except ValueError as e:
        raise plan.Wrong(str(e))
    track = _track(job, todo)
    clips = [_clip(n, p) for n, p in enumerate(job["files"], 1)]
    got = plan.shots(todo, clips, beats.find(track)["times"] if track else None)
    shots, notes = got["shots"], got["notes"]
    for s in shots:
        if s["clip"].get("gone"):
            raise plan.Wrong(f"clip {s['clip']['n']} isn't there any more: {s['clip']['file']}")

    work = media.room("shots", os.path.basename(folder))
    for old in paths.files(os.path.dirname(work)):  # the shots of one video take up to a gigabyte: only the last one's stay
        if old != os.path.basename(work):
            shutil.rmtree(os.path.join(os.path.dirname(work), old), ignore_errors=True)
    os.makedirs(work, exist_ok=True)
    log(f"Making {len(shots)} shots, {got['frames'] / FPS:.1f} s…")
    after = [plan.CUTS[s["cut"]] and min(plan.CUTS[s["cut"]][1], s["frames"], 2 * p["frames"]) for p, s in zip(shots, shots[1:])] + [None]
    with ThreadPoolExecutor(3) as pool:
        films = [_name(s, tail or 0, size) for s, tail in zip(shots, after)]
        new = {f: (s, tail or 0, size, work, f) for f, s, tail in zip(films, shots, after) if not os.path.exists(os.path.join(work, f + ".mov"))}
        list(pool.map(lambda x: _film(*x), new.values()))
        joins = [after[i - 1] and (films[i - 1], films[i], shots[i]["cut"], after[i - 1], shots[i]["frames"]) for i in range(1, len(shots))]
        each = list(dict.fromkeys(filter(None, joins)))
        made = dict(zip(each, pool.map(lambda j: _join(*j, work), each)))
        parts = [films[0]] + [made[j] if j else film for j, film in zip(joins, films[1:])]
        sounds = list(pool.map(_sound, shots))
    keep = {x + e for x in films + parts for e in (".mov", ".tail.mov")}
    for f in os.listdir(work):
        if f not in keep:
            os.remove(os.path.join(work, f))
    with wave.open(os.path.join(work, "own.wav"), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(RATE)
        for s in sounds:
            w.writeframes(s.tobytes())
    with open(os.path.join(work, "list.txt"), "w") as f:
        f.writelines(f"file '{p}.mov'\n" for p in parts)
    with open(os.path.join(work, "text.ass"), "w", encoding="utf-8") as f:
        f.write(looks.subtitles(got["texts"], style, size, FPS))
    log("Putting it together: look, text and sound…")
    done = _finish(work, got, colour, track, volume, any(s["sound"] for s in shots), todo.get("end") == "black")
    video = _place(folder, job, str(todo.get("title") or job["template"]["name"]), done)
    with open(video[:-4] + ".txt", "w", encoding="utf-8") as f:
        f.write(str(todo.get("caption") or todo.get("title") or "") + "\n")
    return {"video": video, "seconds": got["frames"] / FPS, "notes": notes, "pictures": _pictures(video, shots, folder)}


def _track(job, todo):
    path = paths.full(str(todo.get("music") or "")) or job["music"]
    if path == "none":
        return None
    if not path:
        raise plan.Wrong('choose the music: "music" in edit.json, from cli.py sounds')
    if not os.path.isfile(path):
        raise plan.Wrong(f"the music isn't there: {path}")
    return path


def _clip(n, path):
    if not os.path.exists(path):
        return {"n": n, "file": path, "gone": True, "seconds": 1e9, "fps": 30, "photo": False}
    f = media.facts(path)
    return {"n": n, "file": path, **{k: f[k] for k in ("seconds", "w", "h", "fps", "photo", "sound", "hdr", "lights")}}


def _key(*what):
    return hashlib.sha1(json.dumps(what, sort_keys=True).encode()).hexdigest()[:16]


def _name(s, tail, size):
    """What a shot's file is called: another name as soon as anything about it changes."""
    st = os.stat(s["clip"]["file"])
    return "s" + _key({k: v for k, v in s.items() if k not in ("start", "cut", "sound", "clip")}, s["clip"]["file"], st.st_size, st.st_mtime_ns, tail, size)


def _film(s, tail, size, work, name):
    """One shot as <name>.mov, and with a tail the pictures after its end, for the change to the next one."""
    (w, h), clip, n = size, s["clip"], s["frames"]
    if clip["photo"]:
        source, first = ["-loop", "1", "-framerate", str(FPS), "-t", f"{(n + tail) / FPS + 0.2:.3f}", "-i", clip["file"]], []
    else:
        more = tail / FPS * s["speed"] + 0.3  # beyond its end, if the clip goes on
        source = ["-ss", f"{s['from']:.3f}", "-t", f"{s['need'] + more:.3f}", "-i", clip["file"]]
        first = ["setpts=PTS-STARTPTS"]
    if clip["hdr"] or s["steady"]:
        first.append(f"scale={int(w * 1.15) // 2 * 2}:{int(h * 1.15) // 2 * 2}:force_original_aspect_ratio=increase:force_divisible_by=2:flags=lanczos")
    if clip["hdr"]:
        first.append(media.TONE)
    if s["steady"] and not clip["photo"]:
        ff.run(source + ["-an", "-vf", ",".join(first + [f"vidstabdetect=shakiness=7:accuracy=12:result={name}.trf"]), "-f", "null", "-"], cwd=work)
        first.append(f"vidstabtransform=input={name}.trf:smoothing=20:optzoom=1:interpol=bicubic")
    if not clip["photo"]:
        first.append(_speed(s))
    cover = (f"scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2:flags=lanczos:out_color_matrix=bt709:out_range=tv,"
             f"crop={w}:{h}:(iw-ow)*{s['focus']}:(ih-oh)*{s['focus']}")
    frame = cover if s["fit"] == "fill" else (
        f"split[x][y];[x]{cover},scale={w // 8}:{h // 8},gblur=sigma=6,scale={w}:{h}:flags=bicubic,eq=brightness=-0.12[bg];"
        f"[y]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos:out_color_matrix=bt709:out_range=tv[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2")
    chain = first + [f"fps={FPS}", frame] + _light(s) + _move(s["move"], n) + [f"setsar=1,format=yuv420p,{SAME},tpad=stop_mode=clone:stop_duration=3"]
    ends = f"split[a][b];[a]trim=end_frame={n}[v];[b]trim=start_frame={n}:end_frame={n + tail},setpts=PTS-STARTPTS[t]" if tail else f"trim=end_frame={n}[v]"
    out = ["-map", "[v]"] + FAST + [name + ".part.mov"] + (["-map", "[t]"] + FAST + [name + ".tail.mov"] if tail else [])
    ff.run(source + ["-filter_complex", "[0:v:0]" + ",".join(chain) + "," + ends] + out, cwd=work)
    os.replace(os.path.join(work, name + ".part.mov"), os.path.join(work, name + ".mov"))


def _speed(s):
    if not s["ramp"]:
        return f"setpts=PTS/{s['speed']}"
    length = s["frames"] / FPS  # the curve as 24 straight pieces: from a time in the clip to the time in the shot
    out = [length * i / 24 for i in range(25)]
    at = [plan.source_time(s, t) for t in out]
    pieces = [f"(clip(T,{a:.4f},{b:.4f})-{a:.4f})*{(d - c) / (b - a):.4f}" for a, b, c, d in zip(at, at[1:], out, out[1:])]
    return f"setpts='({'+'.join(pieces)}+max(T-{at[-1]:.4f},0)/{s['speed']})/TB'"


def _light(s):
    """A clip that came out darker or brighter than the others is brought a little closer to them. Night stays night."""
    lights = s["clip"]["lights"][int(s["from"]):int(s["from"] + s["need"]) + 1] or s["clip"]["lights"]
    light = float(np.mean(lights))
    if not 0.12 < light < 0.9:
        return []
    gamma = min(max(math.sqrt(math.log(light) / math.log(0.42)), 0.9), 1.3)
    return [f"eq=gamma={gamma:.3f}"] if abs(gamma - 1) > 0.04 else []


def _move(move, frames):
    """A slow zoom or pan. The perspective filter, because it moves by less than a pixel: zoompan and crop shake."""
    if move == "none":
        return []
    p, zoom, x, y = f"(on/{max(frames - 1, 1)})", f"{1 + ZOOM}", "0", "0"
    if move == "in":
        zoom = f"(1+{ZOOM}*{p})"
    elif move == "out":
        zoom = f"max(1,1+{ZOOM}*(1.2-{p}))"
    elif move == "punch":
        zoom = "(1+0.14*exp(-on/4))"
    elif move in ("left", "right"):
        x = f"clip(({p}*2-1)*{-1 if move == 'left' else 1},-1,1)"
    else:
        y = f"clip(({p}*2-1)*{-1 if move == 'up' else 1},-1,1)"
    dx, dy = f"(W-W/{zoom})/2", f"(H-H/{zoom})/2"
    left, top = f"{dx}*(1+{x})", f"{dy}*(1+{y})"
    right, bottom = f"(W-{dx}*(1-{x}))", f"(H-{dy}*(1-{y}))"
    return [f"perspective=x0='{left}':y0='{top}':x1='{right}':y1='{top}':x2='{left}':y2='{bottom}':x3='{right}':y3='{bottom}'"
            ":interpolation=cubic:eval=frame"]


def _join(before, name, cut, frames, length, work):
    """The shot with the change from the one before in its first pictures: the cut itself stays on the beat."""
    out = "j" + _key(before, name, cut, frames)
    if not os.path.exists(os.path.join(work, out + ".mov")):
        ff.run(["-i", before + ".tail.mov", "-i", name + ".mov", "-filter_complex",
                f"[0:v]settb=1/{FPS},setpts=N[a];[1:v]settb=1/{FPS},setpts=N[b];"
                f"[a][b]xfade=transition={plan.CUTS[cut][0]}:duration={frames / FPS:.4f}:offset=0,trim=end_frame={length},format=yuv420p,{SAME}[v]",
                "-map", "[v]", "-r", str(FPS)] + FAST + [out + ".part.mov"], cwd=work)
        os.replace(os.path.join(work, out + ".part.mov"), os.path.join(work, out + ".mov"))
    return out


def _sound(s):
    """The clip's own sound in this shot, exactly as long as its pictures."""
    out = np.zeros((s["frames"] * BIT, 2), "<i2")
    if not s["sound"] or not s["clip"].get("sound") or s["ramp"]:
        return out
    slow, tempo = s["speed"], []
    while slow < 0.5:  # atempo goes down to a half
        tempo.append("atempo=0.5")
        slow /= 0.5
    blocks = list(media.raw(["-ss", f"{s['from']:.3f}", "-t", f"{s['need']:.3f}", "-i", s["clip"]["file"], "-vn", "-af", ",".join(tempo + [f"atempo={slow}"]),
                             "-ac", "2", "-ar", str(RATE), "-f", "s16le", "-"], (BIT // 4, 2), "<i2"))
    if blocks:
        y = np.concatenate(blocks)[:len(out)] * float(s["sound"])
        edge = min(RATE // 25, len(y) // 2)  # no click at the cut
        y[:edge] *= np.linspace(0, 1, edge)[:, None]
        y[len(y) - edge:] *= np.linspace(1, 0, edge)[:, None]
        out[:len(y)] = y
    return out


def _finish(work, got, colour, track, volume, own, black):
    cfg = config.load_config()
    total = got["frames"] / FPS
    fonts = paths.FONTS.replace("\\", "/").replace(":", "\\:").replace("'", "")
    video = "[0:v]" + (colour + "," if colour else "") + f"ass=text.ass:fontsdir='{fonts}'"
    video += f",fade=t=out:st={max(total - 0.8, 0):.3f}:d=0.8" if black else ""
    args = ["-r", str(FPS), "-f", "concat", "-safe", "0", "-i", "list.txt", "-i", "own.wav"]
    level = "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]"
    if track:
        args += ["-ss", f"{got['music_start']:.3f}", "-i", track]
        music = (f"[2:a]aresample={RATE},aformat=channel_layouts=stereo,atrim=0:{total:.3f},volume={volume},afade=t=in:d=0.03,"
                 f"afade=t=out:st={max(total - 1.5, 0):.3f}:d=1.5")
        sound = f"{music},{level}" if not own else (  # the music goes down while the clip is heard
            f"{music}[m];[1:a]asplit[o][k];[m][k]sidechaincompress=threshold=0.03:ratio=4:attack=60:release=500[q];"
            f"[o][q]amix=inputs=2:duration=first:normalize=0,{level}")
    else:
        sound = f"[1:a]{level}" if own else "[1:a]anull[a]"
    quality, encoder = cfg.get("quality", "best"), ff.pick_encoder(cfg.get("encoder", "auto"))
    args += ["-filter_complex", f"{video},format=yuv420p,{SAME}[v];{sound}", "-map", "[v]", "-map", "[a]"]
    end = ["-r", str(FPS), "-c:a", "aac", "-b:a", ff.quality(quality)["audio"], "-ar", "48000", "-t", f"{total:.4f}", "-movflags", "+faststart", "done.mp4"]
    try:
        ff.run(args + ff.video_codec_args(encoder, q=quality) + end, cwd=work)
    except RuntimeError:
        if encoder != "h264_nvenc":
            raise
        ff.run(args + ff.video_codec_args("libx264", q=quality) + end, cwd=work)
    done = os.path.join(work, "done.mp4")
    if abs(media.probe(done)["seconds"] - total) > 0.2:
        raise RuntimeError(f"The video came out {media.probe(done)['seconds']:.1f} s long and not {total:.1f} s.")
    return done


def _place(folder, job, title, done):
    """Into the output folder. The next version of the same video replaces it."""
    name = re.sub(r"\s+", " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title)).strip(" .")[:60] or "My video"
    os.makedirs(paths.OUTPUT, exist_ok=True)
    names = [os.path.join(paths.OUTPUT, name + end) for end in [".mp4"] + [f" ({n}).mp4" for n in range(2, 1000)]]
    old = job.get("video")
    if old and os.path.exists(old):
        try:
            shutil.copyfile(done, old + ".new")
            os.replace(old + ".new", old)
            return old
        except OSError:  # it is being played
            if os.path.exists(old + ".new"):
                os.remove(old + ".new")
    video = next(n for n in names if not os.path.exists(n))
    shutil.copyfile(done, video)
    job["video"] = video
    jobs.save(folder, job)
    return video


def _pictures(video, shots, folder):
    """One picture of every shot of the finished video, for the AI to check its work."""
    with media.scratch() as tmp:
        big = 384 if len(shots) <= 24 else media.CELL
        middles = [s["start"] + s["frames"] // 2 for s in shots]
        ff.run(["-i", video, "-vf", f"select='{'+'.join(f'eq(n,{m})' for m in middles)}',{media.fit(big)}", "-fps_mode", "passthrough", "-q:v", "3",
                os.path.join(tmp, "p%04d.jpg")])
        cells = [(os.path.join(tmp, p), f"shot {i} · clip {s['clip']['n']} · {s['frames'] / FPS:.1f} s") for i, (p, s) in enumerate(zip(sorted(os.listdir(tmp)), shots), 1)]
        for old in os.listdir(folder):
            if re.fullmatch(r"check\d+\.jpg", old):
                os.remove(os.path.join(folder, old))
        return media.sheets(cells, folder, "check", *((4, 3, big) if big == 384 else ()))
