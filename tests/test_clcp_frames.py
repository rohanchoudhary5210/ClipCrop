"""The .clcp file of a reel from New reel or Batch: its script, look, clips, music and recording."""
import json
import os

import pytest

from core import config, library, paths, pipeline, render
from core.studio import clcp

ITEM = {"hook": "Hi", "lines": ["One.", "Two."], "cta": "Bye", "keywords": ["cat"], "caption": "c",
        "style": {"backgrounds": ["", "my.jpg", "", ""], "bg_starts": [0, 1.5, 0, 0], "caption_size": 70}}


def _pc(monkeypatch, root):
    root.mkdir()
    for name in ("STUDIO", "DATA", "OUTPUT", "MUSIC", "MY_CLIPS", "FONTS", "WORK"):
        monkeypatch.setattr(paths, name, str(root / name.lower()))
        (root / name.lower()).mkdir()
    monkeypatch.setattr(paths, "HOME", str(root))
    monkeypatch.setattr(paths, "LIBRARY", str(root / "data" / "library.json"))
    monkeypatch.setattr(paths, "STATE", str(root / "data" / "state.json"))


@pytest.fixture
def made(monkeypatch, tmp_path):
    """make(item) runs the real make_reel, with quick stand-ins for the voice, the clips and FFmpeg."""
    _pc(monkeypatch, tmp_path / "one")
    for name in ("my.jpg", "stock.mp4", "song.mp3", "me talking's.mov"):
        (tmp_path / "one" / name).write_bytes(name.encode())
    at = lambda name: str(tmp_path / "one" / name)
    shown = [{"type": "video", "path": at("stock.mp4")}, {"type": "image", "path": at("my.jpg"), "start": 1.5},
             {"type": "color", "color": "0x101820"}, {"type": "video", "path": at("stock.mp4")}]
    times = [(0, 1), (1, 2), (2, 3), (3, 4)]
    monkeypatch.setattr(render.tts, "make_voice", lambda *a: ("voice.wav", times, []))
    monkeypatch.setattr(render.visuals, "pick", lambda n, *a, **k: shown[:n])
    monkeypatch.setattr(render, "_segment_clip", lambda *a: None)
    monkeypatch.setattr(render, "_pick_music", lambda cfg, log: at("song.mp3"))
    monkeypatch.setattr(render.captions, "build", lambda *a: None)
    monkeypatch.setattr(render.captions, "build_srt", lambda *a: None)
    monkeypatch.setattr(render.ff, "pick_encoder", lambda e: "libx264")
    monkeypatch.setattr(render.ff, "duration", lambda p: 4.0)
    monkeypatch.setattr(render.ff, "run", lambda args, **k: args[-1].endswith(".mp4") and os.path.isabs(args[-1]) and open(args[-1], "w").close())

    def make(item=ITEM, log=lambda t: None):
        sid = library.save_one(dict(item))
        script = next(s for s in library.load_scripts() if s["id"] == sid)
        return sid, render.make_reel(script, dict(config.DEFAULTS, font="Impact"), {}, log)[:-4] + ".clcp"
    make.at = at
    return make


def _style(sid):
    return next(s for s in library.load_scripts() if s["id"] == sid)["style"]


def test_another_pc_gets_the_same_clips_music_and_look(made, monkeypatch, tmp_path):
    sid, file = made()
    _pc(monkeypatch, tmp_path / "two")
    assert clcp.open_file(file) == sid
    look = _style(sid)
    here = [p and open(paths.full(p), "rb").read() for p in look["backgrounds"]]
    assert here == [b"stock.mp4", b"my.jpg", "", b"stock.mp4"] and look["bg_starts"] == [0, 1.5, 0, 0]
    assert open(paths.full(look["music"]), "rb").read() == b"song.mp3"
    assert look["caption_size"] == 70 and look["font"] == "Impact"  # his Settings travel too
    assert all(str(tmp_path / "two") in paths.full(p) for p in look["backgrounds"] + [look["music"]] if p)
    assert pipeline.made_ids() == [] and [s["hook"] for s in library.load_scripts()] == ["Hi"]


def test_opening_it_again_makes_no_copy(made, monkeypatch, tmp_path):
    sid, file = made()
    before = library.load_scripts()
    assert clcp.open_file(file) == sid and library.load_scripts() == before  # on his own PC
    _pc(monkeypatch, tmp_path / "two")
    assert clcp.open_file(file) == clcp.open_file(file) == sid and len(library.load_scripts()) == 1


def test_an_older_version_comes_in_beside_the_one_he_has(made):
    sid, file = made()
    library.update_many([sid], lambda s: s.update(caption="changed since"))
    new = clcp.open_file(file)
    assert new != sid and {s["caption"] for s in library.load_scripts()} == {"changed since", "c"}


