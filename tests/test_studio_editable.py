"""An animation the Studio can read is one Rohan can drag: ClipCrop writes its target out in full."""
import glob
import json
import os
import subprocess

import pytest

from core import downloads, paths
from core.studio import editable
from core.studio import session as S

SCENE = """<template id="scene01-template">
  <div data-composition-id="scene01"><div class="plate">const S = "text", not code</div>
    <script>
      (function () {
        const S = '[data-composition-id="scene01"] ', D = 2.9;
        const q = (s) => '[data-composition-id="scene01"] ' + s;
        const tl = gsap.timeline({ paused: true });
        tl.fromTo(S + ".plate", { y: 20 }, { y: 0, duration: 0.34 }, 0);
        tl.to([S + '.a', S + ".b"], { x: 5 }, 1);
        tl.to(q(".head"), { y: 9 }, 1);
        [1, 2].forEach((at, i) => tl.to(S + ".tr" + i, { opacity: 1 }, at));
        window.__timelines["scene01"] = tl;
      })();
    </script>
  </div>
</template>
"""
FULL = """'[data-composition-id="scene01"] %s'"""


@pytest.fixture
def reel(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "STUDIO", str(tmp_path / "studio"))
    folder = os.path.join(paths.STUDIO, "2026-12-22-aaa")
    os.makedirs(os.path.join(folder, "compositions"))
    open(os.path.join(folder, "index.html"), "w").close()
    with open(os.path.join(folder, "compositions", "scene01.html"), "w", encoding="utf-8", newline="") as f:
        f.write(SCENE.replace("\n", "\r\n"))
    return folder


def _scene(folder):
    with open(os.path.join(folder, "compositions", "scene01.html"), encoding="utf-8", newline="") as f:
        return f.read()


def test_targets_are_written_in_full(reel):
    editable.fix(reel)
    now = _scene(reel)
    assert f"tl.fromTo({FULL % '.plate'}, {{ y: 20 }}" in now
    assert f"tl.to([{FULL % '.a'}, {FULL % '.b'}], {{ x: 5 }}" in now
    assert f"tl.to({FULL % '.head'}, {{ y: 9 }}" in now
    assert 'S + ".tr" + i' in now  # only the browser knows which one
    assert '<div class="plate">const S = "text", not code</div>' in now
    assert now.count("\r\n") == SCENE.count("\n") == now.count("\n")

MOVES = """tl.fromTo('[data-composition-id="scene04"] .ag0', { y: -36 }, { y: 0 }, 1);
tl.to(['[data-composition-id="scene04"] .ag1', ".wire"], { x: 4 }, 1); tl.to(".pad", { y: 3 }, 1); tl.to(".pd0", { left: 5 }, 2);
tl.to(".big", { opacity: 1 }, 1);"""


@pytest.mark.parametrize("before, after", [
    ('<div class="ag ag0">', '<div class="ag0 ag">'),  # the Studio knows an element by its first class
    ('<div id="x" class="ag  ag1 on">', '<div id="x" class="ag1 ag on">'),
    ('<div class="pad pd0"><div class="pad">', '<div class="pd0 pad"><div class="pad">'),  # its own move, not the shared one
    ('<div class="card big">', '<div class="card big">'),  # it only fades
    ('<div class="wire">', '<div class="wire">'),
    ("<p data-class=\"ag ag0\">class=\"ag ag0\"</p>", "<p data-class=\"ag ag0\">class=\"ag ag0\"</p>"),
])
def test_the_class_that_moves_it_comes_first(before, after):
    script = f"<script>{MOVES} el.innerHTML = '<div class=\"ag ag0\">';</script>"
    assert editable.readable(before + script) == after + script


def test_nothing_to_do_leaves_the_file_alone(reel):
    editable.fix(reel)
    path = os.path.join(reel, "compositions", "scene01.html")
    os.utime(path, (1000, 1000))
    editable.fix(reel)
    assert os.path.getmtime(path) == 1000


@pytest.mark.parametrize("js", [
    "let S = '.a '; S = '.b '; tl.to(S + '.x', {});",
    "const S = '.a '; list.forEach((S) => tl.to(S + '.x', {}));",
    "const S = '.a '; list.forEach(S => tl.to(S + '.x', {}));",
    "const S = '.a '; { const S = '.b '; tl.to(S + '.x', {}); }",
    "const S = '.a '; tl.to(n + S + '.x', {});",
    "const S = '[a=\"1\"] '; tl.to(S + \"[b='2']\", {});",
])
def test_unsure_means_untouched(js):
    assert editable.in_full(js) == js


def test_the_studio_can_read_every_target_afterwards(reel, tmp_path):
    """HyperFrames' own reader: one move it can't place stops every drag in that scene."""
    found = glob.glob(os.path.join(downloads.paths.TOOLS, "hyperframes", "node_modules", "hyperframes", "dist", "gsapParserAcorn-*.js"))
    if not found:
        pytest.skip("HyperFrames not installed")
    ask = tmp_path / "ask.mjs"
    ask.write_text("import { readFileSync } from 'node:fs'; import { pathToFileURL } from 'node:url';\n"
                   "const { parseGsapScriptAcorn } = await import(pathToFileURL(process.argv[2]).href);\n"
                   "const js = readFileSync(process.argv[3], 'utf8').match(/<script>([^]*?)<\\/script>/)[1];\n"
                   "console.log(JSON.stringify(parseGsapScriptAcorn(js).animations"
                   ".filter((a) => a.hasUnresolvedSelector && ('x' in a.properties || 'y' in a.properties)).length));", encoding="utf-8")

    def unread():
        r = subprocess.run(["node", str(ask), found[0], os.path.join(reel, "compositions", "scene01.html")],
                           capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)

    assert unread() > 0
    editable.fix(reel)
    assert unread() == 0


def test_an_old_reel_is_fixed_when_opened(reel):
    S.Session.reopen("claude", reel)
    assert FULL % ".plate" in _scene(reel)


def test_a_new_reel_is_fixed_before_its_render(reel, monkeypatch):
    seen = []
    monkeypatch.setattr(S.project, "finish", lambda folder, log=print, job=None: seen.append(_scene(folder)) or "out.mp4")
    s = S.Session("claude", "a reel", live=False)
    s.finish(reel)
    for _ in range(100):
        if not s._jobs:
            break
        S.time.sleep(0.02)
    assert FULL % ".plate" in seen[0]
    path = os.path.join(reel, "compositions", "scene01.html")
    assert s._seen[path] == os.path.getmtime(path)  # not a hand edit, which would pause the AI
