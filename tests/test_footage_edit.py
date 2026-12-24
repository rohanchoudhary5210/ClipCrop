"""Edit footage: from clips and a plan to a finished video. Small made-up clips, real FFmpeg."""
import json
import os
import subprocess

import numpy as np
import pytest

from core import config, ff, paths
from core.footage import edit, jobs, media, plan, study, templates
from tests.media import make_clip, require_tool, run_tool
from tests.test_footage_media import _music


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    for name in ("HOME", "DATA", "CACHE", "WORK", "OUTPUT", "MUSIC", "FONTS"):
        monkeypatch.setattr(paths, name, str(tmp_path / name.lower()))
        os.makedirs(getattr(paths, name), exist_ok=True)
    monkeypatch.setattr(config, "load_config", lambda: dict(config.DEFAULTS, quality="standard"))
    return tmp_path


def _clip(path, colour, seconds=4, size=(1280, 720), tone=False):
    """One plain colour, so the video says which clip is on screen."""
    args = [require_tool("ffmpeg"), "-y", "-f", "lavfi", "-i", f"color=c={colour}:s={size[0]}x{size[1]}:r=30:d={seconds}"]
    if tone:
        args += ["-f", "lavfi", "-i", f"sine=frequency=1000:duration={seconds}"]
    run_tool(args + ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)])
    return str(path)


def _photo(path, colour):
    """Stored the way a camera does (4:2:0): its pictures differ from a video's in one small setting, which once lost half a video."""
    run_tool([require_tool("ffmpeg"), "-y", "-f", "lavfi", "-i", f"color=c={colour}:s=800x800", "-frames:v", "1", "-pix_fmt", "yuvj420p", str(path)])
    return str(path)


@pytest.fixture
def job(home):
    clips = [_clip(home / "1 red.mp4", "red", tone=True), _clip(home / "2 lime.mp4", "lime", size=(720, 1280)), _photo(home / "3.jpg", "blue")]
    for i, c in enumerate(clips):
        os.utime(c, (1_700_000_000 + i * 60,) * 2)
    return jobs.create(clips, templates.ready()[0], music=_music(home / "m.wav", 120, seconds=12), ask="My trip", shape="9:16", seconds=None, own_sound=True)


def _plan(folder, *shots, **more):
    with open(os.path.join(folder, "edit.json"), "w", encoding="utf-8") as f:
        json.dump({"title": "Goa: 2026?", "look": "none", "shots": list(shots), **more}, f)


def _seen(video):
    """The colour in the middle of every picture: r, g, b or something between."""
    out = []
    for p in media.raw(["-i", video, "-vf", "crop=200:200,scale=1:1:flags=area,format=rgb24", "-f", "rawvideo", "-"], (3,)):
        out.append("rgb"[int(np.argmax(p))] if p.max() > 150 and np.sort(p)[1] < 90 else "-")
    return "".join(out)


def test_the_clips_are_looked_at_and_listed(home, job):
    said = []
    jobs.look(job, said.append)
    text = open(os.path.join(job, "footage.txt"), encoding="utf-8").read()
    assert "1 red.mp4" in text and "wide" in text and "upright" in text and "photo" in text
    assert "120" in text  # the music's beats a minute
    assert [os.path.basename(p) for p in jobs.load(job)["files"]] == ["1 red.mp4", "2 lime.mp4", "3.jpg"]
    assert os.path.exists(os.path.join(job, "clips1.jpg")) and said


