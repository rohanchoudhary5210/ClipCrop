import json
import os

import pytest

from core import ai_agent, library, paths
from core.studio import captions, project
from core.studio import session as S

CFG = {"font": "Impact", "highlight_color": "FF0000", "caption_words_per_chunk": 2}


@pytest.fixture
def reel(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "STUDIO", str(tmp_path / "studio"))
    monkeypatch.setattr(paths, "LIBRARY", str(tmp_path / "library.json"))
    monkeypatch.setattr(paths, "STATE", str(tmp_path / "state.json"))
    monkeypatch.delenv(captions.ENV, raising=False)

    def timings(script, cfg, secrets, log=print, voice_out=None):
        open(voice_out, "wb").write(b"RIFF")
        extra = ((script.get("style") or {}).get("pauses") or [0])[0]
        w = lambda t, at: {"text": t, "at": at, "end": at + 0.3}
        return [{"part": 0, "text": "a", "start": 0.0, "end": 2.0 + extra, "duration": 2.0 + extra,
                 "words": [w("API", 0.1), w("kya", 0.5), w("</script>", 0.9)]},
                {"part": 1, "text": "b", "start": 2.0 + extra, "end": 4.0 + extra, "duration": 2.0, "words": [w("Waiter", 0.2)]}]
    monkeypatch.setattr(project.reel_render, "line_timings", timings)
    return project.prepare({"hook": "a", "lines": ["b"], "cta": "", "caption": "c"}, CFG)


def _page(folder):
    return open(os.path.join(folder, "compositions", "captions.html"), encoding="utf-8").read()


def _groups(folder):
    return json.loads(_page(folder).split("const GROUPS = ")[1].split("; // the")[0].replace("<\\/", "</"))


def _index(folder):
    return open(os.path.join(folder, "index.html"), encoding="utf-8").read()


def test_words_come_a_few_at_a_time_and_never_cross_scenes(reel):
    assert not captions.on(reel)
    captions.put(reel, CFG)
    assert captions.on(reel)
    g = _groups(reel)
    assert [[w["t"] for w in x["words"]] for x in g] == [["API", "kya"], ["</script>"], ["Waiter"]]
    assert g[0]["end"] <= g[1]["start"] and g[2]["start"] == 2.2 and g[2]["words"][0]["at"] == 2.2
    assert _page(reel).count("</script>") == 1  # a word can't break the page
    assert "Impact" in _page(reel) and "#FF0000" in _page(reel)


def test_layer_sits_over_the_scenes_and_covers_the_reel(reel):
    before = _index(reel)
    captions.put(reel, CFG)
    captions.put(reel, CFG)
    html = _index(reel)
    assert html.count("captions-layer") == 1 and html.index("scene02-layer") < html.index("captions-layer") < html.index("<audio")
    assert 'data-duration="4"' in html.split("captions-layer")[1][:300]
    assert len(project.scenes(reel)) == 2  # not a scene of its own
    captions.take_off(reel)
    assert _index(reel) == before and not captions.on(reel)


def test_nothing_in_a_scene_can_cover_them(reel):
    """A scene's z-index counted for the whole reel, so its pictures lay over the captions."""
    assert "inset: 0; isolation: isolate; }" in _index(reel)
    old = _index(reel).replace(" isolation: isolate;", "")  # a reel made before
    open(os.path.join(reel, "index.html"), "w", encoding="utf-8").write(old)
    captions.put(reel, CFG)
    assert "inset: 0; isolation: isolate; }" in _index(reel)


def test_own_look_survives_new_words_and_switching_off(reel):
    captions.put(reel, CFG)
    path = os.path.join(reel, "compositions", "captions.html")
    mine = _page(reel).replace("bottom: 672px", "bottom: 900px")
    open(path, "w", encoding="utf-8").write(mine)
    captions.take_off(reel)
    project.extend_scene(reel, 1, 0.5, CFG)
    captions.put(reel, CFG)
    assert "bottom: 900px" in _page(reel) and _groups(reel)[2]["start"] == 2.7
    project.extend_scene(reel, 1, 0.5, CFG)  # switched on: they move along by themselves
    assert _groups(reel)[2]["start"] == 3.2 and 'data-duration="5"' in _index(reel).split("captions-layer")[1][:300]


def test_prepare_adds_them_when_rohan_wants_them(reel, monkeypatch):
    monkeypatch.setenv(captions.ENV, "1")
    folder = project.prepare({"hook": "new", "lines": ["b"], "cta": "", "caption": "c"}, CFG)
    assert captions.on(folder) and library.load_scripts()


def test_session_tells_the_agent_and_makes_sure(reel, monkeypatch):
    seen = {}

    def run(agent, text, coded, log, env=None, **kw):
        seen.update(env=env, text=text)
        os.utime(os.path.join(reel, "compositions"))
        return True
    monkeypatch.setattr(ai_agent, "run", run)
    monkeypatch.setattr(project, "finish", lambda f, log=print, job=None: seen.update(on=captions.on(f)) or "x.mp4")
    for want in (True, False):
        captions.take_off(reel)
        s = S.Session("claude", "3 reels", False, captions=want)
        s.start()
        s.join()
        assert (seen["env"] or {}).get(captions.ENV) == ("1" if want else None)
        assert ("Captions are on" in seen["text"]) is want and seen["on"] is want


def test_hindi_words_name_their_windows_font():
    g = lambda t: [{"start": 0, "end": 1, "words": [{"t": t, "at": 0}]}]
    assert 'local("Nirmala UI")' in captions._page(g("\u0928\u092e\u0938\u094d\u0924\u0947"), "1", {"font": "Nirmala UI"})
    assert "@font-face" not in captions._page(g("Namaste"), "1", {"font": "Impact"})
