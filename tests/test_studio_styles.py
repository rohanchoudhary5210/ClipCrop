r"""The style guide sends AI agents to files in tools\: every path in it must exist, or they waste the run searching."""
import os
import re

import pytest

from core import downloads, paths

GUIDE = os.path.join(paths.DOCS, "studio", "STYLES.md")
TEXT = open(GUIDE, encoding="utf-8").read()


def _need(*ids):
    if not all(downloads.installed(i) for i in ids):
        pytest.skip("style libraries not installed")


def test_every_path_in_the_guide_exists():
    _need(*downloads.REPOS, "hyperframes")
    found = [p for p in re.findall(r"`((?:tools|docs)\\[^`<*]+)`", TEXT)]
    assert len(found) > 15
    assert [p for p in found if not os.path.exists(os.path.join(paths.BASE, *p.split("\\")))] == []


def test_every_named_look_exists():
    _need("opuscar", "ghosteditor")
    table = TEXT.split("## A.")[1].split("Each name is a folder")[0]
    looks = [x for x in re.findall(r"`([a-z0-9-]+)`", table)]
    assert len(looks) > 30
    assert [x for x in looks if not os.path.exists(os.path.join(paths.TOOLS, "opuscar", "styles", x, "STYLE.md"))] == []
    recipes = re.findall(r"`([a-z-]+)`", TEXT.split("SYSTEM.md`:")[1].split("Ignore their rules")[0])
    assert len(recipes) == 9
    assert [x for x in recipes if not os.path.exists(os.path.join(paths.TOOLS, "ghosteditor", "recipes", x, "SYSTEM.md"))] == []


def test_shot_groups_exist():
    _need("shotcraft")
    groups = re.findall(r"`([a-z-]+)`", TEXT.split("Groups:")[1].split("The cards are")[0])
    shots = os.path.join(paths.TOOLS, "shotcraft", "references", "shots")
    assert len(groups) == 10 and [g for g in groups if not os.path.isdir(os.path.join(shots, g))] == []


def test_agents_are_sent_to_the_guide():
    from core import ai_agent
    assert "STYLES.md" in ai_agent.prompt("x", False, studio=True)
    assert r"docs\studio\STYLES.md" in open(os.path.join(paths.BASE, "AGENTS.md"), encoding="utf-8").read()


def test_looks_read_the_library(monkeypatch, tmp_path):
    from core.studio import styles
    monkeypatch.setattr(paths, "TOOLS", str(tmp_path))
    assert styles.looks() == []
    for slug, name, group in (("b", "Beta", "Print"), ("a", "Alpha", "Print"), ("z", "Zed", "Film"), ("_template", "T", "A")):
        d = tmp_path / "opuscar" / "styles" / slug
        d.mkdir(parents=True)
        (d / "style.json").write_text('{"en": "%s", "category_en": "%s", "uses": ["News", "Tech"]}' % (name, group))
    (tmp_path / "opuscar" / "styles" / "README.md").write_text("x")
    found = styles.looks()
    assert [x["id"] for x in found] == ["z", "a", "b"] and found[0]["uses"] == "News, Tech"
    text = styles.ask_for("3 reels", found[0])
    assert text.startswith("3 reels") and r"tools\opuscar\styles\z\STYLE.md" in text
