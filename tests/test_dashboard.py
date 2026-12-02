"""Exercise the local HTTPS authorization boundary with isolated workspace data."""

from __future__ import annotations

import asyncio
import base64
import json
import socket
import ssl
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen
from unittest.mock import patch

import pytest

from creatoros.approval import content_hash, has_current_approval, initialize_owner
from creatoros.errors import LifecycleError
from creatoros.lifecycle import create_content, transition_content, update_content
from creatoros.production import ProductionScope
from test_production import production_workspace

ORIGIN = "https://127.0.0.1:8420"
PASSPHRASE = "test dashboard owner passphrase"
SCOPE = {"brand_id": "brand-fixture", "project_id": "proj-fixture", "account_id": "acc-fixture"}


@pytest.fixture
def dashboard(production_workspace, tmp_path):
    pytest.importorskip("fastapi")
    httpx = pytest.importorskip("httpx")
    from creatoros.dashboard.app import create_app
    from creatoros.dashboard.auth import AgentAccess

    storage = production_workspace
    key = tmp_path / "dashboard-owner.pem"
    with patch("creatoros.approval._require_terminal"), patch("creatoros.approval._confirm"), patch(
        "creatoros.approval._password", return_value=PASSPHRASE.encode(),
    ):
        initialize_owner(storage, key)

    token = "test-only-agent-authorization-token"
    agent = AgentAccess.from_token(token, ProductionScope(**SCOPE))
    now = [100.0]
    app = create_app(storage.root, owner_key=key, agent=agent, clock=lambda: now[0])

    def browser(*, peer="127.0.0.1", origin=ORIGIN, application=app):
        cookies = httpx.Cookies()

        def request(method, path, **kwargs):
            async def send():
                transport = httpx.ASGITransport(app=application, client=(peer, 45700))
                async with httpx.AsyncClient(transport=transport, base_url=origin, cookies=cookies) as client:
                    response = await client.request(method, path if path.startswith("/") else "/api/" + path, **kwargs)
                    cookies.update(client.cookies)
                    for expired in response.cookies.jar:
                        if expired.is_expired():
                            cookies.delete(expired.name)
                    for header in response.headers.get_list("set-cookie"):
                        if "Max-Age=0" in header:
                            cookies.delete(header.split("=", 1)[0])
                    return response
            return asyncio.run(send())
        return request

    return storage, browser, now, token


def _login(browser):
    response = browser("GET", "session")
    bootstrap = response.json()["csrf"]
    response = _post(browser, "session/unlock", {"password": PASSPHRASE}, bootstrap)
    assert response.status_code == 200, response.text
    return response


def _post(browser, path, data, csrf=None, **headers):
    request_headers = {"Origin": ORIGIN, **headers}
    if csrf is not None:
        request_headers["X-CSRF-Token"] = csrf
    return browser("POST", path, json=data, headers=request_headers)


def _review(storage, title="Joinery lesson", *, project="proj-fixture", account="acc-fixture", brand="brand-fixture"):
    content = create_content(storage, brand_id=brand, account_id=account, project_id=project, title=title,
                             platform=storage.read("account", account)["platform"], body="Mark the cut first.")
    return transition_content(storage, content["id"], "review")


def _prepare(browser, csrf, content, action="approve"):
    response = _post(browser, "owner/approval/prepare", {**SCOPE, "content_id": content["id"], "action": action}, csrf)
    assert response.status_code == 200, response.text
    return response.json()


def _commit(browser, csrf, challenge, **overrides):
    return _post(browser, "owner/approval/commit", {
        "challenge": challenge["challenge"], "confirmation": challenge["confirmation"], **overrides,
    }, csrf)


