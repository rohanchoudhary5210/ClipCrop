"""Media probing, silence and cut detection on synthetic clips."""

from __future__ import annotations

import pytest

from creatoros.reels import ReelError
from creatoros.reels.media import detect_cuts, detect_silences, extract_frames, probe, reel_folders
from creatoros.reels.tools import find_tool
from tests.reels_media import make_clip

pytestmark = pytest.mark.skipif(find_tool("ffmpeg") is None or find_tool("ffprobe") is None, reason="FFmpeg not installed")


def test_probe_landscape(tmp_path):
    info = probe(make_clip(tmp_path / "a.mp4", seconds=2, tone_segments=[(0, 2)]))
    assert (info.width, info.height, info.has_audio) == (1280, 720, True)
    assert info.duration == pytest.approx(2.0, abs=0.1)
    assert info.fps == pytest.approx(30, abs=0.5)


def test_probe_no_audio_has_audio_false(tmp_path):
    assert probe(make_clip(tmp_path / "b.mp4", seconds=1)).has_audio is False


def test_probe_rejects_non_video(tmp_path):
    text = tmp_path / "notes.mp4"
    text.write_text("not a video", encoding="utf-8")
    with pytest.raises(ReelError):
        probe(text)


def test_detect_silences_finds_gap(tmp_path):
    clip = make_clip(tmp_path / "c.mp4", seconds=5, tone_segments=[(0, 2), (3, 5)])
    silences = detect_silences(clip)
    assert len(silences) == 1
    assert silences[0][0] == pytest.approx(2.0, abs=0.15)
    assert silences[0][1] == pytest.approx(3.0, abs=0.15)


def test_detect_silences_trailing_silence_closed_at_duration(tmp_path):
    clip = make_clip(tmp_path / "t.mp4", seconds=4, tone_segments=[(0, 2)])
    silences = detect_silences(clip)
    assert silences[-1][0] == pytest.approx(2.0, abs=0.15)
    assert silences[-1][1] == pytest.approx(4.0, abs=0.15)


def test_detect_silences_no_audio_whole_clip(tmp_path):
    clip = make_clip(tmp_path / "d.mp4", seconds=2)
    assert detect_silences(clip) == [(0.0, pytest.approx(2.0, abs=0.1))]


def test_detect_cuts(tmp_path):
    cuts = detect_cuts(make_clip(tmp_path / "e.mp4", seconds=6, cuts_at=[2, 4]))
    assert cuts == [pytest.approx(2.0, abs=0.1), pytest.approx(4.0, abs=0.1)]


def test_extract_frames_count(tmp_path):
    clip = make_clip(tmp_path / "f.mp4", seconds=3)
    frames = extract_frames(clip, [0.0, 1.0, 2.0], tmp_path / "frames")
    assert [f.name for f in frames] == ["frame_0.jpg", "frame_1000.jpg", "frame_2000.jpg"]
    assert all(f.stat().st_size > 0 for f in frames)


def test_extract_frames_caps_at_twelve(tmp_path):
    clip = make_clip(tmp_path / "g.mp4", seconds=2)
    assert len(extract_frames(clip, [i * 0.1 for i in range(20)], tmp_path / "many")) == 12


def test_reel_folders_created_and_brand_scoped(reel_workspace):
    folders = reel_folders(reel_workspace, "brand-fixture")
    assert set(folders) == {"raw", "style", "music", "library", "export", "jobs"}
    assert folders["raw"] == reel_workspace.root / "assets/reels/brand-fixture/raw"
    assert all(path.is_dir() for path in folders.values())


def test_probe_unicode_path(tmp_path):
    clip = make_clip(tmp_path / "Raw Footage" / "मेरा क्लिप.mp4", seconds=1, tone_segments=[(0, 1)])
    assert probe(clip).has_audio is True
