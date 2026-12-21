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
    assert snap["type"] == "snapshot" and snap["state"] == "new" and snap["log"] == ["hello"]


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
