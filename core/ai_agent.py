"""Make reels from one request by running Claude Code or the Antigravity CLI in ClipCrop's folder.
The agent reads AGENTS.md, writes the scripts, makes any coded animations and runs cli.py; we show its progress."""
import json
import os
import re
import shutil
import subprocess

from . import paths

NAMES = {"claude": "Claude Code", "agy": "Antigravity"}
_home = os.path.expanduser("~")
_local = os.environ.get("LOCALAPPDATA", "")
KNOWN = {"claude": [os.path.join(_home, ".local", "bin", "claude.exe")],  # where the installers put them
         "agy": [os.path.join(_home, ".gemini", "bin", "agy.exe"), os.path.join(_local, "agy", "bin", "agy.exe")]}
GET = {"claude": "Claude Code isn't installed. Get it from claude.com/code, sign in once in a terminal, then try again.",
       "agy": "Antigravity CLI isn't installed. Install it from antigravity.google/docs/cli/install, run agy once "
              "to sign in, then try again."}


def find(agent):
    return shutil.which(agent) or next((p for p in KNOWN[agent] if os.path.exists(p)), None)


EFFORTS = {"": "Default effort", "low": "Low effort", "medium": "Medium effort", "high": "High effort",
           "xhigh": "Extra high effort", "max": "Max effort"}
_agy = []  # Antigravity's models, once it has said them


def models(agent):
    """What can be picked, the tool's own setting first: [{"id", "name", "efforts"}].
    Antigravity has to be asked, which takes a few seconds the first time."""
    if agent == "claude":  # these names always mean the newest of their kind
        found = [{"id": m, "name": m.title(), "efforts": list(EFFORTS)} for m in ("opus", "sonnet", "haiku", "fable")]
    else:
        _agy[:] = _agy or _read_agy(_ask_agy())
        found = _agy
    each = [m["efforts"] for m in found if len(m["efforts"]) > 1]  # the default can be any of them
    return [{"id": "", "name": "Default model", "efforts": [e for e in EFFORTS if all(e in x for x in each)]}, *found]


def _ask_agy():
    try:
        return subprocess.run([find("agy") or "", "models"], capture_output=True, stdin=subprocess.DEVNULL, text=True,
                              encoding="utf-8", errors="replace", timeout=30,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.TimeoutExpired):  # not installed, or no internet
        return ""


def _read_agy(said):
    """Lines like "gemini-helium-high<tab>Gemini Helium (High)": one model with its efforts."""
    found = {}
    for line in said.splitlines():
        id_, tab, name = line.strip().partition("\t")
        if not tab:
            continue
        m = re.fullmatch(r"(.+) \((\w+)\)", name)
        effort = m[2].lower() if m and m[2].lower() in EFFORTS and id_.endswith("-" + m[2].lower()) else ""
        if effort:
            id_, name = id_[:-len(effort) - 1], m[1]
        found.setdefault(id_, {"id": id_, "name": name, "efforts": [""]})["efforts"].append(effort)
    for m in found.values():
        m["efforts"] = [e for e in EFFORTS if e in m["efforts"]]
    return list(found.values())


def allowed(agent, model, effort):
    return agent in NAMES and any(m["id"] == model and effort in m["efforts"] for m in models(agent))


def chosen(cfg):
    """(agent, model, effort) as picked last, or the first AI that is installed."""
    ai = cfg.get("ai") or {}
    if ai.get("agent") in NAMES and find(ai["agent"]):
        return ai["agent"], ai.get("model") or "", ai.get("effort") or ""
    return next((a for a in NAMES if find(a)), "claude"), "", ""


FAST = ("\nFAST: Rohan wants this reel quickly. Read one look file and at most one technique, nothing else. Plan briefly, write "
        "each scene once and in full, run cli.py studio-look once, fix what is wrong, look once more, then stop. Keep the "
        "drawing simple and bold instead of detailed.")


def prompt(request, coded, studio=False):
    if studio == "footage":  # a video from his own clips; request: the folder, and what to change in one that exists
        return (f"Read docs\\studio\\FOOTAGE.md in this folder and follow it, section 'Edit a video'. The folder is {request}\n"
                "Do the whole job now without asking questions, until cli.py footage-make has made the video and you have checked its "
                "pictures. Don't make reels from scripts, and don't upload or post anything.")
    if studio == "style":  # request: the folder of a studied video
        return (f"Read docs\\studio\\FOOTAGE.md in this folder and follow it, section 'Study a style'. The folder is {request}\n"
                "Do the whole job now without asking questions, until cli.py style-keep has kept the template. Don't make a video, and "
                "don't upload or post anything.")
    if studio == "edit":  # one change to a finished Studio reel, in a new conversation
        return (f"Read AGENTS.md in this folder and follow it, section 'Studio'. {request}\n"
                "That project already exists: make only this change in it, without asking questions. Don't write a "
                "new script or prepare a project. Don't render: ClipCrop renders when you finish. Don't upload or "
                "post anything.")
    if studio:
        return (f"Read AGENTS.md in this folder and follow it, section 'Studio'. Rohan asks: {request}\n"
                "Do the whole job now without asking questions: write the scripts into inbox\\, run "
                "cli.py studio-prepare on that file, then animate every scene of each project it prints, choosing the look "
                "and techniques with docs\\studio\\STYLES.md, and music and sound effects from cli.py sounds. "
                "Don't render: ClipCrop renders when you finish. Don't upload or post anything. "
                "At the end, list the project folders and say if any part is unfinished.")
    return (f"Read AGENTS.md in this folder and follow it. Rohan asks: {request}\n"
            "Do the whole job now without asking questions: write the scripts into inbox\\, import them and make "
            "the reels"
            + (", with a coded animation for every part (AGENTS.md, section 'Coded animations')" if coded else "")
            + ". Don't upload or post anything. At the end, list the new videos in output\\ and say if any failed.")


