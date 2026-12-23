import os

import pytest

from core.studio import undo


@pytest.fixture
def reel(tmp_path):
    for name, text in (("index.html", "one"), ("compositions/scene01.html", "one"), ("assets/a.svg", "a"),
                       ("renders/out.mp4", "video"), (".hyperframes/state.json", "hf")):
        _write(tmp_path, name, text)
    return str(tmp_path)


def _write(folder, name, text):
    path = os.path.join(str(folder), name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)


def _read(folder, name):
    path = os.path.join(folder, name)
    return open(path).read() if os.path.exists(path) else None


def _ai_changes(reel):
    _write(reel, "compositions/scene01.html", "two")
    _write(reel, "assets/new.svg", "new")
    os.remove(os.path.join(reel, "assets", "a.svg"))
    _write(reel, "renders/out.mp4", "video 2")
    _write(reel, ".hyperframes/state.json", "hf 2")


def test_undo_brings_back_changed_added_and_deleted_files(reel):
    undo.keep(reel)
    _ai_changes(reel)
    undo.undo(reel)
    assert _read(reel, "compositions/scene01.html") == "one" and _read(reel, "assets/a.svg") == "a"
    assert _read(reel, "assets/new.svg") is None


def test_undo_leaves_renders_and_hyperframes_own_files(reel):
    undo.keep(reel)
    _ai_changes(reel)
    undo.undo(reel)
    assert _read(reel, "renders/out.mp4") == "video 2" and _read(reel, ".hyperframes/state.json") == "hf 2"


def test_undo_again_returns_the_ai_change(reel):
    undo.keep(reel)
    _ai_changes(reel)
    undo.undo(reel)
    undo.undo(reel)
    assert _read(reel, "compositions/scene01.html") == "two" and _read(reel, "assets/new.svg") == "new"
    assert _read(reel, "assets/a.svg") is None


def test_nothing_to_undo(reel):
    assert not undo.can(reel)
    with pytest.raises(ValueError, match="Nothing to undo"):
        undo.undo(reel)
    undo.keep(reel)
    assert undo.can(reel)


def test_an_undo_that_breaks_halfway_changes_nothing(reel, monkeypatch):
    undo.keep(reel)
    _ai_changes(reel)
    real = os.remove

    def locked(path):
        if path.endswith("new.svg"):
            raise PermissionError("in use")
        real(path)

    monkeypatch.setattr(undo.os, "remove", locked)
    with pytest.raises(PermissionError):
        undo.undo(reel)
    assert _read(reel, "compositions/scene01.html") == "two" and _read(reel, "assets/a.svg") is None
    monkeypatch.undo()
    undo.undo(reel)  # and it can be tried again
    assert _read(reel, "compositions/scene01.html") == "one"
