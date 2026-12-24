"""Bringing the reels and settings of an older ClipCrop folder into this one."""
import json
import os

import pytest

from core import bring, library, paths


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


@pytest.fixture
def old(tmp_path, monkeypatch):
    """An older folder with one reel, and an empty new ClipCrop."""
    home = str(tmp_path / "new")
    monkeypatch.setattr(paths, "HOME", home)
    for name, p in {"DATA": "data", "LIBRARY": "data/library.json", "STATE": "data/state.json", "CONFIG": "config.yaml",
                    "SECRETS": "secrets.yaml", "OUTPUT": "output"}.items():
        monkeypatch.setattr(paths, name, os.path.join(home, *p.split("/")))
    os.makedirs(paths.DATA)
    o = str(tmp_path / "old")
    _write(o + "/data/library.json", json.dumps([{"id": "a1", "hook": "Old reel", "lines": ["x"], "style": {
        "backgrounds": [o + "\\inbox\\anim\\part0.mp4", "D:\\mine.mp4"]}}]))
    _write(o + "/data/state.json", json.dumps({"a1": {"status": "made", "video": o + "\\output\\a1.mp4"}}))
    for name in ("config.yaml", "secrets.yaml", "output/a1.mp4", "studio/2026-a1/index.html", "tools/piper/x.onnx", "inbox/CHANNEL.md",
                 "app.py", ".venv/x", "data/footage/shots/x.mov", "core/paths.py", "studio/2026-a1/__pycache__/x.pyc"):
        _write(os.path.join(o, name), "old " + name)
    return o


def test_a_new_clipcrop_gets_the_reels_settings_and_tools_but_not_the_program(old):
    before = sorted(os.path.join(d, f) for d, _, fs in os.walk(old) for f in fs)
    _write(paths.CONFIG, "written at the first start")
    assert bring.bring(old.replace("\\", "/")) == 1  # as the folder window gives it
    here = {os.path.relpath(os.path.join(d, f), paths.HOME).replace("\\", "/") for d, _, fs in os.walk(paths.HOME) for f in fs}
    assert here == {"data/library.json", "data/state.json", "config.yaml", "secrets.yaml", "output/a1.mp4", "studio/2026-a1/index.html",
                    "tools/piper/x.onnx", "inbox/CHANNEL.md"}
    assert open(paths.CONFIG).read() == "old config.yaml"  # nothing was made here yet: his settings come along
    assert sorted(os.path.join(d, f) for d, _, fs in os.walk(old) for f in fs) == before  # copied, not moved
    assert library.load_state()["a1"]["video"] == os.path.join(paths.OUTPUT, "a1.mp4")  # its own copy, not the older folder's
    assert library.load_scripts()[0]["style"]["backgrounds"] == [os.path.join(paths.HOME, "inbox", "anim", "part0.mp4"), "D:\\mine.mp4"]


def test_what_is_here_already_stays(old):
    library.save_scripts([{"id": "a1", "hook": "Changed here", "lines": []}, {"id": "b2", "hook": "Mine", "lines": []}])
    library.save_state({"a1": {"status": "uploaded"}})
    _write(paths.CONFIG, "mine")
    _write(paths.HOME + "/studio/2026-a1/index.html", "mine")
    assert bring.bring(old) == 0
    assert [s["hook"] for s in library.load_scripts()] == ["Changed here", "Mine"]
    assert library.load_state() == {"a1": {"status": "uploaded"}}
    assert open(paths.CONFIG).read() == open(paths.HOME + "/studio/2026-a1/index.html").read() == "mine"


def test_the_wrong_folder_is_refused(old, tmp_path):
    (tmp_path / "photos").mkdir()
    for wrong in (str(tmp_path / "photos"), paths.HOME):
        with pytest.raises(ValueError):
            bring.bring(wrong)


def test_it_never_fills_the_disk(old, monkeypatch):
    monkeypatch.setattr(bring.shutil, "disk_usage", lambda p: (0, 0, 10))
    with pytest.raises(ValueError, match="free"):
        bring.bring(old)
    assert os.listdir(paths.DATA) == []


def test_settings_brings_it_in_and_opens_clipcrop_again(window, monkeypatch):
    import time
    from gui import page_settings
    page, asked, said = window.pages["settings"], [], []
    monkeypatch.setattr(page_settings.filedialog, "askdirectory", lambda **k: "C:/old")
    monkeypatch.setattr(page_settings.messagebox, "showinfo", lambda t, text: said.append(text))
    monkeypatch.setattr(window, "restart", lambda: said.append("restart"))
    monkeypatch.setattr(bring, "bring", lambda old, say: asked.append(old) or say(0.5, "Copied 1 of 2 MB") or 3)

    def go(until):
        page.bring()
        end = time.time() + 5
        while not until() and time.time() < end:
            window.update()
            time.sleep(.02)
    go(lambda: "restart" in said)
    assert asked == ["C:/old"] and "3 new" in said[0] and said[1] == "restart"

    def full(old, say):
        raise ValueError("only 1 GB is free")
    monkeypatch.setattr(bring, "bring", full)
    go(lambda: "free" in page.bring_lbl.cget("text"))
    assert "only 1 GB is free" in page.bring_lbl.cget("text") and len(said) == 2
