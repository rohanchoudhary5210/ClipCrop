"""Backup snapshot utility (delegates to creatoros.backups)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from creatoros.backups import create_backup as _create_backup
from creatoros.storage import find_workspace_root


def create_backup(root: Path, scope: str = "data") -> Path:
    """Create a verified zip archive of data/ (or workspace) inside backups/."""
    info = _create_backup(root, scope=scope)
    return root / info["path"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a backup snapshot of CreatorOS data/.")
    parser.add_argument("--root", type=Path, default=None, help="Workspace root directory")
    parser.add_argument("--scope", default="data", choices=["data", "workspace"])
    args = parser.parse_args(argv)

    root = find_workspace_root(args.root)
    archive_path = create_backup(root, scope=args.scope)
    print(f"Backup created: {archive_path.relative_to(root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
