"""Dashboard Reel studio API: views, job creation, cancel/retry/revise, video streaming."""

from __future__ import annotations

import asyncio
import json
import uuid
from unittest.mock import patch

import pytest

from creatoros.approval import initialize_owner
from creatoros.production import ProductionScope
from creatoros.reels.tools import find_tool
from test_dashboard import ORIGIN, PASSPHRASE, _login, _post
from tests.reels_media import make_clip
from tests.test_reels_jobs import SCOPE, fake_transcriber, make_content, make_type, raw

pytestmark = pytest.mark.skipif(find_tool("ffmpeg") is None, reason="FFmpeg not installed")
Q = {"brand_id": "brand-fixture", "project_id": "proj-brand-fixture"}
READY = {"local": {"available": False, "detail": "Run `ollama pull qwen3:4b`."},
         "claude": {"available": True, "detail": "Ready"}, "antigravity": {"available": True, "detail": "Ready"}}


class FakeRunner:
    def __init__(self):
        self.enqueued, self.analyzed, self.cancellable = [], [], set()

    def enqueue(self, job_id):
        self.enqueued.append(job_id)

    def cancel(self, job_id):
        return job_id in self.cancellable

    def apply_effects(self, job_id):
        self.enqueued.append(("effects", job_id))

    def check_effects(self, job_id, effects):
        self.enqueued.append(("check", job_id, len(effects)))
        return "task-check"

    def analyze(self, brand_id, reference, name, overrides):
        self.analyzed.append((brand_id, reference, name))
        return "task-1"

    def tasks(self):
        return [{"id": "task-1", "status": "running"}] if self.analyzed else []

    def recover(self):
        return []

    def shutdown(self, wait=True):
        pass


@pytest.fixture
def reels(reel_workspace, tmp_path):
    pytest.importorskip("fastapi")
    httpx = pytest.importorskip("httpx")
    from creatoros.dashboard.app import create_app
    from creatoros.dashboard.auth import AgentAccess

    storage = reel_workspace
    key = tmp_path / "owner.pem"
    with patch("creatoros.approval._require_terminal"), patch("creatoros.approval._confirm"), patch(
        "creatoros.approval._password", return_value=PASSPHRASE.encode(),
    ):
        initialize_owner(storage, key)
    runner = FakeRunner()
    agent = AgentAccess.from_token("test-only-agent-authorization-token", ProductionScope("brand-other"))
    app = create_app(storage.root, owner_key=key, agent=agent, reel_runner=runner)
    cookies = httpx.Cookies()

    def browser(method, path, **kwargs):
        async def send():
            transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 45700))
            async with httpx.AsyncClient(transport=transport, base_url=ORIGIN, cookies=cookies) as client:
                response = await client.request(method, path if path.startswith("/") else "/api/" + path, **kwargs)
                cookies.update(client.cookies)
                return response
        return asyncio.run(send())

    content = make_content(storage)
    rtype = make_type(storage)
    talk = raw(storage, "talk.mp4", seconds=3, tone_segments=[(0, 2)])
    return storage, browser, runner, content, rtype, talk


def _owner(browser):
    return _login(browser).json()["csrf"]


def _job_body(content, rtype, talk, **extra):
    return {**Q, "content_id": content["id"], "reel_type_id": rtype["id"], "clips": [talk], "instruction": "",
            "brain": "claude", "request_id": str(uuid.uuid4()), **extra}


def test_reels_view_lists_types_jobs_scripts_media_brains(reels):
    storage, browser, _, content, rtype, talk = reels
    _owner(browser)
    with patch("creatoros.dashboard.reels.brain_status", return_value=READY):
        data = browser("GET", "reels", params=Q).json()
    assert [t["id"] for t in data["types"]] == [rtype["id"]]
    assert [s["id"] for s in data["scripts"]] == [content["id"]]
    assert data["media"]["raw"] == [talk] and data["brains"] == READY and data["default_brain"] == "claude"
    assert data["jobs"] == [] and data["tasks"] == []


