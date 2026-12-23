"""One step back from the AI's last change: a copy of the reel's files, kept in <project>/.before-ai.zip."""
import os
import zipfile

from . import project

# shortcut: one step only, make it a numbered list of copies if Rohan wants to go back further


def _copy(folder):
    return os.path.join(folder, ".before-ai.zip")


def _files(folder):
    """The reel itself, as "a/b" names: no finished videos, and no dot files (HyperFrames' own, activity, this copy)."""
    out = []
    for root, dirs, names in os.walk(folder):
        top = root == folder
        dirs[:] = [d for d in dirs if not (top and (d.startswith(".") or d == "renders"))]
        out += [os.path.relpath(os.path.join(root, n), folder).replace(os.sep, "/")
                for n in names if not (top and n.startswith("."))]
    return out


def _pack(folder, path):
    with zipfile.ZipFile(path, "w") as z:
        for name in _files(folder):
            z.write(os.path.join(folder, name), name)


def _unpack(folder, path):
    """Make the reel's files the ones in the copy. Files that are the same already aren't touched: a player may have
    the voice open."""
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            now = os.path.join(folder, name)
            if not os.path.exists(now) or open(now, "rb").read() != z.read(name):
                z.extract(name, folder)
        for name in set(_files(folder)) - set(z.namelist()):
            os.remove(os.path.join(folder, name))


def can(folder):
    return os.path.exists(_copy(folder))


def keep(folder):
    """Copy the reel as it is now, before the AI changes it."""
    new = _copy(folder) + ".new"
    with project.changing:
        _pack(folder, new)
        os.replace(new, _copy(folder))


def undo(folder):
    """Swap the reel with its copy, so a second undo brings the AI's change back."""
    with project.not_rendering():
        if not can(folder):
            raise ValueError("Nothing to undo: the AI hasn't changed this reel since it was made")
        now = _copy(folder) + ".new"
        _pack(folder, now)
        try:
            _unpack(folder, _copy(folder))
        except Exception:
            _unpack(folder, now)
            raise
        os.replace(now, _copy(folder))
        project.same_words_in_library(folder)
