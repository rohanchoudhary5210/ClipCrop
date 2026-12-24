import os
import time

import pytest

from core import paths
from core.studio import session as S


def _folder(name):
    os.makedirs(os.path.join(paths.STUDIO, name, "compositions"), exist_ok=True)
    index = os.path.join(paths.STUDIO, name, "index.html")
    if not os.path.exists(index):
        open(index, "w").close()


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "STUDIO", str(tmp_path / "studio"))
    os.makedirs(paths.STUDIO)
    st = {"make": ["2026-12-22-aaa", "2026-12-22-bbb"], "fail": set(), "rendered": [], "ok": True, "runs": [],
          "studio": [], "ai": [],
          "during": lambda n: None, "rendering": lambda job: None, "kept": []}

    def fake_run(agent, request, coded, log, keep=None, on_event=None, studio=False, resume=False, fast=False, env=None,
                 model="", effort=""):
        for name in st["make"]:
            _folder(name)
        st["runs"].append((request, resume))
        st["ai"].append((agent, model, effort))
        st["studio"].append(studio)
        st["fast"], st["env"] = fast, env
        on_event({"type": "system", "session_id": "chat-1"})
        log("agent working")
        st["during"](len(st["runs"]))
        return st["ok"]

    def fake_finish(folder, log=print, job=None):
        name = os.path.basename(folder)
        st["rendering"](job)
        if name in st["fail"]:
            raise RuntimeError("render broke")
        st["rendered"].append(name)
        return f"out/{name}.mp4"

    monkeypatch.setattr(S, "_apart", set())
    monkeypatch.setattr(S.ai_agent, "run", fake_run)
    monkeypatch.setattr(S.ai_agent, "stop", lambda proc: None)
    monkeypatch.setattr(S.project, "finish", fake_finish)
    monkeypatch.setattr(S.undo, "keep", lambda folder: st["kept"].append((os.path.basename(folder), len(st["runs"]))))
    monkeypatch.setattr(S.project, "selection", lambda folder: st.get("selected", ""))
    return st


def _run(**kw):
    s = S.Session("claude", "2 reels", live=False)
    events = []
    s.subscribe(events.append)
    s.start()
    s.join()
    return s, events


def test_renders_every_project_after_run(env):
    s, _ = _run()
    assert sorted(env["rendered"]) == ["2026-12-22-aaa", "2026-12-22-bbb"]
    assert s.state == "done"


def test_one_failed_render_doesnt_stop_others(env):
    env["fail"] = {"2026-12-22-aaa"}
    s, _ = _run()
    assert env["rendered"] == ["2026-12-22-bbb"]
    assert s.state == "failed" and any("render broke" in line for line in s.log)


def test_no_projects_no_render(env):
    env["make"] = []
    s, _ = _run()
    assert env["rendered"] == [] and s.state == "failed"
    assert "The AI didn't make any project" in s.log[-1]


def test_old_project_folders_are_not_rendered(env):
    os.makedirs(os.path.join(paths.STUDIO, "2026-12-01-old", "compositions"))
    old = os.path.join(paths.STUDIO, "2026-12-01-old")
    os.utime(old, (1, 1))
    os.utime(os.path.join(old, "compositions"), (1, 1))
    _run()
    assert "2026-12-01-old" not in env["rendered"]


def test_stop_skips_render(env, monkeypatch):
    s = S.Session("claude", "x", live=False)
    stopped = []
    monkeypatch.setattr(S.ai_agent, "stop", stopped.append)
    orig = S.ai_agent.run

    def run_then_stopped(*a, **kw):
        orig(*a, **kw)
        s.stop()
        return False

    monkeypatch.setattr(S.ai_agent, "run", run_then_stopped)
    s.start()
    s.join()
    assert s.state == "stopped" and env["rendered"] == []


def test_state_events_in_order(env):
    _, events = _run()
    states = [e["state"] for e in events if e["type"] == "state"]
    assert states == ["running", "rendering", "done"]
    assert any(e["type"] == "projects" and len(e["list"]) == 2 for e in events)


