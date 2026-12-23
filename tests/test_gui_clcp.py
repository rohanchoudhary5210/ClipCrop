"""Opening a .clcp file in the window: the question about who sent it, the password, and where the reel shows up."""
import json
import os

import pytest

from core import config, library, paths, winopen
from core.studio import clcp, server
from gui import page_studio


@pytest.fixture
def studio(window, monkeypatch, tmp_path):
    folder = os.path.join(paths.STUDIO, "2026-12-22-ab12cd34ef")
    os.makedirs(folder)
    for name, text in {"index.html": '<i data-composition-src="compositions/scene01.html" data-start="0" data-duration="2"></i>',
                       "timings.json": '[{"part": 0, "text": "Hi", "start": 0, "end": 2, "duration": 2, "words": []}]',
                       "script.json": json.dumps({"id": "ab12cd34ef", "hook": "Hi", "lines": ["a"]})}.items():
        open(os.path.join(folder, name), "w").write(text)
    path = str(tmp_path / "a.clcp")
    clcp.save(folder, path, log=lambda t: None)
    open(os.path.join(folder, "index.html"), "a").write("<!-- changed since -->")
    page = window.pages["studio"]
    page.asked, page.errors, page.shown, page.answer = [], [], [], False
    monkeypatch.setattr(page_studio.filedialog, "askopenfilename", lambda **k: path)
    monkeypatch.setattr(page_studio.messagebox, "askyesno", lambda t, text, **k: page.asked.append(k.get("default")) or page.answer)
    monkeypatch.setattr(page_studio.messagebox, "showerror", lambda t, text: page.errors.append(text))
    monkeypatch.setattr(page, "open_session", page.shown.append)
    monkeypatch.setattr(server, "stop_previews", lambda: None)
    page.path = path
    return page


def test_open_a_file_asks_who_sent_it_and_no_keeps_the_ai_off(studio):
    studio.open_file()
    assert studio.asked == ["no"] and len(studio.shown) == 1 and studio.shown[0].locked


def test_yes_opens_it_like_any_reel_and_is_remembered(studio):
    studio.answer = True
    studio.open_file()
    folder = studio.shown[0].only
    assert not studio.shown[0].locked
    studio.open_reel(folder)
    assert studio.asked == ["no"]


def test_his_own_reels_are_never_asked_about(studio):
    studio.open_reel(os.path.join(paths.STUDIO, "2026-12-22-ab12cd34ef"))
    assert studio.asked == [] and not studio.shown[0].locked


def test_a_bad_file_says_why(studio):
    open(studio.path, "wb").write(b"hello")
    studio.open_file()
    assert studio.shown == [] and "isn't a ClipCrop" in studio.errors[0]


def test_a_password_is_asked_until_it_is_right(studio, window, monkeypatch, tmp_path):
    window.sec["clcp_password"] = "right"
    config.save_secrets(window.sec)
    clcp.save(os.path.join(paths.STUDIO, "2026-12-22-ab12cd34ef"), studio.path, log=lambda t: None)
    config.save_secrets({})
    typed, asked = ["wrong", "right"], []
    monkeypatch.setattr(page_studio.simpledialog, "askstring", lambda t, text, **k: asked.append(text) or typed.pop(0))
    studio.open_file()
    assert "has a password" in asked[0] and "Wrong" in asked[1] and len(studio.shown) == 1 and studio.errors == []


def test_no_password_typed_opens_nothing(studio, monkeypatch):
    clcp._write(studio.path, b"x", "secret")
    monkeypatch.setattr(page_studio.simpledialog, "askstring", lambda *a, **k: None)
    studio.open_file()
    assert studio.shown == [] and studio.errors == []


@pytest.fixture
def frames(studio, tmp_path):
    import io
    import zipfile
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("script.json", json.dumps({"id": "ff12cd34ef", "hook": "From a friend", "lines": ["One", "Two"], "style": {"font": "Impact"}}))
        z.writestr("media.json", '{"music": "media/music.mp3"}')
        z.writestr("media/music.mp3", "song")
    clcp._write(studio.path, raw.getvalue())
    return studio


def test_a_reel_from_new_reel_opens_there(frames, window):
    frames.open_file()
    create = window.pages["create"]
    assert create.sid == "ff12cd34ef" and [p["text"] for p in create.parts][:3] == ["From a friend", "One", "Two"]
    assert window._page == "create" and frames.asked == [] == frames.shown


def test_an_unsaved_reel_on_that_page_is_not_lost(frames, window):
    create = window.pages["create"]
    create.fill({"hook": "My half-written reel", "lines": ["a"]})
    frames.open_file()  # the answer is No
    assert create.parts[0]["text"] == "My half-written reel" and len(frames.asked) == 1
    assert [s["hook"] for s in library.load_scripts()] == ["From a friend"]  # it waits under Open saved


def test_a_double_clicked_file_reaches_the_open_window(studio, window, monkeypatch):
    winopen._leave(studio.path)
    import time
    end = time.time() + 5
    while not studio.shown and time.time() < end:
        window.update()
        time.sleep(.02)
    assert len(studio.shown) == 1


def test_settings_turn_double_click_on_and_off(window, monkeypatch):
    on = []
    monkeypatch.setattr(winopen, "registered", lambda: bool(on))
    monkeypatch.setattr(winopen, "register", lambda: on.append(1))
    monkeypatch.setattr(winopen, "unregister", on.clear)
    page = window.pages["settings"]
    page.double_click()
    assert on and "ClipCrop opens" in page.dc_note.cget("text")
    page.double_click()
    assert not on and "ClipCrop opens" not in page.dc_note.cget("text")
