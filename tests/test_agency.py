"""Agency briefs, scoped task handoffs, and the owner-review boundary."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

from creatoros.agency import build_brief, queue_work
from creatoros.cli import main
from creatoros.errors import LifecycleError, ValidationError
from creatoros.lifecycle import create_content
from creatoros.memory import add_memory
from creatoros.storage import StorageEngine
from creatoros.tasks import complete_task, update_task

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def agency_workspace(tmp_path: Path) -> Path:
    root = tmp_path / "Agency"
    root.mkdir()
    for folder in ("agents", "skills", "workflows", "schemas"):
        shutil.copytree(WORKSPACE_ROOT / folder, root / folder)
    (root / "assets").mkdir()
    config = json.loads((WORKSPACE_ROOT / "config.json").read_text(encoding="utf-8"))
    config["system"].update(active_brand_id="", active_project_id="")
    StorageEngine(root).save_config(config)
    return root


def test_agency_workflow_from_onboarding_to_manual_handoff(agency_workspace: Path, capsys) -> None:
    root = agency_workspace
    storage = StorageEngine(root)

    def run(*arguments: str, expected: int = 0):
        assert main(["--root", str(root), "--json", *arguments]) == expected
        return json.loads(capsys.readouterr().out)

    def queue(workflow: str, title: str, deliverable: str, depends_on: str | None = None) -> dict:
        dependency = ("--depends-on", depends_on) if depends_on else ()
        return run("agency", "queue", workflow, "--title", title, "--deliverable", deliverable, *dependency)

    assert [item["id"] for item in run("agency", "list")] == [
        "onboarding", "research", "ideas", "drafting", "review", "calendar", "publication", "performance", "reel",
    ]
    assert run("agency", "brief", "onboarding")["missing_inputs"] == []
    assert run("agency", "brief", "drafting")["missing_inputs"] == ["brand", "account"]
    assert not (root / "data").exists()
    onboarding = queue("onboarding", "Confirm furniture brand", "brand-lab")
    run("profile", "create", "--id", "brand-lab", "--name", "Lab Furniture", "--audience", "Designers",
        "--pillars", "Workshop,Materials", "--style-rule", "Use concrete details, even in hooks",
        "--sample-hook", "Look at the joints first.")
    updated = run("profile", "update", "brand-lab", "--tone", "direct", "--avoid-phrase", "game changer")
    assert updated["voice"] == {
        "tone": ["direct"], "style_rules": ["Use concrete details, even in hooks"],
        "sample_hooks": ["Look at the joints first."], "avoid_phrases": ["game changer"],
    }
    account = run("account", "create", "--id", "acc-lab", "--brand", "brand-lab", "--platform", "linkedin", "--handle", "@lab",
                  "--max-chars", "1800", "--hashtag-limit", "3", "--posting-cadence", "Weekly")
    project = run("project", "create", "--brand", "brand-lab", "--name", "Workshop launch", "--goal", "Feature joinery")
    run("context", "switch", "--brand", "brand-lab", "--project", project["id"])
    run("task", "complete", onboarding["id"])

    research = queue("research", "Inspect owner-provided workshop notes", "assets/source-notes.md", onboarding["id"])
    assert run("task", "complete", research["id"], expected=1)["error"] == "LifecycleError"
    (root / "assets/source-notes.md").write_text("Test fixture. Owner-supplied note about the photographed joints.\n", encoding="utf-8")
    run("task", "complete", research["id"])

    idea = run("idea", "create", "--brand", "brand-lab", "--project", project["id"], "--title", "Detail the joints",
               "--angle", "Show one real joint in the build", "--platforms", "linkedin")
    ideas = queue("ideas", "Capture the selected angle", idea["id"], research["id"])
    run("task", "complete", ideas["id"])

    brief = run("agency", "brief", "drafting")
    assert brief["scope"] == {"brand_id": "brand-lab", "project_id": project["id"], "account_id": account["id"]}
    assert brief["account"]["constraints"] == {"max_chars": 1800, "hashtag_limit": 3}
    assert brief["account"]["posting_cadence"] == "Weekly"
    assert [doc["kind"] for doc in brief["documents"]] == ["agent", "skill", "skill", "workflow"]
    content = run("content", "create", "--brand", "brand-lab", "--account", account["id"], "--project", project["id"],
                  "--platform", "linkedin", "--title", "A joint in the workshop", "--body", "Look at how the joint is fitted.",
                  "--caption", "Details from the workshop", "--cta", "What detail would you like to see next?")
    draft = queue("drafting", "Prepare script and caption", content["id"], ideas["id"])
    dependencies = run("agency", "brief", "drafting")["pending_tasks"][0]["dependencies"]
    assert dependencies[0]["id"] == ideas["id"] and dependencies[0]["expected_deliverables"] == [idea["id"]]
    assert run("task", "complete", draft["id"], expected=1)["error"] == "LifecycleError"
    run("task", "update", draft["id"], "--status", "review")
    run("task", "complete", draft["id"])
    assert storage.read("content", content["id"])["status"] == "scripting"

    review = queue("review", "Request owner review", content["id"], draft["id"])
    run("content", "transition", content["id"], "review")
    run("task", "complete", review["id"])
    assert run("content", "transition", content["id"], "scheduled", expected=1)["error"] == "LifecycleError"
    assert run("content", "transition", content["id"], "approved", expected=1)["error"] == "ApprovalRequiredError"

    # Synthetic owner confirmation in this isolated workspace exercises the existing Phase 2 boundary.
    key_path = root.parent / "test-owner.pem"
    with patch("creatoros.approval._require_terminal"), patch("creatoros.approval._confirm"), patch(
        "creatoros.approval._password", return_value=b"test-only passphrase",
    ):
        run("approval", "enroll-owner", "--key", str(key_path))
        run("content", "approve", content["id"], "--by", "Test owner", "--key", str(key_path))
    calendar = queue("calendar", "Record an approved slot", content["id"], review["id"])
    run("content", "update", content["id"], "--scheduled-for", "2027-01-05T12:00:00+05:30")
    run("content", "transition", content["id"], "scheduled")
    run("task", "complete", calendar["id"])

    publication = queue("publication", "Collect the owner's manual publication report", "assets/publication.md", calendar["id"])
    assert run("content", "transition", content["id"], "published", expected=1)["error"] == "LifecycleError"
    assert run("task", "complete", publication["id"], expected=1)["error"] == "LifecycleError"
    (root / "assets/publication.md").write_text("Test fixture only. Owner-reported URL https://example.test/post.\n", encoding="utf-8")
    run("task", "complete", publication["id"])
    performance = queue("performance", "Collect a reported metric export", "assets/performance.csv", publication["id"])
    assert run("task", "complete", performance["id"], expected=1)["error"] == "LifecycleError"
    (root / "assets/performance.csv").write_text("source,metric,value\nTest fixture,impressions,4\n", encoding="utf-8")
    assert run("task", "complete", performance["id"])["status"] == "completed"
    assert storage.read("content", content["id"])["status"] == "scheduled"
    assert all(not storage.list(kind) for kind in ("research", "analytics", "agent_activity"))
    assert storage.validate_all() == []


def test_agency_brief_limits_scope_and_keeps_workflow_reads_pure(agency_workspace: Path) -> None:
    storage = StorageEngine(agency_workspace)
    for brand_id in ("brand-one", "brand-two"):
        storage.create("brand", {
            "id": brand_id, "name": brand_id, "tagline": "", "target_audience": "Audience", "pillars": ["Design"],
            "voice": {"tone": ["plain"], "style_rules": [], "avoid_phrases": []}, "status": "active",
        })
    for account_id, brand in (("acc-one", "brand-one"), ("acc-extra", "brand-one"), ("acc-two", "brand-two")):
        storage.create("account", {"id": account_id, "brand_id": brand, "platform": "x", "handle": account_id, "status": "active"})
    project = storage.create("project", {"name": "Private project", "brand_id": "brand-two", "goal": "", "status": "active"})
    add_memory(storage, scope="brand", brand_id="brand-two", summary="Private voice from another brand")
    other_task = queue_work(storage, "drafting", title="Another account", deliverables=["assets/other.txt"], account_id="acc-extra")
    queue_work(storage, "drafting", title="Requested account", deliverables=["assets/ours.txt"], account_id="acc-one")

    before = storage.load_all_entities()
    brief = build_brief(storage, "drafting", account_id="acc-one")
    assert brief["scope"] == {"brand_id": "brand-one", "project_id": None, "account_id": "acc-one"}
    assert [item["title"] for item in brief["pending_tasks"]] == ["Requested account"]
    assert all("Private voice" not in item["summary"] for item in brief["memories"])
    assert build_brief(storage, "drafting", brand_id="brand-one")["missing_inputs"] == ["account"]
    with pytest.raises(ValidationError, match="must belong"):
        build_brief(storage, "drafting", project_id=project["id"], account_id="acc-one")
    with pytest.raises(ValidationError, match="outside its scope"):
        queue_work(storage, "drafting", title="Wrong dependency", deliverables=["assets/ours.txt"],
                   account_id="acc-one", dependencies=[other_task["id"]])
    assert before == storage.load_all_entities()

    wrong_draft = create_content(storage, brand_id="brand-one", account_id="acc-extra",
                                 title="Other account's draft", platform="x", body="Fixture body.")
    handoff = queue_work(storage, "drafting", title="Conflict", deliverables=[wrong_draft["id"]], account_id="acc-one")
    update_task(storage, handoff["id"], {"status": "review"})
    with pytest.raises(LifecycleError, match="missing required deliverable"):
        complete_task(storage, handoff["id"])
