import json
import os

import pytest

from core import library, paths, pipeline, render, style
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
        seen.get("during", lambda: None)()

    class FakeProc:
        def __init__(self, cmd, **kw):
            fake_run(cmd, **kw)
            self.returncode = seen.get("code", 0)
            self.stdout = iter(seen.get("says", ["hf said no\n"]))

        def wait(self):
            return self.returncode

    def fake_ff(args, cwd=None):
        open(args[-1], "wb").write(b"final")

    monkeypatch.setattr(project.subprocess, "Popen", FakeProc)
    monkeypatch.setattr(project.ai_agent, "stop", lambda proc: None)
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


# ---- scene length ----

@pytest.fixture
def paused_voice(studio, monkeypatch):
    """A fake voice whose parts get longer with their pauses, like the real one."""
    def timings(script, cfg, secrets, log=print, voice_out=None):
        os.makedirs(os.path.dirname(voice_out), exist_ok=True)
        open(voice_out, "wb").write(b"RIFF")
        pauses, t, out = (script.get("style") or {}).get("pauses") or [], 0.0, []
        for i, (text, d) in enumerate([(script["hook"], 2.0), (script["lines"][0], 3.5)]):
            d += (pauses[i] or 0) if i < len(pauses) else 0
            out.append({"part": i, "text": text, "start": t, "end": t + d, "duration": d, "words": []})
            t += d
        return out
    monkeypatch.setattr(project.reel_render, "line_timings", timings)


def _read(folder, *names):
    return open(os.path.join(folder, *names), encoding="utf-8").read()


def test_extend_shifts_later_scenes(paused_voice):
    folder = project.prepare(ITEM, {})
    sc = project.extend_scene(folder, 1, 0.5, {})
    assert [(s["start"], s["duration"]) for s in sc] == [(0.0, 2.5), (2.5, 3.5)]
    assert json.loads(_read(folder, "script.json"))["style"]["pauses"] == [0.5, 0]
    assert json.loads(_read(folder, "timings.json"))[1]["start"] == 2.5
    assert _read(folder, "index.html").count('data-duration="6"') == 2  # the whole reel and its voice
    assert project.extend_scene(folder, 1, -0.5, {})[0]["duration"] == 2.0  # and back


def test_cannot_shorten_below_line(paused_voice):
    folder = project.prepare(ITEM, {})
    before = _read(folder, "index.html"), _read(folder, "script.json")
    with pytest.raises(ValueError, match="can't be shorter than its line"):
        project.extend_scene(folder, 2, -0.5, {})
    assert (_read(folder, "index.html"), _read(folder, "script.json")) == before


def test_scene_file_duration_updated(paused_voice):
    folder = project.prepare(ITEM, {})
    path = os.path.join(folder, "compositions", "scene01.html")
    html = _read(folder, "compositions", "scene01.html").replace("MCP kya hai?", '<b data-duration="1">Mera text</b>')
    open(path, "w", encoding="utf-8").write(html)
    project.extend_scene(folder, 1, 0.5, {})
    assert _read(folder, "compositions", "scene01.html") == html.replace('data-duration="2"', 'data-duration="2.5"')


def test_extend_keeps_what_rohan_added_to_index(paused_voice):
    folder = project.prepare(ITEM, {})
    mine = '<img id="logo" src="assets/logo.png" data-start="1" data-duration="2">'
    index = _read(folder, "index.html").replace("      <audio id", mine + "\n      <audio id")
    open(os.path.join(folder, "index.html"), "w", encoding="utf-8").write(index)
    project.extend_scene(folder, 1, 0.5, {})
    assert mine in _read(folder, "index.html")


# ---- music and beats ----

def test_beats_run_when_music_given(studio, monkeypatch, tmp_path):
    song = tmp_path / "song.mp3"
    song.write_bytes(b"mp3")
    ran = []
    monkeypatch.setattr(project.ff, "duration", lambda p: 60.0)
    made = []
    monkeypatch.setattr(project.ff, "run", lambda args, cwd=None: (made.append(args), open(args[-1], "wb").write(b"even"))[0])
    monkeypatch.setattr(project.subprocess, "run", lambda cmd, **kw: ran.append((cmd, kw["cwd"], kw["env"]))
                        or project.subprocess.CompletedProcess(cmd, 0, "", ""))
    folder = project.prepare(dict(ITEM, style={"music": str(song), "music_volume": 0.2}), {"music_volume": 0.12})
    assert open(os.path.join(folder, "music.mp3"), "rb").read() == b"even"
    assert str(song) in made[0] and "loudnorm" in " ".join(made[0]) and "-stream_loop" in made[0]  # even loudness, never too short
    cmd, cwd, env = ran[0]
    assert "beats" in cmd and cwd == folder and env["HYPERFRAMES_NO_TELEMETRY"] == "1"
    html = _read(folder, "index.html")
    assert '<audio id="music"' in html and 'src="music.mp3"' in html and 'data-volume="0.2"' in html
    assert 'data-fade-out="1"' in html


