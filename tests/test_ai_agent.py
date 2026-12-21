import json
import os

from core import ai_agent, paths


def test_finds_agents_on_path_or_their_install_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(ai_agent.shutil, "which", lambda n: "C:/bin/claude.exe" if n == "claude" else None)
    monkeypatch.setattr(ai_agent, "KNOWN", {"agy": [str(tmp_path / "agy.exe")], "claude": []})
    assert ai_agent.find("claude") == "C:/bin/claude.exe"
    assert ai_agent.find("agy") is None
    (tmp_path / "agy.exe").write_text("")
    assert ai_agent.find("agy") == str(tmp_path / "agy.exe")


def test_prompt_points_at_agents_md_and_forbids_uploads():
    p = ai_agent.prompt("3 reels about MCP", coded=False)
    assert "AGENTS.md" in p and "3 reels about MCP" in p and "upload" in p
    assert "Coded animations" not in p
    assert "Coded animations" in ai_agent.prompt("x", coded=True)


def test_commands_run_unattended_in_auto_mode():
    c = ai_agent.command("claude", "claude.exe", "hi")
    assert c[:3] == ["claude.exe", "-p", "hi"]
    assert c[c.index("--permission-mode") + 1] == "auto" and "stream-json" in c
    assert any("secrets.yaml" in a for a in c)
    a = ai_agent.command("agy", "agy.exe", "hi")
    assert a[:3] == ["agy.exe", "-p", "hi"] and a[a.index("--mode") + 1] == "auto" and "stream-json" in a


def test_reads_claude_progress():
    r = ai_agent.Reader("claude")
    ev = lambda d: r.feed(json.dumps(d))
    assert ev({"type": "system", "subtype": "init"}) == []
    assert ev({"type": "assistant", "message": {"content": [
        {"type": "text", "text": "Writing scripts."},
        {"type": "tool_use", "name": "Bash", "input": {"command": ".venv\\Scripts\\python cli.py make"}}]}}) == [
        "Writing scripts.", "▸ Bash: .venv\\Scripts\\python cli.py make"]
    # the final answer already came as the last assistant text, so a successful result adds nothing
    assert ev({"type": "result", "subtype": "success", "result": "Made 3 reels."}) == []
    assert r.ok is True


def test_reads_antigravity_progress():
    r = ai_agent.Reader("agy")
    step = lambda **s: r.feed(json.dumps({"event": "step_update", "step_update": s}))
    assert step(step_index=2, state="ACTIVE", step_type="tool", tool_name="run_command",
                tool_info={"name": "run_command", "parameters": {"CommandLine": "python cli.py make"}}) == [
        "▸ run_command: python cli.py make"]
    assert step(step_index=2, state="DONE", step_type="tool", tool_name="run_command") == []
    assert step(step_index=3, state="ACTIVE", step_type="agent_response", text_delta="Made ") == []
    assert step(step_index=3, state="DONE", step_type="agent_response", text_delta="2 reels.") == ["Made 2 reels."]
    assert r.feed(json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": "Made 2 reels."}})) == []
    assert r.ok is True


def test_reader_passes_plain_lines_through_and_marks_failure():
    r = ai_agent.Reader("claude")
    assert r.feed("Error: not logged in") == ["Error: not logged in"]
    assert r.feed(json.dumps({"type": "result", "subtype": "error_max_turns", "result": ""})) == ["error_max_turns"]
    assert r.ok is False


def test_run_streams_lines_from_clipcrop_folder(monkeypatch):
    seen = {}

    class FakeProc:
        stdout = iter([json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "hi"}]}}) + "\n",
                       json.dumps({"type": "result", "subtype": "success", "result": "done"}) + "\n"])

        def wait(self):
            return 0

    def fake_popen(cmd, **kw):
        seen.update(kw, cmd=cmd)
        return FakeProc()

    monkeypatch.setattr(ai_agent, "find", lambda a: "claude.exe")
    monkeypatch.setattr(ai_agent.subprocess, "Popen", fake_popen)
    out = []
    ok = ai_agent.run("claude", "make 1 reel", False, out.append)
    assert ok and out == ["hi"]
    assert seen["cwd"] == paths.BASE and seen["cmd"][0] == "claude.exe"


def test_run_without_the_agent_says_how_to_get_it(monkeypatch):
    monkeypatch.setattr(ai_agent, "find", lambda a: None)
    out = []
    assert ai_agent.run("agy", "x", False, out.append) is False
    assert "antigravity.google" in out[0]


def test_studio_prompt_mentions_studio_prepare_and_no_render():
    p = ai_agent.prompt("2 reels on MCP", False, studio=True)
    assert "studio-prepare" in p and "Studio" in p and "don't render" in p.lower()
    assert "make the reels" not in p


def _fake_run(monkeypatch, lines):
    seen = {}

    class FakeProc:
        stdout = iter(lines)

        def wait(self):
            return 0

    def fake_popen(cmd, **kw):
        seen["cmd"] = cmd
        return FakeProc()

    monkeypatch.setattr(ai_agent, "find", lambda a: a + ".exe")
    monkeypatch.setattr(ai_agent.subprocess, "Popen", fake_popen)
    return seen


def test_on_event_receives_parsed_events(monkeypatch):
    ev = {"type": "assistant", "message": {"content": [{"type": "text", "text": "hi"}]}}
    _fake_run(monkeypatch, [json.dumps(ev) + "\n", "plain\n"])
    got = []
    ai_agent.run("claude", "x", False, lambda m: None, on_event=got.append)
    assert got == [ev]


def test_resume_adds_continue_flag(monkeypatch):
    seen = _fake_run(monkeypatch, [])
    ai_agent.run("claude", "keep my edits", False, lambda m: None, resume=True)
    assert "--continue" in seen["cmd"] and seen["cmd"][seen["cmd"].index("-p") + 1] == "keep my edits"
    ai_agent.run("agy", "keep my edits", False, lambda m: None, resume=True)
    assert "-c" in seen["cmd"]
