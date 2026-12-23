"""The "Make reels with AI" card: AI voice, or Rohan's own face and voice. The window is never shown."""
import tkinter as tk

import pytest

from core.studio import session as studio_session
from gui import page_misc


class App:
    pages, cfg = {}, {}

    def __getattr__(self, name):
        return lambda *a, **k: None


@pytest.fixture
def page(monkeypatch):
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    root.withdraw()
    started = []

    class Session:
        def __init__(self, agent, request, live=False, **k):
            started.append(dict(k, request=request))

        def subscribe(self, f):
            pass

        def start(self):
            pass

    monkeypatch.setattr(studio_session, "Session", Session)
    page = page_misc.PromptPage(root, App())
    page.started = started
    yield page
    root.destroy()


def _choose(monkeypatch, path):
    monkeypatch.setattr(page_misc.filedialog, "askopenfilename", lambda **k: path)


def _shown(widget):
    return bool(widget.winfo_manager())


def test_the_two_modes_show_only_what_belongs_to_them(page):
    assert not _shown(page.rec_btn) and _shown(page.studio_box) and _shown(page.coded_box)
    page.set_mode("me")
    assert _shown(page.rec_btn) and _shown(page.look_btn)
    assert not _shown(page.studio_box) and not _shown(page.coded_box)  # a face reel is always a Studio reel
    assert str(page.captions_box.cget("state")) == "normal"
    page.set_mode("ai")
    assert not _shown(page.rec_btn) and not _shown(page.look_btn)
    assert _shown(page.studio_box) and _shown(page.coded_box)
    assert str(page.captions_box.cget("state")) == "disabled"


def test_face_mode_makes_a_studio_reel_from_the_recording(page, monkeypatch):
    page.set_mode("me")
    _choose(monkeypatch, "C:/x/me.mp4")
    page._pick_recording()
    page._agent_toggle()
    assert page.started[0]["recording"].endswith("me.mp4")
    assert page.recording is None  # one recording, one reel


def test_face_mode_asks_for_the_video_and_does_not_start_without_it(page, monkeypatch):
    page.set_mode("me")
    _choose(monkeypatch, "")
    page._agent_toggle()
    assert page.started == [] and page._proc is None


def test_a_chosen_recording_stays_out_of_an_ai_voice_reel(page, monkeypatch):
    page.set_mode("me")
    _choose(monkeypatch, "C:/x/me.mp4")
    page._pick_recording()
    page.set_mode("ai")
    page.studio.set(True)
    page._agent_toggle()
    assert page.started[0]["recording"] is None
    assert page.recording  # still there when he goes back


def test_each_mode_keeps_its_own_request(page):
    page.request.set("5 reels about space")
    page.set_mode("me")
    assert page.request.get() == "Make a reel from my recording"
    page.request.set("Make it funny")
    page.set_mode("ai")
    assert page.request.get() == "5 reels about space"
    page.set_mode("me")
    assert page.request.get() == "Make it funny"


def test_face_mode_needs_nothing_typed(page, monkeypatch):
    page.set_mode("me")
    page.request.set("")
    _choose(monkeypatch, "C:/x/me.mp4")
    page._agent_toggle()
    assert page.started[0]["request"] == "Make a reel from my recording"


def test_the_theme_does_not_wipe_the_colours_when_the_app_opens(window):
    """The theme repaints every widget once its "theme changed" event runs; the app's own colours must come after it."""
    from gui.widgets import C
    chosen, other = [lb for _, lb in window.pages["prompt"].mode_switch.items]
    assert (chosen.cget("bg"), other.cget("bg")) == (C["on"], C["field"])
    assert window.cget("bg") == C["bg"]


def test_pauses_are_cut_unless_he_unticks_it(page, monkeypatch):
    assert not _shown(page.tidy_box)  # nothing to cut in an AI voice
    page.set_mode("me")
    assert _shown(page.tidy_box)
    for want in (True, False):
        page.tidy.set(want)
        page._proc = None
        _choose(monkeypatch, "C:/x/me.mp4")
        page._pick_recording()
        page._agent_toggle()
        assert page.started[-1]["tidy"] is want
    page.set_mode("ai")
    assert not _shown(page.tidy_box)


def test_new_reel_keeps_the_choice_about_pauses(window):
    create = window.pages["create"]
    item = {"hook": "Hi", "lines": ["a"], "style": {"mode": "raw", "recording": "C:/no/me.mp4", "layout": "me"}}
    create.fill(item)
    assert create.tidy.get() and "raw_tidy" not in create.build_item()["style"]
    create.fill(dict(item, style=dict(item["style"], raw_tidy=False)))
    assert not create.tidy.get() and create.build_item()["style"]["raw_tidy"] is False


@pytest.mark.parametrize("width", [1360, 1180])  # as ClipCrop opens, and as small as it goes
def test_a_long_title_never_squeezes_the_raw_footage_switch(window, width):
    window.attributes("-alpha", 0.0)  # Tk only lays out a window that is open: open, but invisible
    window.geometry(f"{width}x860-4000+0")
    window.deiconify()
    window.show("create")
    create = window.pages["create"]
    create.fill({"hook": "WWWW WWWW WWWW WWWW WWWW WWWW", "lines": ["a"]})
    window.update()
    assert create.winfo_width() > width - 300  # the window really has this size
    assert create.mode_switch.winfo_width() >= create.mode_switch.winfo_reqwidth()
    assert create.mode_switch.winfo_x() + create.mode_switch.winfo_width() <= create.mode_switch.master.winfo_width()