def test_loopback_transport_exact_host_origin_and_json(dashboard):
    from creatoros.dashboard.app import create_app

    storage, browser, _, _ = dashboard
    get = browser()
    assert get("GET", "session").status_code == 200
    assert "frame-ancestors 'none'" in get("GET", "session").headers["content-security-policy"]
    assert browser(peer="192.0.2.10")("GET", "session").status_code == 403
    assert browser(origin="http://127.0.0.1:8420")("GET", "session").status_code == 403
    assert get("GET", "session", headers={"Host": "127.0.0.1:8421"}).status_code == 403
    for origin in (None, "null", "https://localhost:8420", "https://127.0.0.1:8421", "https://foreign.example"):
        assert get("POST", "session/unlock", json={"password": PASSPHRASE},
                   headers={} if origin is None else {"Origin": origin}).status_code == 403
    assert get("POST", "session/unlock", data={"password": PASSPHRASE}, headers={"Origin": ORIGIN}).status_code == 415
    preflight = get("OPTIONS", "session/unlock", headers={"Origin": "https://foreign.example"})
    assert "access-control-allow-origin" not in preflight.headers
    wrong_dist = browser(application=create_app(storage.root, assets_dir=storage.root))
    assert wrong_dist("GET", "/assets/evidence.md").status_code == 404


def test_credentials_cookie_flags_csrf_expiration_and_logout(dashboard):
    _, browser, now, _ = dashboard
    client = browser()
    assert client("GET", "workspace").status_code == 401
    assert _post(client, "owner/brand", {"name": "Should fail"}).status_code == 401
    assert _post(client, "session/lock", {}).status_code == 401
    assert _post(client, "session/unlock", {"password": PASSPHRASE}, "forged").status_code == 403
    bootstrap = client("GET", "session").json()["csrf"]
    assert _post(client, "session/unlock", {"password": PASSPHRASE}).status_code == 403
    assert _post(browser(), "session/unlock", {"password": PASSPHRASE}, bootstrap).status_code == 403
    malformed = _post(client, "session/unlock", {"password": {"secret": PASSPHRASE}}, bootstrap)
    assert malformed.status_code == 422 and PASSPHRASE not in malformed.text
    assert _post(client, "session/unlock", {"password": "incorrect"}, bootstrap).status_code == 401
    assert _post(client, "session/unlock", {"password": PASSPHRASE}, bootstrap).status_code == 429
    now[0] += 2
    login = _login(client)
    cookie = next(value for value in login.headers.get_list("Set-Cookie") if value.startswith("__Host-creatoros-owner="))
    assert all(value in cookie.lower() for value in ("httponly", "secure", "samesite=strict", "path=/"))
    assert "domain=" not in cookie.lower()
    csrf = login.json()["csrf"]
    assert csrf != bootstrap and client("GET", "workspace").status_code == 200
    assert _post(client, "owner/brand", {"name": "Should fail"}, bootstrap).status_code == 403
    assert _post(client, "session/lock", {}).status_code == 403
    assert _post(client, "session/lock", {}, csrf).status_code == 200
    assert client("GET", "workspace").status_code == 401
    csrf = _login(client).json()["csrf"]
    now[0] += 901
    assert _post(client, "owner/brand", {"name": "Expired"}, csrf).status_code == 401
    assert client("GET", "session").json()["unlocked"] is False