def test_no_music_no_beats(studio, monkeypatch):
    monkeypatch.setattr(project.subprocess, "run", lambda *a, **kw: pytest.fail("ran something"))
    for style in ({}, {"music": "none"}):
        folder = project.prepare(dict(ITEM, hook="h" + str(style), style=style), {})
        assert 'id="music"' not in _read(folder, "index.html")


def test_extend_keeps_music_to_the_end(paused_voice, monkeypatch, tmp_path):
    (tmp_path / "song.mp3").write_bytes(b"mp3")
    monkeypatch.setattr(project, "_find_beats", lambda folder, log: None)
    monkeypatch.setattr(project.ff, "duration", lambda p: 5.8)
    monkeypatch.setattr(project.ff, "run", lambda args, cwd=None: open(args[-1], "wb").write(b"x"))
    folder = project.prepare(dict(ITEM, style={"music": str(tmp_path / "song.mp3")}), {})
    music = lambda: _read(folder, "index.html").split('id="music"')[1].split("data-volume")[0]
    assert 'data-duration="5.5"' in music()
    project.extend_scene(folder, 1, 0.5, {})
    assert 'data-duration="5.8"' in music()  # the reel is 6 s now, the track only 5.8
    index = _read(folder, "index.html").replace('data-duration="5.8"', 'data-duration="3"')
    open(os.path.join(folder, "index.html"), "w", encoding="utf-8").write(index)
    project.extend_scene(folder, 1, 0.5, {})
    assert 'data-duration="3"' in music()  # Rohan cut it short himself


def test_reels_lists_projects_newest_first(studio):
    assert project.reels() == []
    a = project.prepare(ITEM, {})
    b = project.prepare(dict(ITEM, hook="Second"), {})
    os.utime(os.path.join(a, "index.html"), (1, 1))
    os.makedirs(os.path.join(paths.STUDIO, "2026-12-22-half"))  # not ready
    assert [(r["folder"], r["hook"]) for r in project.reels()] == [(b, "Second"), (a, "MCP kya hai?")]
    assert project.reels()[0]["id"] == json.loads(_read(b, "script.json"))["id"]


def test_animation_library_is_local(studio):
    folder = project.prepare(ITEM, {})
    html = _read(folder, "index.html")
    assert 'src="gsap.min.js"' in html and "https://" not in html
    assert "GSAP 3.15.0" in _read(folder, "gsap.min.js")[:200]


# ---- one look at a reel for the agent ----

def _scene_html(n):
    return f'<template><div data-composition-id="{n}">' + "<path/>" * 10 + "</div></template>"


def test_look_checks_and_photographs_every_scene_once(studio, monkeypatch):
    folder = project.prepare(ITEM, {})
    runs = []

    def hf(args, folder_, timeout=None):
        runs.append(args)
        out = ""
        if args[0] == "check":
            out = ("  \u26a0 nested_media_start_basis_ambiguous: <audio id=x> has data-start\n    a.html\n"
                   "  \u2717 t=1s text_occluded .line \"Hi\"\n    Fix: raise it\n  other line\n")
        else:
            d = os.path.join(folder_, args[[a.startswith("--output=") for a in args].index(True)][9:])
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, "contact-sheet-1.jpg"), "w").close()
        return project.subprocess.CompletedProcess(args, 0, out, "")
    monkeypatch.setattr(project, "_hf", hf)
    text = project.look(folder)
    assert sorted(a[0] for a in runs) == ["check", "snapshot"]
    at = next(a for a in runs[0] + runs[1] if a.startswith("--at="))
    times = [float(x) for x in at[5:].split(",")]
    assert len(times) == 8 and times == sorted(times) and times[0] < 0.2 and times[3] < 2.0 < times[4] and times[-1] < 5.5
    assert "text_occluded" in text and "Fix: raise it" in text and "nested_media" not in text and "other line" not in text
    assert "contact-sheet-1.jpg" in text


def test_look_names_scenes_with_too_many_shapes(studio, monkeypatch):
    """Thousands of inline shapes once made every check take 4 minutes instead of 10 seconds."""
    folder = project.prepare(ITEM, {})
    path = os.path.join(folder, "compositions", "scene02.html")
    open(path, "w", encoding="utf-8").write("<template><div>" + "<path d='M0 0'/>" * 700 + "</div></template>")
    monkeypatch.setattr(project, "_hf", lambda a, f, timeout=None: project.subprocess.CompletedProcess(a, 0, "", ""))
    text = project.look(folder)
    assert "scene02" in text and "702" in text and "assets" in text and "scene01" not in text


