import json
import os
import re

import pytest

from core import ff, library, paths
from core.raw.transcribe import Word
from core.studio import project, recording

CFG = {"quality": "standard", "encoder": "libx264"}  # quick
ITEM = {"hook": "Namaste doston", "lines": ["Ye ek plug hai", "Ye kaam karta hai"], "cta": "Follow karo"}


@pytest.fixture
def studio(monkeypatch, tmp_path):
    for name in ("STUDIO", "WORK", "DATA"):
        monkeypatch.setattr(paths, name, str(tmp_path / name.lower()))
        os.makedirs(getattr(paths, name))
    monkeypatch.setattr(paths, "LIBRARY", str(tmp_path / "library.json"))
    monkeypatch.setattr(paths, "STATE", str(tmp_path / "state.json"))
    return tmp_path


def _hear(monkeypatch, *lines):
    """Pretend the recording says these lines, a quarter of a second per word."""
    words = [w for line in lines for w in line.split()]
    heard = [Word(w, i / 4, i / 4 + 0.2) for i, w in enumerate(words)]
    monkeypatch.setattr("core.raw.render.words_for", lambda path: heard)
    monkeypatch.setattr("core.raw.cache.words_for", lambda path: heard)


def _record(path, seconds=4, picture=True):
    video = ["-f", "lavfi", "-i", f"testsrc=s=180x320:r=30:d={seconds}"] if picture else []
    ff.run(video + ["-f", "lavfi", "-i", f"sine=d={seconds}", "-shortest", str(path)])
    return str(path)


def _prepare(monkeypatch, tmp_path, picture=True, item=ITEM):
    rec = _record(tmp_path / ("me.mp4" if picture else "me.wav"), picture=picture)
    _hear(monkeypatch, item["hook"], *item["lines"], item["cta"])
    monkeypatch.setenv(recording.ENV, rec)
    return project.prepare(item, CFG)


def _index(folder):
    return open(os.path.join(folder, "index.html"), encoding="utf-8").read()


def test_his_video_gives_the_voice_and_the_face(studio, monkeypatch, tmp_path):
    folder = _prepare(monkeypatch, tmp_path)
    end = json.load(open(os.path.join(folder, "timings.json"), encoding="utf-8"))[-1]["end"]
    for name in ("voice.wav", "face.mp4"):
        assert ff.duration(os.path.join(folder, name)) == pytest.approx(end, abs=0.1)


def _faces(html):
    """(look, start, end) of each clip of his face, in the order they play."""
    clips = re.findall(r'<video id="(face-\d)" class="clip face-(\w+)" src="face.mp4" data-start="([\d.]+)" '
                       r'data-duration="([\d.]+)" data-media-start="([\d.]+)" data-track-index="(\d)"', html)
    layer = html.index('id="scene01-layer"')
    for name, look, start, _, media, track in clips:
        assert start == media  # the picture stays with the voice
        assert (html.index(f'"{name}"') < layer) == (look == "big") == (track == "0")  # big: behind the scenes, else in front
    return [(look, float(s), round(float(s) + float(d), 2)) for _, look, s, d, _, _ in sorted(clips, key=lambda c: float(c[2]))]


def test_his_face_is_in_the_middle_of_each_place():
    aim = lambda *spot: re.findall(r"object-position: ([^;]+);", recording.look(spot or None))
    assert aim() == ["50% 50%", "50% 20%", "50% 25%"]  # no face found
    assert aim(0.5, 0.5, 9 / 16) == ["50% 50%"] * 3
    assert aim(0.45, 0.55, 9 / 16) == ["50% 50%", "50% 60%", "50% 61%"]  # low in the picture, as when the phone is close
    assert aim(0.5, 0.95, 9 / 16)[1] == "50% 100%"  # never past the edge
    assert aim(0.3, 0.5, 16 / 9)[0] == "21% 50%"  # lying video: he sits on the left


def test_a_video_without_a_face_uses_the_usual_places(tmp_path):
    assert recording.look_at(_record(tmp_path / "me.mp4")) is None
    assert recording.look_at(str(tmp_path / "gone.mp4")) is None


