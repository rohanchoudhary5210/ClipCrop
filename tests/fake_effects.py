"""A stand-in for the local effects library folder: its SKILL.md table, an fx.py CLI and a .venv Python.

The real library is never copied here (licence); this fake only mimics the CLI ClipCrop calls.
"""

from __future__ import annotations

import sys
import venv
from pathlib import Path

SKILL = """# Effects

## The 51 effects
| # | `fx` name | What it does | Options (all optional) |
|---|---|---|---|
| 2 | `lineup` | Numbered tiles fan out in an arc above your head | `text` (tile names joined with `\\|`) |
| 4 | `orbit` | Your reels circle your head | `images`, `count`, `speed`, `size` |
| 7 | `spotlight` | Kills the lights, keeps you lit | `text` (glowing word behind you), `color`, `push` |
| 9 | `moody` | A moody colour grade | `grade` (`moody`, `bw`, `warm`, `cool`, `pop`) |
| 37 | `liquid-glass-graph` | A liquid glass card under your chin | `text` (label), `from`, `to` (e.g. `197K`, `59%`), `color` |
| 40 | `apple-toggles` | An iPhone settings card | `text` (rows with `\\|`), `ticks`, `color` |
| 48 | `wave-trim` | A dark panel above your head shows your voice | none |

**Named looks** (same effect, a fancier look; they don't add to the count):
- `glitter-spotlight` = `spotlight` with `look=sparkle`: gold rays. `text` (the word), `color`, `push`.
- `apple-toggles` now sits above you, with a gentle zoom (`pos=below` for the old card; `overlap`, `zoom`).
- `liquid-glass-graph` with `look=bento`: smoked glass screen. `text`, `from`, `to`, `donut` (`29%::label`), `kpi` (`672K::label`), `bars` (`197\\|140\\|124::label`).

## Rules
- Never cover the face. Move it (`x`, `y`) or shorten the text.
"""

FX = r'''
import json, shutil, sys
args = sys.argv[1:]
if "--list" in args:
    for i, (name, desc) in enumerate([("lineup", "numbered tiles fan out"), ("orbit", "your reels circle your head"), ("spotlight", "kill the lights, keep you lit"),
                                      ("moody", "a moody colour grade"), ("liquid-glass-graph", "a liquid glass card"),
                                      ("apple-toggles", "an iPhone settings card"), ("wave-trim", "a dark panel shows your voice")]):
        print(f"{i + 1:2d}. {name:15s} {desc}")
    sys.exit(0)
plan_path = args[args.index("--plan") + 1]
plan = json.load(open(plan_path))  # platform default encoding, like the real fx.py
if any(e["fx"] == "boom" for e in plan["effects"]):
    sys.exit("Unknown effect 'boom'.")
rest = [a for i, a in enumerate(args) if a not in ("--plan", "--still", "--width") and args[i - 1] not in ("--plan", "--still", "--width")]
src, dst = rest[0], rest[1]
if "--still" in args:
    times = [float(t) for t in args[args.index("--still") + 1].split(",")]
    import struct, zlib
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    w, h = 108, 192  # a small valid RGB image, like a real check frame but tiny
    rows = b"".join(b"\x00" + b"\x30\x30\x30" * w for _ in range(h))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    for t in times:
        out = dst if len(times) == 1 else dst.replace(".png", f"_{t:.2f}.png")
        open(out, "wb").write(png)
        print("saved", out)
else:
    shutil.copyfile(src, dst)
    print("Done:", dst)
'''


def make(root: Path, *, with_venv: bool = True) -> Path:
    folder = root / "effects"
    (folder / "scripts").mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(SKILL, encoding="utf-8")
    (folder / "scripts" / "fx.py").write_text(FX, encoding="utf-8")
    if with_venv:
        venv.create(folder / ".venv", with_pip=False)
    return folder


def venv_python(folder: Path) -> Path:
    return folder / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
