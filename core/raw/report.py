"""A plain-text view of how each script part was found in a recording (for `python cli.py raw-check`)."""

from core.raw.match import match_script, pick
from core.raw.transcribe import Word


def parts_of(script: dict) -> list[str]:
    """Hook, lines, then the ending: the same order make_reel uses."""
    return [script["hook"], *script.get("lines", []), *([script["cta"]] if script.get("cta") else [])]


def _name(i: int, count: int, has_cta: bool) -> str:
    if i == 0:
        return "Hook"
    return "Ending" if has_cta and i == count - 1 else f"Line {i}"


def report_lines(parts: list[str], words: list[Word], has_cta: bool = False) -> list[str]:
    out = []
    for i, (part, takes) in enumerate(zip(parts, match_script(parts, words))):
        out.append(f"{_name(i, len(parts), has_cta)}: {part}")
        if not takes:
            out.append("  ⚠ not found")
        chosen = pick(takes, None)
        for take in takes:
            said = " ".join(w.text for w in words[take.first:take.last + 1])
            mark = "*" if take == chosen else " "
            out.append(f"{mark} [{take.start:.2f}-{take.end:.2f}] {take.score:.2f}  {said}")
    return out
