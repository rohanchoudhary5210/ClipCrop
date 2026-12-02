"""Schema and referential integrity validator for CreatorOS (delegates to creatoros.storage)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from creatoros.schemas import ENTITY_SPECS
from creatoros.storage import StorageEngine, find_workspace_root


def validate_workspace(root: Path) -> list[str]:
    """Validate all data files against schemas and check cross-entity integrity."""
    return StorageEngine(root).validate_all()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate CreatorOS JSON data and schemas.")
    parser.add_argument("--root", type=Path, default=None, help="Workspace root directory")
    args = parser.parse_args(argv)

    root = find_workspace_root(args.root)
    storage = StorageEngine(root)
    errors = storage.validate_all()
    if errors:
        print(f"Validation FAILED with {len(errors)} error(s):")
        for err in errors:
            print(f"  - {err}")
        return 1

    counts = {name: len(storage.list(name, include_archived=True)) for name in ENTITY_SPECS}
    summary = ", ".join(f"{k}={v}" for k, v in counts.items())
    print(f"Validation PASSED ({summary}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
