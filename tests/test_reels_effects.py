"""The adapter to the locally installed effects library: catalog, validation, plan file and running fx.py."""

from __future__ import annotations

import json

import pytest

from creatoros.errors import ValidationError
from creatoros.reels import ReelError
from creatoros.reels.effects import MAX_EFFECTS, effects_status, run_fx, validate_effects, write_fx_plan
from tests import fake_effects


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    root = tmp_path_factory.mktemp("ws")
    fake_effects.make(root)
    return root


def catalog(root):
    status = effects_status(root)
    assert status["available"], status
    return {item["name"]: item for item in status["items"]}


def test_status_missing_folder(tmp_path):
    status = effects_status(tmp_path)
    assert status == {"available": False, "detail": status["detail"]} and "effects" in status["detail"]


def test_status_missing_venv(tmp_path):
    fake_effects.make(tmp_path, with_venv=False)
    status = effects_status(tmp_path)
    assert not status["available"] and "py -3.12 -m venv" in status["detail"]


def test_catalog_lists_effects_with_descriptions(library):
    items = catalog(library)
    assert set(items) == {"lineup", "orbit", "spotlight", "moody", "liquid-glass-graph", "apple-toggles", "wave-trim"}
    assert items["spotlight"]["description"] == "kill the lights, keep you lit"


def test_catalog_options_union(library):
    items = catalog(library)
    assert {"text", "from", "to", "color", "look", "donut", "kpi", "bars", "x", "y"} <= set(items["liquid-glass-graph"]["options"])
    assert {"text", "color", "push", "look", "x", "y"} <= set(items["spotlight"]["options"])
    assert set(items["moody"]["options"]) == {"grade", "x", "y"}  # values in brackets are not options
    assert set(items["lineup"]["options"]) == {"text", "x", "y"}  # an escaped \\| does not split the row
    assert set(items["wave-trim"]["options"]) == {"x", "y"}
    assert {"pos", "overlap", "zoom", "ticks"} <= set(items["apple-toggles"]["options"])  # named-look keys in brackets


def test_validate_normalises(library):
    effects = validate_effects(catalog(library), [
        {"fx": "spotlight", "start": 1, "end": 2.5, "text": "PAISA", "options": {"color": "#ffcc00"}},
    ], 10.0)
    assert effects == [{"fx": "spotlight", "start": 1.0, "end": 2.5, "text": "PAISA", "options": {"color": "#ffcc00"}}]


def test_validate_rejects_window_outside_reel(library):
    with pytest.raises(ValidationError, match="Effect 1"):
        validate_effects(catalog(library), [{"fx": "spotlight", "start": 9, "end": 12, "options": {}}], 10.0)
    with pytest.raises(ValidationError, match="Effect 2"):
        validate_effects(catalog(library), [{"fx": "moody", "start": 0, "end": 1, "options": {}},
                                            {"fx": "moody", "start": 3, "end": 2, "options": {}}], 10.0)


def test_validate_rejects_unknown_option_images_and_too_many(library):
    cat = catalog(library)
    with pytest.raises(ValidationError, match="speed"):
        validate_effects(cat, [{"fx": "spotlight", "start": 0, "end": 1, "options": {"speed": "2"}}], 10.0)
    with pytest.raises(ValidationError, match="images"):
        validate_effects(cat, [{"fx": "orbit", "start": 0, "end": 1, "options": {"images": "C:/"}}], 10.0)
    with pytest.raises(ValidationError, match="Unknown effect"):
        validate_effects(cat, [{"fx": "nope", "start": 0, "end": 1, "options": {}}], 10.0)
    with pytest.raises(ValidationError, match=str(MAX_EFFECTS)):
        validate_effects(cat, [{"fx": "moody", "start": 0, "end": 1, "options": {}}] * (MAX_EFFECTS + 1), 10.0)


def test_validate_rejects_control_characters_and_long_values(library):
    cat = catalog(library)
    with pytest.raises(ValidationError):
        validate_effects(cat, [{"fx": "spotlight", "start": 0, "end": 1, "text": "a\x00b", "options": {}}], 10.0)
    with pytest.raises(ValidationError):
        validate_effects(cat, [{"fx": "spotlight", "start": 0, "end": 1, "options": {"color": "x" * 201}}], 10.0)


def test_write_plan_non_ascii(tmp_path):
    library_dir = tmp_path / "library"
    text = "kya baat hai 🔥 café नमस्ते"
    path = tmp_path / "effects_plan.json"
    write_fx_plan(path, [
        {"fx": "spotlight", "start": 1.0, "end": 2.0, "text": text, "options": {"color": "#fff"}},
        {"fx": "orbit", "start": 3.0, "end": 4.0, "options": {"count": "6"}},
    ], library_dir)
    raw = path.read_bytes()
    assert raw.isascii()
    plan = json.loads(raw)
    assert plan["effects"][0] == {"fx": "spotlight", "start": 1.0, "end": 2.0, "text": text, "color": "#fff"}
    assert plan["effects"][1]["images"] == str(library_dir) and plan["effects"][1]["count"] == "6"


def test_run_fx_copies_and_stills(library, tmp_path):
    src = tmp_path / "base.mp4"
    src.write_bytes(b"video")
    plan = tmp_path / "plan.json"
    write_fx_plan(plan, [{"fx": "moody", "start": 0.0, "end": 1.0, "options": {}}], tmp_path)
    out = tmp_path / "fx.mp4"
    assert run_fx(library, plan, src, out, width=1080) == [out] and out.read_bytes() == b"video"
    stills = run_fx(library, plan, src, tmp_path / "check.png", width=1080, still=[0.5, 2.25])
    assert [p.name for p in stills] == ["check_0.50.png", "check_2.25.png"] and all(p.is_file() for p in stills)


def test_run_fx_nonzero_raises_reel_error(library, tmp_path):
    src = tmp_path / "base.mp4"
    src.write_bytes(b"video")
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"effects": [{"fx": "boom", "start": 0, "end": 1}]}), encoding="ascii")
    with pytest.raises(ReelError, match="exit"):
        run_fx(library, plan, src, tmp_path / "fx.mp4", width=1080)
