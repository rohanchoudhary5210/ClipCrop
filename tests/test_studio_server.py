import glob
import json
import os
import urllib.error
import urllib.parse
import urllib.request

import pytest

from core import paths
from core.studio import server
from core.studio.session import Session


@pytest.fixture
def srv(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "STUDIO", str(tmp_path / "studio"))
    folder = os.path.join(paths.STUDIO, "2026-12-22-abc")
    os.makedirs(os.path.join(folder, "compositions"))
    monkeypatch.setattr(server.project, "scenes", lambda f: [{"n": 1, "file": "compositions/scene01.html",
                                                              "start": 0.0, "duration": 2.0, "text": "hi"}])
    monkeypatch.setattr(server, "studio_url", lambda f: "http://127.0.0.1:1/?hf_key=x#project/abc")
    s = Session("claude", "x", live=True)
    s.say_log("hello")
    url = server.serve(s)
    parts = urllib.parse.urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    key = urllib.parse.parse_qs(parts.query)["k"][0]
    return s, base, key


def _get(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.status, r.read()


def test_requests_without_key_get_403(srv):
    _, base, _ = srv
    for path in ("/cc/", "/cc/api/scenes?p=2026-12-22-abc", "/cc/events", "/cc/?k=wrong"):
        with pytest.raises(urllib.error.HTTPError) as e:
            _get(base + path)
        assert e.value.code == 403


def test_page_is_served_with_key(srv):
    _, base, key = srv
    code, body = _get(f"{base}/cc/?k={key}")
    assert code == 200 and b"ClipCrop Studio" in body


def test_events_stream_starts_with_snapshot(srv):
    _, base, key = srv
    with urllib.request.urlopen(f"{base}/cc/events?k={key}", timeout=5) as r:
        first = r.readline().decode()
    assert first.startswith("data: ")
    snap = json.loads(first[6:])
    assert snap["type"] == "snapshot" and snap["state"] == "new" and snap["history"] == [{"type": "log", "text": "hello"}]


def test_scenes_endpoint_lists_scene_boxes(srv):
    _, base, key = srv
    _, body = _get(f"{base}/cc/api/scenes?p=2026-12-22-abc&k={key}")
    assert json.loads(body)[0]["duration"] == 2.0


def test_unknown_project_404(srv):
    _, base, key = srv
    for p in ("nope", "..", "..%5Csecrets"):
        with pytest.raises(urllib.error.HTTPError) as e:
            _get(f"{base}/cc/api/scenes?p={p}&k={key}")
        assert e.value.code == 404


def test_studio_url_endpoint(srv):
    _, base, key = srv
    _, body = _get(f"{base}/cc/api/studio?p=2026-12-22-abc&k={key}")
    assert json.loads(body)["url"] == "/?hf_key=x#project/abc"  # same origin: HyperFrames only allows 'self' frames


def test_other_paths_go_to_the_hyperframes_studio(srv):
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Fake(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = f"hf saw {self.path} host={self.headers['Host']}".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    hf = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=hf.serve_forever, daemon=True).start()
    s, base, key = srv
    with pytest.raises(urllib.error.HTTPError) as e:  # no project open yet
        _get(base + "/api/projects")
    assert e.value.code == 502
    s.hf_target = f"127.0.0.1:{hf.server_address[1]}"
    _, body = _get(base + "/api/projects?x=1")
    assert body.decode() == f"hf saw /api/projects?x=1 host={s.hf_target}"
    hf.shutdown()


def _post(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body or {}).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())


def _fails(code, fn, *a):
    with pytest.raises(urllib.error.HTTPError) as e:
        fn(*a)
    assert e.value.code == code
    return json.loads(e.value.read())


def test_pause_and_resume_routes(srv, monkeypatch):
    s, base, key = srv
    _fails(409, _post, f"{base}/cc/api/pause?k={key}")  # nothing is running
    monkeypatch.setattr(s, "pause", lambda: True)
    monkeypatch.setattr(s, "resume", lambda: True)
    assert _post(f"{base}/cc/api/pause?k={key}") == {"ok": True}
    assert _post(f"{base}/cc/api/resume?k={key}") == {"ok": True}
    _fails(403, _post, f"{base}/cc/api/pause")


