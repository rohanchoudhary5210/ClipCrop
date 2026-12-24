"""ClipCrop MCP server (stdio): lets Claude make reels, quick ones and Studio ones, and see how they are doing.

Run:  .venv\\Scripts\\python mcp_server.py   (Claude Code starts it from .mcp.json)
Needs requirements-mcp.txt. Slow work runs as cli.py in its own process: what it prints would break this server's stdout.
Upload/posting is deliberately not exposed (AGENTS.md: never post unless Rohan asks).
"""
import datetime
import json
import os
import re
import subprocess
import sys
import threading
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from core import ai_agent, library, paths, pipeline
from core.studio import captions, clcp, project, recording, server
from core.style import STYLE_KEYS

BASE = os.path.dirname(os.path.abspath(__file__))
JOB_LOG = os.path.join(paths.DATA, "mcp_make.log")
mcp = MCPServer("clipcrop_mcp", instructions=f"""ClipCrop makes vertical reels on this PC, in {paths.HOME}.
Quick reel (voice, captions, stock clips): clipcrop_import_scripts, clipcrop_make, then clipcrop_make_status with wait=50 until it is finished.
Studio reel (animated, Rohan can edit it): read AGENTS.md, section "Studio", in that folder. Choose music with clipcrop_sounds, then \
clipcrop_studio_prepare, write the scenes in the folders it returns, check them with clipcrop_studio_look, and finish with \
clipcrop_studio_render (AGENTS.md says ClipCrop renders by itself: that is only so when its own window started you).
In his own voice, or with his face: clipcrop_hear_recording first, then clipcrop_studio_prepare with the same recording.
Nothing here posts a reel. Rohan does that himself in ClipCrop.""")
_job = None  # (what it is, its process): the last make or render
_starting = threading.Lock()  # tools run in threads
_lines = Annotated[int, Field(ge=1, le=500)]


def _hints(title, reads=False, again=False, online=False):
    return {"title": title, "readOnlyHint": reads, "destructiveHint": False, "idempotentHint": reads or again, "openWorldHint": online}