def test_agent_scope_role_and_workspace_boundary(dashboard, tmp_path):
    from creatoros.dashboard.app import create_app

    storage, browser, _, token = dashboard
    content = _review(storage)
    _review(storage, "Other account", account="acc-alt")
    _review(storage, "Other project", project="proj-sibling")
    _review(storage, "Other brand", brand="brand-other", project="proj-other", account="acc-other")
    authorization = {"Authorization": "Bearer " + token}
    agent = browser()
    rows = agent("GET", "view/review", headers=authorization).json()["content"]
    assert [row["id"] for row in rows] == [content["id"]]
    metadata = agent("GET", "workspace", headers=authorization).json()
    assert [row["id"] for row in metadata["accounts"]] == ["acc-fixture"]
    assert agent("GET", "view/review?account_id=acc-alt", headers=authorization).status_code == 403
    assert agent("GET", "view/review?brand_id=brand-other", headers=authorization).status_code == 403
    assert agent("GET", "view/memory", headers=authorization).status_code == 403
    assert agent("GET", "session", headers=authorization).status_code == 403
    assert _post(agent, "session/unlock", {"password": PASSPHRASE}, **authorization).status_code == 403
    assert _post(agent, "owner/approval/prepare", {**SCOPE, "content_id": content["id"], "action": "approve"}, **authorization).status_code == 403
    owner = browser()
    login = _login(owner)
    csrf = login.json()["csrf"]
    assert owner("GET", "workspace", headers=authorization).status_code == 401
    assert _post(owner, "owner/approval/prepare", {**SCOPE, "content_id": content["id"], "action": "approve"}, csrf, **authorization).status_code == 403
    wrong_scope = {**SCOPE, "account_id": "acc-alt", "content_id": content["id"], "action": "approve"}
    assert _post(owner, "owner/approval/prepare", wrong_scope, csrf).status_code == 404
    raw = next(value for value in login.headers.get_list("set-cookie") if value.startswith("__Host-creatoros-owner="))
    second_workspace = tmp_path / "second"
    second_workspace.mkdir()
    response = browser(application=create_app(second_workspace))("GET", "workspace", headers={"Cookie": raw.split(";", 1)[0]})
    assert response.status_code == 401


def test_review_preview_approval_revocation_and_replay(dashboard):
    storage, browser, _, _ = dashboard
    content = _review(storage)
    client = browser()
    csrf = _login(client).json()["csrf"]
    challenge = _prepare(client, csrf, content)
    assert challenge["sha256"] == content_hash(storage, content)
    assert challenge["deliverables"]["body"] == content["body"]
    assert _commit(client, csrf, challenge, confirmation="APPROVE something else").status_code == 400
    assert _commit(client, csrf, challenge).status_code == 409
    assert not has_current_approval(storage, storage.read("content", content["id"]))
    challenge = _prepare(client, csrf, content)
    approved = _commit(client, csrf, challenge, notes="Reviewed against the fixture.").json()
    assert has_current_approval(storage, approved)
    assert _commit(client, csrf, challenge).status_code == 409
    revoke = _prepare(client, csrf, approved, action="revoke")
    assert _commit(client, csrf, revoke).json()["status"] == "review"
    assert {event["event"] for event in storage.list("approval_event")} == {"granted", "revoked"}
    assert not has_current_approval(storage, storage.read("content", content["id"]))
    assert storage.validate_all() == []


def test_stale_deliverables_and_asset_bytes_expire_confirmation(dashboard):
    storage, browser, now, _ = dashboard
    content = _review(storage)
    client = browser()
    csrf = _login(client).json()["csrf"]
    challenge = _prepare(client, csrf, content)
    content = update_content(storage, content["id"], {"body": "Use a depth stop."})
    assert _commit(client, csrf, challenge).status_code == 409
    content = update_content(storage, content["id"], {"asset_paths": ["assets/evidence.md"]})
    challenge = _prepare(client, csrf, content)
    (storage.root / "assets/evidence.md").write_text("Changed evidence bytes.", encoding="utf-8")
    assert _commit(client, csrf, challenge).status_code == 409
    challenge = _prepare(client, csrf, content)
    now[0] += 121
    assert _commit(client, csrf, challenge).status_code == 409
    assert not storage.list("approval_event")


def test_session_rotation_spends_old_challenges(dashboard):
    storage, browser, _, _ = dashboard
    content = _review(storage)
    original = browser()
    csrf = _login(original).json()["csrf"]
    challenge = _prepare(original, csrf, content)
    replacement = browser()
    other_csrf = _login(replacement).json()["csrf"]
    assert _commit(original, csrf, challenge).status_code == 401
    assert _commit(replacement, other_csrf, challenge).status_code == 409


