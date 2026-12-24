"""The Edit footage page: template, clips, music, and the AI that edits. The window is never shown and no AI is started."""
import json
import os
import time

import pytest

from core import ai_agent, paths
from core.footage import edit, jobs, study, templates
from gui import page_footage
from tests.test_footage_edit import _clip, _music
from tests.test_gui_layout import _open


@pytest.fixture
def page(window, monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "HOME", str(tmp_path))
    monkeypatch.setattr(paths, "TOOLS", str(tmp_path / "tools"))
    monkeypatch.setattr(ai_agent, "find", lambda a: a)
    window.show("footage")
    return window.pages["footage"]


def _wait(window, page):
    end = time.time() + 40
    while page.running() and time.time() < end:
        window.update()
        time.sleep(.02)
    window.update()
    assert not page.running()


def _ai(monkeypatch, plan=None, asked=None, make=True):
    """The AI: writes this plan into the folder it is given and makes the video."""
    def run(agent, request, coded, log, keep=None, studio=False, model="", effort="", **k):
        asked.append((agent, request, studio, model, effort)) if asked is not None else None
        folder = request.split('"')[1]
        with open(os.path.join(folder, "edit.json"), "w", encoding="utf-8") as f:
            json.dump(plan or {"title": "My trip", "shots": [{"clip": 1, "seconds": 1}]}, f)
        if make:
            edit.make(folder, log)
        return True
    monkeypatch.setattr(ai_agent, "run", run)


def test_clips_template_and_music_become_a_video(page, window, monkeypatch, tmp_path):
    asked = []
    _ai(monkeypatch, asked=asked)
    page.pick("cinematic")
    page.clips.set([_clip(tmp_path / "a.mp4", "red", 2)])
    page.music.set(page_footage.NONE)
    page.ask.set("Goa with friends")
    page.toggle()
    assert page.running() and page.go.cget("text") == "Stop"
    _wait(window, page)
    (folder, job), = jobs.every()
    assert job["template"]["id"] == "cinematic" and job["music"] == "none" and job["shape"] == "9:16"
    assert os.path.exists(job["video"]) and page.watch_btn.winfo_manager()
    agent, request, kind, _, _ = asked[0]
    assert kind == "footage" and folder in request and "Goa with friends" in request
    assert page.job.get() == "My trip" and page.ask.get() == ""  # the next request changes this one


def test_a_finished_video_is_changed_and_not_made_new(page, window, monkeypatch, tmp_path):
    asked = []
    _ai(monkeypatch, asked=asked)
    page.clips.set([_clip(tmp_path / "a.mp4", "red", 2)])
    page.music.set(page_footage.NONE)
    page.toggle()
    _wait(window, page)
    page.toggle()
    assert not page.running() and len(asked) == 1  # nothing asked, nothing to change
    page.ask.set("make it shorter")
    page.toggle()
    _wait(window, page)
    assert len(jobs.every()) == 1 and "make it shorter" in asked[1][1]
    page.job.set(page_footage.NEW)
    page._job_picked()
    assert page.go.cget("text") == "Edit my video"


def test_a_plan_the_ai_did_not_make_is_made_by_clipcrop(page, window, monkeypatch, tmp_path):
    _ai(monkeypatch, make=False)
    page.clips.set([_clip(tmp_path / "a.mp4", "red", 2)])
    page.music.set(page_footage.NONE)
    page.toggle()
    _wait(window, page)
    assert os.path.exists(jobs.every()[0][1]["video"])


def test_what_goes_wrong_is_said_and_the_page_works_again(page, window, monkeypatch, tmp_path):
    chosen = []
    monkeypatch.setattr(page.clips, "add", lambda: chosen.append(1))
    page.toggle()
    assert chosen and not page.running()  # no clips yet: it asks for them
    bad = tmp_path / "a.mp4"
    bad.write_bytes(b"x")
    page.clips.set([str(bad)])
    page.toggle()
    _wait(window, page)
    assert "None of these files" in page.log.get("1.0", "end") and page.go.cget("text") == "Edit my video"


