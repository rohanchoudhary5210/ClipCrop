"""Where each AI helper is working, from real signals only: its writes to scene files (seen in the agent's stream)
and the lines helpers add to <project>/.activity.jsonl. No signal, no arrow."""
import json
import os
import re
import time

ROLES = ("script", "motion", "sound", "review")
_SCENE = re.compile(r"studio[\\/](?P<project>[^\\/]+)[\\/]compositions[\\/]scene(?P<n>\d\d)\.html$", re.I)
_WRITE = re.compile(r"write|edit|replace|create", re.I)  # Write, Edit, MultiEdit, write_to_file, replace_file_content
# one step of a command that can't change a file: ClipCrop's and HyperFrames' looking commands, and plain reading
_READS = re.compile(r"""(cd|ls|dir|cat|head|tail|grep|wc|echo|sleep|true|sort|uniq|cut)\b|sed\s+-n\b|\w+=\S*$|\$env:\w+\s*=
    |(Get-Content|Get-ChildItem|Select-Object|Select-String|Format-Table|Set-Location|Where-Object)\b
    |\S*python(\.exe)?\s+cli\.py\s+(studio-look|sounds|timings|list)\b
    |\S*hyperframes(\.cmd)?\s+(check|snapshot|lint)\b""", re.X | re.I)
SLACK = 3.0  # seconds between a tool call's event and the file's own time


def only_reads(command):
    """True when no step of a shell command can write a file. Anything not known to be harmless counts as writing."""
    quiet = re.sub(r"\d?>\s*(/dev/null|\$null|&\d)", "", command)
    if re.search(r"[>`]|\$\(|\btee\b", quiet):
        return False
    return all(_READS.match(step.strip()) for step in re.split(r"[;|&\n]+", quiet) if step.strip())


def _key(path):
    return os.path.normcase(os.path.normpath(path))


class Tracker:
    def __init__(self, agent):
        self.agent = agent
        self._roles = {}  # tool_use id of a helper's start -> its role
        self._calls = {}  # tool call id -> [path or None for a shell command, start, end or None]
        self._written = {}
        self._blind = False  # Antigravity's stream doesn't show what its helpers write

    def feed_event(self, e):
        return self._claude(e) if self.agent == "claude" else self._agy(e)

    def _claude(self, e):
        content = (e.get("message") or {}).get("content") if isinstance(e.get("message"), dict) else None
        out = []
        for c in content if isinstance(content, list) else []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_result":
                self._end(c.get("tool_use_id"))
            elif c.get("type") == "tool_use":
                name, inp = c.get("name") or "", c.get("input") or {}
                if name in ("Task", "Agent"):
                    said = f"{inp.get('name', '')} {inp.get('subagent_type', '')} {inp.get('description', '')}".lower()
                    self._roles[c.get("id")] = next((r for r in ROLES if r in said), "main")
                    continue
                role = self._roles.get(e.get("parent_tool_use_id"), "main")
                out += self._call(c.get("id"), name, inp.get("file_path"), inp.get("command"), role)
        return out

    def _agy(self, e):
        s = e.get("step_update") or {}
        if s.get("step_type") == "subagent":
            self._blind = True
        if s.get("step_type") != "tool":
            return []
        if s.get("state") != "ACTIVE":
            self._end(s.get("step_index"))
            return []
        p = (s.get("tool_info") or {}).get("parameters") or {}
        return self._call(s.get("step_index"), s.get("tool_name") or "",
                          p.get("Path") or p.get("TargetFile") or p.get("AbsolutePath"),
                          p.get("CommandLine"), "main")

    def _call(self, cid, name, path, command, role):
        now = time.time()
        if command and not only_reads(command):
            self._calls[cid] = [None, now, None]
        if not path or not _WRITE.search(name):
            return []
        self._calls[cid] = [_key(path), now, None]
        self._written[_key(path)] = now
        m = _SCENE.search(path)
        return [{"type": "arrow", "project": m["project"], "agent": role, "scene": int(m["n"])}] if m else []

    def _end(self, cid):
        if cid in self._calls:
            self._calls[cid][2] = time.time()

    def feed_activity(self, line):
        try:
            d = json.loads(line)
            ev = {"type": "arrow", "project": d["project"], "agent": d["agent"], "scene": int(d["scene"])}
        except (ValueError, KeyError, TypeError):
            return []
        if ev["agent"] not in ROLES + ("main",) or not isinstance(ev["project"], str):
            return []
        if d.get("doing"):
            ev["doing"] = str(d["doing"])[:160]
        return [ev]

    def written(self, path):
        """When the agent's last write to this file was seen, or None."""
        return self._written.get(_key(path))

    def explains(self, path, mtime):
        """Did the agent change this file at mtime? Yes if it was writing it, or running a shell command (which can
        write any file). Always yes once Antigravity started helpers: their writes can't be told from Rohan's."""
        key = _key(path)
        return self._blind or any(p in (None, key) and start - SLACK <= mtime <= (end or mtime) + SLACK
                   for p, start, end in list(self._calls.values()))