def test_browser_api_workflow_preserves_local_reports_and_revision_guards(dashboard):
    storage, browser, _, _ = dashboard
    client = browser()
    csrf = _login(client).json()["csrf"]

    def post(path, values, status=200):
        response = _post(client, "owner/" + path, values, csrf)
        assert response.status_code == status, response.text
        return response.json()

    brand = post("brand", {"name": "Fixture press", "tone": ["clear"]}, 201)
    account = post("account", {"brand_id": brand["id"], "platform": "linkedin", "handle": "@fixturepress"}, 201)
    project = post("project", {"brand_id": brand["id"], "name": "Workbench"}, 201)
    scope = {"brand_id": brand["id"], "project_id": project["id"], "account_id": account["id"]}
    draft = post("content", {**scope, "title": "Workbench jigs", "body": "Show the stop block."}, 201)
    item_path = "content/" + draft["id"]
    post(item_path + "/status", {**scope, "revision": draft["revision"], "status": "published"}, 422)
    review = post(item_path + "/status", {**scope, "revision": draft["revision"], "status": "review"})
    event = post("calendar", {**scope, "content_id": draft["id"], "at": "2026-12-01T17:00:00Z"}, 201)
    slot = {**scope, "revision": event["revision"], "action": "confirm"}
    post("calendar/" + event["id"], slot, 409)
    challenge = post("approval/prepare", {**scope, "content_id": draft["id"], "action": "approve"})
    assert _commit(client, csrf, challenge).status_code == 200
    confirmed = post("calendar/" + event["id"], slot)
    assert confirmed["status"] == "confirmed"
    current = storage.read("content", draft["id"])
    post(item_path + "/edit", {**scope, "revision": review["revision"], "title": "Stale edit"}, 409)
    edited = post(item_path + "/edit", {
        **scope, "revision": current["revision"], "title": current["title"], "body": "Change the shot order.",
    })
    assert edited["status"] == "review" and not has_current_approval(storage, edited)
    assert any(event["event"] == "revoked" for event in storage.list("approval_event"))
    scope_query = "&".join(f"{name}={value}" for name, value in scope.items())
    assert client("GET", f"view/calendar?{scope_query}").json()["calendar"][0]["effective_status"] == "needs_review"

    memory = post("memory", {**scope, "kind": "preference", "scope": "project",
                              "summary": "Prefer close-ups", "evidence": "Owner confirmed close-ups."}, 201)
    assert client("GET", f"view/memory?{scope_query}&goal=close-ups").json()["memories"][0]["id"] == memory["id"]
    work = post("task", {**scope, "title": "Review the revised copy", "workflow": "drafting", "deliverables": [draft["id"]]}, 201)
    task_path = f"task/{work['id']}"
    post(task_path, {**scope, "revision": work["revision"], "status": "completed"}, 409)
    work = post(task_path, {**scope, "revision": work["revision"], "status": "review"})
    assert post(task_path, {**scope, "revision": work["revision"], "status": "completed"})["status"] == "completed"

    report = post("publication-report", {**scope, "content_id": draft["id"], "owner_report": "Fixture post already shared.",
                                        "post_id": "fixture-post"}, 201)
    snapshot = post("performance", {**scope, "publication_report_id": report["id"], "source": "assets/evidence.md",
        "window_start": "2026-12-01T17:00:00Z", "window_end": "2026-12-02T17:00:00Z",
        "captured_at": "2026-12-02T19:00:00Z", "metrics": {"clicks": 0}}, 201)
    assert snapshot["metrics"] == {"clicks": 0}
    assert storage.read("content", draft["id"])["status"] == "review"
    assert storage.validate_all() == []


