"""Deleting a reel: gone from Batch means gone from the Studio, and its folder waits in the Recycle Bin."""
import os
import shutil

import pytest

from core import library, paths, winopen
from core.studio import project, server
from tests.test_gui_layout import _made


@pytest.fixture
def bin_(monkeypatch):
    """What went to the Recycle Bin (tests leave the real one alone)."""
    gone = []
    monkeypatch.setattr(winopen, "recycle", lambda p: (gone.append(p), shutil.rmtree(p)))
    monkeypatch.setattr(project, "_hf", lambda *a, **k: None)
    return gone


@pytest.fixture
def studio(window, monkeypatch):
    from gui import page_batch, page_studio
    page = window.pages["studio"]
    page.asked, page.said, page.answer = [], [], True
    for m in (page_studio.messagebox, page_batch.messagebox):
        monkeypatch.setattr(m, "askyesno", lambda t, text, **k: page.asked.append(text) or page.answer)
        monkeypatch.setattr(m, "showinfo", lambda t, text, **k: page.said.append(text))
        monkeypatch.setattr(m, "showerror", lambda t, text, **k: page.said.append(text))
    return page


def _titles(page):
    page.refresh()
    return [t.winfo_children()[1].cget("text") for t in page.rows.tiles]


def test_deleting_in_batch_takes_a_studio_reel_out_of_the_studio_too(studio, window, monkeypatch, bin_):
    a, folder = _made("Studio reel", studio=True)
    b, _ = _made("Quick reel")
    _made("Another", studio=True)
    window.show("studio")
    batch = window.pages["batch"]
    monkeypatch.setattr(batch, "sel", lambda: [a, b])
    batch.delete()
    assert _titles(studio) == ["Another"] and bin_ == [folder]
    assert [s["hook"] for s in library.load_scripts()] == ["Another"]
    assert "Recycle Bin" in studio.asked[0]
    assert os.path.exists(os.path.join(paths.OUTPUT, a + ".mp4"))  # the finished video stays


def test_the_studio_page_can_delete_a_reel_batch_no_longer_knows(studio, window, bin_):
    sid, folder = _made("Left over", studio=True)
    library.delete_many([sid])  # as before this was fixed
    window.show("studio")
    delete = studio.rows.tiles[0].delete_btn
    studio.answer = False
    delete.command()
    assert _titles(studio) == ["Left over"] and bin_ == []
    studio.answer = True
    delete.command()
    assert _titles(studio) == [] and bin_ == [folder]


def test_a_reel_the_ai_works_on_is_not_deleted(studio, window, bin_):
    sid, folder = _made("Busy", studio=True)

    class Session:
        state, only = "running", folder

        def projects(self):
            return [folder]
    studio._open[Session()] = "url"
    assert not studio.remove([sid])
    assert "Busy" in _titles(studio) and bin_ == [] and library.load_scripts() and "being made" in studio.said[0]
    studio._open.clear()


def test_a_folder_windows_wont_let_go_of_stays_in_both_lists(studio, window, monkeypatch, bin_):
    def in_use(p):
        raise OSError("in use")
    monkeypatch.setattr(winopen, "recycle", in_use)
    sid, _ = _made("Stuck", studio=True)
    assert not studio.remove([sid])
    assert _titles(studio) == ["Stuck"] and [s["id"] for s in library.load_scripts()] == [sid] and studio.said


def test_a_running_preview_is_stopped_and_it_is_tried_again(monkeypatch):
    tries, stopped = [], []

    def recycle(p):
        tries.append(p)
        if len(tries) == 1:
            raise OSError("in use")
    monkeypatch.setattr(winopen, "recycle", recycle)
    monkeypatch.setattr(project, "_hf", lambda args, folder, **k: stopped.append((args[:2], folder)))
    server.delete("C:/x")
    assert tries == ["C:/x"] * 2 and stopped == [(["preview", "--stop"], "C:/x")]
