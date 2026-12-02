"""Adapter to the effects library installed locally at <workspace>/effects/.

The library is licensed for personal use only (PolyForm Shield), so ClipCrop never contains its code: this module only
reads its SKILL.md option table, and runs its fx.py CLI as a subprocess with the library's own Python.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from creatoros.errors import ValidationError
from creatoros.reels.tools import find_tool, run_tool

EFFECTS_DIR = "effects"
MAX_EFFECTS = 20
MAX_VALUE = 200
FX_TIMEOUT = 1800
IMAGE_EFFECTS = frozenset({
    "noise", "orbit", "profile-wall", "check-pills", "broll-split", "phone-fan", "carousel-spin", "place-in-grid", "fan-build",
})
_ALWAYS = ("x", "y")  # SKILL.md Rules: move an effect off the face with x and y
_SETUP = "py -3.12 -m venv effects\\.venv; effects\\.venv\\Scripts\\python.exe -m pip install -r effects\\requirements.txt"
_TICKED = re.compile(r"`([^`]+)`")
_KEY = re.compile(r"^[a-z_][a-z0-9_]*$")
_LIST_LINE = re.compile(r"^\s*\d+\.\s+(\S+)\s+(.*)$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_cache: dict[tuple, list[dict[str, Any]]] = {}


def effects_python(root: Path) -> Path | None:
    venv = root.resolve() / EFFECTS_DIR / ".venv"
    python = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    return python if python.is_file() else None


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", row.strip().strip("|"))]


def _keys(text: str) -> list[str]:
    """Backticked identifiers outside brackets: '`text` (label), `to` (e.g. `197K`)' -> ['text', 'to']."""
    return [word for word in _TICKED.findall(re.sub(r"\([^)]*\)", "", text)) if _KEY.match(word)]


def _options(skill: str, names: set[str]) -> dict[str, set[str]]:
    options: dict[str, set[str]] = {name: set(_ALWAYS) for name in names}
    looks = False
    for line in skill.splitlines():
        if line.startswith("|"):
            cells = _cells(line)
            if len(cells) >= 4 and cells[0].isdigit():
                name = _TICKED.findall(cells[1])
                if name and name[0] in options:
                    options[name[0]].update(_keys(cells[-1]))
            continue
        if line.startswith("**Named looks**"):
            looks = True
        elif line.startswith("#"):
            looks = False
        elif looks and line.lstrip().startswith("- "):
            ticked = _TICKED.findall(line)
            effect = next((word for word in ticked if word in options), None)
            if effect:
                # Brackets here hold real keys too ("(`pos=below` ...; `overlap`, `zoom`)"), so they are not stripped.
                keys = (w.split("=", 1)[0] for w in ticked)  # `pos=below` names the key pos
                options[effect].update({"look", *(k for k in keys if _KEY.match(k) and k not in names)})
    return options


def _catalog(root: Path, python: Path) -> list[dict[str, Any]]:
    folder = root / EFFECTS_DIR
    skill, fx = folder / "SKILL.md", folder / "scripts" / "fx.py"
    key = (str(folder), skill.stat().st_mtime_ns, fx.stat().st_mtime_ns)
    if key not in _cache:
        listing = run_tool([str(python), str(fx), "--list"], timeout=120, cwd=folder).stdout
        described = [m.groups() for m in map(_LIST_LINE.match, listing.splitlines()) if m]
        options = _options(skill.read_text(encoding="utf-8"), {name for name, _ in described})
        _cache[key] = [{"name": name, "description": description.strip(), "options": sorted(options[name])}
                       for name, description in described]
    return _cache[key]


def effects_status(root: Path) -> dict[str, Any]:
    root = root.resolve()
    folder = root / EFFECTS_DIR
    if not (folder / "scripts" / "fx.py").is_file() or not (folder / "SKILL.md").is_file():
        return {"available": False, "detail": "The effects library is not installed in the workspace's effects folder."}
    python = effects_python(root)
    if python is None:
        return {"available": False, "detail": f"Set up the effects library's Python first: {_SETUP}"}
    if find_tool("ffmpeg") is None:
        return {"available": False, "detail": "FFmpeg is not on PATH."}
    try:
        return {"available": True, "items": _catalog(root, python)}
    except Exception as exc:  # noqa: BLE001 - report a broken install instead of failing the page
        return {"available": False, "detail": f"The effects library did not start: {exc}"}


def _text(value: Any, where: str) -> str:
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise ValidationError(f"{where} must be text.")
    text = str(value)
    if len(text) > MAX_VALUE or _CONTROL.search(text):
        raise ValidationError(f"{where} must be at most {MAX_VALUE} characters, with no control characters.")
    return text


def validate_effects(catalog: dict[str, dict[str, Any]], effects: list[dict[str, Any]], duration: float) -> list[dict[str, Any]]:
    """Check the owner's effect list against the installed catalog and the reel's length; return it normalised."""
    if not isinstance(effects, list):
        raise ValidationError("Effects must be a list.")
    if len(effects) > MAX_EFFECTS:
        raise ValidationError(f"A reel can have at most {MAX_EFFECTS} effects.")
    clean = []
    for number, item in enumerate(effects, start=1):
        name = str(item.get("fx", "")) if isinstance(item, dict) else ""
        label = f"Effect {number} ({name or '?'})"
        if name not in catalog:
            raise ValidationError(f"{label}: Unknown effect.")
        try:
            start, end = float(item["start"]), float(item["end"])
        except (KeyError, TypeError, ValueError):
            raise ValidationError(f"{label}: start and end must be numbers of seconds.") from None
        if not 0 <= start < end <= duration + 1e-6:
            raise ValidationError(f"{label}: times must satisfy 0 ≤ start < end ≤ {duration:.2f} s (the reel's length).")
        options = item.get("options") or {}
        if not isinstance(options, dict):
            raise ValidationError(f"{label}: options must be key and value pairs.")
        allowed = set(catalog[name]["options"]) - {"images", "text"}
        result: dict[str, Any] = {"fx": name, "start": start, "end": end}
        if item.get("text") not in (None, ""):
            result["text"] = _text(item["text"], f"{label} text")
        clean_options = {}
        for key, value in options.items():
            if key == "images":
                raise ValidationError(f"{label}: images come from the brand's library folder and cannot be set here.")
            if key not in allowed:
                raise ValidationError(f"{label}: '{key}' is not an option of this effect.")
            clean_options[key] = _text(value, f"{label} option '{key}'")
        result["options"] = clean_options
        clean.append(result)
    return clean


def write_fx_plan(path: Path, effects: list[dict[str, Any]], library_dir: Path) -> None:
    plan = []
    for effect in effects:
        entry = {"fx": effect["fx"], "start": effect["start"], "end": effect["end"]}
        if effect.get("text"):
            entry["text"] = effect["text"]
        entry.update(effect.get("options", {}))
        if effect["fx"] in IMAGE_EFFECTS:
            entry["images"] = str(library_dir)
        plan.append(entry)
    # ASCII only: fx.py reads the plan with the platform's default encoding.
    path.write_text(json.dumps({"effects": plan}, ensure_ascii=True, indent=1), encoding="ascii")


def run_fx(
    root: Path, plan_path: Path, src: Path, dst: Path, *, width: int, still: list[float] | None = None,
) -> list[Path]:
    root = root.resolve()
    python = effects_python(root)
    if python is None:
        raise ValidationError(f"Set up the effects library's Python first: {_SETUP}")
    folder = root / EFFECTS_DIR
    args = [str(python), str(folder / "scripts" / "fx.py"), "--plan", str(plan_path), str(src), str(dst),
            "--width", str(width)]
    if still:
        args += ["--still", ",".join(f"{t:.2f}" for t in still)]
    pattern = f"{dst.stem}_*{dst.suffix}"
    for old in dst.parent.glob(pattern):
        old.unlink()
    run_tool(args, timeout=FX_TIMEOUT, cwd=folder)
    if not still or len(still) == 1:
        return [dst]
    # fx.py names each still by its frame's own time, which can differ from the requested second.
    return sorted(dst.parent.glob(pattern), key=lambda p: float(p.stem.rsplit("_", 1)[1]))