def test_dashboard_setup_state_only_reports_owner_readiness(dashboard, tmp_path):
    from creatoros.dashboard.app import create_app

    storage, browser, _, _ = dashboard
    unlocked = browser()("GET", "session").json()
    assert unlocked["unlocked"] is False
    assert unlocked["owner_enrolled"] is True
    assert unlocked["owner_key_configured"] is True
    assert unlocked["owner_key_available"] is True
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    readonly = browser(application=create_app(fresh))("GET", "session").json()
    assert readonly["owner_enrolled"] is False
    assert readonly["owner_key_available"] is False
    assert str(tmp_path) not in str(unlocked)


def test_history_and_asset_previews_check_scope_revision_and_review_hash(dashboard):
    storage, browser, _, token = dashboard
    original = _review(storage)
    client = browser()
    csrf = _login(client).json()["csrf"]
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/iZUAAAAASUVORK5CYII=")
    (storage.root / "assets/cover.png").write_bytes(png)
    (storage.root / "assets/fake.png").write_text("<html>Unexpected file type</html>", encoding="utf-8")
    path = f"owner/content/{original['id']}"
    edit = {
        **SCOPE, "revision": original["revision"], "title": original["title"], "body": "Use a wider stop block.",
        "asset_paths": ["assets/cover.png", "assets/evidence.md", "assets/fake.png"],
    }
    assert _post(client, path + "/edit", {**edit, "asset_paths": ["config.json"]}, csrf).status_code == 400
    updated = _post(client, path + "/edit", edit, csrf)
    assert updated.status_code == 200, updated.text
    revision = updated.json()["revision"]

    def get(suffix, **override):
        return client("GET", f"{path}/{suffix}?" + urlencode({**SCOPE, "revision": revision, **override}))

    response = get("history")
    assert response.status_code == 200, response.text
    assert response.json()["versions"][0]["copy"]["body"] == original["body"]
    assert get("history", revision=original["revision"]).status_code == 409
    assert get("history", account_id="acc-alt").status_code == 404
    agent = browser()
    unauthorized = agent("GET", f"{path}/asset/0?revision={revision}", headers={"Authorization": f"Bearer {token}"})
    assert unauthorized.status_code == 403
    assert browser()("GET", f"{path}/history?revision={revision}").status_code == 401
    assert get("asset/0").json()["image"].startswith("data:image/png;base64,")
    assert "half-lap" in get("asset/1").json()["text"]
    assert get("asset/2").status_code == 400
    assert get("asset/-1").status_code == 404
    assert get("asset/0", account_id="acc-alt").status_code == 404

    challenge = _prepare(client, csrf, updated.json())
    assert get("asset/1", sha256=challenge["assets"][1]["sha256"]).status_code == 200
    (storage.root / "assets/evidence.md").write_text("Changed after review opened.", encoding="utf-8")
    assert get("asset/1", sha256=challenge["assets"][1]["sha256"]).status_code == 409
    assert _commit(client, csrf, challenge).status_code == 409
    assert not storage.list("approval_event")


