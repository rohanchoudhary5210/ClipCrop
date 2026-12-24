"""The Videos page: every finished video, played inside ClipCrop's own window."""
import os

import pytest

import app
from core import paths
from gui import page_videos, webframe
from tests.test_gui_layout import _made, _open


class Web:
    """The page area, without a browser. `at` is what it shows."""
    def __init__(self, parent, failed, **k):
        self.at, self.failed = None, failed

    def pack(self, **k):
        pass

    def go(self, url):
        self.at = url


@pytest.fixture
def page(window, monkeypatch):
    monkeypatch.setattr(webframe, "WebFrame", Web)
    page = window.pages["videos"]
    page.outside = []
    monkeypatch.setattr(app, "open_path", page.outside.append)
    return page


def _file(name, folder=None, age=0):
    os.makedirs(folder or paths.OUTPUT, exist_ok=True)
    path = os.path.join(folder or paths.OUTPUT, name)
    open(path, "wb").close()
    os.utime(path, (1_700_000_000 - age,) * 2)
    return path


def _titles(page):
    return [t.winfo_children()[1].cget("text") for t in page.covers.tiles]


def test_it_lists_the_finished_videos_newest_first_under_their_hook(page, window):
    sid, _ = _made("My hook")
    os.utime(os.path.join(paths.OUTPUT, sid + ".mp4"), (1_600_000_000,) * 2)
    _file("old.mov", age=50)
    _file("new.mp4")
    _file("new.txt")
    window.show("videos")
    assert _titles(page) == ["new.mp4", "old.mov", "My hook"]


def test_a_click_plays_it_here_and_not_in_another_program(page, window):
    path = _file("mera reel #1.mp4")
    _open(window, "1180x740")
    window.show("videos")
    window.update()
    page.covers.tiles[0].winfo_children()[0].event_generate("<Button-1>")
    assert page.player.winfo_manager() and not page.list.winfo_manager()
    assert page._web.at.endswith("/mera%20reel%20%231.mp4") and "player.html#file:///" in page._web.at
    assert page.name.cget("text") == os.path.basename(path) and page.outside == []


def test_open_a_video_plays_any_file_from_this_pc(page, window, monkeypatch, tmp_path):
    path = _file("holiday.mp4", str(tmp_path / "phone"))
    monkeypatch.setattr(page_videos.filedialog, "askopenfilename", lambda **k: path)
    window.show("videos")
    page.open_file()
    assert page._web.at.endswith("/phone/holiday.mp4") and not page.edit_btn.winfo_manager()  # not a reel: nothing to edit
    monkeypatch.setattr(page_videos.filedialog, "askopenfilename", lambda **k: "")
    page.back()
    page.open_file()  # Cancel
    assert page.list.winfo_manager()


def test_play_on_another_page_plays_here_and_back_returns_there(page, window):
    sid, _ = _made("Quick")
    window.show("batch")
    window.open_video(sid)
    assert window._page == "videos" and page._web.at.endswith(sid + ".mp4")
    page.back()
    assert window._page == "batch" and page._web.at == "about:blank"


def test_leaving_the_page_stops_the_sound(page, window):
    page.play(_file("a.mp4"))
    window.show("settings")
    assert page._web.at == "about:blank"
    window.show("videos")
    assert page.list.winfo_manager() and _titles(page) == ["a.mp4"]


def test_edit_opens_his_own_reel_and_somebody_elses_from_its_clcp(page, window, monkeypatch, tmp_path):
    sid, _ = _made("Quick")
    opened = []
    monkeypatch.setattr(window, "open_recent", opened.append)
    monkeypatch.setattr(window.pages["studio"], "open_file", opened.append)
    window.open_video(sid)
    assert page.edit_btn.winfo_manager()
    page.edit()
    other = _file("theirs.mp4", str(tmp_path / "mail"))
    clcp = _file("theirs.clcp", str(tmp_path / "mail"))
    page.play(other)
    assert page.edit_btn.winfo_manager()
    page.edit()
    assert opened == [sid, clcp]


def test_without_webview2_the_video_opens_in_windows_player(page, window, monkeypatch):
    def missing(*a, **k):
        raise OSError("no WebView2")
    monkeypatch.setattr(webframe, "WebFrame", missing)
    path = _file("a.mp4")
    window.show("batch")
    page.play(path)
    assert page.outside == [path] and window._page == "batch"


def test_a_page_area_that_fails_later_does_the_same(page, window):
    path = _file("a.mp4")
    page.play(path)
    page._web.failed()
    window._drain()
    assert page.outside == [path] and page.list.winfo_manager()


def test_the_player_page_is_part_of_clipcrop():
    text = open(os.path.join(paths.ASSETS, "player.html"), encoding="utf-8").read()
    assert "<video" in text and "location.hash" in text and "http" not in text