# ---- pause, resume, hand edits ----

def _scene(name="2026-12-22-aaa"):
    folder = os.path.join(paths.STUDIO, name, "compositions")
    _folder(name)
    path = os.path.join(folder, "scene01.html")
    open(path, "w").write("x")
    return path


def _running(env):
    """A session that is mid-run, without its threads."""
    s = S.Session("claude", "x", live=False)
    s.started, s.state, s.chat = time.time() - 5, "running", "chat-1"
    s.events = []
    s.subscribe(s.events.append)
    return s


def _write_event(path, tid="t1"):
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": tid, "name": "Edit", "input": {"file_path": path}}]}}


def test_agent_write_is_not_a_hand_edit(env):
    s, path = _running(env), _scene()
    s.check_edits()
    s._on_event(_write_event(path))
    os.utime(path, (time.time() + 1, time.time() + 1))
    s.check_edits(now=time.time() + 10)
    assert s.state == "running" and s.edited == set()
    assert any(e["type"] == "arrow" and e["scene"] == 1 for e in s.events)


def test_unexplained_change_pauses(env):
    s, path = _running(env), _scene()
    s.check_edits()
    os.utime(path, (time.time() + 1, time.time() + 1))
    s.check_edits(now=time.time() + 10)
    assert s.state == "paused" and s.edited == {path}
    assert {"type": "paused", "reason": "hand edit"} in s.events


def test_first_look_at_a_new_project_is_not_an_edit(env):
    s = _running(env)
    s.check_edits()
    _scene()
    s.check_edits(now=time.time() + 10)
    assert s.state == "running"


def test_resume_lists_changed_files(env):
    env["make"] = []
    s, path = _running(env), _scene()
    s.check_edits()
    s.pause()
    os.utime(path, (time.time() + 5, time.time() + 5))
    assert s.resume()
    s.join()
    text, chat = env["runs"][0]
    assert chat == "chat-1" and os.path.join("2026-12-22-aaa", "compositions", "scene01.html") in text
    assert s.state == "done" and env["rendered"] == ["2026-12-22-aaa"]


def test_pause_during_run_doesnt_render(env):
    s = S.Session("claude", "x", live=False)
    env["during"] = lambda n: s.pause()
    s.start()
    s.join()
    assert s.state == "paused" and env["rendered"] == []


def test_resume_before_the_chat_exists_starts_the_request_again(env):
    s = _running(env)
    s.chat = None
    s.pause()
    s.resume()
    s.join()
    assert env["runs"] == [("x", None)]


def test_resume_after_done_is_refused(env):
    s, _ = _run()
    assert s.state == "done" and s.resume() is False and len(env["runs"]) == 1


def test_activity_file_moves_arrows_once(env):
    s, path = _running(env), _scene()
    f = os.path.join(paths.STUDIO, "2026-12-22-aaa", ".activity.jsonl")
    open(f, "w").write('{"project": "wrong", "agent": "motion", "scene": 1, "doing": "a"}\n{"project": "x", "ag')
    s.read_activity()
    s.read_activity()
    arrows = [e for e in s.events if e["type"] == "arrow"]
    assert len(arrows) == 1 and arrows[0]["project"] == "2026-12-22-aaa"  # the folder it is in; half a line waits


# ---- Tell the AI ----

def test_say_while_running_is_queued_then_sent(env):
    s = S.Session("claude", "x", live=False)
    events = []
    s.subscribe(events.append)
    env["during"] = lambda n: n == 1 and (s.say("bigger text", "2026-12-22-aaa"), s.say("red", "2026-12-22-aaa"))
    s.start()
    s.join()
    assert len(env["runs"]) == 2 and env["runs"][1][1] == "chat-1"
    assert "bigger text" in env["runs"][1][0] and "red" in env["runs"][1][0]
    assert [len(e["items"]) for e in events if e["type"] == "queue"] == [1, 2, 0]
    assert s.state == "done" and sorted(env["rendered"]) == ["2026-12-22-aaa", "2026-12-22-bbb"]  # once each