def _cli_process(args, env):
    """What Popen and run need for cli.py. Unbuffered, so the log shows progress while it works."""
    return dict(args=[sys.executable, os.path.join(BASE, "cli.py"), *args], cwd=paths.HOME, stdin=subprocess.DEVNULL,
                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", **env},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _why(stderr):
    """The message of an error, without the traceback above it."""
    return re.sub(r"(?s).*\n(?: [^\n]*\n)+", "", stderr).strip()[-2000:] or "It failed without saying why."


def _cli(*args, minutes=15, **env):
    """Run a cli.py command to its end. Returns what it printed."""
    try:
        r = subprocess.run(**_cli_process(args, env), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=minutes * 60)
    except subprocess.TimeoutExpired:
        raise ToolError(f"It took over {minutes} minutes, so it was stopped.") from None
    if r.returncode:
        raise ToolError(_why(r.stderr))
    return r.stdout.strip()


def _running():
    return _job is not None and _job[1].poll() is None


def _start(what, *args):
    """Run a cli.py command in the background, one at a time."""
    global _job
    with _starting:
        if _running():
            raise ToolError(f"Still busy with {_job[0]}. Wait with clipcrop_make_status, or end it with clipcrop_stop.")
        os.makedirs(paths.DATA, exist_ok=True)
        with open(JOB_LOG, "w", encoding="utf-8") as log:
            _job = what, subprocess.Popen(**_cli_process(args, {}), stdout=log, stderr=subprocess.STDOUT)
    return f"Started {what}. Follow it with clipcrop_make_status (wait=50)."


def _save(scripts, topic):
    """Check the scripts and put them in a new inbox file: (its path, the scripts, a note about style keys that don't exist)."""
    text = json.dumps(scripts, ensure_ascii=False, indent=1)
    items, errs = library.parse_pasted(text)
    if errs or not items:
        raise ToolError("Nothing was saved. " + ("; ".join(errs) or "The list is empty") + '. Every script needs a "hook" and "lines".')
    folder = os.path.join(paths.HOME, "inbox")
    os.makedirs(folder, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-") or "scripts"
    name = f"{datetime.date.today():%Y-%m-%d}-{slug}"
    path, n = os.path.join(folder, name + ".json"), 2
    while os.path.exists(path):  # an earlier file about the same topic stays
        path, n = os.path.join(folder, f"{name}-{n}.json"), n + 1
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    unknown = sorted({k for s in scripts if isinstance(s.get("style"), dict) for k in s["style"]} - set(STYLE_KEYS))
    return path, items, f" Ignored, no such style keys: {', '.join(unknown)}." if unknown else ""


def _studio(name):
    """The folder of a Studio reel, from its name or path."""
    folder = server._project(os.path.basename(name.rstrip("\\/")))
    if not folder:
        raise ToolError(f"There is no Studio reel {name}. clipcrop_list_scripts shows their names under \"studio\".")
    if clcp.locked(folder):  # its files could hold orders for an AI
        raise ToolError("This reel came from somebody else, and Rohan hasn't said he trusts them. Only he can do that, in ClipCrop.")
    return folder


# ---- scripts and quick reels ----

@mcp.tool(name="clipcrop_list_scripts", annotations=_hints("List scripts and status", reads=True))
def clipcrop_list_scripts(status: Literal["", "new", "studio", "made", "failed", "uploaded"] = "") -> str:
    """List the reel scripts: id, status, hook, video path, length in seconds, error, and "studio" (the reel's folder name
    in studio\\) for a Studio reel. Status "studio" means prepared, but not rendered yet.

    Args:
        status: only scripts with this status. Empty = all.
    """
    state, rows = library.load_state(), []
    folders = {r["id"]: r["folder"] for r in project.reels()}
    for s in library.load_scripts():
        info, folder = state.get(s["id"], {}), folders.get(s["id"])
        row = {"id": s["id"], "status": library.get_status(state, s["id"]), "hook": s["hook"]}
        if status and row["status"] != status or folder and clcp.locked(folder):
            continue
        row.update({k: info[k] for k in ("video", "error", "duration") if info.get(k)})
        rows.append(dict(row, studio=os.path.basename(folder)) if folder else row)
    return json.dumps(rows, ensure_ascii=False, indent=1) if rows else "No scripts" + (f" with status {status}." if status else ".")


@mcp.tool(name="clipcrop_import_scripts", annotations=_hints("Import reel scripts", again=True))
def clipcrop_import_scripts(scripts: list[dict], topic: str) -> str:
    """Add scripts for quick reels (for Studio reels use clipcrop_studio_prepare instead). Saves them in inbox\\ too. A script
    that is there already isn't added twice. If one script is wrong, none is added. Returns their ids.

    Each script: {"hook": str, "lines": [str, ...], "cta": str, "keywords": ["2-3 word stock search", ...],
    "caption": "post caption #tags", "style": {...optional, e.g. {"tts_engine": "edge", "voice": "hi-IN-MadhurNeural"}}}.
    Hinglish in Roman letters needs that hi-IN style plus "voice_rate": "+15%" and "say": every part (hook, each line, cta) again in
    Devanagari with exactly as many words, or it sounds like a robot. Devanagari Hindi gets the Hindi voice on its own.

    Args:
        scripts: list of script objects as above.
        topic: a few words for the inbox file name, e.g. "money tips".
    """
    path, items, note = _save(scripts, topic)
    added = library.import_items(items)
    ids = ", ".join(library.make_id(i) for i in items)
    return f"Added {added} of {len(items)} (the others were there already). Ids: {ids}. Saved in {path}.{note} Next: clipcrop_make."


@mcp.tool(name="clipcrop_make", annotations=_hints("Make quick reels (background)", online=True))
def clipcrop_make(ids: list[str] | None = None) -> str:
    """Make quick reels in the background, 1-3 minutes each (needs internet for the voice and the stock clips).

    Args:
        ids: the scripts to make, also to make one again. Empty = every script that is new or failed.
    """
    state, known = library.load_state(), {s["id"] for s in library.load_scripts()}
    studio = {r["id"] for r in project.reels()}
    for i in ids or []:
        if i not in known:
            raise ToolError(f"There is no script {i}. clipcrop_list_scripts shows the ids.")
        if i in studio:
            raise ToolError(f"{i} is a Studio reel: use clipcrop_studio_render.")
        if library.get_status(state, i) == "uploaded":  # made again it would count as not posted yet
            raise ToolError(f"{i} is posted already. Import a changed script for a new reel.")
    ids = ids or pipeline.new_ids()
    if not ids:
        return "Nothing to make: no script is new or failed."
    return _start(f"making {len(ids)} reel(s)", "make", *ids)


@mcp.tool(name="clipcrop_make_status", annotations=_hints("Progress of a make or render", reads=True))
def clipcrop_make_status(lines: _lines = 30, wait: Annotated[int, Field(ge=0, le=55)] = 0) -> str:
    """How the last clipcrop_make or clipcrop_studio_render is doing, and the end of its log.

    Args:
        lines: how many log lines to return.
        wait: wait up to this many seconds for it to finish, instead of asking again and again.
    """
    if _job is None:
        return "Nothing was started since this server began. clipcrop_list_scripts shows what is made."
    what, proc = _job
    try:
        code = proc.wait(wait)
    except subprocess.TimeoutExpired:
        code = None
    state = "still running" if code is None else "finished" if code == 0 else f"failed or stopped (exit {code})"
    return f"{what}: {state}\n{_tail(JOB_LOG, lines)}".strip()


@mcp.tool(name="clipcrop_stop", annotations=_hints("Stop the make or render", again=True))
def clipcrop_stop() -> str:
    """Stop the make or render that this server started. Reels that are finished stay; the others can be made later."""
    if not _running():
        return "Nothing is running."
    ai_agent.stop(_job[1])
    return f"Stopped {_job[0]}."


def _tail(path, lines):
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        return "".join(f.readlines()[-lines:])


@mcp.tool(name="clipcrop_error_log", annotations=_hints("Read error.log", reads=True))
def clipcrop_error_log(lines: _lines = 40) -> str:
    """The end of error.log: crashes of the ClipCrop window. Why a reel failed is in clipcrop_list_scripts.

    Args:
        lines: how many lines to return.
    """
    return _tail(os.path.join(paths.HOME, "error.log"), lines) or "No errors in error.log."


# ---- Studio reels ----

@mcp.tool(name="clipcrop_sounds", annotations=_hints("Music and sound effects", reads=True))
def clipcrop_sounds() -> str:
    """The music and sound effects a Studio reel can use, with their mood. Put a track's path in the script's style: "music"."""
    return _cli("sounds")


@mcp.tool(name="clipcrop_hear_recording", annotations=_hints("Hear Rohan's recording", reads=True))
def clipcrop_hear_recording(recording: str) -> str:
    """What Rohan says in his own video or audio file, and how to write the script from it. The first time takes a minute or
    two. Then call clipcrop_studio_prepare with that script and the same recording.

    Args:
        recording: full path of the file.
    """
    return _cli("hear", _recording(recording))


def _recording(path):
    path = paths.full(path.strip().strip('"'))
    if not os.path.isfile(path):
        raise ToolError(f"There is no file {path}. Ask Rohan for the full path of his recording.")
    return path


@mcp.tool(name="clipcrop_studio_prepare", annotations=_hints("Prepare Studio reels", again=True, online=True))
def clipcrop_studio_prepare(scripts: list[dict], topic: str, recording_file: str = "", cut_pauses: bool = True,
                            show_captions: bool = False) -> str:
    """Make a Studio project for each script: the voice, when every word is spoken (timings.json), and one empty scene per
    part to animate. Takes up to a minute per script. The same script again gives its existing folder. Returns the folders.

    Args:
        scripts: as in clipcrop_import_scripts. "keywords" are not needed.
        topic: a few words for the inbox file name.
        recording_file: Rohan's own video or audio, for one script written with clipcrop_hear_recording.
        cut_pauses: with a recording: cut out umms and long pauses.
        show_captions: show the spoken words on the video.
    """
    env = {captions.ENV: "1"} if show_captions else {}
    if recording_file:
        if len(scripts) != 1:
            raise ToolError("One recording makes one reel: send exactly one script with it.")
        env[recording.ENV] = _recording(recording_file)
        if not cut_pauses:
            env[recording.KEEP_PAUSES] = "1"
    path, _, note = _save(scripts, topic)
    folders = _cli("studio-prepare", path, **env)
    return (f"Ready to animate:\n{folders}\n{note}\nNow write compositions\\sceneNN.html in each, as AGENTS.md (section \"Studio\") and "
            "docs\\studio\\STYLES.md say. Then clipcrop_studio_look, and clipcrop_studio_render."
            + (captions.ask_for("") if show_captions else ""))


@mcp.tool(name="clipcrop_studio_look", annotations=_hints("Check a Studio reel", reads=True))
def clipcrop_studio_look(name: str) -> str:
    """Check a Studio reel and photograph every scene. Returns what to fix and the paths of the pictures: open them and judge
    them yourself. Takes up to two minutes.

    Args:
        name: the reel's folder name in studio\\, e.g. "2026-12-22-ab12cd34ef".
    """
    return _cli("studio-look", _studio(name))


@mcp.tool(name="clipcrop_studio_render", annotations=_hints("Render a Studio reel (background)"))
def clipcrop_studio_render(name: str) -> str:
    """Make the finished video of a Studio reel in the output folder, in the background (a few minutes).

    Args:
        name: the reel's folder name in studio\\.
    """
    folder = _studio(name)
    return _start(f"rendering {os.path.basename(folder)}", "studio-render", folder)


if __name__ == "__main__":
    mcp.run()
