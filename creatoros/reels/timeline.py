"""Export a reel's cut as an FCP7 XML (xmeml) timeline that Premiere, Resolve and Final Cut can import."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from creatoros.reels.media import probe


def _sub(parent: ET.Element, tag: str, text: Any = None, **attrs: str) -> ET.Element:
    node = ET.SubElement(parent, tag, attrs)
    if text is not None:
        node.text = str(text)
    return node


def _rate(parent: ET.Element, fps: float) -> None:
    rate = _sub(parent, "rate")
    _sub(rate, "timebase", round(fps))
    _sub(rate, "ntsc", "TRUE" if abs(fps - round(fps)) > 0.01 else "FALSE")


def build_xmeml(root: Path, job: dict[str, Any], plan: dict[str, Any], recipe: dict[str, Any], *,
                rate_of: Callable[[Path], float] = lambda p: probe(p).fps) -> str:
    """One clip item per segment on V1 and A1; source frames use each file's own rate (VFR may drift a frame)."""
    seq_fps = recipe["fps"]
    xmeml = ET.Element("xmeml", version="5")
    sequence = _sub(xmeml, "sequence")
    _sub(sequence, "name", job["id"])
    _rate(sequence, seq_fps)
    media = _sub(sequence, "media")
    video = _sub(media, "video")
    chars = _sub(_sub(video, "format"), "samplecharacteristics")
    _sub(chars, "width", recipe["width"])
    _sub(chars, "height", recipe["height"])
    tracks = {"video": _sub(video, "track"), "audio": _sub(_sub(media, "audio"), "track")}
    ids: dict[str, str] = {}
    rates: dict[str, float] = {}
    start = 0
    for segment in plan["segments"]:
        path = (root / segment["clip"]).resolve()
        if segment["clip"] not in rates:
            rates[segment["clip"]] = rate_of(path)
        fps = rates[segment["clip"]]
        end = start + round((segment["out"] - segment["in"]) * seq_fps)
        first_use = segment["clip"] not in ids
        file_id = ids.setdefault(segment["clip"], f"file-{len(ids) + 1}")
        for kind, track in tracks.items():
            item = _sub(track, "clipitem")
            _sub(item, "name", path.name)
            _rate(item, fps)
            _sub(item, "start", start)
            _sub(item, "end", end)
            _sub(item, "in", round(segment["in"] * fps))
            _sub(item, "out", round(segment["out"] * fps))
            file = _sub(item, "file", id=file_id)
            if first_use and kind == "video":  # the full file element appears once; later uses refer to it by id
                _sub(file, "name", path.name)
                _sub(file, "pathurl", path.as_uri())
                _rate(file, fps)
        start = end
    body = ET.tostring(xmeml, encoding="unicode")
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n{body}\n'