def test_reels_view_hides_other_brand_from_agent(reels):
    storage, browser, *_ = reels
    response = browser("GET", "reels", params={"brand_id": "brand-fixture"},
                       headers={"Authorization": "Bearer test-only-agent-authorization-token"})
    assert response.status_code == 403


def test_create_job_requires_owner_and_csrf(reels):
    storage, browser, runner, content, rtype, talk = reels
    assert _post(browser, "owner/reels/job", _job_body(content, rtype, talk)).status_code in {401, 403}
    assert runner.enqueued == []


def test_create_job_unavailable_brain_409(reels):
    storage, browser, runner, content, rtype, talk = reels
    csrf = _owner(browser)
    with patch("creatoros.dashboard.reels.brain_status", return_value=READY):
        response = _post(browser, "owner/reels/job", _job_body(content, rtype, talk, brain="local"), csrf)
    assert response.status_code == 409 and "ollama pull" in response.json()["detail"]
    assert runner.enqueued == [] and storage.list("reel_job") == []


def test_create_job_enqueues_and_returns_queued(reels):
    storage, browser, runner, content, rtype, talk = reels
    csrf = _owner(browser)
    with patch("creatoros.dashboard.reels.brain_status", return_value=READY):
        response = _post(browser, "owner/reels/job", _job_body(content, rtype, talk), csrf)
    assert response.status_code == 201, response.text
    job = response.json()
    assert job["status"] == "queued" and job["brain"] == "claude" and runner.enqueued == [job["id"]]


def test_create_job_same_request_id_returns_same_job(reels):
    storage, browser, runner, content, rtype, talk = reels
    csrf = _owner(browser)
    body = _job_body(content, rtype, talk)
    with patch("creatoros.dashboard.reels.brain_status", return_value=READY):
        first = _post(browser, "owner/reels/job", body, csrf).json()
        second = _post(browser, "owner/reels/job", body, csrf).json()
    assert first["id"] == second["id"] and len(storage.list("reel_job")) == 1 and runner.enqueued == [first["id"]]


def test_create_job_bad_input_400(reels):
    storage, browser, runner, content, rtype, talk = reels
    csrf = _owner(browser)
    with patch("creatoros.dashboard.reels.brain_status", return_value=READY):
        response = _post(browser, "owner/reels/job", _job_body(content, rtype, "assets/reels/brand-other/raw/x.mp4"), csrf)
    assert response.status_code == 400


def test_type_from_reference_returns_task(reels):
    storage, browser, runner, *_ = reels
    csrf = _owner(browser)
    response = _post(browser, "owner/reels/type", {**Q, "name": "Copy", "reference": "assets/reels/brand-fixture/style/r.mp4"}, csrf)
    assert response.status_code == 202 and response.json() == {"task_id": "task-1"}
    assert runner.analyzed == [("brand-fixture", "assets/reels/brand-fixture/style/r.mp4", "Copy")]


def test_type_blank_and_update_with_revision_conflict(reels):
    storage, browser, *_ = reels
    csrf = _owner(browser)
    created = _post(browser, "owner/reels/type", {**Q, "name": "Blank"}, csrf).json()
    assert created["recipe"]["layout"] == {"kind": "full"}
    overrides = {"layout": {"kind": "split", "generated_region": "top", "generated_ratio": 0.5}}
    updated = _post(browser, f"owner/reels/type/{created['id']}", {**Q, "revision": 1, "overrides": overrides}, csrf)
    assert updated.status_code == 200 and updated.json()["recipe"]["layout"]["kind"] == "split"
    stale = _post(browser, f"owner/reels/type/{created['id']}", {**Q, "revision": 1, "overrides": overrides}, csrf)
    assert stale.status_code == 409


