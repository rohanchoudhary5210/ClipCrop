"""Builds the installer: ClipCrop.bat installer  ->  releases\\ClipCrop_Setup_<version>.exe (the version is in clipcrop.iss)

It brings its own Python, so nothing has to be installed first, and ClipCrop's code as plain files: the AI starts cli.py
with that Python, and the Downloads page adds packages to it. A single .exe (ClipCrop.bat release) can do neither."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from importlib.metadata import version

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGE = os.path.join(BASE, "build", "ClipCrop")
PYTHON = os.path.join(STAGE, "python")
INNO = os.path.join(BASE, "tools", "innosetup")
INNO_URL = "https://github.com/jrsoftware/issrc/releases/download/is-6_7_3/innosetup-6.7.3.exe"
INNO_SHA256 = "9c73c3bae7ed48d44112a0f48e66742c00090bdb5bef71d9d3c056c66e97b732"
FILES = ("app.py", "cli.py", "requirements-raw.txt", "AGENTS.md", "CLAUDE.md", "GEMINI.md")
DOCS = ("MANUAL_GUIDE.md", "TEST_SCRIPTS.txt", "CAPABILITIES.md", "studio", "examples")  # the others are notes about making ClipCrop
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc")


def python():
    """The Python this runs on, without what ClipCrop never uses."""
    src = sys.base_prefix
    for f in os.listdir(src):
        if f.lower().endswith(".dll") or f in ("python.exe", "pythonw.exe", "LICENSE.txt"):
            shutil.copy2(os.path.join(src, f), PYTHON)
    shutil.copytree(os.path.join(src, "Lib"), os.path.join(PYTHON, "Lib"), ignore=shutil.ignore_patterns(
        "__pycache__", "site-packages", "test", "tests", "idlelib", "turtledemo", "ensurepip"))
    shutil.copytree(os.path.join(src, "DLLs"), os.path.join(PYTHON, "DLLs"), ignore=shutil.ignore_patterns("_test*", "*.pdb", "*_d.*"))
    shutil.copytree(os.path.join(src, "tcl"), os.path.join(PYTHON, "tcl"), ignore=shutil.ignore_patterns("*.lib", "demos"))
    # with this file it looks nowhere else: another Python's packages or settings on that PC can't get in the way
    with open(os.path.join(PYTHON, "python{}{}._pth".format(*sys.version_info)), "w") as f:
        f.write("Lib\nDLLs\nLib\\site-packages\n..\nimport site\n")


def packages():
    """In the versions ClipCrop is tested with here."""
    pip = [sys.executable, "-m", "pip", "--disable-pip-version-check"]
    pins = os.path.join(BASE, "build", "pins.txt")
    with open(pins, "w") as f:
        subprocess.run(pip + ["freeze"], stdout=f, check=True)
    site = os.path.join(PYTHON, "Lib", "site-packages")
    subprocess.run(pip + ["install", "--quiet", "--no-compile", "--target", site, "-c", pins, "-r", os.path.join(BASE, "requirements.txt"),
                          "pip==" + version("pip")], check=True)
    shutil.rmtree(os.path.join(site, "bin"))  # small .exe files that only start this PC's Python


def program():
    for f in FILES:
        shutil.copy2(os.path.join(BASE, f), STAGE)
    for d in ("core", "gui", "assets"):
        shutil.copytree(os.path.join(BASE, d), os.path.join(STAGE, d), ignore=SKIP)
    os.makedirs(os.path.join(STAGE, "docs"))
    shutil.copy2(os.path.join(BASE, "README.md"), os.path.join(STAGE, "docs"))
    for d in DOCS:
        src, dest = os.path.join(BASE, "docs", d), os.path.join(STAGE, "docs", d)
        shutil.copytree(src, dest, ignore=SKIP) if os.path.isdir(src) else shutil.copy2(src, dest)
    os.makedirs(os.path.join(STAGE, "licenses"))
    shutil.copy2(os.path.join(BASE, "installer", "THIRD_PARTY.txt"), os.path.join(STAGE, "licenses"))
    shutil.copy2(os.path.join(BASE, "editor", "LICENSE"), os.path.join(STAGE, "licenses", "HyperFrames-LICENSE.txt"))
    shutil.copy2(os.path.join(BASE, "editor", "CREDITS.md"), os.path.join(STAGE, "licenses", "HyperFrames-CREDITS.md"))
    open(os.path.join(STAGE, "installed"), "w").close()  # see core/paths.py: the user's own files go to their own folder
    for d, _, names in os.walk(STAGE):  # what the AI reads: on another PC the user isn't Rohan (downloads.py has a voice of that name)
        for f in names:
            if not d.startswith(PYTHON) and f.endswith((".md", ".py")) and f != "downloads.py":
                p = os.path.join(d, f)
                with open(p, encoding="utf-8", newline="") as h:
                    text = h.read()
                with open(p, "w", encoding="utf-8", newline="") as h:
                    h.write(re.sub(r"\bRohan\b", "the user", text))


def check():
    """Nothing private went in, and the whole program loads on its own Python."""
    me = os.path.expanduser("~").encode()
    for d, _, names in os.walk(STAGE):
        for f in names:
            p = os.path.join(d, f)
            assert f not in ("secrets.yaml", "config.yaml", "library.json", "state.json"), p
            with open(p, "rb") as h:
                data = h.read()
            assert me not in data and me.replace(b"\\", b"/") not in data and me.replace(b"\\", b"\\\\") not in data, f"your folder's name is in {p}"
    with tempfile.TemporaryDirectory() as tmp:
        code = ("import sys; from core import paths; "
                "assert paths.INSTALLED and all(p.lower().startswith(paths.BASE.lower()) for p in sys.path), sys.path; "
                "import app, clr, webview, edge_tts, pyttsx3, cryptography, pip")
        subprocess.run([os.path.join(PYTHON, "python.exe"), "-B", "-c", code], cwd=tmp, check=True,
                       env={**os.environ, "USERPROFILE": tmp, "LOCALAPPDATA": tmp})


def inno():
    """Inno Setup, unpacked into tools\\ and not installed on this PC."""
    exe = os.path.join(INNO, "ISCC.exe")
    if not os.path.exists(exe):
        setup = os.path.join(BASE, "build", "innosetup.exe")
        urllib.request.urlretrieve(INNO_URL, setup)
        with open(setup, "rb") as f:
            assert hashlib.sha256(f.read()).hexdigest() == INNO_SHA256, "the Inno Setup download is not the expected file"
        subprocess.run([setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/CURRENTUSER", "/PORTABLE=1", "/DIR=" + INNO], check=True)
    return exe


if __name__ == "__main__":
    shutil.rmtree(STAGE, ignore_errors=True)
    os.makedirs(PYTHON)
    for text, step in (("Python", python), ("Packages", packages), ("ClipCrop", program), ("Checking", check)):
        print(text + "...", flush=True)
        step()
    print("Setup file...", flush=True)
    subprocess.run([inno(), "/Qp", os.path.join(BASE, "installer", "clipcrop.iss")], check=True)
