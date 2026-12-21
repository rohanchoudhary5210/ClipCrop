import os

import pytest

from core import paths
from core.studio import session as S


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "STUDIO", str(tmp_path / "studio"))
    os.makedirs(paths.STUDIO)
    st = {"make": ["2026-12-22-aaa", "2026-12-22-bbb"], "fail": set(), "rendered": [], "ok": True}

    def fake_run(agent, request, coded, log, keep=None, on_event=None, studio=False, resume=False):
        for name in st["make"]:
            os.makedirs(os.path.join(paths.STUDIO, name, "compositions"), exist_ok=True)
        log("agent working")
        return st["ok"]

    def fake_finish(folder, log=print):
        name = os.path.basename(folder)
        if name in st["fail"]:
            raise RuntimeError("render broke")
        st["rendered"].append(name)
        return f"out/{name}.mp4"

    monkeypatch.setattr(S.ai_agent, "run", fake_run)
    monkeypatch.setattr(S.project, "finish", fake_finish)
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
    assert "AI ne koi project nahi banaya" in s.log[-1]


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