def conversation_id(e):
    """The conversation a stream event belongs to (to resume it later), or None."""
    return e.get("session_id") or e.get("conversation_id")


def command(agent, exe, text, resume=None, fast=False, model="", effort=""):
    """resume: a conversation id; text is sent as its next turn. Never "the last conversation": in this folder that
    can be a chat Rohan has open himself. fast: think less, unless he picked an effort."""
    effort = effort or ("low" if fast else "")
    picked = (["--model", model] if model else []) + (["--effort", effort] if effort else [])
    if agent == "claude":  # auto: Claude approves safe steps itself and stops on risky ones. mcp__clipcrop (.mcp.json) is for
        # chats outside ClipCrop: a reel made through it here would be rendered twice, and Stop wouldn't reach it
        return [exe, "-p", text, "--permission-mode", "auto", "--output-format", "stream-json", "--verbose",
                "--disallowedTools", "Read(./secrets.yaml)", "Edit(./secrets.yaml)", "Write(./secrets.yaml)", "mcp__clipcrop"] \
            + picked + (["--resume", resume] if resume else [])
    return [exe, "-p", text, "--mode", "auto", "--output-format", "stream-json"] + picked \
        + (["--conversation", resume] if resume else [])


def _short(d):
    for k in ("command", "CommandLine", "file_path", "AbsolutePath", "TargetFile", "Path", "path", "pattern", "description"):
        if isinstance(d, dict) and d.get(k):
            return str(d[k]).splitlines()[0][:160]
    return ""


def steps(e):
    """The tool steps this stream event starts or ends: [(id, "on", "ok" or "failed")]. One "on" for each ▸ line of Reader."""
    s = e.get("step_update") or {}
    if s.get("step_type") == "tool":
        state = str(s.get("state")).upper()
        now = "on" if state == "ACTIVE" else "ok" if state == "DONE" else "failed" if re.search("ERR|FAIL|CANCEL|DENIED", state) else None
        return [(s.get("step_index"), now)] if now else []
    said = e.get("message")
    parts = said.get("content") if isinstance(said, dict) else None
    return [(c.get("id"), "on") if c.get("type") == "tool_use" else (c.get("tool_use_id"), "failed" if c.get("is_error") else "ok")
            for c in (parts if isinstance(parts, list) else []) if isinstance(c, dict) and c.get("type") in ("tool_use", "tool_result")]


class Reader:
    """Turns the agent's stream-json lines into short readable lines. ok: None until the final result."""

    def __init__(self, agent):
        self.agent, self.ok, self._text = agent, None, {}
        self.event = None  # the last line, parsed (None for plain text)

    def feed(self, line):
        line = line.strip()
        self.event = None
        if not line:
            return []
        try:
            e = json.loads(line)
        except ValueError:
            return [line]  # plain text, e.g. a sign-in error
        if not isinstance(e, dict):
            return [line]
        self.event = e
        return self._claude(e) if self.agent == "claude" else self._agy(e)

    def _claude(self, e):
        if e.get("type") == "assistant":
            out = []
            for c in e.get("message", {}).get("content", []):
                if c.get("type") == "text" and c.get("text", "").strip():
                    out.append(c["text"].strip())
                elif c.get("type") == "tool_use":
                    out.append(f"▸ {c.get('name')}: {_short(c.get('input'))}".rstrip(": "))
            return out
        if e.get("type") == "result":
            self.ok = e.get("subtype") == "success" and not e.get("is_error")
            return [] if self.ok else [str(e.get("result") or e.get("subtype"))]  # success: its text came already
        return []

    def _agy(self, e):
        if e.get("event") == "result":
            self.ok = e.get("result", {}).get("status") == "SUCCESS"
            return []  # its text already came as the last response step
        s = e.get("step_update")
        if not s:
            return []
        if s.get("step_type") == "tool" and s.get("state") == "ACTIVE":
            info = s.get("tool_info", {})
            return [f"▸ {s.get('tool_name')}: {_short(info.get('parameters'))}".rstrip(": ")]
        if s.get("step_type") == "agent_response":
            i = s.get("step_index")
            self._text[i] = self._text.get(i, "") + s.get("text_delta", "")
            if s.get("state") == "DONE":
                text = self._text.pop(i).strip()
                return [text] if text else []
        return []


def run(agent, request, coded, log, keep=lambda proc: None, on_event=None, studio=False, resume=None,
        fast=False, env=None, model="", effort=""):
    """Run the agent to the end, sending readable lines to log. keep(proc) lets a Stop button kill it.
    studio: True = make Studio reels, "edit" = change one, "footage" = edit his clips, "style" = study a video. fast: less thinking and fewer rounds. env: extra
    environment variables for the agent and every command it runs. model, effort: from models(), "" = the tool's own.
    on_event(dict) gets every parsed stream event (Studio arrows). resume: a conversation id, and
    request is its next turn. Returns True if the agent says it finished."""
    exe = find(agent)
    if not exe:
        log(GET[agent])
        return False
    paths.for_the_ai()
    text = request if resume else prompt(request, coded, studio) + (FAST if fast else "")
    proc = subprocess.Popen(command(agent, exe, text, resume, fast, model, effort), cwd=paths.HOME, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                            errors="replace", env=dict(os.environ, **(env or {})),
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    keep(proc)
    reader = Reader(agent)
    for line in proc.stdout:
        for out in reader.feed(line):
            log(out)
        if on_event and reader.event is not None:
            on_event(reader.event)
    code = proc.wait()
    return code == 0 and reader.ok is not False


def stop(proc):
    """Stop the agent and everything it started (a render, npm...)."""
    if proc and proc.poll() is None:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
