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


def test_the_voice_is_picked_remembered_and_used(page, window, monkeypatch):
    from gui.page_misc import AI_VOICES
    brian = "en-US-BrianMultilingualNeural"
    used = {}
    monkeypatch.setattr(ai_agent, "run", lambda agent, *a, **k: used.update(k) or True)
    for voice in (brian, ""):  # "" = the AI chooses
        _pick(page.voice_box, AI_VOICES[voice])
        page.set_ai("claude", "opus", "high")  # another AI doesn't forget the voice
        assert config.load_config()["ai_voice"] == voice
        page.request.set("1 reel")
        page._agent_toggle()
        _until(window, lambda: page._proc is None)
        assert (used["env"] or {}).get("CLIPCROP_VOICE", "") == voice


def test_the_voice_is_only_asked_when_the_ai_speaks(page):
    page.set_mode("me")
    assert not page.voice_row.winfo_manager()
    page.set_mode("ai")
    assert page.voice_row.winfo_manager()


def test_he_can_hear_the_voice_before_he_picks_it(page, window, monkeypatch):
    from core import tts
    from gui.page_misc import AI_VOICES
    heard, played = [], []
    monkeypatch.setattr(tts, "test_voice", lambda cfg, *a: heard.append((cfg["tts_engine"], cfg["voice"])) or "x.wav")
    monkeypatch.setattr(window, "open_path", played.append)
    window.cfg["tts_engine"] = "piper"
    _pick(page.voice_box, AI_VOICES["en-US-BrianMultilingualNeural"])
    page.hear()
    _until(window, lambda: played)
    assert heard == [("edge", "en-US-BrianMultilingualNeural")] and played == ["x.wav"]


def test_every_voice_he_downloads_is_in_the_list_at_once(page, window, monkeypatch):
    from core import tts
    offline, english = "Pratham · Hindi · male · offline", "Ryan · English (US) · male · offline"
    assert offline not in page.voice_box["values"]
    os.makedirs(paths.PIPER_DIR, exist_ok=True)
    for f in ("piper.exe", "hi_IN-pratham-medium.onnx", "hi_IN-pratham-medium.onnx.json", "en_US-ryan-medium.onnx", "en_US-ryan-medium.onnx.json"):
        open(os.path.join(paths.PIPER_DIR, f), "w").close()
    page.fill_voices()  # what opening the list does
    assert offline in page.voice_box["values"] and english in page.voice_box["values"]
    _pick(page.voice_box, offline)
    assert config.load_config()["ai_voice"] == "tools/piper/hi_IN-pratham-medium.onnx" == page.picked_voice()
    heard = []
    monkeypatch.setattr(tts, "test_voice", lambda cfg, a, b, text: heard.append((cfg["tts_engine"], cfg["piper_model"], text)) or "x.wav")
    monkeypatch.setattr(window, "open_path", lambda p: None)
    page.hear()
    _until(window, lambda: heard and not page._hearing)
    _pick(page.voice_box, english)
    page.hear()
    _until(window, lambda: len(heard) == 2)
    assert heard == [("piper", "tools/piper/hi_IN-pratham-medium.onnx", tts.HINDI_SAMPLE),
                     ("piper", "tools/piper/en_US-ryan-medium.onnx", tts.ENGLISH_SAMPLE)]  # each in a language it speaks
    _pick(page.voice_box, offline)
    os.remove(os.path.join(paths.PIPER_DIR, "hi_IN-pratham-medium.onnx"))
    page.fill_voices()
    assert (page.voice.get(), page.picked_voice()) == ("AI chooses", "")  # deleted: never a reel without a voice