def test_look_survives_a_check_that_never_ends(studio, monkeypatch):
    folder = project.prepare(ITEM, {})

    def hf(args, folder_, timeout=None):
        raise project.subprocess.TimeoutExpired(args, timeout)
    monkeypatch.setattr(project, "_hf", hf)
    assert "took too long" in project.look(folder)


def test_look_shows_each_kind_of_warning_once(studio, monkeypatch):
    folder = project.prepare(ITEM, {})
    out = "".join(f'  \u26a0 t=1s outside_safe_zone span "w{i}" is outside\n    Fix: move it\n' for i in range(30))
    monkeypatch.setattr(project, "_hf", lambda a, f, timeout=None: project.subprocess.CompletedProcess(a, 0, out, ""))
    text = project.look(folder)
    assert text.count("outside_safe_zone") == 1 and "30 x" in text and "w0" in text and "w2" in text and "w9" not in text


# ---- stopping a render ----

def test_a_stopped_render_leaves_the_old_video_and_status(made):
    folder = project.prepare(ITEM, {})
    out = project.finish(folder)
    open(out, "wb").write(b"old video")
    library.set_state(library.make_id(ITEM), status="studio")
    job = project.Job()
    made["during"] = job.stop
    with pytest.raises(project.Stopped):
        project.finish(folder, job=job)
    assert open(out, "rb").read() == b"old video"
    assert library.get_status(library.load_state(), library.make_id(ITEM)) == "studio"


def test_stop_while_the_phone_video_is_made(made, monkeypatch):
    folder, job = project.prepare(ITEM, {}), project.Job()
    monkeypatch.setattr(project.ff, "run", lambda args, cwd=None: (open(args[-1], "wb").close(), job.stop()))
    with pytest.raises(project.Stopped):
        project.finish(folder, job=job)
    assert os.listdir(paths.OUTPUT) == []


def test_a_broken_render_leaves_the_old_video(made, monkeypatch):
    folder = project.prepare(ITEM, {})
    out = project.finish(folder)

    def breaks(args, cwd=None):
        open(args[-1], "wb").write(b"half")
        raise RuntimeError("disk full")

    monkeypatch.setattr(project.ff, "run", breaks)
    with pytest.raises(RuntimeError, match="disk full"):
        project.finish(folder)
    assert open(out, "rb").read() == b"final"


BAR = ["  ██░░  25%  Capturing frame 1/398\n", '@hf-progress {"code":"capture","done":1,"total":398,"pct":25}\n',
       '@hf-progress {"code":"capture","done":4,"total":398,"pct":25}\n', '@hf-progress {"code":"encode","pct":80}\n']


def test_render_tells_how_far_it_is(made):
    folder, seen = project.prepare(ITEM, {}), []
    made["says"] = BAR
    project.finish(folder, job=project.Job(seen.append))
    assert seen == [25, 80]  # each number once


def test_a_failed_render_shows_the_reason_not_the_progress(made):
    folder = project.prepare(ITEM, {})
    made.update(code=1, says=["scene02 is broken\n"] + BAR * 50)
    with pytest.raises(RuntimeError) as e:
        project.finish(folder)
    assert "scene02 is broken" in str(e.value) and "hf-progress" not in str(e.value) and "Capturing" not in str(e.value)


def test_finish_removes_only_the_check_photos(made):
    folder = project.prepare(ITEM, {})
    look = os.path.join(folder, ".hyperframes", "look", "s1")
    os.makedirs(look)
    os.makedirs(os.path.join(folder, "assets"))
    gone = os.path.join(look, "frame-00-at-0.05s.png")
    stay = [os.path.join(look, "contact-sheet.jpg"), os.path.join(look, "logo.png"),
            os.path.join(folder, "assets", "frame-00-at-0.05s.png")]
    for p in [gone] + stay:
        open(p, "wb").close()
    project.finish(folder)
    assert not os.path.exists(gone) and all(os.path.exists(p) for p in stay)


# ---- changing what a scene says ----

@pytest.fixture
def talking(studio, monkeypatch):
    """A fake voice that needs a second per word."""
    def timings(script, cfg, secrets, log=print, voice_out=None):
        t, out = 0.0, []
        for i, text in enumerate([script["hook"]] + script["lines"] + ([script["cta"]] if script["cta"] else [])):
            d = float(len(text.split()))
            out.append({"part": i, "text": text, "start": t, "end": t + d, "duration": d, "words": []})
            t += d
        open(voice_out, "w").write(" ".join(p["text"] for p in out))
        return out
    monkeypatch.setattr(project.reel_render, "line_timings", timings)


