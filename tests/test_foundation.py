"""Automated Phase 1 foundation compatibility tests for CreatorOS."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from creatoros.approval import initialize_owner
from creatoros.storage import StorageEngine
from tools.content import approve_content, set_content_status
from tools.context import switch_context
from tools.session import build_startup_context, complete_session
from tools.validate import validate_workspace


WORKSPACE_ROOT = Path(__file__).resolve().parent.parent


class CreatorOSFoundationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "CreatorOS"
        ignore_runtime = shutil.ignore_patterns(".venv", "backups", "logs", "__pycache__", ".pytest_cache", "node_modules", "dist")

        def ignore(directory: str, names: list[str]) -> set[str]:
            ignored = set(ignore_runtime(directory, names))
            if Path(directory) == WORKSPACE_ROOT:
                ignored.update({"data", "assets", "effects"})
            return ignored

        shutil.copytree(WORKSPACE_ROOT, self.root, ignore=ignore)
        (self.root / "backups").mkdir(exist_ok=True)
        (self.root / "logs").mkdir(exist_ok=True)
        # Load isolated demo records into the temp test workspace
        demo_data = self.root / "demo" / "data"
        if demo_data.is_dir():
            for src in demo_data.rglob("*.json"):
                dest = self.root / "data" / src.relative_to(demo_data)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
        # Ensure config points to demo brand/project in temp workspace
        st = StorageEngine(self.root)
        cfg = st.load_config()
        cfg["system"]["active_brand_id"] = "brand-default"
        cfg["system"]["active_project_id"] = "proj-creatoros-launch"
        cfg["governance"].update(auto_backup_on_session_end=True, max_backup_snapshots=20)
        st.save_config(cfg)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_workspace_validates_cleanly(self) -> None:
        errors = validate_workspace(self.root)
        self.assertEqual(errors, [])

    def test_human_approval_gate_blocks_unapproved_publish(self) -> None:
        with self.assertRaises(PermissionError):
            set_content_status(self.root, "cnt-20261130-001", "published")

        with self.assertRaises(PermissionError):
            set_content_status(self.root, "cnt-20261130-001", "scheduled")

    def test_human_approval_allows_scheduling_and_validates(self) -> None:
        set_content_status(self.root, "cnt-20261130-001", "review")
        owner_key = self.root.parent / "owner.pem"
        with patch("creatoros.approval._require_terminal"), patch("creatoros.approval._confirm"), patch(
            "creatoros.approval._password", return_value=b"test-only passphrase",
        ):
            initialize_owner(StorageEngine(self.root), owner_key)
            approved = approve_content(self.root, "cnt-20261130-001", approver="human-owner", owner_key=owner_key)
        self.assertEqual(approved["status"], "approved")
        self.assertTrue(approved["approval"]["approved"])

        scheduled = set_content_status(self.root, "cnt-20261130-001", "scheduled")
        self.assertEqual(scheduled["status"], "scheduled")
        self.assertEqual(validate_workspace(self.root), [])

    def test_context_switch_rejects_unknown_brand(self) -> None:
        with self.assertRaises(ValueError):
            switch_context(self.root, brand_id="brand-nonexistent")

    def test_session_startup_and_completion_persist_and_backup(self) -> None:
        ctx = build_startup_context(self.root)
        self.assertEqual(ctx["system"]["active_brand_id"], "brand-default")
        self.assertGreaterEqual(len(ctx["pending_tasks"]), 1)

        result = complete_session(
            self.root,
            summary="Verified foundation",
            next_actions=["Add real brand details"],
            feedback="Looks clean",
        )
        session_id = result["session"]["id"]
        self.assertTrue((self.root / "data" / "sessions" / f"{session_id}.json").is_file())
        self.assertIsNotNone(result["backup"])
        self.assertTrue((self.root / result["backup"]).is_file())
        self.assertEqual(validate_workspace(self.root), [])


if __name__ == "__main__":
    unittest.main()