def test_a_folder_gives_its_videos_and_photos_in_the_order_they_were_filmed(home):
    trip = home / "trip" / "day 2"
    trip.mkdir(parents=True)
    a, b = _clip(home / "trip" / "b.mp4", "red", 1), _clip(trip / "a.mp4", "blue", 1)
    os.utime(a, (1_700_000_000,) * 2), os.utime(b, (1_600_000_000,) * 2)
    (home / "trip" / "notes.txt").write_text("x")
    (home / "trip" / "broken.mp4").write_bytes(b"x")
    folder, said = jobs.create([str(home / "trip")], templates.ready()[0], "none", "", "9:16", None, False), []
    jobs.look(folder, said.append)
    assert [os.path.basename(p) for p in jobs.load(folder)["files"]] == ["a.mp4", "b.mp4"]
    assert any("broken.mp4" in s for s in said)
    with pytest.raises(ValueError, match="No videos"):
        jobs.create([str(home / "music")], templates.ready()[0], "none", "", "9:16", None, False)


def test_the_plan_becomes_a_video_cut_on_the_beat(home, job):
    jobs.look(job, print)
    _plan(job, {"clip": 1, "from": 0.5, "beats": 2, "sound": 1, "text": "GOA", "move": "in"}, {"clip": 2, "from": 0, "beats": 2, "steady": True, "fit": "blur"},
          {"clip": 3, "beats": 2, "cut": "fade", "move": "left"}, {"clip": 1, "from": 1, "beats": 2, "speed": 1.5, "ramp": "dip"},
          music_start=0.2, caption="Goa! #travel")
    got = edit.make(job, log=print)
    assert os.path.dirname(got["video"]) == paths.OUTPUT and os.path.basename(got["video"]).startswith("Goa 2026")
    f = media.probe(got["video"])
    assert (f["w"], f["h"], f["sound"], f["seconds"]) == (1080, 1920, True, pytest.approx(4, abs=0.05))
    seen = _seen(got["video"])
    assert len(seen) == 120
    assert seen[32:58] == "g" * 26 and seen[74:88] == "b" * 14 and seen[92:] == "r" * 28  # to the frame, the fade is after the beat
    assert open(got["video"][:-4] + ".txt", encoding="utf-8").read().strip() == "Goa! #travel"
    assert os.path.exists(got["pictures"][0])
    assert jobs.load(job)["video"] == got["video"]


def test_only_what_changed_is_made_again_and_the_video_keeps_its_name(home, job, monkeypatch):
    jobs.look(job, print)
    shots = [{"clip": 1, "from": 0, "beats": 2}, {"clip": 2, "from": 0, "beats": 2}, {"clip": 3, "beats": 2}]
    _plan(job, *shots)
    first, made, real = edit.make(job, log=print)["video"], [], edit._film
    assert _seen(first)[2:43:15] + _seen(first)[62:88:25] == "rrgbb"  # the photo, cut in without a transition, lost the rest once
    monkeypatch.setattr(edit, "_film", lambda s, *a: made.append(s["clip"]["n"]) or real(s, *a))
    shots[1]["from"] = 1
    _plan(job, *shots, title="Another name")
    assert edit.make(job, log=print)["video"] == first and made == [2]


def test_the_same_shots_again_and_again(home, job):
    jobs.look(job, print)
    _plan(job, *[{"clip": 1, "beats": 1}, {"clip": 2, "beats": 1, "cut": "slide"}] * 6)
    assert len(_seen(edit.make(job, log=print)["video"])) == 180


def test_the_clips_own_sound_is_only_in_the_shots_that_ask_for_it(home):
    clip = _clip(home / "a.mp4", "red", tone=True)
    folder = jobs.create([clip], templates.ready()[0], "none", "", "16:9", None, True)
    jobs.look(folder, print)
    _plan(folder, {"clip": 1, "from": 0, "seconds": 1}, {"clip": 1, "from": 1, "seconds": 1, "sound": 0.8})
    video = edit.make(folder, log=print)["video"]
    y = media.pcm(video, 8000)
    assert np.abs(y[:7600]).max() < 0.01 and np.abs(y[8800:15000]).max() > 0.05
    assert (media.probe(video)["w"], media.probe(video)["h"]) == (1920, 1080)


