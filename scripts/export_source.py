"""Create a source-only ClipCrop ZIP for review and publication."""

from __future__ import annotations

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


PUBLIC_FILES = (
    ".agent/rules/creatoros.md", ".github/workflows/checks.yml", ".gitignore",
    "AGENTS.md", "CLAUDE.md", "GEMINI.md", "README.md", "SETUP.md", "CONTRIBUTING.md", "SECURITY.md", "LICENSE",
    "config.example.json", "pyproject.toml", "eo.cmd",
    "dashboard/README.md", "dashboard/web/index.html", "dashboard/web/package.json",
    "dashboard/web/package-lock.json", "dashboard/web/tsconfig.json",
    "site/assets/clipcrop-dashboard.png",
)
PUBLIC_TREES = {
    "agents": {".md"}, "creatoros": {".py"}, "demo/data": {".json"},
    "docs": {".md"}, "schemas": {".json"}, "scripts": {".bat", ".ps1", ".py"},
    "site": {".css", ".html"}, "skills": {".md"}, "tests": {".py"},
    "tools": {".py"}, "workflows": {".md"}, "dashboard/web/src": {".css", ".ts", ".tsx"},
}


def export_source(root: Path, destination: Path) -> int:
    root = root.resolve()
    files = {root / name for name in PUBLIC_FILES}
    for subtree, suffixes in PUBLIC_TREES.items():
        folder = root / subtree
        if folder.resolve() != folder or not folder.is_dir():
            raise ValueError(f"Expected a regular source directory: {subtree}")
        files.update(
            path for path in folder.rglob("*")
            if path.suffix in suffixes
            and not path.name.endswith(".secret.json")
            and all(not part.startswith(".") for part in path.relative_to(folder).parts)
            and path.relative_to(root).as_posix() != "docs/TASKS.md"
        )

    members: dict[str, Path] = {}
    for path in sorted(files):
        member = path.relative_to(root).as_posix()
        if path.resolve() != path or path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a regular source file: {member}")
        if member.casefold() in members:
            raise ValueError(f"Conflicting public source path: {member}")
        members[member.casefold()] = path

    destination.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(destination, "x", compression=ZIP_DEFLATED) as archive:
        for path in members.values():
            archive.write(path, path.relative_to(root).as_posix())
    return len(members)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Path of a new ZIP file")
    args = parser.parse_args()
    try:
        count = export_source(Path(__file__).resolve().parent.parent, args.output)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Source export failed: {exc}\n")
    print(f"Exported {count} source files to {args.output}")


if __name__ == "__main__":
    main()
