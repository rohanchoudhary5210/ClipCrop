"""Reference reel analysis and reel type creation."""

from __future__ import annotations

import pytest

from creatoros.errors import ValidationError
from creatoros.reels.analyze import analyze_reference, create_reel_type, update_reel_type
from creatoros.reels.recipe import DEFAULT_RECIPE, regions
from creatoros.reels.tools import find_tool
from creatoros.reels.transcribe import Word
from tests.reels_media import make_clip

pytestmark = pytest.mark.skipif(find_tool("ffmpeg") is None, reason="FFmpeg not installed")


def _fake_transcriber(path, **kwargs):
    return "en", [Word(f"w{i}", i * 0.25, i * 0.25 + 0.2) for i in range(16)]  # 4 words per second for 4 s


def _reference(storage, seconds=6, cuts=(2, 4)):
    return make_clip(
        storage.root / "assets/reels/brand-fixture/style/ref.mp4", seconds=seconds,
        size=(1080, 1920), tone_segments=[(0, 4)], cuts_at=list(cuts),
    )


def test_analyze_measures_cuts_and_hook(reel_workspace):
    result = analyze_reference(reel_workspace, "brand-fixture", _reference(reel_workspace), transcriber=_fake_transcriber)
    measured = result["measured"]
    assert measured["cut_times"] == [pytest.approx(2.0, abs=0.1), pytest.approx(4.0, abs=0.1)]
    assert measured["avg_shot_seconds"] == pytest.approx(2.0, abs=0.1)
    assert measured["hook_seconds"] == pytest.approx(2.0, abs=0.1)
    assert measured["words_per_second"] == pytest.approx(16 / 6, abs=0.05)
    recipe = result["suggested_recipe"]
    assert recipe["avg_shot_seconds"] == pytest.approx(2.0, abs=0.1)
    assert recipe["target_seconds"] == {"min": pytest.approx(4.5, abs=0.1), "max": pytest.approx(7.5, abs=0.1)}


def test_analyze_fast_speech_uses_two_word_captions(reel_workspace):
    def fast(path, **kwargs):
        return "en", [Word("w", i * 0.2, i * 0.2 + 0.15) for i in range(30)]

    result = analyze_reference(reel_workspace, "brand-fixture", _reference(reel_workspace), transcriber=fast)
    assert result["suggested_recipe"]["captions"]["max_words"] == 2


def test_analyze_no_cuts_hook_capped(reel_workspace):
    ref = _reference(reel_workspace, seconds=10, cuts=())
    result = analyze_reference(reel_workspace, "brand-fixture", ref, transcriber=_fake_transcriber)
    assert result["measured"]["hook_seconds"] <= 6.0


def test_analyze_outside_workspace_rejected(reel_workspace, tmp_path):
    outside = make_clip(tmp_path / "elsewhere.mp4", seconds=1)
    with pytest.raises(ValidationError, match="style"):
        analyze_reference(reel_workspace, "brand-fixture", outside, transcriber=_fake_transcriber)


def test_frames_written_under_brand_style(reel_workspace):
    result = analyze_reference(reel_workspace, "brand-fixture", _reference(reel_workspace), transcriber=_fake_transcriber)
    assert len(result["frames"]) == 3
    assert all(frame.startswith("assets/reels/brand-fixture/style/ref_frames/") for frame in result["frames"])
    assert all((reel_workspace.root / frame).is_file() for frame in result["frames"])


def test_create_and_update_reel_type(reel_workspace):
    created = create_reel_type(reel_workspace, "brand-fixture", name="Split tip", recipe=DEFAULT_RECIPE)
    updated = update_reel_type(
        reel_workspace, created["id"],
        recipe_overrides={"layout": {"kind": "split", "generated_region": "top", "generated_ratio": 0.5}},
    )
    assert set(regions(updated["recipe"])) == {"generated", "footage"}
    assert updated["revision"] == 2


def test_update_reel_type_invalid_override_rejected(reel_workspace):
    created = create_reel_type(reel_workspace, "brand-fixture", name="Tip", recipe=DEFAULT_RECIPE)
    with pytest.raises(ValidationError):
        update_reel_type(reel_workspace, created["id"], recipe_overrides={"fps": 1000})
    assert reel_workspace.read("reel_type", created["id"])["revision"] == 1
