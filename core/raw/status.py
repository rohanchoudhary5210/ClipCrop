"""What a storyboard frame says about its part's takes."""
from core.raw.match import Take


def frame_status(takes: list[Take], choice: int | None) -> str:
    if not takes:
        return "⚠ not found"
    if len(takes) == 1:
        return "take found"
    n = choice if choice is not None and 0 <= choice < len(takes) else len(takes) - 1  # as pick() does
    return f"take {n + 1} of {len(takes)}"
