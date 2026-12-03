"""Custom fonts: .ttf / .otf files in the fonts folder are usable without installing them in Windows.

- The video renderer (libass) already reads the fonts folder (fontsdir).
- For the app (dropdowns + live preview) each file is loaded privately for this process.
"""
import os
import shutil
import struct
import sys

from . import paths

EXT = (".ttf", ".otf", ".ttc")


def family(path):
    """The font's family name as Windows / libass know it (name table ID 1, English preferred)."""
    try:
        with open(path, "rb") as f:
            data = f.read()
        off = struct.unpack(">I", data[12:16])[0] if data[:4] == b"ttcf" else 0
        num = struct.unpack(">H", data[off + 4:off + 6])[0]
        for i in range(num):
            rec = off + 12 + 16 * i
            if data[rec:rec + 4] != b"name":
                continue
            toff = struct.unpack(">I", data[rec + 8:rec + 12])[0]
            _, count, soff = struct.unpack(">HHH", data[toff:toff + 6])
            found = {}
            for j in range(count):
                p, _e, lang, nid, ln, o = struct.unpack(">HHHHHH", data[toff + 6 + 12 * j:toff + 18 + 12 * j])
                if nid not in (1, 16):
                    continue
                raw = data[toff + soff + o:toff + soff + o + ln]
                s = raw.decode("utf-16-be", "ignore") if p in (0, 3) else raw.decode("latin-1", "ignore")
                english = p != 3 or lang == 0x409
                if s and (nid not in found or english):
                    found[nid] = s
            if found:
                return found.get(1) or found.get(16)
    except Exception:
        pass
    return os.path.splitext(os.path.basename(path))[0]


def register(path):
    """Make the font usable by this process (Windows only; private, nothing is installed)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.gdi32.AddFontResourceExW(str(path), 0x10, 0)  # FR_PRIVATE
    except Exception:
        pass


def load_all():
    """Register every font in the fonts folder. Returns their family names."""
    names = []
    for f in sorted(os.listdir(paths.FONTS)):
        if f.lower().endswith(EXT):
            p = os.path.join(paths.FONTS, f)
            register(p)
            n = family(p)
            if n not in names:
                names.append(n)
    return names


def import_font(src):
    """Copy a font file into the fonts folder and register it. Returns its family name."""
    dst = os.path.join(paths.FONTS, os.path.basename(src))
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copy2(src, dst)
    register(dst)
    return family(dst)