def test_cancel_running_job_409_and_cancel_queued_ok(reels):
    storage, browser, runner, content, rtype, talk = reels
    csrf = _owner(browser)
    with patch("creatoros.dashboard.reels.brain_status", return_value=READY):
        job = _post(browser, "owner/reels/job", _job_body(content, rtype, talk), csrf).json()
    storage.update("reel_job", job["id"], {"status": "planning"})
    assert _post(browser, f"owner/reels/job/{job['id']}/cancel", Q, csrf).status_code == 409
    storage.update("reel_job", job["id"], {"status": "queued"})
    runner.cancellable.add(job["id"])
    cancelled = _post(browser, f"owner/reels/job/{job['id']}/cancel", Q, csrf)
    assert cancelled.status_code == 200 and cancelled.json()["error"] == "Cancelled by owner"
    storage.update("reel_job", job["id"], {"status": "waiting_for_agent", "brain": "claude"})
    assert _post(browser, f"owner/reels/job/{job['id']}/cancel", Q, csrf).status_code == 409
    storage.update("reel_job", job["id"], {"status": "waiting_for_agent", "brain": "antigravity"})
    assert _post(browser, f"owner/reels/job/{job['id']}/cancel", Q, csrf).status_code == 200


def test_create_job_probes_clips_without_holding_workspace_lock(reels):
    import threading

    from creatoros.dashboard import reels as reel_routes

    storage, browser, runner, content, rtype, talk = reels
    csrf = _owner(browser)
    acquired = []
    real_open_job = reel_routes.open_job

    def slow_open_job(*args, **kwargs):
        def grab():
            with storage.locked():
                acquired.append(True)
        thread = threading.Thread(target=grab)
        thread.start()
        thread.join(3)
        return real_open_job(*args, **kwargs)

    with patch("creatoros.dashboard.reels.brain_status", return_value=READY), \
            patch("creatoros.dashboard.reels.open_job", slow_open_job):
        response = _post(browser, "owner/reels/job", _job_body(content, rtype, talk), csrf)
    assert response.status_code == 201 and acquired == [True]


def test_retry_and_revise_enqueue(reels):
    storage, browser, runner, content, rtype, talk = reels
    csrf = _owner(browser)
    with patch("creatoros.dashboard.reels.brain_status", return_value=READY):
        job = _post(browser, "owner/reels/job", _job_body(content, rtype, talk), csrf).json()
        storage.update("reel_job", job["id"], {"status": "failed", "error": "x"})
        retried = _post(browser, f"owner/reels/job/{job['id']}/retry", {**Q, "brain": "antigravity"}, csrf)
        assert retried.status_code == 200 and retried.json()["brain"] == "antigravity"
        assert storage.read("reel_job", job["id"])["status"] == "queued"
        storage.update("reel_job", job["id"], {"status": "done"})
        (storage.root / job["job_dir"]).mkdir(parents=True, exist_ok=True)
        (storage.root / job["job_dir"] / "transcripts.json").write_text(
            json.dumps({talk: {"language": "hi", "words": [], "silences": []}}), encoding="utf-8")
        revised = _post(browser, f"owner/reels/job/{job['id']}/revise", {**Q, "brain": "claude", "instruction": "Shorter hook"}, csrf)
    assert revised.status_code == 202 and revised.json()["status"] == "queued"
    record = storage.read("reel_job", job["id"])
    assert record["status"] == "queued" and record["brain"] == "claude" and record["revisions"] == ["Shorter hook"]
    assert runner.enqueued == [job["id"]] * 3


def test_video_streams_with_range(reels):
    storage, browser, runner, content, rtype, talk = reels
    csrf = _owner(browser)
    with patch("creatoros.dashboard.reels.brain_status", return_value=READY):
        job = _post(browser, "owner/reels/job", _job_body(content, rtype, talk), csrf).json()
    video = make_clip(storage.root / "assets/reels/brand-fixture/export/out.mp4", seconds=2, tone_segments=[(0, 2)])
    storage.update("reel_job", job["id"], {"status": "done", "output_path": "assets/reels/brand-fixture/export/out.mp4"})
    response = browser("GET", f"owner/reels/job/{job['id']}/video", params=Q, headers={"Range": "bytes=0-99"})
    assert response.status_code == 206 and len(response.content) == 100
    assert response.headers["content-type"] == "video/mp4"
    listing = browser("GET", "reels", params=Q).json()
    assert listing["jobs"][0]["video_url"].startswith(f"/api/owner/reels/job/{job['id']}/video")
    assert video.stat().st_size > 100