def test_the_file_names_nothing_on_this_pc(made, tmp_path):
    _, file = made()
    files = clcp._read(file)
    text = b"".join(v for k, v in files.items() if k.endswith(".json"))
    assert str(tmp_path).replace("\\", "\\\\").encode() not in text and b"song" not in text and b"stock" not in text
    assert sorted(files) == ["media.json", "media/bg1.mp4", "media/bg2.jpg", "media/music.mp3", "script.json"]


def test_a_recording_goes_along(made, monkeypatch, tmp_path):
    from core.raw import render as raw
    monkeypatch.setattr(raw, "make_raw", lambda *a: ("voice.wav", [(0, 1), (1, 2)], [], "base.mp4", [0, 2]))
    said = []
    sid, file = made(dict(ITEM, style={"mode": "raw", "layout": "me", "recording": made.at("me talking's.mov")}), said.append)
    assert "whole recording" in " ".join(said)  # his retakes are in it: he is told
    _pc(monkeypatch, tmp_path / "two")
    look = _style(clcp.open_file(file))
    assert look["mode"] == "raw" and open(paths.full(look["recording"]), "rb").read() == b"me talking's.mov"
    assert "backgrounds" not in look


def test_an_opened_recording_is_found_from_any_folder(made, monkeypatch, tmp_path):
    """Double click starts ClipCrop in the file's folder, not in its own."""
    from core.raw import render as raw
    monkeypatch.setattr(raw, "make_raw", lambda *a: ("voice.wav", [(0, 1), (1, 2)], [], "base.mp4", [0, 2]))
    style = {"mode": "raw", "layout": "split", "recording": made.at("me talking's.mov"), "facecam": made.at("stock.mp4")}
    _, file = made(dict(ITEM, style=style))
    _pc(monkeypatch, tmp_path / "two")
    look = _style(clcp.open_file(file))
    monkeypatch.chdir(tmp_path)
    assert os.path.exists(look["recording"]) and os.path.exists(look["facecam"])


def test_his_own_font_goes_along(made, monkeypatch, tmp_path):
    open(os.path.join(paths.FONTS, "Impact.ttf"), "wb").write(b"font")  # no name inside: the file's name counts
    sid, file = made()
    _pc(monkeypatch, tmp_path / "two")
    clcp.open_file(file)
    assert open(os.path.join(paths.FONTS, "Impact.ttf"), "rb").read() == b"font"


def test_a_strangers_file_cannot_point_at_his_files(made, monkeypatch, tmp_path):
    from tests.test_studio_clcp import _forge
    _pc(monkeypatch, tmp_path / "two")
    for media in ({"music": "../../secrets.yaml"}, {"recording": "C:\\x.mp4"}, {"backgrounds": ["media/none.mp4"]}, {"font": "script.json"}, {"music": 5}, []):
        path = str(tmp_path / "bad.clcp")
        _forge(path, {"script.json": json.dumps(dict(ITEM, id="ab12cd34ef")), "media.json": json.dumps(media), "media/bg1.mp4": "x"})
        with pytest.raises(ValueError):
            clcp.open_file(path)
    assert library.load_scripts() == [] and os.listdir(paths.DATA) == []


def test_a_playlist_dressed_up_as_a_clip_is_refused(made, monkeypatch, tmp_path):
    from tests.test_studio_clcp import _forge
    _pc(monkeypatch, tmp_path / "two")
    for trick in ("#EXTM3U\nfile:///C:/secret", "ffconcat version 1.0\nfile x", " \n<MPD>"):  # FFmpeg would open what they name
        _forge(str(tmp_path / "bad.clcp"), {"script.json": json.dumps(ITEM), "media.json": '{"music": "media/m.mp3"}', "media/m.mp3": trick})
        with pytest.raises(ValueError):
            clcp.open_file(str(tmp_path / "bad.clcp"))


def test_the_video_is_kept_when_the_file_cannot_be_made(made, monkeypatch):
    monkeypatch.setattr(clcp, "_write", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    said = []
    sid, file = made(log=said.append)
    assert library.get_status(library.load_state(), sid) == "made" and "disk full" in " ".join(said) and not os.path.exists(file)


def test_a_quick_preview_gets_no_file(made):
    script = dict(ITEM, id="preview")
    render.make_reel(script, dict(config.DEFAULTS), {}, lambda t: None, out_dir=paths.OUTPUT, record=False)
    assert [f for f in os.listdir(paths.OUTPUT) if f.endswith(".clcp")] == []


@pytest.mark.parametrize("name", ["bg1.txt", "bg1.svg", "bg1.html"])
def test_only_pictures_and_videos_can_be_a_clip(name):
    files = {"media.json": json.dumps({"backgrounds": ["media/" + name]}).encode(), "media/" + name: b"x"}
    with pytest.raises(ValueError):
        clcp._frames(files, {})