def test_what_is_missing_is_said(home, job):
    jobs.look(job, print)
    with pytest.raises(plan.Wrong, match="edit.json"):
        edit.make(job, log=print)
    with open(os.path.join(job, "edit.json"), "w") as f:
        f.write("{")
    with pytest.raises(plan.Wrong, match="edit.json"):
        edit.make(job, log=print)
    os.remove(jobs.load(job)["files"][1])
    _plan(job, {"clip": 1, "beats": 2}, {"clip": 2, "beats": 2})
    with pytest.raises(plan.Wrong, match="2 lime.mp4"):
        edit.make(job, log=print)
    free = jobs.create([jobs.load(job)["files"][0]], templates.ready()[0], "", "", "9:16", None, False)
    jobs.look(free, print)
    _plan(free, {"clip": 1, "beats": 2})
    with pytest.raises(plan.Wrong, match="music"):
        edit.make(free, log=print)


def test_a_reference_video_is_measured(home):
    music = _music(home / "m.wav", 120, seconds=10)
    silent = make_clip(home / "s.mp4", seconds=9, cuts_at=[1.2, 2.2, 3.2, 5.2, 7.2], size=(360, 640))
    video = str(home / "ref.mp4")
    ff.run(["-i", str(silent), "-i", music, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-shortest", video])
    folder = study.look(video, print)
    text = open(os.path.join(folder, "study.txt"), encoding="utf-8").read()
    got = study.measure(video)
    assert [round(s["seconds"], 1) for s in got["shots"]] == [1.2, 1.0, 1.0, 2.0, 2.0, pytest.approx(1.8, abs=0.11)]
    assert got["on_beat"] == 1.0 and got["bpm"] == pytest.approx(120, rel=0.02) and got["beats"][1:5] == [2, 2, 4, 4]
    assert "120" in text and os.path.exists(os.path.join(folder, "shots1.jpg"))


def test_the_studied_style_is_kept_with_a_picture(home):
    video = str(make_clip(home / "ref.mp4", seconds=3, cuts_at=[1.0], size=(360, 640)))
    folder = study.look(video, print)
    with pytest.raises(plan.Wrong, match="template.json"):
        study.keep(folder)
    with open(os.path.join(folder, "template.json"), "w", encoding="utf-8") as f:
        json.dump(dict(templates.ready()[0], name="From a friend"), f)
    saved = study.keep(folder)
    assert saved["id"] == "from-a-friend" and os.path.exists(templates.picture(saved))


def test_the_commands_the_ai_uses(home, job, monkeypatch, capsys):
    import runpy
    import sys

    from core.raw import cache
    from core.raw.transcribe import Word

    def cli(*args):
        monkeypatch.setattr(sys, "argv", ["cli.py", *map(str, args)])
        monkeypatch.setattr(sys.stdout, "reconfigure", lambda **k: None, raising=False)
        runpy.run_path(os.path.join(paths.BASE, "cli.py"), run_name="__main__")
        return capsys.readouterr().out
    jobs.look(job, print)
    capsys.readouterr()
    picture = cli("footage-zoom", job, 2, 0.5, 2).strip()
    assert media.probe(picture)["w"] == 4 * 384
    assert "120 beats a minute" in cli("footage-music", jobs.load(job)["music"])
    monkeypatch.setattr(cache, "words_for", lambda p: [Word("hello", 1, 1.4), Word("there", 1.5, 2), Word("bye", 3, 3.2)])
    assert cli("footage-hear", job, 1).splitlines() == ["1.0-2.0  hello there", "3.0-3.2  bye"]
    with pytest.raises(SystemExit, match="edit.json"):
        cli("footage-make", job)
    _plan(job, {"clip": 1, "beats": 2}, {"clip": 1, "beats": 2})
    out = cli("footage-make", job)
    assert "Video: " in out and "same moment" in out and "check1.jpg" in out
    with pytest.raises(SystemExit, match="no clip 9"):
        cli("footage-zoom", job, 9, 0, 1)
