"""Reel jobs: creation, agent brief, baseline plan and plan submission."""

from __future__ import annotations

import json

import pytest

from creatoros.agency import list_workflows
from creatoros.errors import ValidationError
from creatoros.lifecycle import create_content
from creatoros.production import ProductionScope
from creatoros.reels.analyze import create_reel_type
from creatoros.reels.jobs import baseline_plan, create_job, read_transcripts, submit_plan
from creatoros.reels.recipe import DEFAULT_RECIPE, merge_recipe
from creatoros.reels.tools import find_tool
from creatoros.reels.transcribe import Word
from tests.reels_media import make_clip

pytestmark = pytest.mark.skipif(find_tool("ffmpeg") is None, reason="FFmpeg not installed")
SCOPE = ProductionScope("brand-fixture", "proj-brand-fixture")


def fake_transcriber(path, *, info, **kwargs):
    if not info.has_audio:
        return "", []
    return "hi", [Word("नमस्ते", 0.1, 0.6), Word("दोस्तों", 0.7, 1.4), Word("आज", 3.2, 3.5), Word("tip", 3.6, 4.0)]


def make_content(storage, brand="brand-fixture", fmt="short_video_script"):
    return create_content(
        storage, brand_id=brand, account_id=f"acc-{brand}", platform="instagram", project_id=f"proj-{brand}",
        title="Tip", content_format=fmt, body="Namaste doston. Aaj ka tip.", hook="Ruko!", caption="Save this",
    )


def make_type(storage, brand="brand-fixture", **overrides):
    return create_reel_type(storage, brand, name="Talking tip", recipe=merge_recipe(DEFAULT_RECIPE, overrides))


def raw(storage, name, brand="brand-fixture", **kwargs):
    path = storage.root / f"assets/reels/{brand}/raw/{name}"
    make_clip(path, **kwargs)
    return path.relative_to(storage.root).as_posix()


@pytest.fixture
def job_inputs(reel_workspace):
    talk = raw(reel_workspace, "talk.mp4", seconds=5, tone_segments=[(0, 1.5), (3, 4.2)])
    broll = raw(reel_workspace, "broll.mp4", seconds=2)
    return reel_workspace, make_content(reel_workspace), make_type(reel_workspace), talk, broll


def test_create_job_writes_brief_and_baseline(job_inputs):
    storage, content, rtype, talk, broll = job_inputs
    job = create_job(storage, SCOPE, content_id=content["id"], reel_type_id=rtype["id"], clips=[talk, broll],
                     instruction="Keep it punchy", transcriber=fake_transcriber)
    assert job["status"] == "waiting_for_agent"
    job_dir = storage.root / job["job_dir"]
    brief = (job_dir / "brief.md").read_text(encoding="utf-8")
    assert f"creatoros reel job submit-plan {job['id']}" in brief
    assert "Ruko!" in brief and "Keep it punchy" in brief and "namaste" in brief
    assert (job_dir / "baseline_plan.json").is_file()
    transcripts = read_transcripts(storage, job)
    assert [w.text for w in transcripts[talk]["words"]][:2] == ["namaste", "doston"]


def test_create_job_other_brand_content_rejected(job_inputs):
    storage, _, rtype, talk, _ = job_inputs
    other = make_content(storage, brand="brand-other")
    with pytest.raises(ValidationError, match="brand"):
        create_job(storage, SCOPE, content_id=other["id"], reel_type_id=rtype["id"], clips=[talk], transcriber=fake_transcriber)


def test_create_job_other_brand_clip_rejected(job_inputs):
    storage, content, rtype, _, _ = job_inputs
    foreign = raw(storage, "theirs.mp4", brand="brand-other", seconds=1, tone_segments=[(0, 1)])
    with pytest.raises(ValidationError, match="brand-other"):
        create_job(storage, SCOPE, content_id=content["id"], reel_type_id=rtype["id"], clips=[foreign], transcriber=fake_transcriber)


def test_create_job_non_script_content_rejected(job_inputs):
    storage, _, rtype, talk, _ = job_inputs
    post = make_content(storage, fmt="post")
    with pytest.raises(ValidationError, match="short_video_script"):
        create_job(storage, SCOPE, content_id=post["id"], reel_type_id=rtype["id"], clips=[talk], transcriber=fake_transcriber)


def test_create_job_region_media_needs_split_layout(job_inputs):
    storage, content, rtype, talk, broll = job_inputs
    with pytest.raises(ValidationError, match="generated region"):
        create_job(storage, SCOPE, content_id=content["id"], reel_type_id=rtype["id"], clips=[talk],
                   region_media_path=broll, transcriber=fake_transcriber)


