"""The "brain" that turns a reel job's brief into an edit plan: Local (Ollama), Claude, or an Antigravity handoff."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError

from creatoros.reels import ReelError
from creatoros.reels.settings import reel_settings
from creatoros.storage import StorageEngine, read_json, safe_resolve

BRAINS = ("local", "claude", "antigravity")
_JOB_ID = re.compile(r"^rjob-[A-Za-z0-9-]+$")
CLAUDE_TIMEOUT = 900
LOCAL_TIMEOUT = 600


class BrainUnavailable(ReelError):
    """The chosen brain is not installed, not running, or missing its model."""


# --- shared -------------------------------------------------------------------------------------------

def _schema(storage: StorageEngine) -> dict[str, Any]:
    # Claude's --json-schema rejects the draft 2020-12 "$schema" URI; the structure itself is plain JSON Schema.
    return {k: v for k, v in read_json(storage.root / "schemas" / "edit_plan.schema.json").items() if k != "$schema"}


def _job_file(storage: StorageEngine, job: dict[str, Any], name: str) -> Path:
    return safe_resolve(storage.root, f"{job['job_dir']}/{name}")


def plan_prompt(storage: StorageEngine, job: dict[str, Any], *, feedback: str = "") -> str:
    brief = _job_file(storage, job, "brief.md").read_text(encoding="utf-8")
    baseline = _job_file(storage, job, "baseline_plan.json").read_text(encoding="utf-8")
    parts = [
        brief,
        "## Baseline plan (speech only, silences removed)", "```json", baseline.strip(), "```",
        "## Edit plan schema", "```json", json.dumps(_schema(storage), indent=2), "```",
        "Reply with only one JSON object: the edit plan matching the schema. No explanation, no Markdown.",
    ]
    previous = _job_file(storage, job, "agent_plan.json")
    if feedback:
        parts += ["", "## Your previous plan was rejected", feedback]
        if previous.is_file():
            parts += ["Previous plan:", "```json", previous.read_text(encoding="utf-8").strip(), "```"]
        parts.append("Fix every problem listed and reply with the corrected plan only.")
    elif job.get("revisions") and job.get("plan_path"):
        accepted = safe_resolve(storage.root, job["plan_path"])
        if accepted.is_file():
            parts += ["", "## Current accepted plan (revise it per the revision requests)", "```json",
                      accepted.read_text(encoding="utf-8").strip(), "```"]
    return "\n".join(parts) + "\n"


def extract_json(text: str) -> dict[str, Any]:
    """Accept raw JSON, a fenced block, or the first balanced object inside prose."""
    candidates = [text.strip()]
    candidates += re.findall(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL)
    start = text.find("{")
    if start != -1:
        depth, in_string, escaped = 0, False, False
        for index in range(start, len(text)):
            char = text[index]
            if in_string:
                escaped, in_string = (False, in_string) if escaped else (char == "\\", char != '"')
            elif char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[start: index + 1])
                    break
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(value, dict):
            return value
    raise ReelError("The brain did not return a JSON edit plan.")


# --- Local (Ollama) -----------------------------------------------------------------------------------

def _http_get(url: str, timeout: float) -> Any:
    with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 - loopback only, checked in settings
        return json.loads(response.read().decode("utf-8"))


def _http_post(url: str, payload: dict[str, Any], timeout: float) -> Any:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as response:  # noqa: S310 - loopback only, checked in settings
        return json.loads(response.read().decode("utf-8"))


def _local_status(storage: StorageEngine, http_get: Callable) -> dict[str, Any]:
    settings = reel_settings(storage)
    model = settings["local_model"]
    try:
        names = {m.get("name", "") for m in http_get(f"{settings['ollama_url']}/api/tags", 2).get("models", [])}
    except (URLError, OSError, ValueError):
        return {"available": False, "detail": "Ollama is not running. Install it from ollama.com and start it."}
    if model not in names and f"{model}:latest" not in names:
        return {"available": False, "detail": f"Ollama is running but the model is missing. Run `ollama pull {model}`."}
    return {"available": True, "detail": f"Ready: {model} on this computer."}


def plan_local(storage: StorageEngine, job: dict[str, Any], prompt: str, *, http: Callable = _http_post) -> dict[str, Any]:
    settings = reel_settings(storage)
    payload = {
        "model": settings["local_model"], "messages": [{"role": "user", "content": prompt}],
        "format": _schema(storage), "stream": False, "options": {"temperature": 0.2},
    }
    try:
        reply = http(f"{settings['ollama_url']}/api/chat", payload, LOCAL_TIMEOUT)
    except HTTPError as exc:  # Ollama is running and answered with an error (model missing, out of memory, ...)
        try:
            reply = {"error": json.loads(exc.read().decode("utf-8")).get("error") or str(exc)}
        except (OSError, ValueError, AttributeError):
            reply = {"error": str(exc)}
    except URLError as exc:
        raise BrainUnavailable("Ollama is not running. Install it from ollama.com and start it.") from exc
    except (OSError, ValueError) as exc:
        raise ReelError(f"The local brain failed: {exc}") from exc
    if isinstance(reply, dict) and reply.get("error"):
        message = str(reply["error"])
        if "not found" in message:
            raise BrainUnavailable(f"Run `ollama pull {settings['local_model']}`. ({message})")
        raise ReelError(f"The local brain failed: {message}")
    return extract_json(((reply or {}).get("message") or {}).get("content", ""))


# --- Claude (headless Claude Code) ----------------------------------------------------------------

def plan_claude(
    storage: StorageEngine, job: dict[str, Any], prompt: str, *, run: Callable = subprocess.run,
) -> dict[str, Any]:
    executable = shutil.which("claude")
    if executable is None:
        raise BrainUnavailable("Claude Code is not installed or not on PATH.")
    args = [executable, "-p", "--output-format", "json", "--json-schema", json.dumps(_schema(storage), separators=(",", ":")),
            "--tools", "", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"]
    model = reel_settings(storage)["claude_model"]
    if model:
        args += ["--model", str(model)]
    try:
        result = run(args, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                     cwd=_job_file(storage, job, ""), timeout=CLAUDE_TIMEOUT, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ReelError(f"Claude did not answer within {CLAUDE_TIMEOUT // 60} minutes.") from exc
    except OSError as exc:
        raise BrainUnavailable(f"Claude Code could not be started: {exc}") from exc
    try:
        output = json.loads(result.stdout)
    except (json.JSONDecodeError, ValueError):
        detail = (result.stderr or result.stdout or "").strip()[-500:]
        raise ReelError(f"Claude returned an unreadable response (exit {result.returncode}): {detail}") from None
    if output.get("is_error") or result.returncode != 0:
        raise ReelError(f"Claude reported an error: {str(output.get('result') or output)[:500]}")
    if isinstance(output.get("structured_output"), dict):
        return output["structured_output"]
    return extract_json(str(output.get("result", "")))


# --- Antigravity (visible handoff) ------------------------------------------------------------------

def find_antigravity() -> str | None:
    found = shutil.which("antigravity-ide")
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA")
    if local:
        launcher = Path(local) / "Programs" / "Antigravity IDE" / "_" / "bin" / "antigravity-ide.cmd"
        if launcher.is_file():
            return str(launcher)
    return None


def handoff_antigravity(storage: StorageEngine, job: dict[str, Any], *, popen: Callable = subprocess.Popen) -> None:
    """Open Antigravity on the workspace with a fixed prompt; its agent submits and renders through the CLI."""
    launcher = find_antigravity()
    if launcher is None:
        raise BrainUnavailable("Antigravity IDE launcher not found.")
    if not _JOB_ID.fullmatch(job["id"]) or not re.fullmatch(r"[A-Za-z0-9_./-]+", job["job_dir"]):
        raise ReelError("Refusing to hand off a job with an unexpected ID or folder name.")
    # Only the job ID and fixed paths: no owner text reaches the launcher's command line.
    prompt = f"Run ClipCrop reel job {job['id']}. Follow workflows/agency/reel.md and {job['job_dir']}/brief.md."
    try:
        popen([launcher, "chat", "--mode", "agent", "--reuse-window", prompt], cwd=storage.root,
              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        raise BrainUnavailable(f"Antigravity could not be started: {exc}") from exc


# --- dispatch -----------------------------------------------------------------------------------------

def make_plan(storage: StorageEngine, job: dict[str, Any], brain: str, *, feedback: str = "") -> dict[str, Any]:
    if brain == "local":
        return plan_local(storage, job, plan_prompt(storage, job, feedback=feedback))
    if brain == "claude":
        return plan_claude(storage, job, plan_prompt(storage, job, feedback=feedback))
    raise ReelError(f"The '{brain}' brain hands the job to an agent; it does not return a plan.")


def brain_status(storage: StorageEngine, *, http_get: Callable = _http_get) -> dict[str, dict[str, Any]]:
    return {
        "local": _local_status(storage, http_get),
        "claude": ({"available": True, "detail": "Ready (uses your Claude subscription)."} if shutil.which("claude")
                   else {"available": False, "detail": "Claude Code is not installed or not on PATH."}),
        "antigravity": ({"available": True, "detail": "Ready (opens Antigravity; the job waits for its agent)."}
                        if find_antigravity() else {"available": False, "detail": "Antigravity IDE launcher not found."}),
    }