def test_change_line_remakes_voice_and_times_but_not_the_design(talking):
    folder = project.prepare(dict(ITEM, cta="Follow karo"), {})
    scene = _read(folder, "compositions", "scene02.html")
    sc = project.change_line(folder, 2, "  Ek chhota\n plug hai. ", {})
    assert [(s["start"], s["duration"], s["text"]) for s in sc] == [
        (0.0, 3.0, "MCP kya hai?"), (3.0, 4.0, "Ek chhota plug hai."), (7.0, 2.0, "Follow karo")]
    assert "Ek chhota plug hai." in _read(folder, "voice.wav")
    assert _read(folder, "compositions", "scene02.html") == scene.replace('data-duration="3"', 'data-duration="4"')


def test_a_changed_line_is_not_read_from_the_old_spelling(talking):
    folder = project.prepare(dict(ITEM, style={"say": ["एक", "दो"], "voices": ["a", "b"]}), {})
    project.change_line(folder, 2, "Naya plug", {})
    style = json.loads(_read(folder, "script.json"))["style"]
    assert style == {"say": ["एक", ""], "voices": ["a", "b"], "tight": True}
    assert library.load_scripts()[0]["style"] == style


def test_an_old_reel_keeps_the_pauses_its_scenes_were_made_for(talking, monkeypatch):
    """Else changing one line would shorten every other scene and cut its animation off."""
    asked, made = [], project.reel_render.line_timings
    monkeypatch.setattr(project.reel_render, "line_timings", lambda script, cfg, *a, **k: (
        asked.append(style.effective(script, cfg).get("tight")), made(script, cfg, *a, **k))[1])
    folder = project.prepare(ITEM, {})
    project.change_line(folder, 2, "Naya plug", {})
    script = json.loads(_read(folder, "script.json"))
    for look in ({}, {"voices": ["a", "b"]}):  # made before ClipCrop cut the silence; it did for several voices
        with open(os.path.join(folder, "script.json"), "w", encoding="utf-8") as f:
            json.dump(dict(script, style=look), f)
        project.change_line(folder, 2, "Naya plug", {})
    assert asked == [True, True, False, True]


def test_change_line_works_for_hook_and_ending(talking):
    folder = project.prepare(dict(ITEM, cta="Follow karo"), {})
    project.change_line(folder, 1, "MCP?", {})
    project.change_line(folder, 3, "Save karo", {})
    s = json.loads(_read(folder, "script.json"))
    assert (s["hook"], s["lines"], s["cta"]) == ("MCP?", ["Ek plug hai."], "Save karo")


def test_change_line_keeps_the_same_reel_in_the_library(talking):
    folder = project.prepare(ITEM, {})
    project.change_line(folder, 1, "MCP?", {})
    lib = library.load_scripts()
    assert [(s["id"], s["hook"]) for s in lib] == [(library.make_id(ITEM), "MCP?")]


def test_a_line_that_cannot_be_changed_changes_nothing(talking, monkeypatch):
    folder = project.prepare(ITEM, {})
    before = [_read(folder, f) for f in ("script.json", "timings.json", "index.html", "voice.wav")]
    for n, text in ((1, "  "), (9, "hi")):
        with pytest.raises(ValueError):
            project.change_line(folder, n, text, {})

    def no_internet(*a, **kw):
        raise OSError("no internet")
    monkeypatch.setattr(project.reel_render, "line_timings", no_internet)
    with pytest.raises(OSError):
        project.change_line(folder, 1, "MCP?", {})
    assert [_read(folder, f) for f in ("script.json", "timings.json", "index.html", "voice.wav")] == before


def test_his_own_recording_cannot_be_reworded(talking):
    folder = project.prepare(dict(ITEM, style={"mode": "raw"}), {})
    with pytest.raises(ValueError, match="your own recording"):
        project.change_line(folder, 1, "MCP?", {})


def test_undo_takes_the_library_back_too(talking):
    from core.studio import undo
    folder = project.prepare(ITEM, {})
    undo.keep(folder)
    project.change_line(folder, 1, "MCP?", {})
    undo.undo(folder)
    assert project.scenes(folder)[0]["text"] == library.load_scripts()[0]["hook"] == "MCP kya hai?"


def test_a_reel_whose_voice_failed_can_be_prepared_again(studio, monkeypatch):
    works = project.reel_render.line_timings

    def no_internet(*a, **kw):
        raise OSError("no internet")
    monkeypatch.setattr(project.reel_render, "line_timings", no_internet)
    with pytest.raises(OSError):
        project.prepare(ITEM, {})
    monkeypatch.setattr(project.reel_render, "line_timings", works)
    assert os.path.exists(os.path.join(project.prepare(ITEM, {}), "index.html"))


def test_a_program_lying_in_a_reels_folder_is_never_started():
    """HyperFrames' .cmd looks for "node", and Windows looks in the current folder first unless this is set."""
    assert project.hf_env()["NoDefaultCurrentDirectoryInExePath"] == "1"
