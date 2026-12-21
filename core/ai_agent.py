"""Make reels from one request by running Claude Code or the Antigravity CLI in ClipCrop's folder.
The agent reads AGENTS.md, writes the scripts, makes any coded animations and runs cli.py; we show its progress."""
import json
import os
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


def prompt(request, coded):
    return (f"Read AGENTS.md in this folder and follow it. Rohan asks: {request}\n"
            "Do the whole job now without asking questions: write the scripts into inbox\\, import them and make "
            "the reels"
            + (", with a coded animation for every part (AGENTS.md, section 'Coded animations')" if coded else "")
            + ". Don't upload or post anything. At the end, list the new videos in output\\ and say if any failed.")


def command(agent, exe, text):
    if agent == "claude":  # auto: Claude approves safe steps itself and stops on risky ones
        return [exe, "-p", text, "--permission-mode", "auto", "--output-format", "stream-json", "--verbose",
                "--disallowedTools", "Read(./secrets.yaml)", "Edit(./secrets.yaml)", "Write(./secrets.yaml)"]
    return [exe, "-p", text, "--mode", "auto", "--output-format", "stream-json"]


def _short(d):
    for k in ("command", "CommandLine", "file_path", "AbsolutePath", "TargetFile", "path", "pattern", "description"):
        if isinstance(d, dict) and d.get(k):
            return str(d[k]).splitlines()[0][:160]
    return ""


class Reader:
    """Turns the agent's stream-json lines into short readable lines. ok: None until the final result."""

    def __init__(self, agent):
        self.agent, self.ok, self._text = agent, None, {}

    def feed(self, line):
        line = line.strip()
        if not line:
            return []
        try:
            e = json.loads(line)
        except ValueError:
            return [line]  # plain text, e.g. a sign-in error
        if not isinstance(e, dict):
            return [line]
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


def run(agent, request, coded, log, keep=lambda proc: None):
    """Run the agent to the end, sending readable lines to log. keep(proc) lets a Stop button kill it.
    Returns True if the agent says it finished."""
    exe = find(agent)
    if not exe:
        log(GET[agent])
        return False
    proc = subprocess.Popen(command(agent, exe, prompt(request, coded)), cwd=paths.BASE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                            errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    keep(proc)
    reader = Reader(agent)
    for line in proc.stdout:
        for out in reader.feed(line):
            log(out)
    code = proc.wait()
    return code == 0 and reader.ok is not False


def stop(proc):
    """Stop the agent and everything it started (a render, npm...)."""
    if proc and proc.poll() is None:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