def test_video_other_brand_404(reels):
    storage, browser, runner, *_ = reels
    _owner(browser)
    other_content = make_content(storage, brand="brand-other")
    other_type = make_type(storage, brand="brand-other")
    clip = raw(storage, "o.mp4", brand="brand-other", seconds=1, tone_segments=[(0, 1)])
    from creatoros.reels.jobs import open_job

    job = open_job(storage, ProductionScope("brand-other"), content_id=other_content["id"], reel_type_id=other_type["id"], clips=[clip])
    storage.update("reel_job", job["id"], {"status": "done", "output_path": clip})
    assert browser("GET", f"owner/reels/job/{job['id']}/video", params=Q).status_code == 404


def test_startup_recovers_interrupted_jobs(reel_workspace, tmp_path):
    pytest.importorskip("fastapi")
    from creatoros.dashboard.app import create_app
    from creatoros.reels.jobs import open_job
    from fastapi.testclient import TestClient

    content, rtype = make_content(reel_workspace), make_type(reel_workspace)
    clip = raw(reel_workspace, "t.mp4", seconds=1, tone_segments=[(0, 1)])
    job = open_job(reel_workspace, SCOPE, content_id=content["id"], reel_type_id=rtype["id"], clips=[clip], brain="claude")
    reel_workspace.update("reel_job", job["id"], {"status": "planning"})
    app = create_app(reel_workspace.root)
    with TestClient(app, base_url=ORIGIN):
        pass
    record = reel_workspace.read("reel_job", job["id"])
    assert record["status"] == "failed" and "Press Retry" in record["error"]


# --- Task 6: reels in review ------------------------------------------------------------------------

def _rendered_content(storage):
    import hashlib

    from creatoros.lifecycle import transition_content, update_content

    content = make_content(storage)
    video = make_clip(storage.root / "assets/reels/brand-fixture/export/review.mp4", seconds=2, tone_segments=[(0, 2)])
    rel = "assets/reels/brand-fixture/export/review.mp4"
    update_content(storage, content["id"], {"asset_paths": [rel]})
    item = transition_content(storage, content["id"], "review")
    return item, hashlib.sha256(video.read_bytes()).hexdigest()


def test_preview_mp4_returns_video_path_and_hash(reels):
    from creatoros.dashboard.review import preview_asset

    storage = reels[0]
    item, digest = _rendered_content(storage)
    assert preview_asset(storage, item, 0) == {"video": f"owner/content/{item['id']}/video/0", "sha256": digest}


def test_content_video_range_request(reels):
    storage, browser, *_ = reels
    _owner(browser)
    item, _ = _rendered_content(storage)
    response = browser("GET", f"owner/content/{item['id']}/video/0", params={**Q, "revision": item["revision"]},
                       headers={"Range": "bytes=10-19"})
    assert response.status_code == 206 and len(response.content) == 10 and response.headers["content-type"] == "video/mp4"


def test_content_video_stale_revision_409(reels):
    storage, browser, *_ = reels
    _owner(browser)
    item, _ = _rendered_content(storage)
    response = browser("GET", f"owner/content/{item['id']}/video/0", params={**Q, "revision": item["revision"] - 1})
    assert response.status_code == 409


def test_content_video_requires_owner(reels):
    storage, browser, *_ = reels
    item, _ = _rendered_content(storage)
    response = browser("GET", f"owner/content/{item['id']}/video/0", params={**Q, "revision": item["revision"]})
    assert response.status_code in {401, 403}


