"""Brand, account, and project context switcher (delegates to creatoros.storage)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from creatoros.context import switch_context as _switch_context
from creatoros.errors import CreatorOSError
from creatoros.storage import StorageEngine, find_workspace_root


def switch_context(root: Path, brand_id: str | None = None, project_id: str | None = None) -> dict[str, str]:
    """Switch context while preserving the legacy exception contract."""
    try:
        return _switch_context(StorageEngine(root), brand_id=brand_id, project_id=project_id)
    except CreatorOSError as exc:
        raise ValueError(str(exc)) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show or switch active CreatorOS brand/project.")
    parser.add_argument("--root", type=Path, default=None, help="Workspace root directory")
    parser.add_argument("--brand", type=str, default=None, help="Brand ID to activate")
    parser.add_argument("--project", type=str, default=None, help="Project ID to activate")
    args = parser.parse_args(argv)

    root = find_workspace_root(args.root)
    if args.brand or args.project:
        result = switch_context(root, brand_id=args.brand, project_id=args.project)
        print(f"Active context updated: brand={result['active_brand_id']}, project={result['active_project_id']}")
    else:
        cfg = StorageEngine(root).load_config()["system"]
        print(f"Active brand: {cfg['active_brand_id']}")
        print(f"Active project: {cfg['active_project_id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
