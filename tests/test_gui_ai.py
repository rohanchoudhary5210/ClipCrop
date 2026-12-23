"""Picking the AI, its model and its effort: on Write scripts, and what the Studio picks. The window is never shown."""
import os
import time

import pytest

from core import ai_agent, config, paths
from core.studio import server
from core.studio.session import Session


@pytest.fixture
def page(window, monkeypatch):
    monkeypatch.setattr(ai_agent, "find", lambda a: a)
    page = window.pages["prompt"]
    page.show_ai()
    return page


def _until(window, ok):
    end = time.time() + 5
    while not ok() and time.time() < end:
        window.update()
        time.sleep(.02)
    assert ok()


def _pick(box, value):
    box.set(value)
    box.event_generate("<<ComboboxSelected>>")


def test_model_and_effort_are_picked_and_remembered(page, window, monkeypatch):
    _until(window, lambda: "Sonnet" in page.model_box["values"])
    _pick(page.model_box, "Sonnet")
    _until(window, lambda: "Extra high effort" in page.effort_box["values"])
    _pick(page.effort_box, "Extra high effort")
    assert page.ai == ("claude", "sonnet", "xhigh") == ai_agent.chosen(config.load_config())
    used = {}
    monkeypatch.setattr(ai_agent, "run", lambda agent, *a, **k: used.update(k, agent=agent) or True)
    page.request.set("1 reel")
    page._agent_toggle()
    _until(window, lambda: page._proc is None)
    assert (used["agent"], used["model"], used["effort"]) == ("claude", "sonnet", "xhigh")


def test_another_ai_has_its_own_models(page, window):
    page.set_ai("claude", "opus", "max")
    _pick(page.agent_box, "Antigravity")
    assert page.ai == ("agy", "", "")
    _until(window, lambda: "Gemini Helium" in page.model_box["values"])
    page.set_ai("agy", "gemini-4-hydrogen", "xhigh")
    _until(window, lambda: page.model.get() == "Gemini Hydrogen")
    _pick(page.model_box, "Gemini Helium")  # it has no Extra high
    assert page.ai == ("agy", "gemini-helium", "")


def test_what_he_picks_in_the_studio_counts_for_the_next_reel_too(page, window, monkeypatch):
    monkeypatch.setattr(server, "serve", lambda s: "http://x")
    monkeypatch.setattr(server, "stop_previews", lambda: None)
    studio = window.pages["studio"]
    studio._web = False
    monkeypatch.setattr(studio, "_window", lambda: None)
    page.set_ai("claude", "haiku", "low")
    folder = os.path.join(paths.STUDIO, "2026-12-22-ab12cd34ef")
    os.makedirs(folder)
    studio.open_reel(folder)
    s = next(iter(studio._open))
    assert (s.agent, s.model, s.effort) == ("claude", "haiku", "low")  # it opens with his last choice
    s.choose("claude", "opus", "high")
    _until(window, lambda: page.ai == ("claude", "opus", "high"))
    _until(window, lambda: (page.model.get(), page.effort.get()) == ("Opus", "High effort"))


def test_a_studio_run_starts_with_the_choice(page, window, monkeypatch):
    monkeypatch.setattr(Session, "start", lambda self: None)
    page.set_ai("claude", "sonnet", "medium")
    page.studio.set(True)
    page._studio_start("1 reel")
    assert (page._session.agent, page._session.model, page._session.effort) == ("claude", "sonnet", "medium")
