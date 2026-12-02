"""Caption lines on the output timeline, written as an ASS subtitle track for FFmpeg to burn in."""

from __future__ import annotations

from typing import Any, NamedTuple

from creatoros.reels.recipe import regions
from creatoros.reels.transcribe import Word

GAP_BREAK_SECONDS = 0.4


class CaptionLine(NamedTuple):
    text: str
    start: float
    end: float
    words: list[Word]


def retimed_words(plan: dict[str, Any], transcripts: dict[str, Any]) -> list[Word]:
    words, offset = [], 0.0
    for segment in plan["segments"]:
        start, end = segment["in"], segment["out"]
        for word in transcripts.get(segment["clip"], {}).get("words", []):
            if start <= (word.start + word.end) / 2 <= end:
                words.append(Word(
                    word.text, round(offset + max(word.start, start) - start, 3), round(offset + min(word.end, end) - start, 3),
                ))
        offset += end - start
    return words


def captions_from_plan(plan: dict[str, Any], transcripts: dict[str, Any], *, max_words: int) -> list[CaptionLine]:
    if plan.get("captions"):
        return [CaptionLine(c["text"], c["start"], c["end"], []) for c in plan["captions"]]
    lines: list[CaptionLine] = []
    group: list[Word] = []
    for word in retimed_words(plan, transcripts):
        if group and (len(group) >= max_words or word.start - group[-1].end >= GAP_BREAK_SECONDS):
            lines.append(CaptionLine(" ".join(w.text for w in group), group[0].start, group[-1].end, group))
            group = []
        group.append(word)
    if group:
        lines.append(CaptionLine(" ".join(w.text for w in group), group[0].start, group[-1].end, group))
    return lines


def _bgr(color: str) -> str:
    return f"{color[5:7]}{color[3:5]}{color[1:3]}".upper()


def _time(seconds: float) -> str:
    centis = int(round(max(0.0, seconds) * 100))
    return f"{centis // 360000}:{centis // 6000 % 60:02d}:{centis // 100 % 60:02d}.{centis % 100:02d}"


def _text(text: str, uppercase: bool) -> str:
    text = text.replace("{", "(").replace("}", ")").replace("\\", "/").replace("\n", " ")
    return text.upper() if uppercase else text


def _anchor_y(recipe: dict[str, Any]) -> int:
    position, height = recipe["captions"]["position"], recipe["height"]
    if position == "auto":
        parts = regions(recipe)
        if "generated" in parts:
            return parts["footage"].y if parts["footage"].y else parts["footage"].h
        return int(height * 0.70)
    return int(height * {"top": 0.15, "center": 0.5, "bottom": 0.82}[position])


def build_ass(lines: list[CaptionLine], recipe: dict[str, Any]) -> str:
    style = recipe["captions"]
    header = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {recipe['width']}", f"PlayResY: {recipe['height']}",
        "ScaledBorderAndShadow: yes", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: Default,{style['font']},{style['size']},&H00{_bgr(style['color'])},&H00{_bgr(style['color'])},"
        f"&H00{_bgr(style['outline_color'])},&H00000000,-1,0,0,0,100,100,0,0,1,{style['outline']},0,5,40,40,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    if not style["enabled"]:
        return "\n".join(header) + "\n"
    pos = rf"{{\an5\pos({recipe['width'] // 2},{_anchor_y(recipe)})}}"
    events = []
    for line in lines:
        if style["highlight_color"] and line.words:
            mark = rf"{{\c&H{_bgr(style['highlight_color'])}&\fscx112\fscy112}}"
            for index, word in enumerate(line.words):
                end = line.words[index + 1].start if index + 1 < len(line.words) else line.end
                text = " ".join(
                    f"{mark}{_text(w.text, style['uppercase'])}{{\\r}}" if i == index else _text(w.text, style["uppercase"])
                    for i, w in enumerate(line.words)
                )
                pop = r"{\t(0,80,\fscx104\fscy104)}" if index == 0 else ""  # the line pops in on its first word
                events.append(f"Dialogue: 0,{_time(word.start)},{_time(end)},Default,,0,0,0,,{pos}{pop}{text}")
        else:
            events.append(f"Dialogue: 0,{_time(line.start)},{_time(line.end)},Default,,0,0,0,,{pos}{_text(line.text, style['uppercase'])}")
    return "\n".join(header + events) + "\n"



def _srt_time(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def build_srt(lines: list[CaptionLine]) -> str:
    """Plain subtitles to upload with the reel (YouTube, Facebook), one caption line per cue."""
    return "\n".join(
        f"{n}\n{_srt_time(line.start)} --> {_srt_time(line.end)}\n{line.text}\n" for n, line in enumerate(lines, 1)
    )
