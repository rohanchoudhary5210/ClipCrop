"""What is in a clip: its length and shape, how sharp, bright and steady every second is, and small pictures of it for the AI."""
import contextlib
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import uuid

import numpy as np

from .. import ff, paths, thumbs
from ..captions import _esc

VIDEOS = thumbs.VIDEO_EXT + (".m4v", ".mts", ".m2ts", ".3gp")
PHOTOS = (".jpg", ".jpeg", ".png", ".webp")
CELL = 256  # pixels of one small picture
RATE, SMALL = 10, 192  # looked at 10 times a second, at 192 x 192
HDR = ("arib-std-b67", "smpte2084")
TONE = ("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv,"
        "format=yuv420p")  # HDR phones: without this their colours come out grey


def fit(size):
    return f"scale={size}:{size}:force_original_aspect_ratio=decrease,pad={size}:{size}:(ow-iw)/2:(oh-ih)/2,setsar=1"


def probe(path):
    exe = ff.find("ffprobe")
    if not exe:
        raise RuntimeError("ffprobe not found (comes with FFmpeg).")
    r = subprocess.run([exe, "-v", "error", "-read_intervals", "%+#1", "-show_frames", "-show_streams", "-show_format", "-of", "json", path],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=ff._NO_WINDOW)
    try:
        d = json.loads(r.stdout)
        v = next(s for s in d["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic"))
        w, h = int(v["width"]), int(v["height"])
    except (ValueError, KeyError, StopIteration):
        raise RuntimeError(f"{os.path.basename(path)} can't be read as a video or photo")
    photo = path.lower().endswith(PHOTOS)
    side = v.get("side_data_list", []) + [s for f in d.get("frames", []) if f.get("media_type") == "video" for s in f.get("side_data_list", [])]
    if any(round(float(s["rotation"])) % 180 for s in side if "rotation" in s):
        w, h = h, w
    top, _, bottom = str(v.get("avg_frame_rate") or "0/1").partition("/")
    fps = float(top) / float(bottom) if float(bottom or 0) else 0.0
    form = d.get("format", {})
    seconds = 0.0 if photo else min(float(x) for x in (v.get("duration"), form.get("duration")) if x) if v.get("duration") or form.get("duration") else 0.0
    if not photo and seconds <= 0:
        raise RuntimeError(f"{os.path.basename(path)} has no length, it may be damaged")
    try:
        when = datetime.datetime.fromisoformat(form["tags"]["creation_time"].replace("Z", "+00:00")).astimezone()
    except (KeyError, ValueError):
        when = datetime.datetime.fromtimestamp(os.path.getmtime(path))
    return {"seconds": round(seconds, 3), "w": w, "h": h, "fps": 0.0 if photo else round(fps, 3), "photo": photo,
            "sound": any(s["codec_type"] == "audio" for s in d["streams"]), "hdr": v.get("color_transfer") in HDR,
            "when": when.strftime("%Y-%m-%d %H:%M")}


def room(*names):
    """Where the working files are: inside ClipCrop's own folder, because Antigravity's commands may write nowhere else."""
    return os.path.join(paths.DATA, "footage", *names)


@contextlib.contextmanager
def scratch():
    """A new folder for one job, gone afterwards. Not tempfile's: that opens for one Windows user only, and Antigravity's commands run as another."""
    folder = room(uuid.uuid4().hex[:12])
    os.makedirs(folder)
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _cache(path, kind):
    st = os.stat(path)
    key = f"{os.path.abspath(path)}|{st.st_size}|{st.st_mtime_ns}|{kind}"
    return room("clips", hashlib.sha1(key.encode("utf-8")).hexdigest()[:20])


def raw(args, shape, dtype=np.uint8):
    """FFmpeg's output read piece by piece, so a long clip doesn't have to fit in the memory."""
    p = subprocess.Popen([ff.ffmpeg_path(), "-nostdin", "-hide_banner", "-loglevel", "error", "-y"] + args, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, creationflags=ff._NO_WINDOW)
    size = int(np.prod(shape)) * np.dtype(dtype).itemsize
    try:
        while len(data := p.stdout.read(size)) == size:
            yield np.frombuffer(data, dtype).reshape(shape)
    finally:
        p.stdout.close()
        p.wait()


