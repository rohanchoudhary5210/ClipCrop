"""Double click on a .clcp file: Windows starts ClipCrop with it, or the ClipCrop that is open takes it."""
import os
import subprocess
import sys
import uuid
import winreg

import pytest

from core import paths, winopen

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


@pytest.fixture
def classes(monkeypatch):
    """A corner of the registry of its own, not the one Windows uses."""
    root = "Software\\ClipCropTest-" + uuid.uuid4().hex
    monkeypatch.setattr(winopen, "CLASSES", root)
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, root)
    yield root
    winopen._delete(root)


def _value(path):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
        return winreg.QueryValueEx(k, "")[0]


def test_on_and_off(classes):
    assert not winopen.registered()
    winopen.register()
    assert winopen.registered() and _value(classes + "\\.clcp") == "ClipCrop.Reel"
    command = _value(classes + "\\ClipCrop.Reel\\shell\\open\\command")
    program, script = command.split('"')[1], command.split('"')[3]
    assert command.endswith('"%1"') and os.path.basename(program) == "pythonw.exe" and all(map(os.path.exists, (program, script)))
    assert os.path.exists(_value(classes + "\\ClipCrop.Reel\\DefaultIcon").split(",")[0])
    winopen.unregister()
    assert not winopen.registered()
    winopen.unregister()  # twice does no harm


def test_off_leaves_another_programs_choice_alone(classes):
    winopen.register()
    winreg.SetValue(winreg.HKEY_CURRENT_USER, classes + "\\.clcp", winreg.REG_SZ, "Other.App")
    assert not winopen.registered()
    winopen.unregister()
    assert _value(classes + "\\.clcp") == "Other.App"


def test_a_file_goes_to_the_clipcrop_that_is_open(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "DATA", str(tmp_path))
    assert winopen.asked() is None
    winopen._leave("D:\\reels\\मेरी reel.clcp")
    assert winopen.asked() == "D:\\reels\\मेरी reel.clcp" and winopen.asked() is None  # once


def test_nobody_takes_it_when_no_clipcrop_is_open(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "DATA", str(tmp_path))
    monkeypatch.setattr(winopen, "WAIT", 0.3)
    monkeypatch.setattr(winopen, "_name", lambda: "ClipCropTest-" + uuid.uuid4().hex)
    assert not winopen.hand_over("a.clcp")  # so this one opens it itself
    assert winopen.asked() is None


def test_the_argument_is_found(tmp_path):
    f = tmp_path / "A b.CLCP"
    f.write_bytes(b"")
    assert winopen.argument(["app.py", str(f)]) == str(f) and winopen.argument(["app.py", "--selftest"]) is None


def test_a_program_lying_beside_the_file_is_never_started(tmp_path):
    """Windows starts ClipCrop in the folder of the file, and looks for programs there first."""
    (tmp_path / "planted.cmd").write_text("@echo bad")
    start = ("import os, runpy, shutil, sys, tkinter\n"
             "def window(*a, **k):\n    print(os.getcwd(), shutil.which('planted'))\n    raise SystemExit\n"
             f"tkinter.Tk.__init__ = window\nsys.path[0] = {paths.BASE!r}\nsys.argv = ['app.py']\n"
             f"runpy.run_path({os.path.join(paths.BASE, 'app.py')!r}, run_name='__main__')")
    env = {k: v for k, v in os.environ.items() if k.lower() != "nodefaultcurrentdirectoryinexepath"}
    r = subprocess.run([sys.executable, "-c", start], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert r.stdout.strip() == f"{paths.HOME} None", r.stderr
