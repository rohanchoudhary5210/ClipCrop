"""Raw footage render: chosen takes cut in order, in every layout, and faceless mode untouched."""

import json
import subprocess
import sys

import pytest

from core import ff
from core.raw.transcribe import Word
from tests.media import make_clip

WORDS = [Word("hello", 0.5, 0.9), Word("world", 1.0, 1.4),  # take 1 of the hook
         Word("hello", 2.0, 2.4), Word("world", 2.5, 2.9),  # take 2 (the default)
         Word("good", 4.0, 4.4), Word("bye", 4.5, 4.9)]
SCRIPT = {"id": "t", "hook": "Hello world", "lines": ["Good bye"], "cta": "", "keywords": [], "caption": ""}


def _probe(path):
    out = subprocess.run([ff.find("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,width,height",
                          "-of", "json", str(path)], capture_output=True, text=True).stdout
    return json.loads(out)["streams"]


def _cfg(rec, layout, **extra):
    return {"mode": "raw", "recording": str(rec), "layout": layout, "fps": 30, "quality": "standard",
            "encoder": "libx264", **extra}


@pytest.fixture
def raw(monkeypatch, tmp_path):
    from core.raw import render as rr

    monkeypatch.setattr(rr, "words_for", lambda path: WORDS)
    rec = make_clip(tmp_path / "Rohan's take 1.mkv", seconds=6, tone_segments=[(0, 6)])
    work = tmp_path / "work"
    work.mkdir()
    return rr, rec, work


def test_make_raw_cuts_chosen_takes_in_order(raw):
    rr, rec, work = raw
    voice, seg_times, words, base, kept = rr.make_raw(SCRIPT, _cfg(rec, "me"), str(work), print)
    assert kept == [0, 1] and seg_times[0][0] == 0 and seg_times[1][0] == pytest.approx(seg_times[0][1])
    assert ff.duration(voice) == pytest.approx(2.12, abs=0.06)
    assert ff.duration(base) == pytest.approx(ff.duration(voice), abs=0.1)
    video = [s for s in _probe(base) if s["codec_type"] == "video"][0]
    assert (video["width"], video["height"]) == (1080, 1920)
    assert [w["seg"] for w in words] == [0, 0, 1, 1] and [w["text"] for w in words] == ["Hello", "world", "Good", "bye"]
    assert words[0]["start"] == pytest.approx(0.08, abs=0.01)  # the second take (2.0 s), cut from 1.92 s


def test_unmatched_part_is_skipped_and_logged(raw):
    rr, rec, work = raw
    log = []
    script = dict(SCRIPT, lines=["Never said here", "Good bye"])
    _, seg_times, _, _, kept = rr.make_raw(script, _cfg(rec, "voice"), str(work), log.append)
    assert kept == [0, 2] and len(seg_times) == 2
    assert any("⚠" in line and "Never said here" in line for line in log)


def test_no_part_found_raises(raw):
    rr, rec, work = raw
    with pytest.raises(RuntimeError, match="No script line was found"):
        rr.make_raw(dict(SCRIPT, hook="Nothing", lines=["matches at all"]), _cfg(rec, "voice"), str(work), print)


def test_voice_layout_cuts_only_audio(raw):
    rr, rec, work = raw
    voice, _, _, base, _ = rr.make_raw(SCRIPT, _cfg(rec, "voice"), str(work), print)
    assert base is None and ff.duration(voice) == pytest.approx(2.12, abs=0.06)


@pytest.mark.parametrize("layout", ["split", "screen", "me"])
def test_each_video_layout_renders(raw, tmp_path, layout):
    rr, rec, work = raw
    cam = make_clip(tmp_path / "cam.mp4", seconds=4, size=(640, 480), tone_segments=None)
    cfg = _cfg(rec, layout, facecam=str(cam), facecam_offset=1.0)
    _, _, _, base, _ = rr.make_raw(SCRIPT, cfg, str(work), print)
    video = [s for s in _probe(base) if s["codec_type"] == "video"][0]
    assert (video["width"], video["height"]) == (1080, 1920)


def test_split_without_facecam_says_so(raw):
    rr, rec, work = raw
    with pytest.raises(RuntimeError, match="face cam"):
        rr.make_raw(SCRIPT, _cfg(rec, "split"), str(work), print)


def test_make_reel_voice_layout_end_to_end(raw, tmp_path):
    from core import render
    from core.config import DEFAULTS

    rr, rec, _ = raw
    script = dict(SCRIPT, style={"mode": "raw", "recording": str(rec), "layout": "voice"})
    cfg = dict(DEFAULTS, visual_source="color", music="none", quality="standard", encoder="libx264")
    out = render.make_reel(script, cfg, {}, print, out_dir=str(tmp_path), record=False)
    assert ff.duration(out) == pytest.approx(2.12, abs=0.15)


def test_faceless_path_untouched(monkeypatch, tmp_path):
    from core import render, tts
    from core.config import DEFAULTS

    class Sentinel(Exception):
        pass

    def boom(*a, **k):
        raise Sentinel

    monkeypatch.setattr(tts, "make_voice", boom)
    sys.modules.pop("core.raw.render", None)
    with pytest.raises(Sentinel):
        render.make_reel(dict(SCRIPT), dict(DEFAULTS, music="none"), {}, print, out_dir=str(tmp_path), record=False)
    assert "core.raw.render" not in sys.modules


def test_video_layout_on_audio_only_recording_says_so(raw, tmp_path):
    rr, rec, work = raw
    audio = tmp_path / "phone.wav"
    ff.run(["-i", str(rec), "-vn", str(audio)])
    with pytest.raises(RuntimeError, match="no picture"):
        rr.make_raw(SCRIPT, _cfg(str(audio), "me"), str(work), print)


def test_voice_and_picture_stay_in_sync_across_pieces(raw):
    # review I1: video pieces are whole frames; the audio must be cut to the same length or lips drift
    rr, rec, work = raw
    voice, seg_times, words, base, kept = rr.make_raw(SCRIPT, _cfg(rec, "me"), str(work), print)
    assert abs(ff.duration(voice) - ff.duration(base)) < 0.005