def test_baseline_skips_audioless_clip_and_trims_silence(job_inputs):
    storage, content, rtype, talk, broll = job_inputs
    job = create_job(storage, SCOPE, content_id=content["id"], reel_type_id=rtype["id"], clips=[talk, broll], transcriber=fake_transcriber)
    plan = baseline_plan(job, rtype["recipe"], read_transcripts(storage, job))
    assert {s["clip"] for s in plan["segments"]} == {talk}
    assert len(plan["segments"]) == 2
    first, second = plan["segments"]
    assert first["in"] == pytest.approx(0.0, abs=0.05) and first["out"] == pytest.approx(1.58, abs=0.2)
    assert second["in"] == pytest.approx(2.92, abs=0.2) and second["out"] == pytest.approx(4.28, abs=0.2)
    assert [s["zoom"] for s in plan["segments"]] == [1.0, DEFAULT_RECIPE["zoom"]["punch_in"]]
    assert plan["captions"] is None


def _job(job_inputs):
    storage, content, rtype, talk, broll = job_inputs
    return storage, create_job(storage, SCOPE, content_id=content["id"], reel_type_id=rtype["id"], clips=[talk, broll],
                               transcriber=fake_transcriber), talk


def _submit(storage, job, plan):
    path = storage.root / job["job_dir"] / "agent_plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    return submit_plan(storage, job["id"], path.relative_to(storage.root).as_posix())


@pytest.mark.parametrize(("segment", "message"), [
    ({"clip": "assets/reels/brand-fixture/raw/nope.mp4", "in": 0, "out": 1}, "segment 0: clip"),
    ({"in": 0, "out": 9.0}, "segment 0: out"),
    ({"in": 2.0, "out": 1.0}, "segment 0: in"),
])
def test_submit_plan_rejects_bad_segment(job_inputs, segment, message):
    storage, job, talk = _job(job_inputs)
    with pytest.raises(ValidationError, match=message):
        _submit(storage, job, {"segments": [{"clip": talk, **segment}], "captions": None})
    assert storage.read("reel_job", job["id"])["status"] == "waiting_for_agent"


def test_submit_plan_rejects_schema_violation(job_inputs):
    storage, job, talk = _job(job_inputs)
    with pytest.raises(ValidationError):
        _submit(storage, job, {"segments": [{"clip": talk, "in": 0, "out": 1, "zoom": 5}]})


def test_submit_plan_accepts_baseline(job_inputs):
    storage, job, _ = _job(job_inputs)
    updated = submit_plan(storage, job["id"], f"{job['job_dir']}/baseline_plan.json")
    assert updated["status"] == "planned"
    assert (storage.root / updated["plan_path"]).name == "edit_plan.json"


def test_agency_list_includes_reel():
    assert "reel" in {row["id"] for row in list_workflows()}


# --- phase 2: open / prepare split and revisions -----------------------------------------------------

def test_open_job_is_queued_without_transcribing(job_inputs):
    from creatoros.reels.jobs import open_job

    storage, content, rtype, talk, _ = job_inputs
    job = open_job(storage, SCOPE, content_id=content["id"], reel_type_id=rtype["id"], clips=[talk], brain="claude")
    assert job["status"] == "queued" and job["brain"] == "claude"
    assert not (storage.root / job["job_dir"] / "transcripts.json").exists()


def test_open_job_validates_like_create(job_inputs):
    from creatoros.reels.jobs import open_job

    storage, _, rtype, talk, _ = job_inputs
    post = make_content(storage, fmt="post")
    with pytest.raises(ValidationError, match="short_video_script"):
        open_job(storage, SCOPE, content_id=post["id"], reel_type_id=rtype["id"], clips=[talk])


def test_prepare_job_reaches_waiting(job_inputs):
    from creatoros.reels.jobs import open_job, prepare_job

    storage, content, rtype, talk, _ = job_inputs
    job = open_job(storage, SCOPE, content_id=content["id"], reel_type_id=rtype["id"], clips=[talk])
    prepared = prepare_job(storage, job["id"], transcriber=fake_transcriber)
    assert prepared["status"] == "waiting_for_agent" and prepared["brain"] == "agent"
    assert (storage.root / job["job_dir"] / "brief.md").is_file()


def test_prepare_job_failure_marks_failed(job_inputs):
    from creatoros.reels.jobs import open_job, prepare_job

    storage, content, rtype, talk, _ = job_inputs
    job = open_job(storage, SCOPE, content_id=content["id"], reel_type_id=rtype["id"], clips=[talk])

    def broken(path, **kwargs):
        raise RuntimeError("model exploded")

    with pytest.raises(RuntimeError):
        prepare_job(storage, job["id"], transcriber=broken)
    failed = storage.read("reel_job", job["id"])
    assert failed["status"] == "failed" and "exploded" in failed["error"]


def test_add_revision_updates_brief(job_inputs):
    from creatoros.reels.jobs import add_revision

    storage, job, _ = _job(job_inputs)
    updated = add_revision(storage, job["id"], "Make the hook shorter")
    assert updated["revisions"] == ["Make the hook shorter"]
    brief = (storage.root / job["job_dir"] / "brief.md").read_text(encoding="utf-8")
    assert "## Revision requests" in brief and "Make the hook shorter" in brief
