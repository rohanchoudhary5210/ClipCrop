"""Double click on a .clcp file. Windows is told, for this user only, to start ClipCrop with it; a ClipCrop that is
open already takes the file instead of a second window starting."""
import contextlib
import hashlib
import os
import sys
import time

from . import paths

if sys.platform == "win32":
    import ctypes
    import winreg
    from ctypes import wintypes

    class _FileOp(ctypes.Structure):  # SHFILEOPSTRUCTW
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", ctypes.c_ushort), ("aborted", wintypes.BOOL), ("maps", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]

CLASSES = "Software\\Classes"
KIND = "ClipCrop.Reel"
WAIT = 5  # seconds the open window gets to take a file
_lock = None  # kept for as long as this ClipCrop runs


# ---- the file type ----
def _command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" "%1"'
    window = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")  # no console
    return f'"{window}" "{os.path.join(paths.BASE, "app.py")}" "%1"'


def _get(path):
    try:
        return winreg.QueryValue(winreg.HKEY_CURRENT_USER, CLASSES + path)
    except OSError:
        return None


def registered():
    return _get("\\.clcp") == KIND and _get(f"\\{KIND}\\shell\\open\\command") == _command()


def register():
    for path, value in ((f"\\{KIND}", "ClipCrop reel"), (f"\\{KIND}\\DefaultIcon", os.path.join(paths.ASSETS, "clipcrop.ico") + ",0"),
                        (f"\\{KIND}\\shell\\open\\command", _command()), ("\\.clcp", KIND)):
        winreg.SetValue(winreg.HKEY_CURRENT_USER, CLASSES + path, winreg.REG_SZ, value)
    _tell_windows()


def unregister():
    if _get("\\.clcp") == KIND:
        _delete(CLASSES + "\\.clcp")
    _delete(f"{CLASSES}\\{KIND}")
    _tell_windows()


def _delete(path):
    with contextlib.suppress(OSError):  # not there
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            inside = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
        for name in inside:
            _delete(f"{path}\\{name}")
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)


def _tell_windows():
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # file types changed: show the new icon


def recycle(path):
    """Move a file or folder to the Recycle Bin, without a question. While something in it is in use nothing moves: OSError."""
    op = _FileOp(wFunc=3, pFrom=os.path.abspath(path) + "\0", fFlags=0x40 | 0x10 | 0x4 | 0x400)  # delete; undo, silent
    failed = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if failed or op.aborted:
        raise OSError(f"Windows can't delete {path} (error {failed}). Is it open in another program?")


# ---- one window ----
def argument(argv):
    """The .clcp file ClipCrop was started with, or None."""
    return next((os.path.abspath(a) for a in argv[1:] if a.lower().endswith(".clcp")), None)


def leave_folder():
    """A double click starts ClipCrop in the file's own folder, and Windows looks there first for the programs ClipCrop
    starts (agy, taskkill...). One lying beside a file from somebody else must not run."""
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
    os.chdir(paths.HOME)


def _name():
    return "ClipCrop-" + hashlib.sha1(os.path.normcase(paths.HOME).encode("utf-8")).hexdigest()[:12]


def _running():
    """Is another ClipCrop open? From the first call on, this one counts as open."""
    global _lock
    if sys.platform != "win32":
        return False
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    _lock = k.CreateMutexW(None, False, _name())
    return ctypes.get_last_error() == 183  # it was there already


def _box():
    return os.path.join(paths.DATA, "open.txt")


def _leave(path):
    with open(_box() + ".tmp", "w", encoding="utf-8") as f:
        f.write(path)
    os.replace(_box() + ".tmp", _box())


def asked():
    """The file another ClipCrop left for this one to open, or None."""
    try:
        with open(_box(), encoding="utf-8") as f:
            path = f.read()
        os.remove(_box())
        return path
    except OSError:
        return None


def hand_over(path):
    """Mark this ClipCrop as open. True if one was open already and took the file (when there is one)."""
    if not _running() or not path:
        return False
    ctypes.windll.user32.AllowSetForegroundWindow(-1)  # so that window may come to the front
    _leave(path)
    end = time.time() + WAIT
    while time.time() < end:
        if not os.path.exists(_box()):
            return True
        time.sleep(.1)
    return asked() is None