def test_say_when_done_resumes_and_rerenders(env):
    s, _ = _run()
    env["rendered"].clear()
    env["make"] = []
    old = time.time() - 60
    for name in os.listdir(paths.STUDIO):  # nothing touched since the first render
        for p in (os.path.join(paths.STUDIO, name, "compositions"), os.path.join(paths.STUDIO, name)):
            os.utime(p, (old, old))
    s.say("scene 2 bigger", "2026-12-22-bbb")
    s.join()
    assert env["runs"][1][1] == "chat-1" and "scene 2 bigger" in env["runs"][1][0]
    assert env["rendered"] == ["2026-12-22-bbb"] and s.state == "done"


def test_selection_included(env):
    s, _ = _run()
    env["selected"] = "<p class=line> in scene02"
    s.say("bigger", "2026-12-22-aaa")
    s.join()
    assert "selected: <p class=line> in scene02" in env["runs"][1][0]


def test_half_made_project_is_not_listed(env):
    s = _running(env)
    os.makedirs(os.path.join(paths.STUDIO, "2026-12-22-ccc", "compositions"))  # studio-prepare is still at it
    assert s.projects() == []
    _folder("2026-12-22-ccc")
    assert len(s.projects()) == 1


# ---- reopening an old reel ----

def test_reopened_reel_edits_without_making_a_new_script(env):
    _folder("2026-12-01-old")
    _folder("2026-12-01-other")
    s = S.Session.reopen("claude", os.path.join(paths.STUDIO, "2026-12-01-old"))
    assert s.state == "done" and [os.path.basename(p) for p in s.projects()] == ["2026-12-01-old"]
    env["make"] = []
    s.say("bigger", "2026-12-01-old")
    s.join()
    assert env["runs"][0][1] is None and "bigger" in env["runs"][0][0] and env["studio"] == ["edit"]
    assert env["rendered"] == ["2026-12-01-old"] and s.state == "done"


def test_a_run_leaves_reopened_reels_alone(env):
    """Editing an old reel while the AI makes a new one is not a hand edit in the new one, and it isn't rendered by it."""
    _folder("2026-12-01-old")
    old = os.path.join(paths.STUDIO, "2026-12-01-old")
    S.Session.reopen("claude", old)
    s = _running(env)
    assert s.projects() == []


def test_fast_reaches_the_agent(env):
    for fast in (True, False):
        s = S.Session("claude", "x", live=False, fast=fast)
        s.start()
        s.join()
        assert env["fast"] is fast


# ---- found in review ----

def test_agent_that_gives_up_is_not_done(env):
    """E.g. the plan's limit is reached halfway: what exists is rendered, but it must not look finished."""
    env["ok"] = False
    s, _ = _run()
    assert env["rendered"] and s.state == "failed" and any("stopped early" in line for line in s.log)


def test_stop_forgets_waiting_sentences(env):
    s = S.Session("claude", "x", live=False)
    env["during"] = lambda n: n == 1 and (s.say("old wish", "2026-12-22-aaa"), s.stop())
    s.start()
    s.join()
    env["during"] = lambda n: None
    s.say("new wish", "2026-12-22-aaa")
    s.join()
    assert len(env["runs"]) == 2 and "old wish" not in env["runs"][1][0]


def test_clipcrops_own_change_does_not_pause_the_ai(env):
    s, path = _running(env), _scene()
    s.check_edits()
    os.utime(path, (time.time() + 1, time.time() + 1))
    s.own_change(os.path.join(paths.STUDIO, "2026-12-22-aaa"))
    s.check_edits(now=time.time() + 10)
    assert s.state == "running" and not s.edited


def test_closed_page_stops_listening(env):
    s = S.Session("claude", "x", live=False)
    got = []
    s.subscribe(got.append)
    s.unsubscribe(got.append)
    s.say_log("hi")
    assert got == [] and s._subs == []


# ---- stopping and finishing renders ----

def _stops(job):
    if job.stopped:
        raise S.project.Stopped()


