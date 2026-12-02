"""FCP7 XML export: frames at each file's own rate, safe file URLs, one file element per clip."""

from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree

from creatoros.reels.timeline import build_xmeml

RECIPE = {"fps": 30, "width": 1080, "height": 1920}
RATES = {"a.mp4": 59.94, "b.mp4": 30.0}


def _doc(root, segments):
    job = {"id": "reel-1"}
    xml = build_xmeml(root, job, {"segments": segments}, RECIPE, rate_of=lambda p: RATES[p.name])
    assert xml.startswith('<?xml version="1.0" encoding="UTF-8"?>') and "<!DOCTYPE xmeml>" in xml
    return ElementTree.fromstring(xml.split("<!DOCTYPE xmeml>", 1)[1])


def _items(doc, kind):
    return doc.findall(f"sequence/media/{kind}/track/clipitem")


def test_xmeml_frames_and_rates(tmp_path):
    doc = _doc(tmp_path, [{"clip": "raw/a.mp4", "in": 1.0, "out": 3.0}, {"clip": "raw/b.mp4", "in": 0.5, "out": 1.5}])
    assert doc.get("version") == "5" and doc.findtext("sequence/rate/timebase") == "30"
    assert doc.findtext("sequence/rate/ntsc") == "FALSE"
    first, second = _items(doc, "video")
    assert (first.findtext("in"), first.findtext("out"), first.findtext("rate/timebase"), first.findtext("rate/ntsc")) == (
        "60", "180", "60", "TRUE")
    assert (second.findtext("in"), second.findtext("out"), second.findtext("rate/ntsc")) == ("15", "45", "FALSE")
    assert [(i.findtext("start"), i.findtext("end")) for i in (first, second)] == [("0", "60"), ("60", "90")]
    assert len(_items(doc, "audio")) == 2


def test_xmeml_path_with_space_and_apostrophe(tmp_path):
    root = tmp_path / "Reel's studio x"
    doc = _doc(root, [{"clip": "raw/a.mp4", "in": 0.0, "out": 1.0}])
    assert _items(doc, "video")[0].findtext("file/pathurl") == Path(root / "raw/a.mp4").resolve().as_uri()


def test_xmeml_reuses_file_ids(tmp_path):
    doc = _doc(tmp_path, [{"clip": "raw/a.mp4", "in": 0.0, "out": 1.0}, {"clip": "raw/a.mp4", "in": 2.0, "out": 3.0}])
    files = [item.find("file") for item in _items(doc, "video")]
    assert files[0].get("id") == files[1].get("id") == "file-1"
    assert files[0].findtext("pathurl") and files[1].find("pathurl") is None