def test_a_studied_video_becomes_a_template_that_is_picked(page, window, monkeypatch, tmp_path):
    video = _clip(tmp_path / "ref.mp4", "red", 2)
    monkeypatch.setattr(page_footage.filedialog, "askopenfilename", lambda **k: video)

    asked = []

    def run(agent, request, coded, log, keep=None, studio=False, **k):
        assert studio == "style"
        asked.append(request)
        with open(os.path.join(request.split('"')[1], "template.json"), "w", encoding="utf-8") as f:
            json.dump(dict(templates.ready()[1], name="Dreamy"), f)
        study.keep(request.split('"')[1])
        return True
    monkeypatch.setattr(ai_agent, "run", run)
    page.study()
    assert not page.running()  # first it asks what to study
    page.study_ticks["Colours"].set(True)
    page.study_ticks["Transitions"].set(True)
    page.study_words.set("how the titles fade")
    page.study_go.command()
    _wait(window, page)
    assert not page.study_win.winfo_exists()
    assert "study above all: Transitions, Colours." in asked[0] and asked[0].endswith("how the titles fade")
    assert page.template == "dreamy" and "dreamy" in page.tiles
    page.study()
    page.study_go.command()  # nothing chosen: everything, as before
    _wait(window, page)
    assert asked[1].endswith('".')
    page.study()
    page.study_win.destroy()  # changed his mind
    assert not page.running() and len(asked) == 2
    monkeypatch.setattr(page_footage.messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(templates.winopen, "recycle", os.remove)
    page.delete("dreamy")
    assert "dreamy" not in page.tiles and page.template in page.tiles


def test_a_template_can_be_seen_changed_and_deleted(page, window, monkeypatch):
    said, answer = [], [True]
    monkeypatch.setattr("tkinter.messagebox.showerror", lambda title, text, **k: said.append(text))
    monkeypatch.setattr("tkinter.messagebox.askyesno", lambda title, text, **k: said.append(text) or answer[0])
    monkeypatch.setattr(templates.winopen, "recycle", os.remove)
    for t in templates.ready():  # every one goes through the form as it is
        page.pick(t["id"])
        page.open_template()
        win = page.template_win
        assert win.changed() == dict(t, name=t["name"] + " (mine)") and not win.delete_btn.winfo_manager()
        win.close()
        assert not win.winfo_exists() and not said  # nothing changed, nothing asked
    page.pick("cinematic")
    page.open_template()
    page.template_win.vars["beats"].set("8 four 2")
    page.template_win.save()
    assert "Length of the shots" in said[-1] and page.template_win.winfo_exists() and not templates.mine()
    answer[0] = False
    page.template_win.close()
    assert "without saving" in said[-1] and page.template_win.winfo_exists()
    page.template_win.vars["beats"].set("8, 2.5 2")
    page.template_win.save()
    assert page.template == "cinematic-mine" and templates.get("cinematic-mine")["beats"] == [8, 2.5, 2]
    own = dict(templates.get("cinematic-mine"), look={"sat": 0.2})  # as the AI can write it
    templates.save(own, own["id"])
    page.open_template()
    page.template_win.boxes["story"].insert("end", "\nOne more part\n\n")
    page.template_win.vars["name"].set("Trailer")
    page.template_win.save()
    (got,) = templates.mine()
    assert (got["id"], got["name"], got["look"], got["story"]) == (own["id"], "Trailer", {"sat": 0.2}, own["story"] + ["One more part"])
    page.open_template()
    page.template_win.delete_btn.command()
    assert templates.mine() and page.template_win.winfo_exists()  # he said no
    answer[0] = True
    page.template_win.delete_btn.command()
    assert not templates.mine() and not page.template_win.winfo_exists() and page.template == templates.READY[0]["id"]


def test_music_can_be_picked_from_the_list(page, window, monkeypatch, tmp_path):
    os.makedirs(paths.MUSIC, exist_ok=True)
    track = _music(os.path.join(paths.MUSIC, "sea.wav"), 120, seconds=5)
    page.fill_music()
    name = next(n for n in page.music_box["values"] if n.startswith("sea"))
    page.music.set(name)
    assert page.picked_music() == track
    page.music.set(page_footage.AI)
    assert page.picked_music() == ""


def test_the_ai_picked_on_write_scripts_is_used_here_too(page, window, monkeypatch, tmp_path):
    asked = []
    _ai(monkeypatch, asked=asked)
    window.pages["prompt"].set_ai("agy", "tab-nine", "")
    assert page.agent_box.get() == "Antigravity"
    page.clips.set([_clip(tmp_path / "a.mp4", "red", 2)])
    page.music.set(page_footage.NONE)
    page.toggle()
    _wait(window, page)
    assert (asked[0][0], asked[0][3]) == ("agy", "tab-nine")


@pytest.mark.parametrize("size", ["1360x860", "1180x740"])
def test_nothing_falls_off_the_page(window, size, tmp_path):
    _open(window, size)
    window.show("footage")
    window.update()
    page = window.pages["footage"]
    page.clips.set([str(tmp_path / f"{i}.mp4") for i in range(9)])
    window.update()
    strip = page.clips.strip.winfo_children()[-1]  # the + after the six pictures
    assert strip.winfo_rootx() + strip.winfo_width() <= page.music_box.winfo_rootx()
    for w in (page.go, page.study_btn, page.open_btn, page.job_box, page.folder_btn):
        assert w.winfo_ismapped() and w.winfo_rootx() + w.winfo_width() <= window.winfo_rootx() + window.winfo_width()
        assert w.winfo_rooty() + w.winfo_height() <= window.pages_box.winfo_rooty() + window.pages_box.winfo_height()