def test_captions_go_under_his_mouth_when_his_face_fills_the_screen(studio, monkeypatch, tmp_path):
    monkeypatch.setenv("CLIPCROP_CAPTIONS", "1")
    folder = _prepare(monkeypatch, tmp_path, item=dict(ITEM, style={"face": ["full", "half", "corner", "full"]}))
    page = open(os.path.join(folder, "compositions", "captions.html"), encoding="utf-8").read()
    groups = json.loads(page.split("const GROUPS = ")[1].split("; // the")[0])
    parts = json.load(open(os.path.join(folder, "timings.json"), encoding="utf-8"))
    for g in groups:
        assert ("low" in g) == (g["start"] < parts[0]["end"] or g["start"] >= parts[3]["start"])


def test_his_face_changes_place_from_scene_to_scene(studio, monkeypatch, tmp_path):
    folder = _prepare(monkeypatch, tmp_path)
    sc = project.scenes(folder)
    want = [(look, s["start"], round(s["start"] + s["duration"], 2)) for look, s in zip(["big", "half", "card", "big"], sc)]
    assert _faces(_index(folder)) == want


def test_the_ai_can_choose_the_places(studio, monkeypatch, tmp_path):
    folder = _prepare(monkeypatch, tmp_path, item=dict(ITEM, style={"face": ["full", "full", "corner", "half"]}))
    sc = project.scenes(folder)
    got = _faces(_index(folder))
    assert [g[0] for g in got] == ["big", "card", "half"]  # two scenes with the same place are one clip
    assert got[0][1:] == pytest.approx((0, sc[2]["start"]), abs=.01) and got[2][2] == pytest.approx(sc[3]["start"] + sc[3]["duration"], abs=.01)
    see = ["background: #111" not in open(os.path.join(folder, s["file"]), encoding="utf-8").read() for s in sc]
    assert see == [True, True, False, False]


@pytest.mark.parametrize("face", [["full"], ["full", "left", "corner", "full"], "full", [1, 2, 3, 4], [[], {}, None, "full"]])
def test_places_that_make_no_sense_are_sent_back(studio, monkeypatch, tmp_path, face):
    with pytest.raises(ValueError, match="full, half or corner"):
        _prepare(monkeypatch, tmp_path, item=dict(ITEM, style={"face": face}))
    assert library.load_scripts() == [] and os.listdir(paths.STUDIO) == []


def test_a_wish_to_keep_the_pauses_makes_its_own_reel(studio, monkeypatch, tmp_path):
    first = _prepare(monkeypatch, tmp_path)
    monkeypatch.setenv(recording.KEEP_PAUSES, "1")
    second = project.prepare(ITEM, CFG)
    read = lambda f: json.load(open(os.path.join(f, "script.json"), encoding="utf-8"))["style"]
    assert second != first and read(second)["raw_tidy"] is False and "raw_tidy" not in read(first)


def test_captions_stay_in_front_of_the_face(studio, monkeypatch, tmp_path):
    from core.studio import captions
    monkeypatch.setenv(captions.ENV, "1")
    html = _index(_prepare(monkeypatch, tmp_path))
    assert html.rindex('id="face-') < html.index("captions-layer")


def test_only_scenes_over_the_big_face_start_see_through(studio, monkeypatch, tmp_path):
    folder = _prepare(monkeypatch, tmp_path)
    see = ["background: #111" not in open(os.path.join(folder, s["file"]), encoding="utf-8").read()
           for s in project.scenes(folder)]
    assert see == [True, False, False, True]


def test_sound_only_gives_a_reel_without_a_face(studio, monkeypatch, tmp_path):
    folder = _prepare(monkeypatch, tmp_path, picture=False)
    assert os.path.exists(os.path.join(folder, "voice.wav")) and not os.path.exists(os.path.join(folder, "face.mp4"))
    assert "face" not in _index(folder)


