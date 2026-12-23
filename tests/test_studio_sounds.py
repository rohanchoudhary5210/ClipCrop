import json
import os

import pytest

from core import ai_agent, paths
from core.studio import sounds


@pytest.fixture
def lib(monkeypatch, tmp_path):
    for attr, name in (("MUSIC", "mine.mp3"), ("SOUNDS", "ping.wav")):
        d = tmp_path / attr.lower()
        d.mkdir()
        (d / name).write_bytes(b"x")
        monkeypatch.setattr(paths, attr, str(d))
    monkeypatch.setattr(paths, "BASE", str(tmp_path))
    monkeypatch.setattr(paths, "TOOLS", str(tmp_path / "tools"))
    g = tmp_path / "tools" / "ghosteditor" / "library"
    for kind, items in (("music", {"lofi": {"file": "lofi.mp3", "mood": ["chill", "warm"], "duration": 98.2},
                                   "gone": {"file": "gone.mp3", "mood": ["sad"]}}),
                        ("sfx", {"boom": {"file": "boom.wav", "role": "impact", "tags": ["reveal"], "duration": 0.9}})):
        (g / kind).mkdir(parents=True)
        (g / kind / "manifest.json").write_text(json.dumps(items))
    (g / "music" / "lofi.mp3").write_bytes(b"x")
    (g / "sfx" / "boom.wav").write_bytes(b"x")


def test_lists_only_files_that_exist_with_what_they_are_for(lib):
    text = sounds.listing()
    music, sfx = text.split("SOUND EFFECTS")
    assert os.path.join("music", "mine.mp3") in music and "Rohan's own" in music
    assert "lofi.mp3" in music and "chill, warm" in music and "98 s" in music and "gone.mp3" not in text
    assert "boom.wav" in sfx and "impact" in sfx and "reveal" in sfx and "ping.wav" in sfx


def test_nothing_installed_is_fine(monkeypatch, tmp_path):
    for attr in ("MUSIC", "SOUNDS", "TOOLS"):
        monkeypatch.setattr(paths, attr, str(tmp_path / attr))
    assert "none" in sounds.listing()


def test_prompt_says_when_rohan_wants_no_sound():
    assert "cli.py sounds" in ai_agent.prompt("x", False, studio=True)
    assert "No music" in sounds.without("3 reels") and sounds.without("3 reels").startswith("3 reels")
