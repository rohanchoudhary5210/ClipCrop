"""The window's layout: no button falls off a page, and a reel opens where it can be edited."""
import json
import os
import time

import pytest

from core import library, paths


def _open(window, size):
    """Widgets only get their real places in a mapped window: map it, but fully transparent."""
    window.attributes("-alpha", 0.0)
    window.geometry(size)
    window.deiconify()
    window.update()


def _made(hook, studio=False):
    """A finished reel: its script, its video and, for a Studio reel, its project folder. Returns its id and that folder."""
    library.import_items([{"hook": hook, "lines": ["a"]}])
    sid = next(s["id"] for s in library.load_scripts() if s["hook"] == hook)
    os.makedirs(paths.OUTPUT, exist_ok=True)
    video = os.path.join(paths.OUTPUT, sid + ".mp4")
    open(video, "wb").close()
    library.set_state(sid, status="made", video=video, duration=9.5, made_at="2026-12-22 10:00")
    folder = os.path.join(paths.STUDIO, "2026-12-22-" + sid)
    if studio:
        os.makedirs(folder)
        open(os.path.join(folder, "index.html"), "w").close()
        with open(os.path.join(folder, "script.json"), "w", encoding="utf-8") as f:
            json.dump({"id": sid, "hook": hook}, f)
    return sid, folder


@pytest.mark.parametrize("size", ["1360x860", "1180x740"])  # as ClipCrop opens, and as small as it goes
def test_copy_prompt_and_help_are_never_pushed_out(window, size):
    for i in range(4):
        _made(f"Reel {i}")
    window.refresh_recent()
    _open(window, size)
    window.show("prompt")
    window.pages["prompt"].show_tab("copy")
    window.update()
    for w in (window.pages["prompt"].copy_btn, window.nav["help"][0]):
        assert w.winfo_ismapped() and w.winfo_height() > 20
        assert w.winfo_rooty() + w.winfo_height() <= window.winfo_rooty() + window.winfo_height()


def test_the_studio_shows_covers_in_rows_and_a_click_opens_one(window, monkeypatch):
    for i in range(7):
        _made(f"Reel {i}", studio=True)
    _open(window, "1180x740")
    window.show("studio")
    window.update()
    page, opened = window.pages["studio"], []
    assert len({t.winfo_y() for t in page.rows.tiles}) == 2  # five fit beside each other
    assert max(t.winfo_x() + t.winfo_width() for t in page.rows.tiles) <= page.rows.canvas.winfo_width()
    monkeypatch.setattr(page, "open_reel", opened.append)
    page.rows.tiles[0].winfo_children()[0].event_generate("<Button-1>")
    assert len(opened) == 1 and os.path.isdir(opened[0])


def test_only_a_reel_without_a_video_says_so(window):
    _made("Made", studio=True)
    _, folder = _made("Not made", studio=True)
    os.remove(os.path.join(paths.OUTPUT, os.path.basename(folder)[11:] + ".mp4"))
    window.show("studio")
    said = {t.winfo_children()[1].cget("text"): bool(t.winfo_children()[0].find_all()) for t in window.pages["studio"].rows.tiles}
    assert said == {"Made": False, "Not made": True}  # also while its picture is still loading


def test_a_recent_reel_opens_where_it_can_be_edited(window, monkeypatch):
    quick, _ = _made("Quick")
    studio, folder = _made("Studio", studio=True)
    opened = []
    monkeypatch.setattr(window.pages["studio"], "open_reel", opened.append)
    window.open_recent(studio)
    assert opened == [folder] and window._page == "studio"
    window.open_recent(quick)
    assert len(opened) == 1 and window._page == "create" and window.pages["create"].sid == quick


def test_the_bar_is_one_line_until_something_is_being_made(window):
    shown = lambda: (bool(window._slim.winfo_manager()), bool(window._bar.winfo_manager()))
    assert shown() == (True, False)
    window.run_job("Working", lambda: None)
    window._reset_prog()  # the timer of an earlier job goes off
    assert shown() == (False, True)
    end = time.time() + 5
    while window.busy and time.time() < end:
        window.update()
        time.sleep(.01)
    assert shown() == (False, True)  # the result stays a few seconds
    window._reset_prog()
    assert shown() == (True, False)
