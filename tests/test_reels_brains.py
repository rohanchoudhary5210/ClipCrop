"""Brain adapters with injected fakes: no network, no CLI calls."""

from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace
from unittest.mock import patch
import io
from urllib.error import HTTPError, URLError

import pytest

from creatoros.reels import ReelError
from creatoros.reels.brains import (
    BrainUnavailable, brain_status, extract_json, handoff_antigravity, make_plan, plan_claude, plan_local, plan_prompt,
)
from creatoros.reels.tools import find_tool
from tests.test_reels_jobs import SCOPE, fake_transcriber, make_content, make_type, raw

pytestmark = pytest.mark.skipif(find_tool("ffmpeg") is None, reason="FFmpeg not installed")


@pytest.fixture
def job(reel_workspace):
    from creatoros.reels.jobs import create_job

    content = make_content(reel_workspace)
    rtype = make_type(reel_workspace)
    talk = raw(reel_workspace, "talk.mp4", seconds=5, tone_segments=[(0, 1.5), (3, 4.2)])
    return reel_workspace, create_job(reel_workspace, SCOPE, content_id=content["id"], reel_type_id=rtype["id"],
                                      clips=[talk], instruction="Keep it & del * punchy", transcriber=fake_transcriber)


PLAN = {"segments": [{"clip": "a.mp4", "in": 0, "out": 1}], "captions": None}


@pytest.mark.parametrize("text", [
    json.dumps(PLAN),
    "```json\n" + json.dumps(PLAN) + "\n```",
    "Here is the plan:\n" + json.dumps(PLAN) + "\nHope that helps!",
])
def test_extract_json_accepts_raw_fenced_and_prose(text):
    assert extract_json(text) == PLAN


@pytest.mark.parametrize("text", ["", "no json here", "{broken"])
def test_extract_json_junk_raises(text):
    with pytest.raises(ReelError, match="JSON edit plan"):
        extract_json(text)


def test_plan_prompt_includes_brief_baseline_schema_and_feedback(job):
    storage, record = job
    prompt = plan_prompt(storage, record)
    assert f"# Reel job {record['id']}" in prompt and '"segments"' in prompt and "edit plan" in prompt.lower()
    assert "rejected" not in prompt
    retry = plan_prompt(storage, record, feedback="segment 0: out past end")
    assert "Your previous plan was rejected" in retry and "segment 0: out past end" in retry


def _completed(stdout, code=0):
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=stdout, stderr="")


def test_plan_claude_args_stdin_and_structured_output(job):
    storage, record = job
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs))
        return _completed(json.dumps({"type": "result", "is_error": False, "result": "", "structured_output": PLAN}))

    with patch("creatoros.reels.brains.shutil.which", return_value="claude"):
        assert plan_claude(storage, record, "PROMPT TEXT", run=run) == PLAN
    args, kwargs = calls[0]
    assert args[args.index("--tools") + 1] == "" and "-p" in args and "--no-session-persistence" in args
    assert "--strict-mcp-config" in args and "--disable-slash-commands" in args
    schema = json.loads(args[args.index("--json-schema") + 1])
    assert schema["title"] == "Reel edit plan" and "$schema" not in schema
    assert kwargs["input"] == "PROMPT TEXT" and "PROMPT TEXT" not in args
    assert str(kwargs["cwd"]).endswith(record["id"])


def test_plan_claude_falls_back_to_result_text(job):
    storage, record = job
    output = json.dumps({"is_error": False, "result": "```json\n" + json.dumps(PLAN) + "\n```"})
    with patch("creatoros.reels.brains.shutil.which", return_value="claude"):
        assert plan_claude(storage, record, "p", run=lambda *a, **k: _completed(output)) == PLAN


def test_plan_claude_error_reports_message(job):
    storage, record = job
    output = json.dumps({"is_error": True, "result": "Invalid API key · Please run /login"})
    with patch("creatoros.reels.brains.shutil.which", return_value="claude"):
        with pytest.raises(ReelError, match="login"):
            plan_claude(storage, record, "p", run=lambda *a, **k: _completed(output, code=1))


def test_plan_claude_timeout_is_reel_error(job):
    storage, record = job

    def run(*args, **kwargs):
        raise subprocess.TimeoutExpired("claude", 900)

    with patch("creatoros.reels.brains.shutil.which", return_value="claude"):
        with pytest.raises(ReelError, match="did not answer"):
            plan_claude(storage, record, "p", run=run)


