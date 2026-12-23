import shutil
import tkinter as tk

import pytest


@pytest.fixture
def tmp(tmp_path):
    """test_coded_reel.py asks for a plain folder path under this name."""
    return str(tmp_path)


@pytest.fixture(autouse=True)
def no_keys(monkeypatch, tmp_path):
    """No test reads or writes Rohan's secrets.yaml."""
    from core import paths
    monkeypatch.setattr(paths, "SECRETS", str(tmp_path / "secrets.yaml"))


@pytest.fixture(autouse=True)
def antigravity(monkeypatch):
    """No test starts Antigravity to ask for its models. Change the list to change what it has."""
    from core import ai_agent
    said = ["Fetching available models...", "gemini-helium-high\tGemini Helium (High)", "gemini-helium-low\tGemini Helium (Low)",
            "gemini-4-hydrogen-low\tGemini Hydrogen (Low)", "gemini-4-hydrogen-high\tGemini Hydrogen (High)",
            "gemini-4-hydrogen-xhigh\tGemini Hydrogen (XHigh)", "tab-nine\tTab Nine (Thinking)"]
    monkeypatch.setattr(ai_agent, "_ask_agy", lambda: "\n".join(said))
    monkeypatch.setattr(ai_agent, "_agy", [])
    return said


@pytest.fixture
def window(monkeypatch, tmp_path):
    """The real ClipCrop window, never shown. Everything it writes goes to a temp folder, not to Rohan's files."""
    import app
    from core import paths
    from gui import page_create
    data = tmp_path / "data"
    data.mkdir()
    for name, p in {"CONFIG": "config.yaml", "SECRETS": "secrets.yaml", "DATA": "data", "LIBRARY": "data/library.json",
                    "STATE": "data/state.json", "STUDIO": "studio", "PIPER_DIR": "piper", "APPDATA": "app", "WORK": "app/work",
                    "CACHE": "app/cache", "PEXELS_CLIPS": "app/cache/pexels", "OUTPUT": "output", "MUSIC": "music",
                    "MY_CLIPS": "clips", "FONTS": "fonts"}.items():
        monkeypatch.setattr(paths, name, str(tmp_path / p))
    monkeypatch.setattr(paths, "DEFAULT_FOLDERS", {k: str(tmp_path / k) for k in ("output", "music", "clips", "fonts")})
    monkeypatch.setattr(page_create, "DRAFT", str(data / "draft.json"))
    monkeypatch.setattr(app, "open_path", lambda p: None)
    monkeypatch.setattr(app.App, "_system_check", lambda self: None)  # it goes online
    try:
        w = app.App()
    except tk.TclError:
        pytest.skip("no display")
    w.withdraw()
    w.update()
    yield w
    try:
        w.destroy()
    except tk.TclError:
        pass  # the test closed it
    shutil.rmtree(tmp_path / "app", ignore_errors=True)
