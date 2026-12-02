"""Reel types, reel jobs and recipe layout math."""

from __future__ import annotations

import pytest

from creatoros.errors import ValidationError
from creatoros.reels.recipe import DEFAULT_RECIPE, Rect, merge_recipe, regions


def _reel_type(storage, brand="brand-fixture", rid="rtype-a"):
    return storage.create("reel_type", {"id": rid, "brand_id": brand, "name": "Talking tip", "recipe": DEFAULT_RECIPE})


def _content(storage, brand="brand-fixture"):
    from creatoros.lifecycle import create_content

    return create_content(
        storage, brand_id=brand, account_id=f"acc-{brand}", platform="instagram", project_id=f"proj-{brand}",
        title="Tip", content_format="short_video_script", body="Line one. Line two.",
    )


def test_reel_type_round_trip(reel_workspace):
    created = _reel_type(reel_workspace)
    assert reel_workspace.read("reel_type", created["id"])["recipe"] == DEFAULT_RECIPE


def test_reel_type_other_brand_job_rejected(reel_workspace):
    _reel_type(reel_workspace, brand="brand-other", rid="rtype-other")
    content = _content(reel_workspace)
    with pytest.raises(ValidationError, match="different brand"):
        reel_workspace.create("reel_job", {
            "brand_id": "brand-fixture", "content_id": content["id"], "reel_type_id": "rtype-other",
            "status": "waiting_for_agent", "clips": [],
        })


def test_merge_recipe_deep():
    merged = merge_recipe(DEFAULT_RECIPE, {"captions": {"size": 80}})
    assert merged["captions"]["size"] == 80
    assert merged["captions"]["font"] == DEFAULT_RECIPE["captions"]["font"]
    assert DEFAULT_RECIPE["captions"]["size"] == 64


def test_merge_recipe_rejects_ratio_out_of_range():
    with pytest.raises(ValidationError, match="generated_ratio"):
        merge_recipe(DEFAULT_RECIPE, {"layout": {"kind": "split", "generated_region": "top", "generated_ratio": 0.9}})


def test_merge_recipe_rejects_unknown_key():
    with pytest.raises(ValidationError):
        merge_recipe(DEFAULT_RECIPE, {"captionz": {}})


def test_regions_split_top():
    recipe = merge_recipe(DEFAULT_RECIPE, {"layout": {"kind": "split", "generated_region": "top", "generated_ratio": 0.5}})
    assert regions(recipe) == {"generated": Rect(0, 0, 1080, 960), "footage": Rect(0, 960, 1080, 960)}


def test_regions_split_bottom():
    recipe = merge_recipe(DEFAULT_RECIPE, {"layout": {"kind": "split", "generated_region": "bottom", "generated_ratio": 0.4}})
    result = regions(recipe)
    assert result["footage"].y == 0 and result["generated"].y == result["footage"].h


def test_regions_split_odd_ratio_even_heights():
    recipe = merge_recipe(DEFAULT_RECIPE, {"layout": {"kind": "split", "generated_region": "top", "generated_ratio": 0.37}})
    result = regions(recipe)
    assert result["generated"].h % 2 == 0 and result["footage"].h % 2 == 0
    assert result["generated"].h + result["footage"].h == 1920


def test_regions_full():
    assert regions(DEFAULT_RECIPE) == {"footage": Rect(0, 0, 1080, 1920)}