def test_stop_ends_the_render(env):
    s = S.Session("claude", "x", live=False)
    events = []
    s.subscribe(events.append)
    env["rendering"] = lambda job: (s.stop(), _stops(job))
    s.start()
    s.join()
    assert s.state == "stopped" and env["rendered"] == []
    assert [e["project"] for e in events if e["type"] == "rendering"] == ["2026-12-22-aaa"]  # and not the next one
    assert [e["error"] for e in events if e["type"] == "render_failed"] == [""]


def _wait(until):
    end = time.time() + 5
    while not until():  # asked once a round: it may do something, like start a render
        assert time.time() < end
        time.sleep(0.01)


def test_finish_twice_renders_once(env):
    import threading
    _folder("2026-12-01-old")
    folder, go = os.path.join(paths.STUDIO, "2026-12-01-old"), threading.Event()
    s = S.Session.reopen("claude", folder)
    env["rendering"] = lambda job: go.wait(5)
    assert s.finish(folder) is True and s.finish(folder) is False
    go.set()
    _wait(lambda: any(e["type"] == "rendered" for e in s.history))
    assert env["rendered"] == ["2026-12-01-old"]
    _wait(lambda: s.finish(folder))  # done: it can be rendered again


def test_failed_finish_says_why(env):
    _folder("2026-12-01-old")
    env["fail"] = {"2026-12-01-old"}
    folder = os.path.join(paths.STUDIO, "2026-12-01-old")
    s = S.Session.reopen("claude", folder)
    s.finish(folder)
    _wait(lambda: any(e["type"] == "render_failed" for e in s.history))
    assert [e["error"] for e in s.history if e["type"] == "render_failed"] == ["render broke"]


# ---- undo the AI's change ----

def test_a_copy_is_kept_before_each_sentence(env):
    """Only of the reel it is about, and none before the first run: there is nothing to go back to."""
    s, _ = _run()
    assert env["kept"] == []
    s.say("bigger", "2026-12-22-bbb")
    s.join()
    s.say("red", "2026-12-22-aaa")
    s.join()
    assert env["kept"] == [("2026-12-22-bbb", 1), ("2026-12-22-aaa", 2)]


def test_a_copy_that_fails_does_not_stop_the_ai(env, monkeypatch):
    s, _ = _run()

    def full(folder):
        raise OSError("disk full")
    monkeypatch.setattr(S.undo, "keep", full)
    s.say("bigger", "2026-12-22-bbb")
    s.join()
    assert len(env["runs"]) == 2 and any("can't be undone" in line for line in s.log)


def test_undo_waits_for_the_ai(env, monkeypatch):
    monkeypatch.setattr(S.undo, "undo", lambda folder: pytest.fail("changed files under the AI"))
    s = _running(env)
    for state in ("running", "rendering"):
        s.state = state
        with pytest.raises(ValueError, match="AI"):
            s.undo("2026-12-22-aaa")


def test_the_ai_hears_about_an_undo_once(env, monkeypatch):
    undone = []
    monkeypatch.setattr(S.undo, "undo", lambda folder: undone.append(os.path.basename(folder)))
    s, _ = _run()
    s.undo("2026-12-22-aaa")
    s.say("green instead", "2026-12-22-aaa")
    s.join()
    s.say("bigger", "2026-12-22-aaa")
    s.join()
    assert undone == ["2026-12-22-aaa"]
    assert "undid" in env["runs"][1][0] and "undid" not in env["runs"][2][0]


def test_progress_reaches_the_page_but_not_the_history(env):
    s = S.Session("claude", "x", live=False)
    got = []
    s.subscribe(got.append)
    env["rendering"] = lambda job: job.progress(42)
    s.start()
    s.join()
    assert {"type": "progress", "project": "2026-12-22-aaa", "pct": 42} in got
    assert not any(e["type"] == "progress" for e in s.history)  # a page that opens later needs only the newest


# ---- his own recording ----

