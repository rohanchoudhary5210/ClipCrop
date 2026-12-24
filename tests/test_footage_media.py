"""Edit footage: what ClipCrop sees and hears in a clip. Small made-up clips, nothing is downloaded."""
import os
import subprocess
import wave

import numpy as np
import pytest

from core import ff, paths
from core.footage import beats, media
from tests.media import make_clip, make_image, require_tool, run_tool


@pytest.fixture(autouse=True)
def cache(monkeypatch, tmp_path):
    for name in ("DATA", "CACHE", "WORK"):
        monkeypatch.setattr(paths, name, str(tmp_path / name.lower()))


def _lavfi(path, graph, *more):
    run_tool([require_tool("ffmpeg"), "-y", "-f", "lavfi", "-i", graph, *more, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)])
    return str(path)


def test_a_clip_is_measured_once(tmp_path, monkeypatch):
    clip = str(make_clip(tmp_path / "it's a clip.mp4", seconds=4, tone_segments=[(0, 4)], cuts_at=[2.0]))
    f = media.facts(clip)
    assert (f["w"], f["h"], round(f["fps"]), f["sound"], f["photo"], f["hdr"]) == (1280, 720, 30, True, False, False)
    assert f["seconds"] == pytest.approx(4, abs=0.1)
    assert len(f["cuts"]) == 1 and f["cuts"][0] == pytest.approx(2.0, abs=0.15)
    assert f["pictures"][0][1] == 0 and all(os.path.exists(p) for p, _ in f["pictures"])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: 1 / 0)
    assert media.facts(clip) == f


def test_two_can_look_at_the_same_clip_at_once(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    clip = str(make_clip(tmp_path / "a.mp4", seconds=2))
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(media.facts, [clip] * 4))
    assert got == [got[0]] * 4 and len(os.listdir(os.path.join(paths.DATA, "footage", "clips"))) == 1


def test_antigravity_can_do_it_too(tmp_path):
    """Its commands run as another Windows user, who may write only in ClipCrop's own folder."""
    clip = str(make_clip(tmp_path / "a.mp4", seconds=2))
    kept = os.path.dirname(media.facts(clip)["pictures"][0][0])
    media.zoom(clip, 0, 1, str(tmp_path / "data" / "job"), "zoom")
    assert not os.path.exists(paths.CACHE) and not os.path.exists(paths.WORK)
    assert os.listdir(os.path.join(paths.DATA, "footage")) == ["clips"]  # nothing half made stays
    if os.name == "nt":  # open to the same people as the folder around it
        assert "(I)" in subprocess.run(["icacls", kept], capture_output=True, text=True).stdout


def test_a_clip_filmed_upright_is_upright(tmp_path):
    flat = make_clip(tmp_path / "a.mp4", seconds=1)
    turned = tmp_path / "b.mp4"
    run_tool([require_tool("ffmpeg"), "-y", "-display_rotation", "90", "-i", str(flat), "-c", "copy", str(turned)])
    assert (media.facts(str(turned))["w"], media.facts(str(turned))["h"]) == (720, 1280)


def test_dark_and_shaky_parts_are_found(tmp_path):
    scene = "mandelbrot=s=1280x720:r=30:start_scale=0.5:end_scale=0.5:maxiter=300,trim=end_frame=1,loop=-1:1,setpts=N/30/TB"
    shaky = _lavfi(tmp_path / "s.mp4", f"{scene},crop=960:540:x='160+if(gt(t,3),60*sin(n*1.9),0)':y='90+if(gt(t,3),50*cos(n*2.3),0)'", "-t", "6")
    spans = media.spans(media.facts(shaky))
    assert spans["shaky"] == [(3, 6)] and spans["good"] == [(0, 3)]
    dark = str(make_clip(tmp_path / "d.mp4", seconds=6, cuts_at=[3.0]))  # navy, then white
    assert (0, 3) in media.spans(media.facts(dark))["dark"]


def test_photos_and_files_that_are_no_video(tmp_path):
    f = media.facts(str(make_image(tmp_path / "p.png", size=(800, 600))))
    assert f["photo"] and (f["w"], f["h"], f["sound"]) == (800, 600, False) and len(f["pictures"]) == 1
    (tmp_path / "x.mp4").write_bytes(b"no video")
    with pytest.raises(RuntimeError, match="x.mp4"):
        media.facts(str(tmp_path / "x.mp4"))


def test_the_sheets_hold_every_picture(tmp_path):
    f = media.facts(str(make_clip(tmp_path / "a.mp4", seconds=8, cuts_at=[4.0])))
    pages = media.sheets([(p, f"1 · {t:.1f}") for p, t in f["pictures"]] * 14, str(tmp_path / "out"), "clips")
    assert len(pages) == -(-len(f["pictures"]) * 14 // 36)
    page = media.probe(pages[0])
    assert (page["w"], page["h"]) == (6 * media.CELL, 6 * media.CELL)


def _music(path, bpm, seconds=30, quiet_until=0):
    rate, rng = 22050, np.random.default_rng(1)
    y = rng.normal(0, 0.01, rate * seconds)
    step = 60 / bpm
    for i, t in enumerate(np.arange(0.2, seconds - 0.2, step)):
        n = np.arange(int(rate * 0.12))
        hit = np.sin(2 * np.pi * (80 if i % 4 == 0 else 400) * n / rate) * np.exp(-n / (rate * 0.03))
        a = int(t * rate)
        y[a:a + len(n)] += hit * (0.15 if t < quiet_until else 0.8)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    return str(path)


@pytest.mark.parametrize("bpm", [84, 120, 150])
def test_the_beats_are_where_they_are_heard(tmp_path, bpm):
    got = beats.find(_music(tmp_path / "m.wav", bpm))
    assert got["bpm"] == pytest.approx(bpm, rel=0.02)
    real = np.arange(0.2, 29.8, 60 / bpm)
    off = [np.min(np.abs(real - t)) for t in got["times"][2:-2]]
    assert np.max(off) < 0.05


def test_where_the_music_gets_loud(tmp_path):
    got = beats.find(_music(tmp_path / "m.wav", 120, quiet_until=15))
    loud = [e for t, e in zip(got["times"], got["loud"]) if t > 16]
    quiet = [e for t, e in zip(got["times"], got["loud"]) if t < 14]
    assert np.mean(loud) > 3 * np.mean(quiet)
    assert got["start"](10) >= 14  # a 10 second video starts where it is loud


def test_silence_has_no_beats(tmp_path):
    out = tmp_path / "s.wav"
    ff.run(["-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t", "5", str(out)])
    with pytest.raises(RuntimeError, match="beat"):
        beats.find(str(out))