def test_approval_challenge_lists_mp4_hash(reels):
    from creatoros.approval import content_fingerprint

    storage = reels[0]
    item, digest = _rendered_content(storage)
    _, assets = content_fingerprint(storage, item)
    assert assets == [{"path": "assets/reels/brand-fixture/export/review.mp4", "sha256": digest}]


# --- effects -------------------------------------------------------------------------------------------------------

SPOT = [{"fx": "spotlight", "start": 0.2, "end": 1.0, "text": "PAISA", "options": {"color": "#ffcc00"}}]


def _rendered(storage):
    from creatoros.reels.render import render_job
    from tests import fake_effects
    from tests.test_reels_render import planned_job

    fake_effects.make(storage.root)
    job, _, _ = planned_job(storage)
    return render_job(storage, job["id"])


def test_reels_view_reports_effects_catalog(reels):
    storage, browser, *_ = reels
    _owner(browser)
    with patch("creatoros.dashboard.reels.brain_status", return_value=READY):
        assert browser("GET", "reels", params=Q).json()["effects"]["available"] is False
        _rendered(storage)
        effects = browser("GET", "reels", params=Q).json()["effects"]
    assert effects["available"] and "spotlight" in {item["name"] for item in effects["items"]}


def test_effects_routes_require_owner_csrf(reels):
    storage, browser, runner, *_ = reels
    job = _rendered(storage)
    for path in ("effects", "effects/apply", "effects/check"):
        assert _post(browser, f"owner/reels/job/{job['id']}/{path}", {**Q, "effects": SPOT}).status_code in {401, 403}
    assert runner.enqueued == []


def test_save_effects_draft_only(reels):
    storage, browser, runner, *_ = reels
    job = _rendered(storage)
    csrf = _owner(browser)
    saved = _post(browser, f"owner/reels/job/{job['id']}/effects", {**Q, "effects": SPOT}, csrf)
    assert saved.status_code == 200 and saved.json()["effects"] == SPOT and saved.json()["status"] == "done"
    bad = _post(browser, f"owner/reels/job/{job['id']}/effects", {**Q, "effects": [{**SPOT[0], "end": 999}]}, csrf)
    assert bad.status_code == 400 and "Effect 1" in bad.text and runner.enqueued == []


def test_apply_effects_queues_and_returns_202(reels):
    storage, browser, runner, *_ = reels
    job = _rendered(storage)
    csrf = _owner(browser)
    response = _post(browser, f"owner/reels/job/{job['id']}/effects/apply", {**Q, "effects": SPOT}, csrf)
    assert response.status_code == 202 and response.json()["status"] == "queued" and response.json()["step"] == "effects"
    assert runner.enqueued == [("effects", job["id"])]
    again = _post(browser, f"owner/reels/job/{job['id']}/effects/apply", {**Q, "effects": SPOT}, csrf)
    assert again.status_code == 409


def test_apply_effects_unavailable_409(reels):
    import shutil

    storage, browser, runner, *_ = reels
    job = _rendered(storage)
    shutil.rmtree(storage.root / "effects" / ".venv")
    csrf = _owner(browser)
    response = _post(browser, f"owner/reels/job/{job['id']}/effects/apply", {**Q, "effects": SPOT}, csrf)
    assert response.status_code == 409 and "venv" in response.text and runner.enqueued == []


def test_check_effects_returns_task(reels):
    storage, browser, runner, *_ = reels
    job = _rendered(storage)
    csrf = _owner(browser)
    response = _post(browser, f"owner/reels/job/{job['id']}/effects/check", {**Q, "effects": SPOT}, csrf)
    assert response.status_code == 202 and response.json() == {"task_id": "task-check"}
    assert runner.enqueued == [("check", job["id"], 1)]


def test_words_route_returns_output_timeline(reels):
    storage, browser, *_ = reels
    job = _rendered(storage)
    _owner(browser)
    data = browser("GET", f"owner/reels/job/{job['id']}/words", params=Q).json()
    assert data["duration"] > 0 and data["words"]
    assert all(0 <= w["start"] < w["end"] <= data["duration"] + 0.01 for w in data["words"])
    assert data["words"][0]["text"]


