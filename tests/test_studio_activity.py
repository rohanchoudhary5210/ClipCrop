import json

from core.studio.activity import Tracker

SCENE = r"C:\x\studio\2026-12-22-abc\compositions\scene05.html"


def _use(name, inp, tid="t1", parent=None):
    return {"type": "assistant", "parent_tool_use_id": parent,
            "message": {"content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


def test_claude_subagent_write_moves_its_arrow():
    t = Tracker("claude")
    assert t.feed_event(_use("Task", {"description": "motion for scenes", "subagent_type": "general-purpose"}, "a1")) == []
    assert t.feed_event(_use("Edit", {"file_path": SCENE}, "a2", parent="a1")) == [
        {"type": "arrow", "project": "2026-12-22-abc", "agent": "motion", "scene": 5}]


def test_main_agent_write_uses_main():
    t = Tracker("claude")
    out = t.feed_event(_use("Write", {"file_path": SCENE.replace("\\", "/")}))
    assert out[0]["agent"] == "main" and out[0]["scene"] == 5
    assert t.written(SCENE) is not None and t.written(SCENE.replace("05", "06")) is None


def test_reading_a_scene_is_not_a_write():
    t = Tracker("claude")
    assert t.feed_event(_use("Read", {"file_path": SCENE})) == [] and t.written(SCENE) is None


def test_antigravity_write_uses_main():
    t = Tracker("agy")
    e = {"step_update": {"step_type": "tool", "state": "ACTIVE", "tool_name": "write_to_file",
                         "tool_info": {"parameters": {"TargetFile": SCENE}}}}
    assert t.feed_event(e)[0]["agent"] == "main"


def test_activity_line_moves_arrow():
    line = json.dumps({"project": "p", "agent": "sound", "scene": 2, "doing": "beat hit"})
    assert Tracker("claude").feed_activity(line) == [
        {"type": "arrow", "project": "p", "agent": "sound", "scene": 2, "doing": "beat hit"}]


def test_non_scene_file_gives_no_arrow():
    t = Tracker("claude")
    assert t.feed_event(_use("Write", {"file_path": r"C:\x\inbox\a.json"})) == []


def test_bad_activity_line_ignored():
    t = Tracker("claude")
    for bad in ("", "{", "[]", '{"project":"p","agent":"hacker","scene":1}', '{"project":"p","agent":"main","scene":"x"}',
                '{"agent":"main","scene":1}', '{"project":"p","agent":["main"],"scene":1}'):
        assert t.feed_activity(bad) == []


def test_shell_command_explains_changes_while_it_ran():
    import time
    t, now = Tracker("claude"), time.time()
    assert not t.explains(SCENE, now)
    t.feed_event(_use("Bash", {"command": "cat > scene05.html"}, "b1"))
    assert t.explains(SCENE, time.time()) and t.explains(SCENE, now + 60)  # still running
    t.feed_event({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "b1"}]}})
    assert t.explains(SCENE, time.time()) and not t.explains(SCENE, time.time() + 10)


def test_antigravity_helpers_are_invisible_so_nothing_counts_as_a_hand_edit():
    t = Tracker("agy")
    t.feed_event({"step_update": {"step_type": "subagent", "state": "ACTIVE", "tool_name": "invoke_subagent"}})
    assert t.explains(SCENE, 10 ** 10)


def test_antigravity_names_the_file_path():
    """What agy really sends (seen in a real run): write_file with Path."""
    t = Tracker("agy")
    e = {"step_update": {"step_type": "tool", "state": "ACTIVE", "step_index": 4, "tool_name": "write_file",
                         "tool_info": {"name": "write_file", "parameters": {"Path": SCENE}}}}
    assert t.feed_event(e) == [{"type": "arrow", "project": "2026-12-22-abc", "agent": "main", "scene": 5}]
    assert t.written(SCENE) is not None


def test_commands_that_only_look_do_not_hide_a_hand_edit():
    import time
    looks = [r".venv\Scripts\python cli.py studio-look studio\2026-12-22-abc", "cat a.html | head -40; ls studio",
             "cd studio/x && grep -n foo scene05.html", "sed -n 1,40p scene05.html", "Get-Content a.html | Select-Object -First 5",
             "$env:HYPERFRAMES_NO_TELEMETRY='1'; ..\\..\\hyperframes.cmd check",
             "P=studio/x; .venv/Scripts/python cli.py sounds 2>/dev/null"]
    writes = ["sed -i 's/a/b/' scene05.html", "cat > scene05.html <<'E'\nhi\nE", "ls; python build.py", "echo hi >> scene05.html",
              "cat a | tee scene05.html", "cp a b", ".venv/Scripts/python cli.py studio-prepare x.json", "ls $(python build.py)",
              "ls `python build.py`", "ls\npython build.py"]
    for cmds, hidden in ((looks, False), (writes, True)):
        for c in cmds:
            t = Tracker("claude")
            t.feed_event(_use("Bash", {"command": c}, "b1"))
            assert t.explains(SCENE, time.time()) is hidden, c
