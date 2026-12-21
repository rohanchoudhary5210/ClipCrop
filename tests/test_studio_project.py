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

    monkeypatch.setattr(project.reel_render, "line_timings", fake_timings)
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


@pytest.fixture
def made(studio, monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "OUTPUT", str(tmp_path / "out"))
    os.makedirs(paths.OUTPUT)
    seen = {}

    def fake_run(cmd, cwd=None, env=None, **kw):
        seen.update(cmd=cmd, cwd=cwd, env=env)
        out = cmd[cmd.index("-o") + 1]
        os.makedirs(os.path.dirname(os.path.join(cwd, out)), exist_ok=True)
        open(os.path.join(cwd, out), "wb").write(b"mp4")
        return project.subprocess.CompletedProcess(cmd, seen.get("code", 0), "hf said no", "")

    def fake_ff(args, cwd=None):
        open(args[-1], "wb").write(b"final")

    monkeypatch.setattr(project.subprocess, "run", fake_run)
    monkeypatch.setattr(project.ff, "run", fake_ff)
    monkeypatch.setattr(project.ff, "duration", lambda p: 5.5)
    return seen


def test_render_runs_hyperframes_without_telemetry(made):
    folder = project.prepare(ITEM, {})
    out = project.render(folder)
    assert made["env"]["HYPERFRAMES_NO_TELEMETRY"] == "1"
    assert made["cwd"] == folder and "render" in made["cmd"] and "-o" in made["cmd"]
    assert os.path.dirname(out) == paths.OUTPUT and out.endswith("_" + library.make_id(ITEM) + ".mp4")


def test_finish_writes_caption_srt_and_marks_made(made):
    folder = project.prepare(ITEM, {})
    out = project.finish(folder)
    assert open(out[:-4] + ".txt", encoding="utf-8").read().strip() == "MCP #ai"
    srt = open(out[:-4] + ".srt", encoding="utf-8").read()
    assert "MCP" in srt and "00:00:02,600" in srt  # "plug" said 0.6 s into part 2, which starts at 2.0
    st = library.load_state()[library.make_id(ITEM)]
    assert st["status"] == "made" and st["video"] == out


def test_render_failure_keeps_status_studio(made):
    folder = project.prepare(ITEM, {})
    made["code"] = 1
    with pytest.raises(RuntimeError, match="hf said no"):
        project.finish(folder)
    assert library.get_status(library.load_state(), library.make_id(ITEM)) == "studio"


def test_index_elements_have_ids_for_studio_and_render(studio):
    html = open(os.path.join(project.prepare(ITEM, {}), "index.html"), encoding="utf-8").read()
    assert '<audio id="voice"' in html  # without an id HyperFrames renders the audio silent
    assert 'id="scene01-layer"' in html and 'id="scene02-layer"' in html