def test_owner_can_archive_an_account_and_keep_its_linked_history(dashboard):
    storage, browser, _, token = dashboard
    owner = browser()
    csrf = _login(owner).json()["csrf"]
    account = next(row for row in owner("GET", "workspace").json()["accounts"] if row["id"] == SCOPE["account_id"])
    path = f"owner/account/{account['id']}/archive"
    payload = {"brand_id": account["brand_id"], "revision": account["revision"]}
    assert _post(browser(), path, payload).status_code == 401
    assert _post(browser(), path, payload, Authorization=f"Bearer {token}").status_code == 403
    assert _post(owner, path, payload).status_code == 403
    assert _post(owner, path, {**payload, "brand_id": "brand-other"}, csrf).status_code == 400
    assert _post(owner, path, {**payload, "revision": account["revision"] + 1}, csrf).status_code == 409

    content = _review(storage)
    assert _commit(owner, csrf, _prepare(owner, csrf, content)).status_code == 200
    plan = {"content_id": content["id"], "at": "2026-12-01T17:00:00Z"}
    tentative = _post(owner, "owner/calendar", {**SCOPE, **plan}, csrf)
    assert tentative.status_code == 201, tentative.text
    slot_path = f"owner/calendar/{tentative.json()['id']}"
    confirmed = _post(owner, slot_path, {**SCOPE, "revision": tentative.json()["revision"], "action": "confirm"}, csrf)
    assert confirmed.status_code == 200, confirmed.text
    report = _post(owner, "owner/publication-report", {
        **SCOPE, "content_id": content["id"], "owner_report": "Previously posted a test copy.", "post_id": "fixture-archive",
    }, csrf)
    assert report.status_code == 201, report.text
    before = storage.read("content", content["id"])
    revisions = storage.list("content_revision", content_id=content["id"])

    archived = _post(owner, path, payload, csrf)
    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "archived" and archived.json()["archived"]
    assert _post(owner, path, payload, csrf).status_code == 409
    assert storage.read("account", account["id"]) == archived.json()
    assert {row["id"] for row in owner("GET", "workspace").json()["accounts"]} == {"acc-alt", "acc-other"}
    assert storage.read("content", content["id"]) == before
    assert storage.list("content_revision", content_id=content["id"]) == revisions
    assert has_current_approval(storage, before)

    all_accounts = {key: value for key, value in SCOPE.items() if key != "account_id"}
    query = urlencode(all_accounts)
    assert owner("GET", f"view/content?{query}").json()["content"][0]["id"] == content["id"]
    assert owner("GET", f"view/performance?{query}").json()["reports"][0]["id"] == report.json()["id"]
    slot = owner("GET", f"view/calendar?{query}").json()["calendar"][0]
    assert slot["status"] == "confirmed" and slot["effective_status"] == "needs_review"
    assert _post(owner, "owner/calendar", {**all_accounts, **plan}, csrf).status_code == 409
    assert _post(owner, slot_path, {**all_accounts, "revision": slot["revision"], "action": "confirm"}, csrf).status_code == 409
    cancelled = _post(owner, slot_path, {
        **all_accounts, "revision": slot["revision"], "action": "cancel", "note": "Destination retired.",
    }, csrf)
    assert cancelled.status_code == 200, cancelled.text
    with pytest.raises(LifecycleError, match="Account .* is unavailable"):
        transition_content(storage, content["id"], "scheduled")
    assert storage.validate_all() == []


def test_research_capture_review_and_idea_selection(dashboard):
    storage, browser, _, _ = dashboard
    client = browser()
    csrf = _login(client).json()["csrf"]
    evidence = {"source": "assets/evidence.md", "claim": "The fixture uses a half-lap."}
    body = {**SCOPE, "topic": "Joinery", "summary": "Study a workshop setup.", "evidence": [evidence]}
    assert _post(client, "owner/research", body).status_code == 403
    assert _post(client, "owner/research", {**body, "evidence": [{**evidence, "source": "missing.txt"}]}, csrf).status_code == 400
    captured = _post(client, "owner/research", body, csrf)
    assert captured.status_code == 201, captured.text
    finding = captured.json()
    idea = _post(client, "owner/idea", {**SCOPE, "title": "Show a stop block", "angle": "A close-up of the jig."}, csrf).json()
    selection = {**SCOPE, "revision": idea["revision"], "research_ids": [finding["id"]], "note": "Use the verified finding."}
    assert _post(client, f"owner/idea/{idea['id']}/select", selection, csrf).status_code == 409
    review = {**SCOPE, "revision": finding["revision"], "outcome": "reviewed", "note": "Checked the fixture evidence."}
    reviewed = _post(client, f"owner/research/{finding['id']}/review", review, csrf)
    assert reviewed.status_code == 200, reviewed.text
    assert _post(client, f"owner/research/{finding['id']}/review", review, csrf).status_code == 409
    selected = _post(client, f"owner/idea/{idea['id']}/select", selection, csrf)
    assert selected.status_code == 200, selected.text
    assert selected.json()["research_ids"] == [finding["id"]]
    assert storage.validate_all() == []


