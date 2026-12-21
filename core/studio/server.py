"""The Studio window's tiny local web server: 127.0.0.1 only, a random port, a per-session key.
Its own routes live under /cc/ (page, events, small JSON calls). Every other path goes to the open project's
HyperFrames Studio, so the Studio can sit in an iframe: it only allows frames from its own origin."""
import http.client
import json
import os
import queue
import secrets
import shutil
import socket
import subprocess
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .. import downloads, paths
from . import project

PAGE = os.path.join(os.path.dirname(__file__), "page.html")
_urls, _url_lock = {}, threading.Lock()


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _hf(args, folder, timeout=120):
    return subprocess.run([downloads.node_tool("hyperframes")] + args, cwd=folder, env=project.hf_env(),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def studio_url(folder):
    """Start HyperFrames' own Studio for this project (once) and return its keyed URL."""
    with _url_lock:
        if folder not in _urls:
            _hf(["preview", "--background", "--no-open", "--port", str(_free_port()), "."], folder)
            st = json.loads(_hf(["preview", "--status", "--json", "."], folder).stdout or "{}")
            url = (st.get("result") or {}).get("studioUrl")
            if not url:
                raise RuntimeError("HyperFrames Studio didn't start")
            _urls[folder] = url
        return _urls[folder]


def stop_previews():
    with _url_lock:
        for folder in list(_urls):
            _hf(["preview", "--stop", "."], folder, timeout=30)
            _urls.pop(folder)


def open_window(url):
    """An app-style window (no tabs, no address bar) in Edge, else Chrome, else the default browser."""
    for exe in (os.path.join(os.environ.get("ProgramFiles(x86)", ""), r"Microsoft\Edge\Application\msedge.exe"),
                shutil.which("msedge"), shutil.which("chrome"),
                os.path.join(os.environ.get("ProgramFiles", ""), r"Google\Chrome\Application\chrome.exe")):
        if exe and os.path.exists(exe):
            subprocess.Popen([exe, f"--app={url}", "--window-size=1500,950"])
            return
    webbrowser.open(url)


def _project(name):
    """The studio folder for a project name from the page, or None (no paths, only known folders)."""
    if not name or name != os.path.basename(name) or name in (".", "..") or "\\" in name or "/" in name:
        return None
    folder = os.path.join(paths.STUDIO, name)
    return folder if os.path.isdir(folder) else None


_HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "proxy-authorization",
        "proxy-authenticate", "content-length"}


def serve(session):
    """Start the server for this session in the background and return the page URL (with its key)."""
    key = secrets.token_urlsafe(16)
    session.hf_target = None  # "127.0.0.1:<port>" of the HyperFrames Studio shown in the page

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _proxy(self):
            """Pass the request to HyperFrames Studio and stream its answer back (its live updates are SSE)."""
            if not session.hf_target:
                return self._send(502, {"error": "no HyperFrames Studio open"})
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else None
            heads = {k: v for k, v in self.headers.items() if k.lower() not in _HOP and k.lower() != "host"}
            heads["Host"] = session.hf_target
            if "Origin" in heads:
                heads["Origin"] = "http://" + session.hf_target
            conn = http.client.HTTPConnection(session.hf_target, timeout=600)
            try:
                conn.request(self.command, self.path, body=body, headers=heads)
                r = conn.getresponse()
            except OSError as e:
                return self._send(502, {"error": f"HyperFrames Studio didn't answer: {e}"})
            self.send_response(r.status, r.reason)
            for k, v in r.getheaders():
                if k.lower() not in _HOP:
                    if k.lower() == "location":
                        v = v.replace("http://" + session.hf_target, "")
                    self.send_header(k, v)
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            try:
                while True:
                    chunk = r.read1(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except OSError:
                pass  # the page went away
            finally:
                conn.close()

        def _route(self):
            u = urllib.parse.urlsplit(self.path)
            if not u.path.startswith("/cc/"):
                self._proxy()
                return None, None, None
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            if not secrets.compare_digest(q.get("k", ""), key):
                self._send(403, {"error": "wrong key"})
                return None, None, None
            return u.path[3:], q, _project(q.get("p"))

        def do_GET(self):
            path, q, folder = self._route()
            if path is None:
                return
            if path == "/":
                self._send(200, open(PAGE, "rb").read(), "text/html; charset=utf-8")
            elif path == "/events":
                self._events()
            elif path in ("/api/scenes", "/api/studio"):
                if not folder:
                    self._send(404, {"error": "no such project"})
                elif path == "/api/scenes":
                    self._send(200, project.scenes(folder))
                else:
                    try:
                        hf = urllib.parse.urlsplit(studio_url(folder))
                        session.hf_target = hf.netloc
                        self._send(200, {"url": urllib.parse.urlunsplit(("", "", hf.path or "/", hf.query,
                                                                         hf.fragment))})
                    except Exception as e:  # noqa: BLE001 - shown on the page
                        self._send(500, {"error": str(e)})
            else:
                self._send(404, {"error": "not found"})

        do_PUT = do_PATCH = do_DELETE = _proxy

        def do_POST(self):
            path, q, folder = self._route()
            if path is None:
                return
            if path == "/api/finish":
                if not folder:
                    return self._send(404, {"error": "no such project"})
                threading.Thread(target=_finish, args=(session, folder), daemon=True).start()
                return self._send(200, {"ok": True})
            self._send(404, {"error": "not found"})

        def _events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            inbox = queue.Queue()
            session.subscribe(inbox.put)
            snap = {"type": "snapshot", "state": session.state, "log": session.log,
                    "projects": [os.path.basename(p) for p in session.projects()] if session.started else [],
                    "history": [e for e in session.history if e["type"] != "log"]}
            try:
                self._event(snap)
                while True:
                    try:
                        self._event(inbox.get(timeout=15))
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
            except OSError:
                pass  # the page was closed

        def _event(self, ev):
            self.wfile.write(b"data: " + json.dumps(ev).encode("utf-8") + b"\n\n")
            self.wfile.flush()

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    session.server = httpd
    return f"http://127.0.0.1:{httpd.server_address[1]}/cc/?k={key}"


def _finish(session, folder):
    """Finish (re-render) one project from the page."""
    name = os.path.basename(folder)
    session.emit({"type": "rendering", "project": name})
    try:
        out = project.finish(folder, log=session.say_log)
        session.emit({"type": "rendered", "project": name, "video": out})
    except Exception as e:  # noqa: BLE001 - shown on the page
        session.say_log(f"{name}: {e}")
