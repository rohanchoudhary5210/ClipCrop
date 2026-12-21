import json
import os

import pytest

from core import library, paths, pipeline, render
from core.studio import project

ITEM = {"hook": "MCP kya hai?", "lines": ["Ek plug hai."], "cta": "", "caption": "MCP #ai"}


@pytest.fixture
def studio(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "STUDIO", str(tmp_path / "studio"))
    monkeypatch.setattr(paths, "LIBRARY", str(tmp_path / "library.json"))
    monkeypatch.setattr(paths, "STATE", str(tmp_path / "state.json"))
    calls = []

    def fake_timings(script, cfg, secrets, log=print, voice_out=None):
        calls.append(script["id"])
        os.makedirs(os.path.dirname(voice_out), exist_ok=True)
        open(voice_out, "wb").write(b"RIFF")
        return [{"part": 0, "text": script["hook"], "start": 0.0, "end": 2.0, "duration": 2.0,
                 "words": [{"text": "MCP", "at": 0.1, "end": 0.5}]},
                {"part": 1, "text": script["lines"][0], "start": 2.0, "end": 5.5, "duration": 3.5,
                 "words": [{"text": "plug", "at": 0.6, "end": 1.0}]}]

    monkeypatch.setattr(render, "line_timings", fake_timings)
    return calls


def test_prepare_makes_one_scene_per_part(studio):
    folder = project.prepare(ITEM, {})
    assert os.path.exists(os.path.join(folder, "compositions", "scene01.html"))
    assert os.path.exists(os.path.join(folder, "compositions", "scene02.html"))
    sc = project.scenes(folder)
    assert [s["start"] for s in sc] == [0.0, 2.0]
    assert [s["duration"] for s in sc] == [2.0, 3.5]
    assert sc[1] == {"n": 2, "file": "compositions/scene02.html", "start": 2.0, "duration": 3.5, "text": "Ek plug hai."}


def test_prepare_imports_script_as_studio(studio):
    project.prepare(ITEM, {})
    sid = library.make_id(ITEM)
    assert library.get_status(library.load_state(), sid) == "studio"
    assert pipeline.new_ids() == []


def test_index_has_voice_and_portrait_size(studio):
    html = open(os.path.join(project.prepare(ITEM, {}), "index.html"), encoding="utf-8").read()
    for want in ('data-width="1080"', 'data-height="1920"', 'src="voice.wav"', 'data-duration="5.5"',
                 'data-composition-src="compositions/scene02.html"'):
        assert want in html


def test_prepare_same_script_twice_reuses_folder(studio):
    a = project.prepare(ITEM, {})
    b = project.prepare(ITEM, {})
    assert a == b and len(library.load_scripts()) == 1 and len(studio) == 1


def test_prepare_saves_timings_and_script(studio):
    folder = project.prepare(ITEM, {})
    t = json.load(open(os.path.join(folder, "timings.json"), encoding="utf-8"))
    s = json.load(open(os.path.join(folder, "script.json"), encoding="utf-8"))
    assert t[1]["words"][0]["text"] == "plug" and s["id"] == library.make_id(ITEM)