def test_recording_is_heard_before_the_ai_starts(env, monkeypatch):
    monkeypatch.setattr(S.recording_layer, "ask_for", lambda text, path: f"{text} + words of {path}")
    s = S.Session("claude", "funny", live=False, recording="me.mp4")
    s.start()
    s.join()
    assert env["runs"][0][0] == "funny + words of me.mp4" and env["env"] == {S.recording_layer.ENV: "me.mp4"}
    s.say("bigger", "2026-12-22-aaa")
    s.join()
    assert "words of" not in env["runs"][1][0]  # the AI has them already


def test_a_recording_without_speech_stops_the_run(env, monkeypatch):
    def nothing(text, path):
        raise RuntimeError("No speech found")
    monkeypatch.setattr(S.recording_layer, "ask_for", nothing)
    s = S.Session("claude", "funny", live=False, recording="me.mp4")
    s.start()
    s.join()
    assert s.state == "failed" and env["runs"] == [] and any("No speech found" in line for line in s.log)


def test_a_new_model_or_effort_counts_from_the_next_sentence(env):
    s, events = _run()
    s.choose("claude", "sonnet", "high")
    s.say("bigger", "2026-12-22-aaa")
    s.join()
    assert env["ai"] == [("claude", "", ""), ("claude", "sonnet", "high")]
    assert env["runs"][1][1] == "chat-1"  # the same conversation goes on
    assert {"type": "ai", "agent": "claude", "model": "sonnet", "effort": "high"} in events


def test_another_ai_starts_its_own_conversation(env):
    s, _ = _run()
    s.choose("agy", "gemini-helium", "low")
    s.say("bigger", "2026-12-22-aaa")
    s.join()
    assert env["ai"][1] == ("agy", "gemini-helium", "low") and env["runs"][1][1] is None and env["studio"][1] == "edit"
    assert s.tracker.agent == "agy"


def test_the_ai_is_not_switched_in_the_middle_of_its_work(env):
    s = S.Session("claude", "x", live=False)
    said = []

    def during(n):
        with pytest.raises(ValueError) as e:
            s.choose("agy", "", "")
        said.append(str(e.value))
        s.choose("claude", "haiku", "low")  # the same AI can change its model
    env["during"] = during
    s.start()
    s.join()
    assert "done" in said[0] and (s.agent, s.model, s.effort) == ("claude", "haiku", "low")


def test_a_model_that_ai_does_not_have_is_refused(env):
    s, _ = _run()
    for bad in (("claude", "gemini-helium", ""), ("agy", "gemini-helium", "max"), ("x", "", ""), ("claude", None, None)):
        with pytest.raises(ValueError):
            s.choose(*bad)
    assert (s.agent, s.model, s.effort) == ("claude", "", "")


def test_a_change_right_after_send_waits_for_the_next_sentence(env, monkeypatch):
    s, _ = _run()
    monkeypatch.setattr(S.undo, "keep", lambda folder: s.choose("claude", "sonnet", ""))  # while the copy is being made
    s.choose("claude", "haiku", "low")
    s.say("bigger", "2026-12-22-aaa")
    s.join()
    s.say("smaller", "2026-12-22-aaa")
    s.join()
    assert env["ai"][1:] == [("claude", "haiku", "low"), ("claude", "sonnet", "")]


def test_the_wish_to_keep_pauses_reaches_the_agents_commands(env, monkeypatch):
    monkeypatch.setattr(S.recording_layer, "ask_for", lambda text, path: text)
    for tidy, want in ((True, None), (False, "1")):
        s = S.Session("claude", "x", live=False, recording="me.mp4", tidy=tidy)
        s.start()
        s.join()
        assert env["env"].get(S.recording_layer.KEEP_PAUSES) == want and env["env"][S.recording_layer.ENV] == "me.mp4"


def test_the_voice_he_picked_reaches_the_agents_commands(env):
    for voice in ("hi-IN-SwaraNeural", ""):
        s = S.Session("claude", "x", False, voice=voice)
        s.start()
        s.join(10)
        assert (env["env"] or {}).get("CLIPCROP_VOICE", "") == voice
