"""FFmpeg rendering, failure safety, and attaching the reel to its content item."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from creatoros.cli import main
from creatoros.production import ProductionScope
from creatoros.reels import ReelError
from creatoros.reels.jobs import create_job, submit_plan
from creatoros.reels.media import probe
from creatoros.reels.recipe import DEFAULT_RECIPE, merge_recipe
from creatoros.reels.render import build_ffmpeg_args, render_job
from creatoros.reels.tools import find_tool
from tests.reels_media import make_image
from tests.test_reels_jobs import SCOPE, fake_transcriber, make_content, make_type, raw

pytestmark = pytest.mark.skipif(find_tool("ffmpeg") is None, reason="FFmpeg not installed")
SPLIT = {"layout": {"kind": "split", "generated_region": "top", "generated_ratio": 0.5}}


def planned_job(storage, *, recipe_overrides=None, region=None, clip_size=(1280, 720), clip_name="talk.mp4"):
    content = make_content(storage)
    rtype = make_type(storage, **(recipe_overrides or {}))
    talk = raw(storage, clip_name, seconds=5, size=clip_size, tone_segments=[(0, 1.5), (3, 4.2)])
    job = create_job(storage, SCOPE, content_id=content["id"], reel_type_id=rtype["id"], clips=[talk],
                     region_media_path=region, transcriber=fake_transcriber)
    job = submit_plan(storage, job["id"], f"{job['job_dir']}/baseline_plan.json")
    return job, content, talk


def _plan_total(storage, job):
    plan = json.loads((storage.root / job["plan_path"]).read_text(encoding="utf-8"))
    return sum(s["out"] - s["in"] for s in plan["segments"])


# --- argument building (pure) ---------------------------------------------------------------------

def _args(recipe, *, region=None, music=None):
    job = {"clips": [{"path": "a.mp4", "duration": 5.0, "has_audio": True, "width": 1280, "height": 720}],
           "region_media_path": region, "music_path": music}
    plan = {"segments": [{"clip": "a.mp4", "in": 0.0, "out": 2.0, "zoom": 1.2}]}
    return build_ffmpeg_args(Path("/ws"), job, plan, recipe, Path("/ws/c.ass"), Path("/ws/out.mp4"))


def test_args_cover_crop_not_stretch():
    graph = _args(DEFAULT_RECIPE)[_args(DEFAULT_RECIPE).index("-filter_complex") + 1]
    assert "force_original_aspect_ratio=increase" in graph and "crop=1080:1920" in graph


def test_args_zoom_scales_up_then_crops():
    graph = _args(DEFAULT_RECIPE)[_args(DEFAULT_RECIPE).index("-filter_complex") + 1]
    assert "scale=1296:2304" in graph


def test_args_setsar_after_zoom():
    graph = _args(DEFAULT_RECIPE)[_args(DEFAULT_RECIPE).index("-filter_complex") + 1]
    first = graph.split(";")[0]
    assert first.index("scale=1296:2304") < first.index("setsar=1")


def test_render_zoom_on_odd_split_region(reel_workspace):
    recipe = {"layout": {"kind": "split", "generated_region": "top", "generated_ratio": 0.4}, "zoom": {"punch_in": 1.15, "every_n_segments": 1}}
    job, _, _ = planned_job(reel_workspace, recipe_overrides=recipe)
    assert probe(reel_workspace.root / render_job(reel_workspace, job["id"])["output_path"])[1:3] == (1080, 1920)


def test_args_split_vstack_order():
    recipe = merge_recipe(DEFAULT_RECIPE, SPLIT)
    args = _args(recipe)
    graph = args[args.index("-filter_complex") + 1]
    assert "[gen][body]vstack" in graph and "color=c=0x111111" in " ".join(args)


def test_args_music_ducked():
    args = _args(DEFAULT_RECIPE, music="m.mp3")
    graph = args[args.index("-filter_complex") + 1]
    assert "sidechaincompress" in graph and "-stream_loop" in args


def test_args_subtitles_use_bare_filename():
    args = _args(DEFAULT_RECIPE)
    assert "subtitles=filename=c.ass" in args[args.index("-filter_complex") + 1]


# --- real renders -------------------------------------------------------------------------------------

def test_render_landscape_clip_to_vertical(reel_workspace):
    job, content, _ = planned_job(reel_workspace)
    done = render_job(reel_workspace, job["id"])
    info = probe(reel_workspace.root / done["output_path"])
    assert (info.width, info.height, info.has_audio) == (1080, 1920, True)
    assert info.fps == pytest.approx(30, abs=0.5)
    assert info.duration == pytest.approx(_plan_total(reel_workspace, job), abs=0.25)


def test_render_split_with_image_region_and_unicode_names(reel_workspace):
    image = make_image(reel_workspace.root / "assets/reels/brand-fixture/library/कार्ड.png")
    job, _, _ = planned_job(
        reel_workspace, recipe_overrides=SPLIT, region=image.relative_to(reel_workspace.root).as_posix(),
        clip_name="मेरा क्लिप.mp4",
    )
    done = render_job(reel_workspace, job["id"])
    assert probe(reel_workspace.root / done["output_path"])[1:3] == (1080, 1920)


def test_render_vertical_and_square_sources(reel_workspace):
    for size in ((1080, 1920), (720, 720)):
        job, _, _ = planned_job(reel_workspace, clip_size=size, clip_name=f"c{size[0]}.mp4")
        assert probe(reel_workspace.root / render_job(reel_workspace, job["id"])["output_path"])[1:3] == (1080, 1920)


def test_render_failure_leaves_no_file_and_content_unchanged(reel_workspace):
    job, content, _ = planned_job(reel_workspace)
    with patch("creatoros.reels.render.run_tool", side_effect=ReelError("boom")):
        with pytest.raises(ReelError, match="boom"):
            render_job(reel_workspace, job["id"])
    export = reel_workspace.root / "assets/reels/brand-fixture/export"
    assert not list(export.glob("*.mp4"))
    assert reel_workspace.read("content", content["id"])["revision"] == content["revision"]
    failed = reel_workspace.read("reel_job", job["id"])
    assert failed["status"] == "failed" and "boom" in failed["error"]


def test_originals_unchanged(reel_workspace):
    job, _, talk = planned_job(reel_workspace)
    before = hashlib.sha256((reel_workspace.root / talk).read_bytes()).hexdigest()
    render_job(reel_workspace, job["id"])
    assert hashlib.sha256((reel_workspace.root / talk).read_bytes()).hexdigest() == before


def test_render_requires_plan(reel_workspace):
    content = make_content(reel_workspace)
    rtype = make_type(reel_workspace)
    talk = raw(reel_workspace, "t.mp4", seconds=2, tone_segments=[(0, 2)])
    job = create_job(reel_workspace, SCOPE, content_id=content["id"], reel_type_id=rtype["id"], clips=[talk],
                     transcriber=fake_transcriber)
    with pytest.raises(ReelError, match="plan"):
        render_job(reel_workspace, job["id"])


# --- attach to content --------------------------------------------------------------------------------

def test_finish_attaches_and_moves_to_review(reel_workspace):
    job, content, _ = planned_job(reel_workspace)
    done = render_job(reel_workspace, job["id"])
    updated = reel_workspace.read("content", content["id"])
    assert updated["status"] == "review"
    assert updated["asset_paths"] == [done["output_path"]]
    assert done["status"] == "done" and done["content_revision_rendered"] == updated["content_revision"]


def test_rerender_replaces_asset_not_appends_and_keeps_old_file(reel_workspace):
    job, content, _ = planned_job(reel_workspace)
    first = render_job(reel_workspace, job["id"])["output_path"]
    second = render_job(reel_workspace, job["id"])["output_path"]
    assert first != second
    assert reel_workspace.read("content", content["id"])["asset_paths"] == [second]
    assert (reel_workspace.root / first).is_file()


def test_rerender_after_approval_revokes_approval(reel_workspace, capsys):
    job, content, _ = planned_job(reel_workspace)
    render_job(reel_workspace, job["id"])
    key = reel_workspace.root.parent / "owner.pem"
    with patch("creatoros.approval._require_terminal"), patch("creatoros.approval._confirm"), patch(
        "creatoros.approval._password", return_value=b"test owner passphrase",
    ):
        assert main(["--root", str(reel_workspace.root), "--json", "approval", "enroll-owner", "--key", str(key)]) == 0
        assert main(["--root", str(reel_workspace.root), "--json", "content", "approve", content["id"],
                     "--by", "Owner", "--key", str(key)]) == 0
    capsys.readouterr()
    assert reel_workspace.read("content", content["id"])["approval"]["approved"] is True
    render_job(reel_workspace, job["id"])
    after = reel_workspace.read("content", content["id"])
    assert after["approval"]["approved"] is False and after["status"] == "review"


def test_render_refuses_archived_content(reel_workspace):
    from creatoros.lifecycle import transition_content

    job, content, _ = planned_job(reel_workspace)
    transition_content(reel_workspace, content["id"], "archived")
    with pytest.raises(ReelError, match="archived"):
        render_job(reel_workspace, job["id"])
    assert reel_workspace.read("reel_job", job["id"])["status"] == "planned"


# --- final review fixes ---------------------------------------------------------------------------------

def test_render_interrupt_marks_failed_and_cleans_temp(reel_workspace):
    job, content, _ = planned_job(reel_workspace)

    def interrupted(args, **kwargs):
        Path(args[-1]).write_bytes(b"partial")
        raise KeyboardInterrupt

    with patch("creatoros.reels.render.run_tool", side_effect=interrupted):
        with pytest.raises(KeyboardInterrupt):
            render_job(reel_workspace, job["id"])
    assert not list((reel_workspace.root / "assets/reels/brand-fixture/export").glob("*.mp4"))
    assert reel_workspace.read("reel_job", job["id"])["status"] == "failed"
    assert reel_workspace.read("content", content["id"])["revision"] == content["revision"]


def test_job_stuck_in_rendering_can_render_again(reel_workspace):
    job, _, _ = planned_job(reel_workspace)
    reel_workspace.update("reel_job", job["id"], {"status": "rendering"})
    assert render_job(reel_workspace, job["id"])["status"] == "done"


def test_render_revalidates_plan_on_disk(reel_workspace):
    from creatoros.errors import ValidationError

    job, _, talk = planned_job(reel_workspace)
    (reel_workspace.root / job["plan_path"]).write_text(
        json.dumps({"segments": [{"clip": talk, "in": 0, "out": 99}], "captions": None}), encoding="utf-8")
    with pytest.raises(ValidationError, match="segment 0"):
        render_job(reel_workspace, job["id"])
    assert reel_workspace.read("reel_job", job["id"])["status"] == "planned"


def test_render_with_apostrophe_in_workspace_path(tmp_path):
    from tests.conftest import build_reel_workspace

    storage = build_reel_workspace(tmp_path / "D'Souza ws")
    job, _, _ = planned_job(storage)
    assert probe(storage.root / render_job(storage, job["id"])["output_path"])[1:3] == (1080, 1920)


def test_render_refuses_cancelled_content(reel_workspace):
    from creatoros.lifecycle import transition_content

    job, content, _ = planned_job(reel_workspace)
    transition_content(reel_workspace, content["id"], "cancelled")
    with pytest.raises(ReelError, match="cancelled"):
        render_job(reel_workspace, job["id"])
    assert reel_workspace.read("content", content["id"])["status"] == "cancelled"


def test_brief_names_a_separate_agent_plan_file(reel_workspace):
    job, _, _ = planned_job(reel_workspace)
    brief = (reel_workspace.root / job["job_dir"] / "brief.md").read_text(encoding="utf-8")
    assert "agent_plan.json" in brief


def test_args_speech_normalized_and_music_fades_out():
    args = _args(DEFAULT_RECIPE, music="m.mp3")
    graph = args[args.index("-filter_complex") + 1]
    assert "loudnorm=I=-15:TP=-1.5:LRA=11" in graph
    assert "afade=t=out:st=0.500:d=1.500" in graph  # a 2 s reel fades over its last 1.5 s


def test_args_take_codec():
    job = {"clips": [{"path": "a.mp4", "duration": 5.0, "has_audio": True, "width": 1280, "height": 720}],
           "region_media_path": None, "music_path": None}
    plan = {"segments": [{"clip": "a.mp4", "in": 0.0, "out": 2.0}]}
    args = build_ffmpeg_args(Path("/ws"), job, plan, DEFAULT_RECIPE, None, Path("/ws/o.mp4"), codec=["-c:v", "h264_nvenc"])
    assert args[args.index("-c:v") + 1] == "h264_nvenc" and "libx264" not in args


def test_render_writes_srt_beside_reel(reel_workspace):
    job, _, _ = planned_job(reel_workspace)
    done = render_job(reel_workspace, job["id"])
    srt = (reel_workspace.root / done["output_path"]).with_suffix(".srt")
    text = srt.read_text(encoding="utf-8")
    assert text.startswith("1\n00:00:") and " --> " in text