def test_extend_route(srv, monkeypatch):
    s, base, key = srv
    calls = []
    monkeypatch.setattr(server.project, "extend_scene", lambda f, n, sec, cfg, log=None: calls.append((n, sec)) or [{"n": 1}])
    assert _post(f"{base}/cc/api/extend?p=2026-12-22-abc&n=2&s=-0.5&k={key}") == [{"n": 1}]
    assert calls == [(2, -0.5)]
    for bad in ("n=2&s=99", "n=x&s=0.5", "n=2&s=nan"):
        _fails(400, _post, f"{base}/cc/api/extend?p=2026-12-22-abc&{bad}&k={key}")


def test_say_route(srv, monkeypatch):
    s, base, key = srv
    said = []
    monkeypatch.setattr(s, "say", lambda text, name: said.append((text, name)))
    _post(f"{base}/cc/api/say?p=2026-12-22-abc&k={key}", {"text": " bada karo "})
    assert said == [("bada karo", "2026-12-22-abc")]
    _fails(400, _post, f"{base}/cc/api/say?p=2026-12-22-abc&k={key}", {"text": "  "})


@pytest.fixture
def lib(srv, monkeypatch, tmp_path):
    for attr, name in (("MY_CLIPS", "cat.png"), ("MUSIC", "song.mp3"), ("SOUNDS", "pop.wav")):
        d = tmp_path / attr
        d.mkdir()
        (d / name).write_bytes(b"data")
        (d / "notes.txt").write_text("no")
        monkeypatch.setattr(paths, attr, str(d))
    (tmp_path / "secret.png").write_bytes(b"secret")
    return srv


def test_library_lists_three_folders(lib):
    _, base, key = lib
    _, body = _get(f"{base}/cc/api/library?k={key}")
    assert json.loads(body) == {"photos": ["photos/cat.png"], "music": ["music/song.mp3"], "sounds": ["sounds/pop.wav"]}


def test_use_copies_into_assets(lib):
    _, base, key = lib
    url = f"{base}/cc/api/library/use?p=2026-12-22-abc&id=photos/cat.png&k={key}"
    assert _post(url) == {"file": "assets/cat.png"} and _post(url) == {"file": "assets/cat-2.png"}
    assert open(os.path.join(paths.STUDIO, "2026-12-22-abc", "assets", "cat-2.png"), "rb").read() == b"data"


def test_use_refuses_paths_outside_library(lib):
    _, base, key = lib
    for bad in ("photos/../secret.png", "photos/..%5Csecret.png", "photos/notes.txt", "nope/cat.png", "cat.png", ""):
        _fails(404, _post, f"{base}/cc/api/library/use?p=2026-12-22-abc&id={bad}&k={key}")
    assert not os.path.exists(os.path.join(paths.STUDIO, "2026-12-22-abc", "assets"))


def test_proxy_keeps_the_length_of_audio_ranges(srv):
    """Edge refuses a 206 answer without Content-Length, and then the voice is silent in the preview."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Fake(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(206)
            self.send_header("Content-Range", "bytes 0-3/100")
            self.send_header("Content-Length", "4")
            self.end_headers()
            self.wfile.write(b"RIFF")

    hf = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=hf.serve_forever, daemon=True).start()
    s, base, _ = srv
    s.hf_target = f"127.0.0.1:{hf.server_address[1]}"
    with urllib.request.urlopen(base + "/voice.wav", timeout=5) as r:
        assert r.status == 206 and r.headers["Content-Length"] == "4" and r.read() == b"RIFF"
    hf.shutdown()


def test_proxy_only_rewrites_its_own_origin(srv):
    """The preview frame is sandboxed: it sends Origin "null" and needs that same origin allowed in the answer."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Fake(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(self.headers["Origin"].encode())

    hf = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=hf.serve_forever, daemon=True).start()
    s, base, _ = srv
    s.hf_target = f"127.0.0.1:{hf.server_address[1]}"
    for sent, want in (("null", "null"), ("https://evil.example", "https://evil.example"),
                       (base, "http://" + s.hf_target)):
        _, body = _get(urllib.request.Request(base + "/x", headers={"Origin": sent}))
        assert body.decode() == want
    hf.shutdown()