def pcm(path, rate):
    parts = [np.frombuffer(b.tobytes(), "<i2") for b in raw(["-i", path, "-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"], (rate // 10,), "<i2")]
    return np.concatenate(parts).astype(np.float32) / 32768 if parts else np.zeros(0, np.float32)


def cuts(diffs, rate, least):
    """Where a cut is in a row of differences between one picture and the next: much more than around it."""
    d, out = np.asarray(diffs, dtype=float), []
    near = max(int(rate * 0.4), 2)
    for i in range(1, len(d)):
        around = np.concatenate([d[max(i - near, 1):i], d[i + 1:i + 1 + near]])
        if d[i] > least and d[i] > 3.5 * np.median(around) + 0.01 and d[i] == d[max(i - 2, 0):i + 3].max():
            out.append(i / rate)
    return out


def _measure(path, f, folder):
    """The numbers of every second, and the small pictures."""
    step = 1 if f["photo"] else max(min(3, f["seconds"] / 2), f["seconds"] / 24)
    tone = TONE + "," if f["hdr"] else ""
    args = ["-i", path, "-filter_complex",
            f"[0:v:0]split[a][b];[a]select='isnan(prev_selected_t)+gt(floor(t/{step}),floor(prev_selected_t/{step}))',{fit(CELL)},{tone}format=yuvj420p[j];"
            f"[b]fps={RATE},scale={SMALL}:{SMALL}:flags=area,format=gray[g]", "-map", "[j]", "-fps_mode", "passthrough", "-q:v", "3",
            os.path.join(folder, "p%03d.jpg"), "-map", "[g]", "-f", "rawvideo", "-"]
    window = np.outer(np.hanning(SMALL), np.hanning(SMALL)).astype(np.float32)
    light, sharp, shift, diff, before, spectrum = [], [], [], [], None, None
    for g in raw(args, (SMALL, SMALL)):
        g = g.astype(np.float32) / 255
        edges = np.abs(4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]).mean()
        light.append(float(g.mean()))
        sharp.append(float(edges / (g.std() + 0.02)))
        now = np.fft.rfft2((g - g.mean()) * window)
        diff.append(0.0 if before is None else float(np.abs(g - before).mean()))
        shift.append((0.0, 0.0) if before is None else _shift(now, spectrum))
        before, spectrum = g, now
    if not light:
        raise RuntimeError(f"{os.path.basename(path)} can't be read as a video or photo")
    move, cut = np.array(shift), cuts(diff, RATE, 0.12)
    for i in (round(t * RATE) for t in cut):  # a cut inside the clip isn't a shake
        move[max(i - 1, 0):i + 2] = np.median(move[max(i - 4, 0):i + 5], axis=0)
    smooth = np.stack([np.convolve(np.pad(m, 2, "edge"), np.ones(5) / 5, "valid") for m in move.T], 1)
    shake = np.hypot(*(move - smooth).T) * 100 / SMALL  # in hundredths of the picture
    calm = lambda v: [round(float(np.mean(np.sort(v[i:i + RATE])[:-2] if len(v[i:i + RATE]) > 4 else v[i:i + RATE])), 3) for i in range(0, len(v), RATE)]
    second = lambda v: [round(float(np.mean(v[i:i + RATE])), 3) for i in range(0, len(v), RATE)]
    pictures = sorted(n for n in os.listdir(folder) if n.startswith("p"))
    return {"light": round(float(np.mean(light)), 3), "lights": second(light), "sharp": second(sharp), "shake": calm(shake),
            "cuts": [round(t, 1) for t in cut], "pictures": [[n, round(i * step, 1)] for i, n in enumerate(pictures)]}


def _shift(a, b):
    """How far the picture moved, in pixels (x, y), from the spectra of two pictures."""
    cross = a * np.conj(b)
    peak = np.fft.irfft2(cross / (np.abs(cross) + 1e-6), (SMALL, SMALL))
    y, x = np.unravel_index(np.argmax(peak), peak.shape)
    if peak[y, x] < 0.04:
        return 0.0, 0.0  # nothing in common: a cut, a flash or an empty picture

    def between(l, m, r):  # the top lies between two pixels
        d = l - 2 * m + r
        return float(np.clip(0.5 * (l - r) / d, -0.5, 0.5)) if d else 0.0
    dx = x + between(peak[y, x - 1], peak[y, x], peak[y, (x + 1) % SMALL])
    dy = y + between(peak[y - 1, x], peak[y, x], peak[(y + 1) % SMALL, x])
    return tuple(v - SMALL if v > SMALL / 2 else v for v in (dx, dy))


def _look(path, folder, new):
    f = probe(path)
    f.update(_measure(path, f, new))
    f["loud"] = None
    if f["sound"] and not f["photo"]:
        y = pcm(path, 8000)
        if len(y):
            f["loud"] = round(20 * float(np.log10(np.sqrt(np.mean(y ** 2)) + 1e-6)))
        else:
            f["sound"] = False
    with open(os.path.join(new, "facts.json"), "w", encoding="utf-8") as h:
        json.dump(f, h)
    with contextlib.suppress(OSError):  # the other one was first
        os.rename(new, folder)


def facts(path):
    """Everything about one clip. Kept by file: the second time is instant."""
    folder = _cache(path, "clip5")
    kept = os.path.join(folder, "facts.json")
    if not os.path.exists(kept):
        os.makedirs(os.path.dirname(folder), exist_ok=True)
        with scratch() as new:  # the window and the AI's command can look at the same clip at once
            _look(path, folder, new)
    with open(kept, encoding="utf-8") as h:
        f = json.load(h)
    f["pictures"] = [(os.path.join(folder, n), t) for n, t in f["pictures"]]
    return f


def spans(f):
    """{"good", "shaky", "dark", "bright", "soft"}: lists of (from, to) in seconds."""
    if f["photo"]:
        return {}
    usual = float(np.median(f["sharp"]))
    kinds = []
    for light, sharp, shake in zip(f["lights"], f["sharp"], f["shake"]):
        kinds.append("dark" if light < 0.13 else "bright" if light > 0.93 else "shaky" if shake > 0.9 else "soft" if sharp < 0.55 * usual else "good")
    out = {k: [] for k in ("good", "shaky", "dark", "bright", "soft")}
    for i, k in enumerate(kinds):
        end = min(i + 1, round(f["seconds"], 1))
        if out[k] and out[k][-1][1] == i:
            out[k][-1] = (out[k][-1][0], end)
        elif end > i:
            out[k].append((i, end))
    return out


def zoom(path, start, end, folder, name, many=12):
    """Bigger pictures of one part of a clip."""
    f = facts(path)
    end = min(max(end, start + 0.2), f["seconds"]) if not f["photo"] else start + 1
    start = min(max(start, 0), max(end - 0.2, 0))
    size, step = 384, (end - start) / many
    with scratch() as tmp:
        place = [] if f["photo"] else ["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}"]
        ff.run(place + ["-i", path, "-vf", f"select='isnan(prev_selected_t)+gt(floor(t/{step}),floor(prev_selected_t/{step}))',{fit(size)}"
                        + ("," + TONE if f["hdr"] else ""), "-fps_mode", "passthrough", "-frames:v", str(many), "-q:v", "3", os.path.join(tmp, "p%03d.jpg")])
        cells = [(os.path.join(tmp, n), f"{start + i * step:.1f}") for i, n in enumerate(sorted(os.listdir(tmp)))]
        return sheets(cells, folder, name, cols=4, rows=3, size=size)[0]


def sheets(cells, folder, name, cols=6, rows=6, size=CELL):
    """Pages of small pictures with a label on each. cells: [(picture, label)], every picture size x size."""
    os.makedirs(folder, exist_ok=True)
    pages = []
    for p in range(0, len(cells), cols * rows):
        part = cells[p:p + cols * rows]
        deep = -(-len(part) // cols)  # the last page is only as long as it has to be
        out = os.path.join(folder, f"{name}{len(pages) + 1}.jpg")
        lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {cols * size}", f"PlayResY: {deep * size}", "", "[V4+ Styles]",
                 "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, "
                 "MarginL, MarginR, MarginV, Encoding", "Style: L,Arial,22,&H00FFFFFF,&H30000000,&H30000000,-1,3,4,0,7,0,0,0,1", "", "[Events]",
                 "Format: Layer, Start, End, Style, Text"]
        lines += [f"Dialogue: 0,0:00:00.00,9:00:00.00,L,{{\\pos({i % cols * size + 6},{i // cols * size + 6})}}{_esc(text)}" for i, (_, text) in enumerate(part)]
        listed = os.path.join(folder, f"{name}.txt")
        labels = os.path.join(folder, f"{name}.ass")
        with open(labels, "w", encoding="utf-8") as h:
            h.write("\n".join(lines) + "\n")
        with open(listed, "w", encoding="utf-8") as h:
            h.writelines("file '" + os.path.abspath(j).replace("\\", "/").replace("'", "'\\''") + "'\nduration 1\n" for j, _ in part)
        ff.run(["-f", "concat", "-safe", "0", "-i", f"{name}.txt", "-vf", f"tile={cols}x{deep},ass={name}.ass", "-frames:v", "1", "-q:v", "4",
                os.path.abspath(out)], cwd=folder)
        os.remove(listed)
        os.remove(labels)
        pages.append(out)
    return pages
