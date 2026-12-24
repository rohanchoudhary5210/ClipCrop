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
    assert seen["cwd"] == paths.HOME and seen["cmd"][0] == "claude.exe"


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


def test_resume_goes_on_with_that_conversation(monkeypatch):
    # never --continue: that is the newest chat in this folder, which can be Rohan's own open Claude session
    seen = _fake_run(monkeypatch, [])
    ai_agent.run("claude", "keep my edits", False, lambda m: None, resume="abc-1")
    assert seen["cmd"][seen["cmd"].index("--resume") + 1] == "abc-1" and "--continue" not in seen["cmd"]
    assert seen["cmd"][seen["cmd"].index("-p") + 1] == "keep my edits"
    ai_agent.run("agy", "keep my edits", False, lambda m: None, resume="abc-2")
    assert seen["cmd"][seen["cmd"].index("--conversation") + 1] == "abc-2" and "-c" not in seen["cmd"]


def test_conversation_id_from_events():
    assert ai_agent.conversation_id({"type": "system", "session_id": "s1"}) == "s1"
    assert ai_agent.conversation_id({"event": "init", "conversation_id": "c1"}) == "c1"
    assert ai_agent.conversation_id({"event": "step_update", "step_update": {}}) is None


def test_edit_prompt_changes_one_project_only():
    p = ai_agent.prompt("Rohan says about studio\\x: bigger", False, studio="edit")
    assert "section 'Studio'" in p and "bigger" in p and "Don't write a new script" in p and "studio-prepare on that file" not in p


def test_antigravity_log_shows_the_file():
    line = json.dumps({"step_update": {"step_type": "tool", "state": "ACTIVE", "tool_name": "read_file",
                                       "tool_info": {"parameters": {"Path": "docs/x.md"}}}})
    assert ai_agent.Reader("agy").feed(line) == ["▸ read_file: docs/x.md"]


def test_steps_start_and_end():
    tool = lambda state: {"step_update": {"step_type": "tool", "step_index": 4, "state": state}}
    assert [ai_agent.steps(tool(s)) for s in ("ACTIVE", "DONE", "ERROR", "QUEUED")] == [[(4, "on")], [(4, "ok")], [(4, "failed")], []]
    assert ai_agent.steps({"type": "assistant", "message": {"content": [{"type": "text"}, {"type": "tool_use", "id": "a"}]}}) == [("a", "on")]
    assert ai_agent.steps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "a", "is_error": True},
                                                                   {"type": "tool_result", "tool_use_id": "b"}]}}) == [("a", "failed"), ("b", "ok")]
    assert ai_agent.steps({"type": "user", "message": {"content": "hi"}}) == ai_agent.steps({"type": "result", "message": "x"}) == []


def test_fast_uses_less_effort_and_one_round(monkeypatch):
    seen = _fake_run(monkeypatch, [])
    for agent in ("claude", "agy"):
        ai_agent.run(agent, "x", False, lambda m: None, studio=True, fast=True)
        assert seen["cmd"][seen["cmd"].index("--effort") + 1] == "low"
        assert "FAST" in seen["cmd"][seen["cmd"].index("-p") + 1]
        ai_agent.run(agent, "x", False, lambda m: None, studio=True)
        assert "--effort" not in seen["cmd"] and "FAST" not in seen["cmd"][seen["cmd"].index("-p") + 1]
    ai_agent.run("claude", "bigger", False, lambda m: None, resume="c1", fast=True)  # a later sentence stays as typed
    assert seen["cmd"][seen["cmd"].index("-p") + 1] == "bigger" and "--effort" in seen["cmd"]


def test_the_chosen_model_and_effort_reach_both_tools():
    for agent in ("claude", "agy"):
        cmd = ai_agent.command(agent, "x.exe", "hi", resume="c1", model="opus", effort="high")
        assert cmd[cmd.index("--model") + 1] == "opus" and cmd[cmd.index("--effort") + 1] == "high"
        assert "--model" not in ai_agent.command(agent, "x.exe", "hi")  # the tool's own setting counts
        fast = ai_agent.command(agent, "x.exe", "hi", fast=True, effort="high")
        assert fast.count("--effort") == 1 and "high" in fast  # a picked effort beats what Fast would use


def test_antigravitys_list_becomes_models_with_their_efforts(antigravity):
    models = ai_agent.models("agy")
    assert [(m["id"], m["name"]) for m in models] == [("", "Default model"), ("gemini-helium", "Gemini Helium"),
                                                      ("gemini-4-hydrogen", "Gemini Hydrogen"), ("tab-nine", "Tab Nine (Thinking)")]
    assert models[1]["efforts"] == ["", "low", "high"] and models[2]["efforts"] == ["", "low", "high", "xhigh"]
    assert models[3]["efforts"] == [""] and models[0]["efforts"] == ["", "low", "high"]  # the default can be any of them


def test_antigravity_is_asked_again_only_when_it_gave_no_answer(antigravity):
    full, antigravity[:] = list(antigravity), ["Error: not signed in"]
    assert [m["id"] for m in ai_agent.models("agy")] == [""]
    antigravity[:] = full
    assert len(ai_agent.models("agy")) == 4
    antigravity[:] = []
    assert len(ai_agent.models("agy")) == 4


def test_only_what_an_ai_really_has_is_allowed():
    assert ai_agent.allowed("claude", "", "") and ai_agent.allowed("claude", "opus", "max") and ai_agent.allowed("agy", "gemini-helium", "high")
    assert not ai_agent.allowed("agy", "gemini-helium", "max") and not ai_agent.allowed("agy", "opus", "")
    assert not ai_agent.allowed("claude", "--dangerously-skip-permissions", "") and not ai_agent.allowed("other", "", "")


def test_the_last_choice_counts_while_that_ai_is_installed(monkeypatch):
    monkeypatch.setattr(ai_agent, "find", lambda a: a)
    assert ai_agent.chosen({}) == ("claude", "", "")
    cfg = {"ai": {"agent": "agy", "model": "gemini-helium", "effort": "low"}}
    assert ai_agent.chosen(cfg) == ("agy", "gemini-helium", "low")
    monkeypatch.setattr(ai_agent, "find", lambda a: a == "claude")
    assert ai_agent.chosen(cfg) == ("claude", "", "")


def test_claude_inside_clipcrop_leaves_the_mcp_server_alone():
    cmd = ai_agent.command("claude", "claude.exe", "x")
    assert "mcp__clipcrop" in cmd[cmd.index("--disallowedTools"):]


def test_footage_and_style_prompts_name_the_guide_and_the_folder():
    for studio, command in (("footage", "footage-make"), ("style", "style-keep")):
        p = ai_agent.prompt("data\\edits\\x", False, studio)
        assert "FOOTAGE.md" in p and "data\\edits\\x" in p and command in p and "don't upload" in p and "inbox" not in p
