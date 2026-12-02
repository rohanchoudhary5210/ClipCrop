"""Caption timing on the output timeline and ASS styling."""

from __future__ import annotations

import pytest

from creatoros.reels.captions import CaptionLine, build_ass, captions_from_plan
from creatoros.reels.recipe import DEFAULT_RECIPE, merge_recipe
from creatoros.reels.transcribe import Word

A, B = "assets/reels/b/raw/a.mp4", "assets/reels/b/raw/b.mp4"


def _transcripts():
    return {
        A: {"words": [Word("skip", 0.5, 0.9), Word("one", 2.1, 2.4), Word("two", 3.0, 3.3), Word("late", 4.5, 4.8)]},
        B: {"words": [Word("three", 1.5, 1.8)]},
    }


def _plan(captions=None):
    return {"segments": [{"clip": A, "in": 2.0, "out": 4.0}, {"clip": B, "in": 1.0, "out": 2.0}], "captions": captions}


def test_retime_onto_output_timeline():
    lines = captions_from_plan(_plan(), _transcripts(), max_words=1)
    assert [(l.text, l.start, l.end) for l in lines] == [
        ("one", pytest.approx(0.1), pytest.approx(0.4)),
        ("two", pytest.approx(1.0), pytest.approx(1.3)),
        ("three", pytest.approx(2.5), pytest.approx(2.8)),
    ]


def test_group_max_words_and_gap_break():
    transcripts = {A: {"words": [Word("a", 0.0, 0.2), Word("b", 0.25, 0.4), Word("c", 0.45, 0.6), Word("d", 1.5, 1.7)]}}
    plan = {"segments": [{"clip": A, "in": 0.0, "out": 2.0}], "captions": None}
    assert [l.text for l in captions_from_plan(plan, transcripts, max_words=2)] == ["a b", "c", "d"]


def test_explicit_captions_override():
    lines = captions_from_plan(_plan([{"text": "Hello", "start": 0.0, "end": 1.0}]), _transcripts(), max_words=3)
    assert lines == [CaptionLine("Hello", 0.0, 1.0, [])]


def test_build_ass_colors_and_resolution():
    ass = build_ass([CaptionLine("hi", 0.0, 1.0, [])], DEFAULT_RECIPE)
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass
    assert "&H00FFFFFF" in ass and "&H00000000" in ass
    assert "Dialogue: 0,0:00:00.00,0:00:01.00,Default" in ass


def test_auto_position_split_sits_on_seam():
    recipe = merge_recipe(DEFAULT_RECIPE, {"layout": {"kind": "split", "generated_region": "top", "generated_ratio": 0.5}})
    assert r"\pos(540,960)" in build_ass([CaptionLine("hi", 0.0, 1.0, [])], recipe)


def test_auto_position_full_at_seventy_percent():
    assert r"\pos(540,1344)" in build_ass([CaptionLine("hi", 0.0, 1.0, [])], DEFAULT_RECIPE)


def test_highlight_one_event_per_word():
    words = [Word("kya", 0.0, 0.3), Word("haal", 0.3, 0.7)]
    ass = build_ass([CaptionLine("kya haal", 0.0, 0.7, words)], DEFAULT_RECIPE)
    events = [line for line in ass.splitlines() if line.startswith("Dialogue")]
    assert len(events) == 2
    mark = r"{\c&H00D4FF&\fscx112\fscy112}"
    assert mark + r"kya{\r}" in events[0] and mark + r"haal{\r}" in events[1]


def test_uppercase_and_brace_escaping():
    recipe = merge_recipe(DEFAULT_RECIPE, {"captions": {"uppercase": True, "highlight_color": None}})
    ass = build_ass([CaptionLine("a {b}", 0.0, 1.0, [])], recipe)
    assert "A (B)" in ass and "{b}" not in ass


def test_disabled_captions_have_no_events():
    recipe = merge_recipe(DEFAULT_RECIPE, {"captions": {"enabled": False}})
    assert "Dialogue" not in build_ass([CaptionLine("hi", 0.0, 1.0, [])], recipe)


def test_highlighted_word_pops():
    words = [Word("kya", 0.0, 0.3), Word("haal", 0.3, 0.7)]
    events = [l for l in build_ass([CaptionLine("kya haal", 0.0, 0.7, words)], DEFAULT_RECIPE).splitlines() if l.startswith("Dialogue")]
    assert r"\fscx112\fscy112" in events[0] and r"\t(0,80,\fscx104\fscy104)" in events[0]
    assert r"\t(" not in events[1]  # only the line's first word pops the line in


def test_build_srt():
    from creatoros.reels.captions import build_srt

    srt = build_srt([CaptionLine("kya haal", 0.0, 0.7, []), CaptionLine("bhai {x}", 61.25, 62.0, [])])
    assert srt == "1\n00:00:00,000 --> 00:00:00,700\nkya haal\n\n2\n00:01:01,250 --> 00:01:02,000\nbhai {x}\n"
