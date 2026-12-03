"""Small PNG thumbnails (Tk can show PNG) for videos and images, cached in cache/thumbs."""
import hashlib
import os

from . import ff, paths

DIR = os.path.join(paths.CACHE, "thumbs")
os.makedirs(DIR, exist_ok=True)
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".avi")


def get(path, w, h, at=1.2):
    """Return a cached PNG of `path` cropped to w x h, or None if it can't be made."""
    if not path or not os.path.exists(path):
        return None
    os.makedirs(DIR, exist_ok=True)  # may have been cleared (Settings -> Clear temporary files)
    key = f"{os.path.abspath(path)}|{os.path.getmtime(path)}|{w}x{h}|{at}"
    out = os.path.join(DIR, hashlib.sha1(key.encode("utf-8")).hexdigest()[:16] + ".png")
    if os.path.exists(out):
        return out
    vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    src = ["-ss", str(at), "-i", path] if path.lower().endswith(VIDEO_EXT) else ["-i", path]
    try:
        ff.run(src + ["-frames:v", "1", "-vf", vf, out])
    except Exception:
        if path.lower().endswith(VIDEO_EXT):  # very short clip: take the first frame
            try:
                ff.run(["-i", path, "-frames:v", "1", "-vf", vf, out])
            except Exception:
                return None
        else:
            return None
    return out if os.path.exists(out) else None
