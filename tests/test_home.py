"""An installed ClipCrop can't write next to its program: Rohan's own files live in their own folder."""
import os
import shutil
import subprocess
import sys

import pytest

from core import downloads, paths

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run(program, code, **env):
    env = {k: v for k, v in os.environ.items() if k != "CLIPCROP_HOME"} | env
    r = subprocess.run([sys.executable, "-B", "-c", code], cwd=program, env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


@pytest.fixture
def program(tmp_path):
    p = tmp_path / "Program"
    shutil.copytree(os.path.join(REPO, "core"), p / "core", ignore=shutil.ignore_patterns("__pycache__", "editor"))
    shutil.copytree(os.path.join(REPO, "docs"), p / "docs")
    for f in ("cli.py", "AGENTS.md", "CLAUDE.md", "GEMINI.md"):
        shutil.copy(os.path.join(REPO, f), p)
    return p


WHERE = "from core import paths; print(paths.HOME); print(paths.OUTPUT, paths.CONFIG, paths.STUDIO, paths.TOOLS, paths.SOUNDS, paths.LIBRARY, sep='|')"


def test_here_everything_stays_in_clipcrops_folder(program, tmp_path):
    home, files = _run(program, WHERE, LOCALAPPDATA=str(tmp_path / "local")).splitlines()
    assert home == str(program) and all(f.startswith(str(program)) for f in files.split("|"))


def test_installed_it_uses_the_users_own_folder_and_leaves_the_program_alone(program, tmp_path):
    (program / "installed").write_text("")
    before = sorted(str(p) for p in program.rglob("*"))
    home, files = _run(program, WHERE, USERPROFILE=str(tmp_path / "me"), LOCALAPPDATA=str(tmp_path / "local")).splitlines()
    assert home == str(tmp_path / "me" / "ClipCrop") and all(f.startswith(home) for f in files.split("|"))
    assert sorted(str(p) for p in program.rglob("*")) == before


def test_the_ai_finds_its_instructions_and_commands_there(program, tmp_path):
    (program / "installed").write_text("")
    env = dict(USERPROFILE=str(tmp_path / "me"), LOCALAPPDATA=str(tmp_path / "local"))
    _run(program, "from core import paths; paths.for_the_ai()", **env)
    home = tmp_path / "me" / "ClipCrop"
    text = (home / "AGENTS.md").read_text(encoding="utf-8")
    assert sys.executable in text and ".venv\\Scripts\\python" not in text.replace(sys.executable, "")
    assert (home / "docs" / "studio" / "STYLES.md").exists() and (home / "CLAUDE.md").exists()
    fonts = os.path.join("docs", "studio", "pixel-game", "Jersey10-Regular.ttf")  # a look with its own folder, and not only text in it
    assert (home / fonts).read_bytes() == (program / fonts).read_bytes()
    (home / "inbox").mkdir()
    (home / "inbox" / "a.json").write_text('[{"hook": "Hi", "lines": ["there"]}]')
    run = lambda *a: subprocess.run([sys.executable, "-B", "cli.py", *a], cwd=home, env=dict(os.environ, **env), capture_output=True, text=True)
    assert "Added 1" in run("import", "inbox\\a.json").stdout and "Hi" in run("list").stdout
    assert (home / "data" / "library.json").exists() and not (program / "data").exists()


def test_the_offline_voice_unpacks_where_clipcrop_looks_for_it(monkeypatch, tmp_path):
    import zipfile
    monkeypatch.setattr(paths, "TOOLS", str(tmp_path / "tools"))
    monkeypatch.setattr(paths, "PIPER_DIR", str(tmp_path / "tools" / "piper"))
    monkeypatch.setattr(paths, "HOME", str(tmp_path))
    monkeypatch.setattr(paths, "BASE", str(tmp_path))

    def fake(url, out, *a):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if out.endswith(".zip"):
            with zipfile.ZipFile(out, "w") as z:
                z.writestr("piper/piper.exe", "x")
        else:
            open(out, "w").close()
    monkeypatch.setattr(downloads, "_download", fake)
    downloads.install("piper", lambda *a: None)
    assert downloads.installed("piper")


def test_videos_are_found_again_after_the_folder_moved(tmp_path, monkeypatch):
    from core import library
    monkeypatch.setattr(paths, "STATE", str(tmp_path / "state.json"))
    monkeypatch.setattr(paths, "OUTPUT", str(tmp_path / "output"))
    (tmp_path / "output").mkdir()
    (tmp_path / "output" / "a.mp4").write_bytes(b"x")
    (tmp_path / "mine.mp4").write_bytes(b"x")
    library.save_state({"moved": {"video": "Q:\\old\\output\\a.mp4"}, "gone": {"video": "Q:\\old\\b.mp4"},
                        "elsewhere": {"video": str(tmp_path / "mine.mp4")}, "new": {"status": "failed"}})
    state = library.load_state()
    assert state["moved"]["video"] == str(tmp_path / "output" / "a.mp4")
    assert state["gone"]["video"] == "Q:\\old\\b.mp4"  # really gone: nothing is made up
    assert state["elsewhere"]["video"] == str(tmp_path / "mine.mp4")
    assert state["new"] == {"status": "failed"}
