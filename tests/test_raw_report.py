from core.raw.report import parts_of, report_lines
from core.raw.transcribe import Word


def test_report_marks_default_take_and_missing_parts():
    words = [Word(t, i * 0.5, i * 0.5 + 0.4) for i, t in enumerate(["hello", "world", "uh", "hello", "world"])]
    out = "\n".join(report_lines(["Hello world", "Not said at all"], words))
    assert "Hook: Hello world" in out and "Line 1: Not said at all" in out
    assert "  [0.00-0.90] 1.00  hello world" in out
    assert "* [1.50-2.40] 1.00  hello world" in out
    assert "⚠ not found" in out


def test_parts_of_script_and_text():
    assert parts_of({"hook": "H", "lines": ["a", "b"], "cta": "C"}) == ["H", "a", "b", "C"]
    assert parts_of({"hook": "H", "lines": ["a"], "cta": ""}) == ["H", "a"]