def test_scenes_of_a_deleted_project_is_404(srv, monkeypatch):
    _, base, key = srv

    def gone(folder):
        raise FileNotFoundError("index.html")
    monkeypatch.setattr(server.project, "scenes", gone)
    _fails(404, _get, f"{base}/cc/api/scenes?p=2026-12-22-abc&k={key}")


# ---- our own copy of the HyperFrames editor ----

HF_PAGE = """<!doctype html>
<html lang="en">
  <head><meta name="x-hyperframes-studio-key" content="k1"><script>window.__HF=1;</script>
    <meta charset="UTF-8" />
    <script type="module" src="/assets/index-old.js"></script>
  </head><body><div id="root"></div></body></html>"""


@pytest.fixture
def editor(srv, monkeypatch, tmp_path):
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    seen = {"page": HF_PAGE}

    class Fake(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            seen["cookie"], seen["encoding"] = self.headers["Cookie"], self.headers["Accept-Encoding"]
            body = seen["page"].encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=UTF-8")
            self.send_header("Set-Cookie", "a=b")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    hf = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=hf.serve_forever, daemon=True).start()
    srv[0].hf_target = f"127.0.0.1:{hf.server_address[1]}"
    d = tmp_path / "editor"
    (d / "assets").mkdir(parents=True)
    (d / "index.html").write_text('<html><head><meta charset="UTF-8" /><script src="/cc-editor/assets/new.js">'
                                  '</script></head><body></body></html>')
    (d / "assets" / "new.js").write_text("ours")
    (tmp_path / "secret.txt").write_text("no")
    monkeypatch.setattr(server, "EDITOR", str(d))
    yield srv, seen
    hf.shutdown()


def test_our_editor_page_keeps_what_hyperframes_adds(editor):
    (_, base, _), seen = editor
    with urllib.request.urlopen(urllib.request.Request(base + "/", headers={"Cookie": "c=1", "Accept-Encoding": "gzip"}),
                                timeout=5) as r:
        page = r.read().decode()
        assert r.headers["Set-Cookie"] == "a=b" and int(r.headers["Content-Length"]) == len(page.encode())
    assert 'content="k1"' in page and "__HF=1" in page and "/cc-editor/assets/new.js" in page
    assert "index-old.js" not in page and seen["cookie"] == "c=1" and seen["encoding"] == "identity"


def test_other_hyperframes_pages_stay_as_they_are(editor):
    (_, base, _), seen = editor
    seen["page"] = "<!doctype html><script>location.replace('/')</script>"  # its sign-in step
    assert _get(base + "/?hf_key=1")[1].decode() == seen["page"]


def test_editor_files_are_served_only_from_its_folder(editor):
    (_, base, _), _ = editor
    with urllib.request.urlopen(base + "/cc-editor/assets/new.js", timeout=5) as r:
        assert r.read() == b"ours" and "javascript" in r.headers["Content-Type"]
        assert "immutable" in r.headers["Cache-Control"]
    for bad in ("../secret.txt", "..%2Fsecret.txt", "assets/..%5C..%5Csecret.txt", "assets/none.js", "assets", ""):
        _fails(404, _get, base + "/cc-editor/" + bad)


def test_preview_link_comes_from_the_start_command(monkeypatch):
    calls = []

    def hf(args, folder, timeout=None):
        calls.append(args[1])
        out = json.dumps({"ok": True, "result": {"studioUrl": "http://127.0.0.1:5/?hf_key=x"}})
        return server.subprocess.CompletedProcess(args, 0, out, "")
    monkeypatch.setattr(server, "_urls", {})
    monkeypatch.setattr(server.project, "_hf", hf)
    assert server.studio_url("f") == server.studio_url("f") == "http://127.0.0.1:5/?hf_key=x" and calls == ["--background"]


def test_preview_link_when_it_is_already_running(monkeypatch):
    """E.g. after a crash of ClipCrop: starting it again fails, asking for its status works."""
    def hf(args, folder, timeout=None):
        ok = {"ok": True, "result": {"studioUrl": "http://127.0.0.1:5/?hf_key=x"}}
        return server.subprocess.CompletedProcess(args, 0, json.dumps(ok if "--status" in args else {"ok": False}), "")
    monkeypatch.setattr(server, "_urls", {})
    monkeypatch.setattr(server.project, "_hf", hf)
    assert server.studio_url("f") == "http://127.0.0.1:5/?hf_key=x"


