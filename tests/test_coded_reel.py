import os

from core import coded_reel as cr

SCENE = """<template><style>.cap { top: 1px !important; }</style>
<div id="root" data-composition-id="s1">
  <div class="scrim"></div>
  <div id="s1-pill" class="clip top-pill" data-start="0.05" data-duration="3">NIGHT 1</div>
  <div id="s1-cap" class="clip cap" data-start="1.5" data-duration="2">
    <div class="hero-line">THE <span class="red">SIREN</span> WENT OFF.</div>
    <div class="sub-hand">250m.</div>
  </div>
</div></template>"""


def test_edit_roundtrip(tmp_path):
    f = os.path.join(tmp_path, "s1.html")
    open(f, "w", encoding="utf-8").write(SCENE)
    els = cr.elements(f, scene_start=10)
    assert [e["text"] for e in els] == ["NIGHT 1", "THE SIREN WENT OFF.", "250m."]
    assert els[0]["at"] == 10.5 and els[1]["at"] == 11.95  # preview lands inside each one's own clip

    cr.save_element(f, 1, html='THE <span class="red">ALARM</span> RANG.', dx=-20, dy=40, size=60, color="#fff")
    e = cr.elements(f)[1]
    assert (e["text"], e["dx"], e["dy"], e["size"], e["color"]) == ("THE ALARM RANG.", -20, 40, "60", "#fff")
    assert 'translate: -20px 40px !important' in open(f, encoding="utf-8").read()

    cr.save_element(f, 1, dx=0, dy=0, size="", color="", hidden=True)
    e = cr.elements(f)[1]
    assert (e["dx"], e["size"], e["hidden"]) == (0, "", True)
    assert len(cr.elements(f)) == 3  # indexes stay stable after edits

    cr.restore_scene(f)
    assert open(f, encoding="utf-8").read() == SCENE


SCENE2 = SCENE.replace("</div></template>", "</div>\n  <script>\n    const tl = gsap.timeline({ paused: true });\n"
                       '    window.__timelines["s1"] = tl;\n  </script></template>')


def test_keyframes_and_overlays(tmp_path):
    f = os.path.join(tmp_path, "s1.html")
    open(f, "w", encoding="utf-8").write(SCENE2)
    cr.add_keyframe(f, 1, 1.8, 0.4, y=-120, color="#ff0000")
    el = cr.elements(f)[1]
    assert el["id"].startswith("cc-") and el["text"] == "THE SIREN WENT OFF."  # got an id, text untouched
    kf = cr.keyframes(f, el["id"])
    assert len(kf) == 1 and "y: -120" in kf[0] and "color: '#ff0000'" in kf[0] and kf[0].endswith("/* cc-kf */")
    src = open(f, encoding="utf-8").read()
    assert src.index("cc-kf") < src.index("window.__timelines")

    cr.add_overlay(f, 2.0, 0.5, strokes=[("#fff", 8, [(10, 20), (30, 40)])])
    ov = cr.overlays(f)
    assert len(ov) == 1 and 'points="10,20 30,40"' in ov[0] and 'data-start="2"' in ov[0]
    assert open(f, encoding="utf-8").read().index("cc-overlay") < open(f, encoding="utf-8").read().index("<script>")
    assert len(cr.elements(f)) == 3  # the drawing is not listed as text

    cr.remove_line(f, kf[0])
    cr.remove_line(f, ov[0])
    assert cr.keyframes(f, el["id"]) == [] and cr.overlays(f) == []
    cr.restore_scene(f)
    assert open(f, encoding="utf-8").read() == SCENE2


def test_save_project(tmp):
    proj = os.path.join(tmp, "proj")
    os.makedirs(os.path.join(proj, "compositions"))
    os.makedirs(os.path.join(proj, "renders"))
    for f in ("index.html", "compositions/s1.html", "compositions/s1.html.orig", "renders/x.mp4"):
        open(os.path.join(proj, f), "w").write("x")
    dst = cr.save_project(proj, os.path.join(tmp, "out", "reel.mp4"))
    assert dst.endswith("reel_project")
    assert os.path.exists(os.path.join(dst, "compositions", "s1.html"))
    assert not os.path.exists(os.path.join(dst, "renders"))
    assert not os.path.exists(os.path.join(dst, "compositions", "s1.html.orig"))
    assert cr.save_project(dst, os.path.join(tmp, "out", "reel.mp4")) == dst  # re-render from the copy: no self-copy


def test_check(tmp):
    os.makedirs(os.path.join(tmp, "compositions"))
    open(os.path.join(tmp, "index.html"), "w").write(
        '<div data-composition-src="compositions/a.html" data-start="0" data-duration="2"></div>')
    open(os.path.join(tmp, "compositions", "a.html"), "w").write(
        '<template><div id="root"><img src="assets/title.png"></div>\n<script>const t = 1;</script></template>')
    bad = " ".join(cr.check(tmp))
    assert "no editable text" in bad and "keyframes" in bad and "assets/title.png" in bad, bad
    assert "drawings" not in bad, bad


def test_text_boxes(tmp_path):
    import json
    (tmp_path / "els.json").write_text(json.dumps({"frames": [{"elements": [
        {"kind": "text", "label": "THE WENT OFF.", "box": [0, 0, 1, 1]},
        {"kind": "block", "label": "THE SIREN  WENT OFF.", "box": [0.2, 0.3, 0.8, 0.4]},
        {"kind": "media", "label": None, "box": [0, 0, 1, 1]}]}]}), encoding="utf-8")
    assert cr.text_boxes(str(tmp_path)) == [("THE SIREN  WENT OFF.", [0.2, 0.3, 0.8, 0.4])]
    assert cr.same_text("Rock &amp; roll", "rock & roll")
    assert cr.text_boxes(str(tmp_path / "missing")) == []
