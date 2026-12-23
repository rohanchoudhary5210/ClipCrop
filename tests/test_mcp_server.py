"""The tools a Claude chat gets from mcp_server.py. No reel is made here: cli.py is never started."""
import asyncio
import json
import os
import subprocess

import pytest

pytest.importorskip("mcp")
import mcp_server as m  # noqa: E402
from core import library, paths  # noqa: E402

SCRIPT = {"hook": "Hi", "lines": ["one"], "cta": "", "style": {"voice": "x"}}


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    for name, p in {"HOME": "", "DATA": "data", "LIBRARY": "data/library.json", "STATE": "data/state.json", "STUDIO": "studio"}.items():
        monkeypatch.setattr(paths, name, str(tmp_path / p))
    (tmp_path / "data").mkdir()
    (tmp_path / "studio").mkdir()
    monkeypatch.setattr(m, "JOB_LOG", str(tmp_path / "data" / "job.log"))
    monkeypatch.setattr(m, "_job", None)
    return tmp_path


@pytest.fixture
def started(monkeypatch):
    calls = []
    monkeypatch.setattr(m, "_start", lambda what, *args: calls.append(args) or "Started")
    return calls


def _studio_reel(home, sid):
    folder = home / "studio" / f"2026-12-22-{sid}"
    folder.mkdir()
    (folder / "index.html").write_text("x")
    (folder / "script.json").write_text(json.dumps({"id": sid, "hook": "Hi"}))
    return folder


def test_the_tools_and_no_way_to_post():
    names = {t.name for t in asyncio.run(m.mcp.list_tools())}
    assert names == {"clipcrop_" + n for n in ("list_scripts", "import_scripts", "make", "make_status", "stop", "error_log", "sounds",
                                               "hear_recording", "studio_prepare", "studio_look", "studio_render")}


def test_a_second_import_keeps_the_first_file(home):
    m.clipcrop_import_scripts([SCRIPT], "Money tips")
    m.clipcrop_import_scripts([dict(SCRIPT, hook="Other")], "Money tips")
    hooks = {json.loads(f.read_text(encoding="utf-8"))[0]["hook"] for f in (home / "inbox").iterdir()}
    assert hooks == {"Hi", "Other"} and len(library.load_scripts()) == 2


def test_one_wrong_script_stops_the_import_and_says_which(home):
    with pytest.raises(m.ToolError, match="#2: missing lines"):
        m.clipcrop_import_scripts([SCRIPT, {"hook": "x"}], "t")
    assert not (home / "inbox").exists() and library.load_scripts() == []


def test_style_keys_that_do_not_exist_are_named():
    assert "colour" in m.clipcrop_import_scripts([dict(SCRIPT, style={"colour": "red", "font": "Arial"})], "t")


def test_make_only_takes_quick_reels_that_are_not_posted(home, started):
    m.clipcrop_import_scripts([SCRIPT, dict(SCRIPT, hook="Studio one"), dict(SCRIPT, hook="Posted")], "t")
    quick, studio, posted = (s["id"] for s in library.load_scripts())
    _studio_reel(home, studio)
    library.set_state(posted, status="uploaded")
    for wrong in ("nope", studio, posted):
        with pytest.raises(m.ToolError):
            m.clipcrop_make([quick, wrong])
    assert started == []
    m.clipcrop_make([quick])
    assert started == [("make", quick)]


def test_a_reel_from_somebody_else_stays_out_of_reach(home, started):
    m.clipcrop_import_scripts([SCRIPT], "t")
    folder = _studio_reel(home, library.load_scripts()[0]["id"])
    assert folder.name in m.clipcrop_list_scripts()
    m.clcp._set_locked(str(folder), True)
    assert m.clipcrop_list_scripts() == "No scripts."
    for tool in (m.clipcrop_studio_look, m.clipcrop_studio_render):
        with pytest.raises(m.ToolError, match="trusts"):
            tool(folder.name)
        with pytest.raises(m.ToolError, match="no Studio reel"):
            tool("..")
    assert started == []


def test_his_recording_and_choices_reach_the_command(home, monkeypatch):
    seen = {}
    monkeypatch.setattr(m, "_cli", lambda *args, **env: seen.update(env, args=args) or "folder")
    rec = home / "me.mp4"
    rec.write_bytes(b"x")
    m.clipcrop_studio_prepare([SCRIPT], "t", recording_file=str(rec), cut_pauses=False, show_captions=True)
    assert seen[m.recording.ENV] == str(rec) and seen[m.recording.KEEP_PAUSES] == "1" and seen[m.captions.ENV] == "1"
    assert seen["args"][0] == "studio-prepare" and os.path.exists(seen["args"][1])
    with pytest.raises(m.ToolError, match="exactly one"):
        m.clipcrop_studio_prepare([SCRIPT, SCRIPT], "t", recording_file=str(rec))


def test_an_error_is_the_message_without_the_traceback(monkeypatch):
    err = 'Voice...\nTraceback (most recent call last):\n  File "cli.py", line 1, in <module>\n    x()\nValueError: Not found: a\nCopy it exactly\n'
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess([], 1, "", err))
    with pytest.raises(m.ToolError) as e:
        m._cli("studio-prepare", "x.json")
    assert str(e.value) == "ValueError: Not found: a\nCopy it exactly"


def test_one_job_at_a_time_and_its_status(monkeypatch):
    class Proc:
        code = None

        def poll(self):
            return self.code

        def wait(self, timeout):
            if self.code is None:
                raise subprocess.TimeoutExpired("x", timeout)
            return self.code
    proc = Proc()
    monkeypatch.setattr(m.subprocess, "Popen", lambda *a, **k: proc)
    m._start("making 1 reel(s)", "make", "a")
    assert "still running" in m.clipcrop_make_status()
    with pytest.raises(m.ToolError, match="Still busy"):
        m._start("another", "make")
    proc.code = 0
    assert "finished" in m.clipcrop_make_status()