def test_check_image_serves_png_and_rejects_traversal(reels):
    storage, browser, *_ = reels
    job = _rendered(storage)
    _owner(browser)
    checks = storage.root / job["job_dir"] / "checks"
    checks.mkdir()
    (checks / "check_0.60.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    (storage.root / job["job_dir"] / "secret.png").write_bytes(b"no")
    ok = browser("GET", f"owner/reels/job/{job['id']}/check/check_0.60.png", params=Q)
    assert ok.status_code == 200 and ok.headers["content-type"] == "image/png"
    for name in ("..%2fsecret.png", "..%5Csecret.png", "secret.txt"):
        assert browser("GET", f"owner/reels/job/{job['id']}/check/{name}", params=Q).status_code in {404, 422}


def test_cancel_effects_returns_done_not_failed(reels):
    storage, browser, runner, *_ = reels
    job = _rendered(storage)
    csrf = _owner(browser)
    _post(browser, f"owner/reels/job/{job['id']}/effects/apply", {**Q, "effects": SPOT}, csrf)
    runner.cancellable.add(job["id"])
    cancelled = _post(browser, f"owner/reels/job/{job['id']}/cancel", Q, csrf)
    assert cancelled.status_code == 200
    record = cancelled.json()
    assert record["status"] == "done" and record["step"] is None and record["effects_error"] == "Cancelled by owner"
    assert record["output_path"] == job["output_path"] and record["error"] is None


def test_other_brand_job_effects_404(reels):
    storage, browser, runner, *_ = reels
    from creatoros.reels.jobs import open_job

    other_content, other_type = make_content(storage, brand="brand-other"), make_type(storage, brand="brand-other")
    clip = raw(storage, "o.mp4", brand="brand-other", seconds=1, tone_segments=[(0, 1)])
    job = open_job(storage, ProductionScope("brand-other"), content_id=other_content["id"], reel_type_id=other_type["id"], clips=[clip])
    storage.update("reel_job", job["id"], {"status": "done", "output_path": clip})
    csrf = _owner(browser)
    assert _post(browser, f"owner/reels/job/{job['id']}/effects/apply", {**Q, "effects": SPOT}, csrf).status_code == 404
    assert browser("GET", f"owner/reels/job/{job['id']}/words", params=Q).status_code == 404


# --- cut editor ----------------------------------------------------------------------------------------------------

def _segments(storage, job):
    return json.loads((storage.root / job["plan_path"]).read_text(encoding="utf-8"))["segments"]


def _trim(storage, job):
    segments = _segments(storage, job)
    return [{**segments[0], "out": round(segments[0]["out"] - 0.3, 3)}, *segments[1:]]


def test_cut_routes_require_owner_csrf(reels):
    storage, browser, runner, *_ = reels
    job = _rendered(storage)
    assert _post(browser, f"owner/reels/job/{job['id']}/cut", {**Q, "segments": _trim(storage, job)}).status_code in {401, 403}
    assert browser("GET", f"owner/reels/job/{job['id']}/source", params=Q).status_code in {401, 403}
    assert runner.enqueued == []


def test_source_lists_words_and_ai_segments(reels):
    storage, browser, *_ = reels
    job = _rendered(storage)
    _owner(browser)
    data = browser("GET", f"owner/reels/job/{job['id']}/source", params=Q).json()
    clip = data["clips"][0]
    assert clip["index"] == 0 and clip["path"] == job["clips"][0]["path"] and clip["name"] == "talk.mp4"
    assert clip["has_audio"] is True and clip["duration"] > 0 and clip["words"][0]["text"]
    assert data["segments"] == _segments(storage, job) == data["ai_segments"] and data["limit"] == 65


def test_save_cut_queues_and_double_save_409(reels):
    storage, browser, runner, *_ = reels
    job = _rendered(storage)
    csrf = _owner(browser)
    body = {**Q, "segments": _trim(storage, job)}
    first = _post(browser, f"owner/reels/job/{job['id']}/cut", body, csrf)
    assert first.status_code == 202 and first.json()["step"] == "cut" and runner.enqueued == [job["id"]]
    assert _post(browser, f"owner/reels/job/{job['id']}/cut", body, csrf).status_code == 409
    assert runner.enqueued == [job["id"]]


def test_save_cut_empty_400(reels):
    storage, browser, runner, *_ = reels
    job = _rendered(storage)
    csrf = _owner(browser)
    response = _post(browser, f"owner/reels/job/{job['id']}/cut", {**Q, "segments": []}, csrf)
    assert response.status_code == 400 and runner.enqueued == []
    assert storage.read("reel_job", job["id"])["status"] == "done"


def test_clip_stream_and_bad_index(reels):
    storage, browser, *_ = reels
    job = _rendered(storage)
    _owner(browser)
    ok = browser("GET", f"owner/reels/job/{job['id']}/clip/0", params=Q, headers={"Range": "bytes=0-99"})
    assert ok.status_code in {200, 206} and ok.headers["content-type"].startswith("video/")
    assert browser("GET", f"owner/reels/job/{job['id']}/clip/5", params=Q).status_code == 404


def test_cancel_cut_returns_done(reels):
    storage, browser, runner, *_ = reels
    job = _rendered(storage)
    csrf = _owner(browser)
    _post(browser, f"owner/reels/job/{job['id']}/cut", {**Q, "segments": _trim(storage, job)}, csrf)
    runner.cancellable.add(job["id"])
    record = _post(browser, f"owner/reels/job/{job['id']}/cancel", Q, csrf).json()
    assert record["status"] == "done" and record["step"] is None and record["edit_error"] == "Cancelled by owner"
    assert record["output_path"] == job["output_path"]


def test_rendering_cut_keeps_video_url(reels):
    storage, browser, *_ = reels
    job = _rendered(storage)
    _owner(browser)
    storage.update("reel_job", job["id"], {"status": "rendering", "step": "cut"})
    with patch("creatoros.dashboard.reels.brain_status", return_value=READY):
        row = next(j for j in browser("GET", "reels", params=Q).json()["jobs"] if j["id"] == job["id"])
    assert row["video_url"]


def test_other_brand_cut_404(reels):
    storage, browser, runner, *_ = reels
    from creatoros.reels.jobs import open_job

    other_content, other_type = make_content(storage, brand="brand-other"), make_type(storage, brand="brand-other")
    clip = raw(storage, "o.mp4", brand="brand-other", seconds=1, tone_segments=[(0, 1)])
    job = open_job(storage, ProductionScope("brand-other"), content_id=other_content["id"], reel_type_id=other_type["id"], clips=[clip])
    csrf = _owner(browser)
    assert _post(browser, f"owner/reels/job/{job['id']}/cut", {**Q, "segments": []}, csrf).status_code == 404
    for path in ("source", "clip/0"):
        assert browser("GET", f"owner/reels/job/{job['id']}/{path}", params=Q).status_code == 404


def test_timeline_route_downloads(reels):
    storage, browser, *_ = reels
    job = _rendered(storage)
    _owner(browser)
    response = browser("GET", f"owner/reels/job/{job['id']}/timeline.xml", params=Q)
    assert response.status_code == 200 and response.headers["content-type"].startswith("application/xml")
    assert "attachment" in response.headers["content-disposition"] and "<xmeml" in response.text
    from creatoros.reels.jobs import open_job

    clip = raw(storage, "o.mp4", brand="brand-other", seconds=1, tone_segments=[(0, 1)])
    other = open_job(storage, ProductionScope("brand-other"), content_id=make_content(storage, brand="brand-other")["id"],
                     reel_type_id=make_type(storage, brand="brand-other")["id"], clips=[clip])
    assert browser("GET", f"owner/reels/job/{other['id']}/timeline.xml", params=Q).status_code == 404
