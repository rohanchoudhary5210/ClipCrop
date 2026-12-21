"""ClipCrop MCP server (stdio): lets Claude import reel scripts, make the reels and check their status.

Run:  .venv\\Scripts\\python mcp_server.py   (Claude Code starts it from .mcp.json)
Upload/posting is deliberately not exposed (AGENTS.md: never post unless Rohan asks).
"""
import datetime
import json
import os
import re
import subprocess
import sys

from mcp.server.mcpserver import MCPServer

from core import library, paths

BASE = os.path.dirname(os.path.abspath(__file__))
MAKE_LOG = os.path.join(paths.DATA, "mcp_make.log")
mcp = MCPServer("clipcrop_mcp")
_make_proc = None


@mcp.tool(name="clipcrop_list_scripts",
          annotations={"title": "List scripts and status", "readOnlyHint": True, "openWorldHint": False})
def clipcrop_list_scripts(status: str = "") -> str:
    """List imported reel scripts with id, status (new | made | failed | uploaded), hook, video path and error.

    Args:
        status: optional filter, e.g. "failed" or "made". Empty = all.
    """
    st = library.load_state()
    rows = []
    for s in library.load_scripts():
        info = st.get(s["id"], {})
        row = {"id": s["id"], "status": library.get_status(st, s["id"]), "hook": s["hook"]}
        row.update({k: info[k] for k in ("video", "error", "duration") if info.get(k)})
        if not status or row["status"] == status:
            rows.append(row)
    return json.dumps(rows, ensure_ascii=False, indent=1) if rows else "No scripts."


@mcp.tool(name="clipcrop_import_scripts",
          annotations={"title": "Import reel scripts", "readOnlyHint": False, "destructiveHint": False,
                       "idempotentHint": True, "openWorldHint": False})
def clipcrop_import_scripts(scripts: list[dict], topic: str) -> str:
    """Save scripts to inbox\\<date>-<topic>.json and import them (duplicates are skipped).

    Each script: {"hook": str, "lines": [str, ...], "cta": str, "keywords": ["2-3 word stock search", ...],
    "caption": "post caption #tags", "style": {...optional, e.g. {"tts_engine": "edge", "voice": "hi-IN-MadhurNeural"}}}.
    Hinglish in Roman letters needs that hi-IN style; Devanagari Hindi gets the Hindi voice on its own.

    Args:
        scripts: list of script objects as above.
        topic: short topic slug for the inbox file name, e.g. "money-tips".
    """
    text = json.dumps(scripts, ensure_ascii=False, indent=1)
    inbox = os.path.join(BASE, "inbox")
    os.makedirs(inbox, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-") or "scripts"
    path = os.path.join(inbox, f"{datetime.date.today():%Y-%m-%d}-{slug}.json")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    items, errs = library.parse_pasted(text)
    added = library.import_items(items)
    msg = f"Saved {path}. Added {added} of {len(items)} valid scripts."
    return msg + (" Skipped: " + "; ".join(errs) if errs else "") + " Next: clipcrop_make."


@mcp.tool(name="clipcrop_make",
          annotations={"title": "Make reels (background)", "readOnlyHint": False, "destructiveHint": False,
                       "openWorldHint": True})
def clipcrop_make() -> str:
    """Start rendering every script whose status is new or failed, in the background (1-3 min per reel,
    needs internet for the edge voice and Pexels clips). Poll clipcrop_make_status for progress."""
    global _make_proc
    if _make_proc and _make_proc.poll() is None:
        return "Already running. Use clipcrop_make_status."
    os.makedirs(paths.DATA, exist_ok=True)
    log = open(MAKE_LOG, "w", encoding="utf-8")
    # separate process: render prints to stdout, which would corrupt the MCP stdio channel
    _make_proc = subprocess.Popen([sys.executable, os.path.join(BASE, "cli.py"), "make"], cwd=BASE,
                                  stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                  env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    return f"Started making reels (pid {_make_proc.pid}). Poll clipcrop_make_status."


@mcp.tool(name="clipcrop_make_status",
          annotations={"title": "Make progress", "readOnlyHint": True, "openWorldHint": False})
def clipcrop_make_status(lines: int = 30) -> str:
    """Show whether a make run is going and the last lines of its log.

    Args:
        lines: how many log lines to return (default 30).
    """
    state = "running" if _make_proc and _make_proc.poll() is None else (
        f"finished (exit {_make_proc.returncode})" if _make_proc else "not started in this session")
    tail = ""
    if os.path.exists(MAKE_LOG):
        with open(MAKE_LOG, encoding="utf-8", errors="replace") as f:
            tail = "".join(f.readlines()[-max(1, lines):])
    return f"Make: {state}\n{tail}".strip()


@mcp.tool(name="clipcrop_error_log",
          annotations={"title": "Read error.log", "readOnlyHint": True, "openWorldHint": False})
def clipcrop_error_log(lines: int = 40) -> str:
    """Return the last lines of error.log, to explain why a reel failed.

    Args:
        lines: how many lines to return (default 40).
    """
    path = os.path.join(BASE, "error.log")
    if not os.path.exists(path):
        return "No error.log."
    with open(path, encoding="utf-8", errors="replace") as f:
        return "".join(f.readlines()[-max(1, lines):]) or "error.log is empty."


if __name__ == "__main__":
    mcp.run()