def test_csv_import_uses_publication_scope_and_rejects_invalid_rows_without_writes(dashboard):
    storage, browser, _, _ = dashboard
    item = _review(storage)
    client = browser()
    csrf = _login(client).json()["csrf"]
    report = _post(client, "owner/publication-report", {**SCOPE, "content_id": item["id"],
        "owner_report": "Manual fixture.", "post_id": "fixture-csv"}, csrf).json()
    values = {
        **SCOPE, "publication_report_id": report["id"], "source": "assets/evidence.md",
        "window_start": "2026-12-01T17:00:00Z", "window_end": "2026-12-02T17:00:00Z",
        "captured_at": "2026-12-02T19:00:00Z",
    }
    path = "owner/performance/import"
    for text in ("metric,wrong\nlikes,1", "metric,count\nlikes,-1", "metric,count\nlikes,3\nlikes,4",
                 "metric,count\nunknown,1", 'metric,count\n"unclosed,2', "metric,count\nlikes,1,2"):
        assert _post(client, path, {**values, "csv_text": text}, csrf).status_code == 400
    assert not storage.list("analytics")
    response = _post(client, path, {**values, "csv_text": "\ufeffmetric,count\r\nClicks,0\r\nLikes,120\r\n"}, csrf)
    assert response.status_code == 201, response.text
    assert response.json()["metrics"] == {"clicks": 0, "likes": 120}
    duplicate = _post(client, path, {**values, "csv_text": "metric,count\nlikes,120\nclicks,0"}, csrf)
    assert duplicate.json()["id"] == response.json()["id"]
    assert _post(client, path, {**values, "account_id": "acc-alt", "csv_text": "metric,count\nlikes,1"}, csrf).status_code == 400
    assert len(storage.list("analytics")) == 1


def test_dashboard_launcher_serves_real_loopback_tls(dashboard, tmp_path):
    from creatoros.dashboard.tls import initialize_tls
    from creatoros.errors import ValidationError

    pytest.importorskip("uvicorn")
    storage, _, _, _ = dashboard
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!DOCTYPE html><title>CreatorOS</title>", encoding="utf-8")
    (dist / "assets/example.js").write_text("console.log('fixture');", encoding="utf-8")
    certificates = initialize_tls(storage.root)
    with pytest.raises(ValidationError, match="already exist"):
        initialize_tls(storage.root)
    context = ssl.create_default_context(cafile=certificates["ca"])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    config = storage.load_config()
    config["dashboard"]["api_port"] = port
    storage.save_config(config)
    origin = f"https://127.0.0.1:{port}"
    log_path = tmp_path / "dashboard.log"
    with log_path.open("wb") as log:
        server = subprocess.Popen([
            sys.executable, "-m", "creatoros.dashboard", "--workspace", str(storage.root), "serve",
            "--web-dist", str(dist),
        ], stdout=log, stderr=log)
        try:
            for _ in range(80):
                try:
                    with urlopen(origin + "/api/session", context=context, timeout=1) as response:
                        payload = json.load(response)
                    break
                except (URLError, TimeoutError):
                    if server.poll() is not None:
                        pytest.fail(log_path.read_text(encoding="utf-8"))
                    time.sleep(0.1)
            else:
                pytest.fail(log_path.read_text(encoding="utf-8"))
            assert payload["unlocked"] is False and payload["owner_key_configured"] is False
            with urlopen(origin + "/", context=context, timeout=2) as response:
                assert b"CreatorOS" in response.read()
            with urlopen(origin + "/assets/example.js", context=context, timeout=2) as response:
                assert b"fixture" in response.read()
        finally:
            server.terminate()
            server.wait(timeout=10)