def test_plan_claude_missing_is_unavailable(job):
    storage, record = job
    with patch("creatoros.reels.brains.shutil.which", return_value=None):
        with pytest.raises(BrainUnavailable, match="Claude Code"):
            plan_claude(storage, record, "p", run=lambda *a, **k: _completed("{}"))


def test_plan_local_posts_schema_to_loopback(job):
    storage, record = job
    sent = []

    def http(url, payload, timeout):
        sent.append((url, payload))
        return {"message": {"content": json.dumps(PLAN)}}

    assert plan_local(storage, record, "PROMPT", http=http) == PLAN
    url, payload = sent[0]
    assert url == "http://127.0.0.1:11434/api/chat"
    assert payload["model"] == "qwen3:4b" and payload["stream"] is False
    assert payload["format"]["title"] == "Reel edit plan" and payload["messages"][0]["content"] == "PROMPT"


def test_plan_local_unreachable_is_unavailable(job):
    storage, record = job

    def http(url, payload, timeout):
        raise URLError("refused")

    with pytest.raises(BrainUnavailable, match="Ollama"):
        plan_local(storage, record, "p", http=http)


def test_make_plan_rejects_handoff_brains(job):
    storage, record = job
    for brain in ("antigravity", "agent"):
        with pytest.raises(ReelError):
            make_plan(storage, record, brain)


def test_brain_status_variants(reel_workspace):
    def tags(models):
        def get(url, timeout):
            if models is None:
                raise URLError("refused")
            return {"models": [{"name": m} for m in models]}
        return get

    with patch("creatoros.reels.brains.shutil.which", return_value=None), \
            patch("creatoros.reels.brains.find_antigravity", return_value=None):
        down = brain_status(reel_workspace, http_get=tags(None))
        missing = brain_status(reel_workspace, http_get=tags(["llama3:8b"]))
        ready = brain_status(reel_workspace, http_get=tags(["qwen3:4b"]))
    assert not down["local"]["available"] and "not running" in down["local"]["detail"]
    assert not missing["local"]["available"] and "ollama pull qwen3:4b" in missing["local"]["detail"]
    assert ready["local"]["available"]
    assert not ready["claude"]["available"] and "not installed" in ready["claude"]["detail"]
    assert not ready["antigravity"]["available"]


def test_handoff_prompt_has_only_job_id_and_paths(job):
    storage, record = job
    launched = []
    with patch("creatoros.reels.brains.find_antigravity", return_value="antigravity-ide.cmd"):
        handoff_antigravity(storage, record, popen=lambda args, **kwargs: launched.append((args, kwargs)))
    args, kwargs = launched[0]
    assert args[:5] == ["antigravity-ide.cmd", "chat", "--mode", "agent", "--reuse-window"]
    assert record["id"] in args[5] and "brief.md" in args[5]
    assert "del" not in " ".join(args) and "punchy" not in " ".join(args)
    assert kwargs["cwd"] == storage.root


def test_handoff_rejects_bad_job_id(job):
    storage, record = job
    with patch("creatoros.reels.brains.find_antigravity", return_value="antigravity-ide.cmd"):
        with pytest.raises(ReelError):
            handoff_antigravity(storage, {**record, "id": "rjob-x & calc"}, popen=lambda *a, **k: None)


def test_handoff_missing_launcher_is_unavailable(job):
    storage, record = job
    with patch("creatoros.reels.brains.find_antigravity", return_value=None):
        with pytest.raises(BrainUnavailable, match="Antigravity"):
            handoff_antigravity(storage, record, popen=lambda *a, **k: None)


def _http_error(code, body):
    return HTTPError("http://127.0.0.1:11434/api/chat", code, "err", {}, io.BytesIO(json.dumps(body).encode()))


def test_plan_local_missing_model_http_404_says_pull(job):
    storage, record = job

    def http(url, payload, timeout):
        raise _http_error(404, {"error": "model 'qwen3:4b' not found"})

    with pytest.raises(BrainUnavailable, match="ollama pull qwen3:4b"):
        plan_local(storage, record, "p", http=http)


def test_plan_local_server_error_is_reported_not_unavailable(job):
    storage, record = job

    def http(url, payload, timeout):
        raise _http_error(500, {"error": "CUDA out of memory"})

    with pytest.raises(ReelError, match="CUDA out of memory") as caught:
        plan_local(storage, record, "p", http=http)
    assert not isinstance(caught.value, BrainUnavailable)