def test_same_address_every_time_so_the_editor_remembers(monkeypatch):
    """The browser keeps the theme and panel places per address; a new port each time forgot them."""
    monkeypatch.setattr(server, "PORTS", range(47710, 47713))
    port = lambda s: s.server.server_address[1]
    a, b = Session("claude", "x", True), Session("claude", "x", True)
    server.serve(a)
    server.serve(b)  # two open at once: the next one, never the same
    assert (port(a), port(b)) == (47710, 47711)
    a.server.shutdown()
    a.server.server_close()
    c = Session("claude", "x", True)
    server.serve(c)
    assert port(c) == 47710
    monkeypatch.setattr(server, "PORTS", range(47710, 47712))
    d = Session("claude", "x", True)
    server.serve(d)  # all taken: any free port still works
    assert port(d) not in (47710, 47711)
    for s in (b, c, d):
        s.server.shutdown()
        s.server.server_close()


def test_captions_switch(srv, monkeypatch):
    s, base, key = srv
    from core.studio import captions
    state = {"on": False}
    monkeypatch.setattr(captions, "on", lambda f: state["on"])
    monkeypatch.setattr(captions, "put", lambda f, cfg=None: state.update(on=True))
    monkeypatch.setattr(captions, "take_off", lambda f: state.update(on=False))
    url = f"{base}/cc/api/captions?p=2026-12-22-abc&k={key}"
    assert json.loads(_get(url)[1]) == {"on": False}
    assert _post(url + "&on=1") == {"on": True} and json.loads(_get(url)[1]) == {"on": True}
    assert _post(url + "&on=0") == {"on": False}
    _fails(404, _post, f"{base}/cc/api/captions?p=nope&on=1&k={key}")


def test_captions_wait_for_a_render(srv, monkeypatch):
    s, base, key = srv
    from core.studio import captions, project
    monkeypatch.setattr(project, "WAIT", 0.2)
    monkeypatch.setattr(captions, "put", lambda f, cfg=None: pytest.fail("changed the reel during its render"))
    import threading
    held, done = threading.Event(), threading.Event()

    def render():
        with project._busy:
            held.set()
            done.wait(5)
    t = threading.Thread(target=render)
    t.start()
    held.wait(5)
    try:
        assert "render" in _fails(400, _post, f"{base}/cc/api/captions?p=2026-12-22-abc&on=1&k={key}")["error"]
    finally:
        done.set()
        t.join()


def test_finish_route_refuses_a_second_render(srv, monkeypatch):
    s, base, key = srv
    answers = [True, False]
    monkeypatch.setattr(s, "finish", lambda folder: answers.pop(0))
    url = f"{base}/cc/api/finish?p=2026-12-22-abc&k={key}"
    assert _post(url) == {"ok": True}
    assert "already" in _fails(409, _post, url)["error"]


def test_undo_route(srv, monkeypatch):
    s, base, key = srv
    from core.studio import undo
    folder = os.path.join(paths.STUDIO, "2026-12-22-abc")
    scene = os.path.join(folder, "compositions", "scene01.html")
    url = f"{base}/cc/api/undo?p=2026-12-22-abc&k={key}"
    assert json.loads(_get(url)[1]) == {"can": False}
    assert "Nothing" in _fails(400, _post, url)["error"]
    open(scene, "w").write("one")
    undo.keep(folder)
    open(scene, "w").write("two")
    assert json.loads(_get(url)[1]) == {"can": True}
    assert _post(url) == {"ok": True} and open(scene).read() == "one"


def test_line_route(srv, monkeypatch):
    s, base, key = srv
    calls, real = [], server.project.change_line
    monkeypatch.setattr(server.project, "change_line", lambda f, n, text, cfg, log=None: calls.append((n, text)) or [{"n": 2}])
    url = f"{base}/cc/api/line?p=2026-12-22-abc&k={key}"
    assert _post(url + "&n=2", {"text": "naya नया"}) == [{"n": 2}] and calls == [(2, "naya नया")]
    assert s.history[-1] == {"type": "scenes", "project": "2026-12-22-abc"}
    _fails(400, _post, url + "&n=x", {"text": "hi"})
    monkeypatch.setattr(server.project, "change_line", real)
    assert "empty" in _fails(400, _post, url + "&n=2", {})["error"]


