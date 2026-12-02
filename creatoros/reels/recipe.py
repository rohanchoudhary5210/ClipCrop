"""Reel type recipes: defaults, validated merging and frame layout."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any, NamedTuple

from creatoros.errors import ValidationError
from creatoros.schemas import ensure_jsonschema_available

_SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "reel_type.schema.json"

DEFAULT_RECIPE: dict[str, Any] = {
    "width": 1080,
    "height": 1920,
    "fps": 30,
    "target_seconds": {"min": 15, "max": 60},
    "hook_seconds": 3.0,
    "avg_shot_seconds": 2.5,
    "layout": {"kind": "full"},
    "captions": {
        "enabled": True, "font": "Arial", "size": 64, "color": "#FFFFFF", "outline_color": "#000000",
        "outline": 4, "position": "auto", "max_words": 3, "highlight_color": "#FFD400", "uppercase": False,
    },
    "zoom": {"punch_in": 1.15, "every_n_segments": 2},
    "music": {"volume": 0.18, "duck_under_speech": True},
}


class Rect(NamedTuple):
    x: int
    y: int
    w: int
    h: int


def _merge(base: Any, overrides: Any) -> Any:
    if isinstance(base, dict) and isinstance(overrides, dict):
        merged = deepcopy(base)
        for key, value in overrides.items():
            merged[key] = _merge(base.get(key), value) if key in base else deepcopy(value)
        return merged
    return deepcopy(overrides)


def validate_recipe(recipe: dict[str, Any]) -> None:
    ensure_jsonschema_available()
    from jsonschema import Draft202012Validator

    schema = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator({**schema["$defs"]["recipe"], "$defs": schema["$defs"]})
    errors = []
    for err in validator.iter_errors(recipe):
        path = ".".join(str(p) for p in err.path) or "recipe"
        detail = "; ".join(sorted({sub.message for sub in err.context})) if err.context else err.message
        errors.append(f"{path}: {detail}")
    if recipe.get("target_seconds", {}).get("min", 0) > recipe.get("target_seconds", {}).get("max", 0):
        errors.append("target_seconds: min must not exceed max")
    if errors:
        raise ValidationError("Invalid reel recipe:\n" + "\n".join(f"  - {e}" for e in errors))


def merge_recipe(base: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Deep-merge overrides into a recipe and validate the result. A new layout replaces the old one."""
    merged = _merge(base, {k: v for k, v in overrides.items() if k != "layout"})
    if "layout" in overrides:
        merged["layout"] = deepcopy(overrides["layout"])
    validate_recipe(merged)
    return merged


def regions(recipe: dict[str, Any]) -> dict[str, Rect]:
    width, height, layout = recipe["width"], recipe["height"], recipe["layout"]
    if layout["kind"] == "full":
        return {"footage": Rect(0, 0, width, height)}
    generated_h = int(round(height * layout["generated_ratio"] / 2)) * 2
    footage_h = height - generated_h
    if layout["generated_region"] == "top":
        return {"generated": Rect(0, 0, width, generated_h), "footage": Rect(0, generated_h, width, footage_h)}
    return {"footage": Rect(0, 0, width, footage_h), "generated": Rect(0, footage_h, width, generated_h)}