def test_a_quiet_recording_is_made_louder(studio, monkeypatch, tmp_path):
    rec = str(tmp_path / "me.wav")
    ff.run(["-f", "lavfi", "-i", "sine=d=4", "-af", "volume=-30dB", rec])
    _hear(monkeypatch, ITEM["hook"], *ITEM["lines"], ITEM["cta"])
    monkeypatch.setenv(recording.ENV, rec)
    folder = project.prepare(ITEM, CFG)

    def level(p):
        import subprocess
        err = subprocess.run([ff.ffmpeg_path(), "-i", p, "-af", "volumedetect", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        return float(re.search(r"mean_volume: (-?[\d.]+)", err)[1])
    assert level(os.path.join(folder, "voice.wav")) > level(rec) + 15


def test_the_same_words_recorded_again_make_a_new_reel(studio, monkeypatch, tmp_path):
    first = _prepare(monkeypatch, tmp_path)
    assert project.prepare(ITEM, CFG) == first  # the same recording: the same reel
    again = _record(tmp_path / "again.mp4", 5)
    monkeypatch.setenv(recording.ENV, again)
    second = project.prepare(ITEM, CFG)
    assert second != first
    ids = [s["id"] for s in library.load_scripts()]
    assert len(set(ids)) == 2 and all(library.load_state()[i]["status"] == "studio" for i in ids)


def test_length_of_a_recorded_scene_cannot_be_changed(studio, monkeypatch, tmp_path):
    folder = _prepare(monkeypatch, tmp_path)
    before = _index(folder)
    with pytest.raises(ValueError, match="your own recording"):
        project.extend_scene(folder, 1, 0.5, {})
    assert _index(folder) == before


def test_the_ai_gets_his_words_and_the_places_of_his_face(monkeypatch, tmp_path):
    _hear(monkeypatch, "Namaste doston", "Follow karo")
    text = recording.ask_for("Make it funny", _record(tmp_path / "me.mp4", 1))
    assert text.startswith("Make it funny") and '"Namaste doston Follow karo"' in text and "exactly one reel" in text
    assert "transparent" in text and "x 120-460" in text and "y 960-1920" in text and '"face"' in text
    sound = recording.ask_for("Make it funny", _record(tmp_path / "me.wav", 1, picture=False))
    assert "Namaste" in sound and "face" not in sound


def test_a_misheard_line_is_found_by_what_was_heard(studio, monkeypatch, tmp_path):
    """Whisper writes "imel mein et saain" for "Email mein at sign": captions need the right words, the cut the heard ones."""
    item = {"hook": "Email mein at sign kyun?", "lines": ["Ye ek plug hai"], "cta": "",
            "style": {"raw_heard": ["imel mein et saain kyon", "ye ek plug hai"]}}
    _hear(monkeypatch, "imel mein et saain kyon", "ye ek plug hai")
    monkeypatch.setenv(recording.ENV, _record(tmp_path / "me.wav", picture=False))
    folder = project.prepare(library.clean_item(item)[0], CFG)
    parts = json.load(open(os.path.join(folder, "timings.json"), encoding="utf-8"))
    assert [p["text"] for p in parts] == ["Email mein at sign kyun?", "Ye ek plug hai"]
    assert [w["text"] for w in parts[0]["words"]] == ["Email", "mein", "at", "sign", "kyun?"]


@pytest.mark.parametrize("style", [{}, {"raw_heard": ["imel mein et saain kyon"]}])
def test_a_line_that_is_not_in_the_recording_is_an_error_not_a_gap(studio, monkeypatch, tmp_path, style):
    _hear(monkeypatch, "imel mein et saain kyon", "ye ek plug hai")
    monkeypatch.setenv(recording.ENV, _record(tmp_path / "me.wav", picture=False))
    with pytest.raises(ValueError, match="raw_heard"):
        project.prepare({"hook": "Email mein at sign kyun?", "lines": ["Kuch aur hi baat"], "cta": "", "style": style}, CFG)
    assert library.load_scripts() == [] and os.listdir(paths.STUDIO) == []  # nothing half made is left behind