def _post_ai(url, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_the_page_lists_the_installed_ais_and_picks_one(srv, monkeypatch):
    s, base, key = srv
    monkeypatch.setattr(server.ai_agent, "find", lambda a: a)
    got = json.loads(_get(f"{base}/cc/api/ai?k={key}")[1])
    assert [a["name"] for a in got["agents"]] == ["Claude Code", "Antigravity"] and got["efforts"]["xhigh"] == "Extra high effort"
    assert got["agents"][1]["models"][1]["id"] == "gemini-helium"
    assert _post_ai(f"{base}/cc/api/ai?k={key}", {"agent": "claude", "model": "opus", "effort": "max"})[0] == 200
    assert (s.model, s.effort) == ("opus", "max")
    for bad in ({"agent": "claude", "model": "nope", "effort": ""}, {}, [], {"agent": ["claude"], "model": {}, "effort": 1}):
        code, body = _post_ai(f"{base}/cc/api/ai?k={key}", bad)
        assert code == 400 and body["error"]
    assert (s.model, s.effort) == ("opus", "max")
    monkeypatch.setattr(server.ai_agent, "find", lambda a: a == "claude")
    assert len(json.loads(_get(f"{base}/cc/api/ai?k={key}")[1])["agents"]) == 1


def test_the_snapshot_says_which_ai_it_is(srv):
    _, base, key = srv
    with urllib.request.urlopen(f"{base}/cc/events?k={key}", timeout=5) as r:
        assert json.loads(r.readline().decode()[6:])["ai"] == {"agent": "claude", "model": "", "effort": ""}


def test_a_reel_from_a_stranger_cannot_pick_the_ai(srv, monkeypatch):
    s, base, key = srv
    monkeypatch.setattr(Session, "locked", True)
    assert _post_ai(f"{base}/cc/api/ai?k={key}", {"agent": "claude", "model": "opus", "effort": "max"})[0] == 403 and s.model == ""


def test_a_drag_moves_the_whole_animation():
    """The page turns "auto-record keyframes" off by its button, so the editor we ship must still have that button."""
    page = server._our_page('<html><head><meta charset="UTF-8" /></head><body><div id="root"></div></body></html>')
    label = "Auto-record manual edits as keyframes"
    assert page.count(label) == 1
    built = "".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(server.EDITOR, "assets", "index-*.js")))
    assert f'"aria-label":"{label}","aria-pressed":' in built


def test_the_editor_isnt_told_about_moves_it_cant_place(srv):
    """One of them (from a loop) would stop every drag in that scene, not only of what the loop moves."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    asked = []

    class Fake(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            asked.append(self.headers.get("If-None-Match"))
            body = b"not json" if "broken" in self.path else json.dumps({"timelineVar": "tl", "animations": [
                {"id": "a", "targetSelector": ".plate"},
                {"id": "b", "targetSelector": "__unresolved__", "hasUnresolvedSelector": True}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    hf = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=hf.serve_forever, daemon=True).start()
    s, base, _ = srv
    s.hf_target = f"127.0.0.1:{hf.server_address[1]}"
    url = base + "/api/projects/x/gsap-animations/compositions/scene01.html"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"If-None-Match": '"old"'}), timeout=5) as r:
        assert json.loads(r.read()) == {"timelineVar": "tl", "animations": [{"id": "a", "targetSelector": ".plate"}]}
    assert asked == [None]  # an answer the browser kept from before would still have them
    assert _get(url + "?broken")[1] == b"not json"
    hf.shutdown()


def test_a_site_that_points_its_own_name_at_this_pc_gets_nothing(srv):
    """DNS rebinding: the browser thinks 127.0.0.1 is that site, but the Host still says its name."""
    _, base, key = srv
    for path, method in ((f"/cc/?k={key}", "GET"), ("/__hyperframes_config", "GET"), ("/cc-editor/index.html", "GET"), ("/api/x", "PUT")):
        for host in ("evil.example", "evil.example:" + base.rsplit(":", 1)[1]):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(urllib.request.Request(base + path, headers={"Host": host}, method=method), timeout=5)
            assert e.value.code == 403
