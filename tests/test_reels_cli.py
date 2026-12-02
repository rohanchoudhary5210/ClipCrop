"""`creatoros reel ...` commands end to end."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from creatoros.cli import main
from creatoros.reels.media import probe
from creatoros.reels.tools import find_tool
from tests.reels_media import make_clip, make_image
from tests.test_reels_jobs import fake_transcriber, make_content

pytestmark = pytest.mark.skipif(find_tool("ffmpeg") is None, reason="FFmpeg not installed")


@pytest.fixture(autouse=True)
def no_model():
    with patch("creatoros.reels.transcribe.transcribe", side_effect=fake_transcriber):
        yield


def run(storage, capsys, *args, code=0):
    assert main(["--root", str(storage.root), "--json", "reel", *args]) == code
    return json.loads(capsys.readouterr().out)


def test_cli_type_create_from_reference_and_list(reel_workspace, capsys):
    ref = make_clip(reel_workspace.root / "assets/reels/brand-fixture/style/ref.mp4", seconds=6, size=(1080, 1920),
                    tone_segments=[(0, 5)], cuts_at=[2, 4])
    overrides = reel_workspace.root / "assets/split.json"
    overrides.write_text(json.dumps({"layout": {"kind": "split", "generated_region": "top", "generated_ratio": 0.5}}), "utf-8")
    created = run(reel_workspace, capsys, "type", "create", "--name", "Copy this", "--from-reference",
                  "assets/reels/brand-fixture/style/ref.mp4", "--recipe-file", "assets/split.json")
    assert created["recipe"]["avg_shot_seconds"] == pytest.approx(2.0, abs=0.1)
    assert created["recipe"]["layout"]["kind"] == "split"
    assert created["reference_paths"] == ["assets/reels/brand-fixture/style/ref.mp4"]
    assert [row["id"] for row in run(reel_workspace, capsys, "type", "list")] == [created["id"]]
    shown = run(reel_workspace, capsys, "type", "show", created["id"])
    assert shown["name"] == "Copy this"


def test_cli_type_update(reel_workspace, capsys):
    created = run(reel_workspace, capsys, "type", "create", "--name", "Plain")
    (reel_workspace.root / "assets/big.json").write_text(json.dumps({"captions": {"size": 90}}), "utf-8")
    updated = run(reel_workspace, capsys, "type", "update", created["id"], "--recipe-file", "assets/big.json")
    assert updated["recipe"]["captions"]["size"] == 90


def test_cli_job_create_submit_render_end_to_end(reel_workspace, capsys):
    root = reel_workspace.root
    content = make_content(reel_workspace)
    make_clip(root / "assets/reels/brand-fixture/raw/talk.mp4", seconds=5, tone_segments=[(0, 1.5), (3, 4.2)])
    make_clip(root / "assets/reels/brand-fixture/raw/broll.mp4", seconds=2)
    make_image(root / "assets/reels/brand-fixture/library/card.png")
    make_clip(root / "assets/reels/brand-fixture/music/bed.m4a", seconds=3, tone_segments=[(0, 3)])
    (root / "assets/split.json").write_text(json.dumps({"layout": {"kind": "split", "generated_region": "top", "generated_ratio": 0.4}}), "utf-8")
    rtype = run(reel_workspace, capsys, "type", "create", "--name", "Split", "--recipe-file", "assets/split.json")
    job = run(reel_workspace, capsys, "job", "create", "--content", content["id"], "--type", rtype["id"],
              "--clip", "assets/reels/brand-fixture/raw/talk.mp4", "--clip", "assets/reels/brand-fixture/raw/broll.mp4",
              "--music", "assets/reels/brand-fixture/music/bed.m4a",
              "--region-media", "assets/reels/brand-fixture/library/card.png", "--instruction", "Fast cuts")
    shown = run(reel_workspace, capsys, "job", "show", job["id"])
    assert shown["brief_path"].endswith("brief.md") and (root / shown["brief_path"]).is_file()
    assert [row["id"] for row in run(reel_workspace, capsys, "job", "list", "--status", "waiting_for_agent")] == [job["id"]]
    done = run(reel_workspace, capsys, "job", "render", job["id"], "--baseline")
    info = probe(root / done["output_path"])
    assert (info.width, info.height, info.has_audio) == (1080, 1920, True)
    stored = reel_workspace.read("content", content["id"])
    assert stored["status"] == "review" and stored["asset_paths"] == [done["output_path"]]


def test_cli_errors_are_json_with_nonzero_exit(reel_workspace, capsys):
    root = reel_workspace.root
    content = make_content(reel_workspace)
    make_clip(root / "assets/reels/brand-fixture/raw/talk.mp4", seconds=2, tone_segments=[(0, 2)])
    rtype = run(reel_workspace, capsys, "type", "create", "--name", "Plain")
    job = run(reel_workspace, capsys, "job", "create", "--content", content["id"], "--type", rtype["id"],
              "--clip", "assets/reels/brand-fixture/raw/talk.mp4")
    bad = root / job["job_dir"] / "bad.json"
    bad.write_text(json.dumps({"segments": [{"clip": "assets/reels/brand-fixture/raw/talk.mp4", "in": 0, "out": 30}]}), "utf-8")
    error = run(reel_workspace, capsys, "job", "submit-plan", job["id"], "--plan", f"{job['job_dir']}/bad.json", code=1)
    assert error["error"] == "ValidationError" and "segment 0" in error["message"]


def test_cli_render_without_plan_fails_cleanly(reel_workspace, capsys):
    content = make_content(reel_workspace)
    make_clip(reel_workspace.root / "assets/reels/brand-fixture/raw/t.mp4", seconds=2, tone_segments=[(0, 2)])
    rtype = run(reel_workspace, capsys, "type", "create", "--name", "Plain")
    job = run(reel_workspace, capsys, "job", "create", "--content", content["id"], "--type", rtype["id"],
              "--clip", "assets/reels/brand-fixture/raw/t.mp4")
    assert run(reel_workspace, capsys, "job", "render", job["id"], code=1)["error"] == "ReelError"
