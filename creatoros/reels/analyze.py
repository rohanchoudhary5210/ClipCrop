"""Study a reference reel and keep its style as a reusable reel type."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from creatoros.errors import ValidationError
from creatoros.reels.media import detect_cuts, detect_silences, extract_frames, probe, reel_folders
from creatoros.reels.recipe import DEFAULT_RECIPE, merge_recipe, validate_recipe
from creatoros.reels.transcribe import transcribe
from creatoros.storage import StorageEngine

MAX_HOOK_SECONDS = 6.0


def workspace_relative(storage: StorageEngine, path: Path, *, hint: str) -> str:
    """Return a workspace-relative POSIX path, or explain where the file must go."""
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(storage.root).as_posix()
    except ValueError:
        raise ValidationError(f"'{Path(path).name}' is outside the ClipCrop workspace. Copy it into {hint} first.") from None


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def analyze_reference(
    storage: StorageEngine, brand_id: str, video_path: Path, *, transcriber: Callable = transcribe,
) -> dict[str, Any]:
    folders = reel_folders(storage, brand_id)
    workspace_relative(storage, video_path, hint=f"assets/reels/{brand_id}/style/")
    video_path = Path(video_path).resolve()
    info = probe(video_path)
    cuts = detect_cuts(video_path)
    silences = detect_silences(video_path)
    _, words = transcriber(video_path, info=info)

    first_pause = next((start for start, _ in silences if start >= 1.0), None)
    hook = cuts[0] if cuts else (first_pause if first_pause is not None else info.duration)
    silent = sum(end - start for start, end in silences)
    measured = {
        "duration": round(info.duration, 3), "width": info.width, "height": info.height,
        "cut_times": [round(c, 3) for c in cuts],
        "avg_shot_seconds": round(info.duration / (len(cuts) + 1), 3),
        "hook_seconds": round(min(hook, MAX_HOOK_SECONDS), 3),
        "words_per_second": round(len(words) / info.duration, 3),
        "speech_ratio": round(_clamp(1 - silent / info.duration, 0.0, 1.0), 3),
    }
    suggested = merge_recipe(DEFAULT_RECIPE, {
        "avg_shot_seconds": _clamp(measured["avg_shot_seconds"], 0.2, 60),
        "hook_seconds": _clamp(measured["hook_seconds"], 0.5, 15),
        "target_seconds": {
            "min": round(max(1.0, info.duration * 0.75), 2), "max": round(max(1.0, info.duration * 1.25), 2),
        },
        "captions": {"max_words": 2 if measured["words_per_second"] > 3 else 3},
    })
    frames = extract_frames(video_path, [0.0, *cuts], folders["style"] / f"{video_path.stem}_frames")
    return {
        "measured": measured, "suggested_recipe": suggested,
        "frames": [frame.relative_to(storage.root).as_posix() for frame in frames],
    }


def create_reel_type(
    storage: StorageEngine, brand_id: str, *, name: str, recipe: dict[str, Any],
    reference_paths: list[str] | None = None, measured: dict[str, Any] | None = None, description: str = "",
) -> dict[str, Any]:
    validate_recipe(recipe)
    record: dict[str, Any] = {
        "brand_id": brand_id, "name": name.strip(), "recipe": recipe, "description": description,
        "reference_paths": reference_paths or [],
    }
    if measured is not None:
        record["measured"] = measured
    return storage.create("reel_type", record)


def update_reel_type(
    storage: StorageEngine, reel_type_id: str, *, recipe_overrides: dict[str, Any], expected_revision: int | None = None,
) -> dict[str, Any]:
    current = storage.read("reel_type", reel_type_id)
    recipe = merge_recipe(current["recipe"], recipe_overrides)
    return storage.update("reel_type", reel_type_id, {"recipe": recipe}, expected_revision=expected_revision)
