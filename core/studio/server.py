"""The Studio window's tiny local web server: 127.0.0.1 only, a per-session key.
Its own routes live under /cc/ (page, events, small JSON calls). Every other path goes to the open project's
HyperFrames Studio, so the Studio can sit in an iframe: it only allows frames from its own origin.
The editor page itself is ours: HyperFrames' editor with ClipCrop's changes, built from editor/ into core/studio/editor/.
HyperFrames still answers everything the editor asks (files, preview, undo)."""
import contextlib
import http.client
import json
import math
import mimetypes
import os
import queue
import re
import secrets
import shutil
import socket
import subprocess
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .. import ai_agent, config, paths, render, thumbs, winopen
from . import captions, project, undo

PAGE = os.path.join(os.path.dirname(__file__), "page.html")
EDITOR = os.path.join(os.path.dirname(__file__), "editor")
PORTS = range(47610, 47620)  # the browser remembers the editor's theme and panels per address, so keep the address
_urls, _url_lock = {}, threading.Lock()


def _placed(text):
    """HyperFrames' list of a scene's animations without those it can't place (made in a loop). The editor stops every drag
    in the scene for one of them; without it, it still sees in the live preview what they move, and stops only that."""
    try:
        data = json.loads(text)
        data["animations"] = [a for a in data["animations"] if not a.get("hasUnresolvedSelector")]
    except (ValueError, KeyError, TypeError, AttributeError):
        return text
    return json.dumps(data)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _preview_url(args, folder):
    try:
        return json.loads(project._hf(["preview"] + args + ["--json", "."], folder, 120).stdout)["result"]["studioUrl"]
    except (ValueError, KeyError, TypeError):
        return None


def studio_url(folder):
    """Start HyperFrames' own Studio for this project (once) and return its keyed URL."""
    with _url_lock:
        if folder not in _urls:
            url = _preview_url(["--background", "--no-open", "--port", str(_free_port())], folder) \
                or _preview_url(["--status"], folder)  # it was already running
            if not url:
                raise RuntimeError("HyperFrames Studio didn't start")
            _urls[folder] = url
        return _urls[folder]


def _stop_preview(folder):
    with _url_lock:
        project._hf(["preview", "--stop", "."], folder, timeout=30)
        _urls.pop(folder, None)


def stop_previews():
    for folder in list(_urls):
        _stop_preview(folder)


def delete(folder):
    """Move a reel's folder to the Recycle Bin. OSError, and all of it stays, if something in it is in use."""
    try:
        winopen.recycle(folder)
    except OSError:  # HyperFrames' preview runs in there
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            _stop_preview(folder)
        winopen.recycle(folder)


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


def library():
    """What Rohan can put in a reel: {"photos": ["photos/<file>"...], "music": [...], "sounds": [...]}."""
    out = {}
    for kind, folder, ext in _shelves():
        with contextlib.suppress(OSError):  # on a drive that isn't there
            os.makedirs(folder, exist_ok=True)
        out[kind] = [f"{kind}/{f}" for f in paths.files(folder) if f.lower().endswith(ext)]
    return out


def _shelves():
    return (("photos", paths.MY_CLIPS, (".jpg", ".jpeg", ".png", ".webp", ".gif") + thumbs.VIDEO_EXT),
            ("music", paths.MUSIC, render.AUDIO_EXT), ("sounds", paths.SOUNDS, render.AUDIO_EXT))


def use(folder, item):
    """Copy a library item into the project's assets. Returns its path in the project, or None if not in the library."""
    kind, _, name = item.partition("/")
    if item not in library().get(kind, []):
        return None
    src = os.path.join({k: d for k, d, _ in _shelves()}[kind], name)
    assets = os.path.join(folder, "assets")
    os.makedirs(assets, exist_ok=True)
    stem, ext = os.path.splitext(name)
    new, n = name, 2
    while os.path.exists(os.path.join(assets, new)):
        new, n = f"{stem}-{n}{ext}", n + 1
    shutil.copyfile(src, os.path.join(assets, new))
    return "assets/" + new


def _editor_file(path):
    """A built file of our editor for a /cc-editor/ path, or None (nothing outside its folder)."""
    root = os.path.realpath(EDITOR)
    full = os.path.realpath(os.path.join(root, urllib.parse.unquote(path[len("/cc-editor/"):])))
    return full if full.startswith(root + os.sep) and os.path.isfile(full) else None


# A drag moves an element for its whole animation, not only at the moment on screen (it would slide back to its old place).
# That is the editor's red diamond button, on by default and not remembered: press it once. Rohan can turn it on again.
_WHOLE_MOVES = """
    <script>
      new MutationObserver((_, me) => {
        const b = document.querySelector('[aria-label="Auto-record manual edits as keyframes"][aria-pressed="true"]');
        if (b) { me.disconnect(); b.click(); }
      }).observe(document, { childList: true, subtree: true });
    </script>"""


def _our_page(html):
    """HyperFrames' editor page -> ours, with the key and settings its server adds in front of the charset line.
    Any other page (its sign-in step), or a missing build, comes back unchanged."""
    index = os.path.join(EDITOR, "index.html")
    added = re.search(r"<head>(.*?)<meta charset", html, re.S)
    if 'id="root"' not in html or not added or not os.path.exists(index):
        return html
    ours = open(index, encoding="utf-8").read()
    return ours.replace("<head>", "<head>" + _WHOLE_MOVES + added[1], 1)


_HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "proxy-authorization",
        "proxy-authenticate", "content-length"}


class _Server(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows, reuse would let two servers share one port


def _listen(handler):
    for port in PORTS:
        try:
            return _Server(("127.0.0.1", port), handler)
        except OSError:
            continue  # taken: another Studio, or another program
    return _Server(("127.0.0.1", 0), handler)


def _seconds(q):
    seconds = float(q.get("s", ""))
    if not math.isfinite(seconds) or abs(seconds) > 5:
        raise ValueError("bad length")
    return seconds


def _text(body):
    """The "text" of a JSON body, or ""."""
    try:
        return str(json.loads(body)["text"]).strip()
    except (ValueError, KeyError, TypeError):
        return ""


def serve(session):
    """Start the server for this session in the background and return the page URL (with its key)."""
    key = secrets.token_urlsafe(16)
    session.hf_target = None  # "127.0.0.1:<port>" of the HyperFrames Studio shown in the page

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def parse_request(self):
            """Only for pages from this address: a site can point its own name at this PC, and then the Host says that name."""
            if not super().parse_request():
                return False
            if self.headers.get("Host") == f"127.0.0.1:{self.server.server_address[1]}":
                return True
            self._send(403, {"error": "wrong address"})
            return False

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
            path = urllib.parse.urlsplit(self.path).path
            change = None
            if self.command == "GET":
                change = _our_page if path == "/" else _placed if "/gsap-animations/" in path else None
            if change:  # it is read below, so it must come whole
                heads = {k: v for k, v in heads.items() if change is _our_page or k.lower() != "if-none-match"}
                heads["Accept-Encoding"] = "identity"
            if heads.get("Origin") == "http://" + self.headers.get("Host", ""):  # else (the sandboxed preview) as sent
                heads["Origin"] = "http://" + session.hf_target
            conn = http.client.HTTPConnection(session.hf_target, timeout=600)
            try:
                conn.request(self.command, self.path, body=body, headers=heads)
                r = conn.getresponse()
            except OSError as e:
                return self._send(502, {"error": f"HyperFrames Studio didn't answer: {e}"})
            changed = change(r.read().decode("utf-8")).encode("utf-8") if change else None
            self.send_response(r.status, r.reason)
            if change:
                self.send_header("Content-Length", str(len(changed)))
            for k, v in r.getheaders():
                if k.lower() not in _HOP or k.lower() == "content-length" and not change:  # Edge needs it for audio
                    if k.lower() == "location":
                        v = v.replace("http://" + session.hf_target, "")
                    self.send_header(k, v)
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            try:
                if change:
                    self.wfile.write(changed)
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

        def _editor(self, path):
            full = _editor_file(path)
            if not full:
                return self._send(404, {"error": "not found"})
            data = open(full, "rb").read()
            self.send_response(200)
            kind = "text/javascript" if full.endswith(".js") else mimetypes.guess_type(full)[0]
            self.send_header("Content-Type", kind or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            # the build puts a hash in the names under assets/
            self.send_header("Cache-Control", "max-age=31536000, immutable" if "/assets/" in path else "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def _route(self):
            u = urllib.parse.urlsplit(self.path)
            if u.path.startswith("/cc-editor/"):  # plain program files: no key needed
                self._editor(u.path)
                return None, None, None
            if not u.path.startswith("/cc/"):
                self._proxy()
                return None, None, None
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            if not secrets.compare_digest(q.get("k", ""), key):
                self._send(403, {"error": "wrong key"})
                return None, None, None
            folder = _project(q.get("p"))
            if session.locked:  # code in the reel can call this server too, so it must not reach the AI or his files
                if u.path[3:] in ("/api/say", "/api/ai", "/api/library", "/api/library/use"):
                    self._send(403, {"error": "Off for this reel: it came from a file you haven't trusted yet"})
                    return None, None, None
                folder = folder if folder == session.only else None
            return u.path[3:], q, folder

        def do_GET(self):
            path, q, folder = self._route()
            if path is None:
                return
            if path == "/":
                self._send(200, open(PAGE, "rb").read(), "text/html; charset=utf-8")
            elif path == "/events":
                self._events()
            elif path == "/api/library":
                self._send(200, library())
            elif path == "/api/ai":
                self._send(200, {"efforts": ai_agent.EFFORTS, "agents": [
                    {"id": a, "name": n, "models": ai_agent.models(a)} for a, n in ai_agent.NAMES.items() if ai_agent.find(a)]})
            elif path == "/api/captions" and folder:
                self._send(200, {"on": captions.on(folder)})
            elif path == "/api/undo" and folder:
                self._send(200, {"can": undo.can(folder)})
            elif path in ("/api/scenes", "/api/studio"):
                if not folder:
                    self._send(404, {"error": "no such project"})
                elif path == "/api/scenes":
                    try:
                        self._send(200, project.scenes(folder))
                    except (OSError, ValueError):  # deleted, or being written right now
                        self._send(404, {"error": "project not ready"})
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
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if path in ("/api/pause", "/api/resume"):
                ok = session.pause() if path == "/api/pause" else session.resume()
                return self._send(200, {"ok": True}) if ok else self._send(409, {"error": "The AI isn't running"})
            if path == "/api/ai":
                try:
                    ai = json.loads(body)
                    session.choose(*(str(ai[k]) for k in ("agent", "model", "effort")))
                except (KeyError, TypeError):
                    return self._send(400, {"error": "Pick an AI, a model and an effort"})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                return self._send(200, {"ok": True})
            if path not in ("/api/finish", "/api/extend", "/api/library/use", "/api/say", "/api/captions",
                            "/api/undo", "/api/line"):
                return self._send(404, {"error": "not found"})
            if not folder:
                return self._send(404, {"error": "no such project"})
            if path == "/api/finish":
                if not session.finish(folder):
                    return self._send(409, {"error": "This reel is already being rendered"})
                self._send(200, {"ok": True})
            elif path == "/api/undo":
                try:
                    session.undo(os.path.basename(folder))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                except Exception as e:  # noqa: BLE001 - shown on the page
                    return self._send(500, {"error": f"Nothing was undone: {e}"})
                session.emit({"type": "scenes", "project": os.path.basename(folder)})
                self._send(200, {"ok": True})
            elif path == "/api/captions":
                try:
                    with project.not_rendering():
                        captions.put(folder) if q.get("on") == "1" else captions.take_off(folder)
                    session.own_change(folder)
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                except Exception as e:  # noqa: BLE001 - shown on the page
                    return self._send(500, {"error": str(e)})
                self._send(200, {"on": captions.on(folder)})
            elif path == "/api/extend":
                self._retime(folder, lambda cfg: project.extend_scene(folder, int(q.get("n", "")), _seconds(q), cfg,
                                                                      log=session.say_log))
            elif path == "/api/line":
                self._retime(folder, lambda cfg: project.change_line(folder, int(q.get("n", "")), _text(body), cfg,
                                                                     log=session.say_log))
            elif path == "/api/library/use":
                new = use(folder, q.get("id", ""))
                self._send(200, {"file": new}) if new else self._send(404, {"error": "not in the library"})
            else:
                text = _text(body)
                if not text:
                    return self._send(400, {"error": "Type something first"})
                session.say(text, os.path.basename(folder))
                self._send(200, {"ok": True})

        def _retime(self, folder, change):
            """change(cfg) remakes the voice and returns the new scenes."""
            try:
                new = change(config.load_config())
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001 - e.g. no internet for the voice; shown on the page
                return self._send(500, {"error": str(e)})
            session.emit({"type": "scenes", "project": os.path.basename(folder)})
            self._send(200, new)

        def _events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            inbox = queue.Queue()
            listen = inbox.put
            session.subscribe(listen)
            snap = {"type": "snapshot", "state": session.state, "locked": session.locked,
                    "ai": session.ai,
                    "projects": [os.path.basename(p) for p in session.projects()] if session.started else [],
                    "history": session.history}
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
            finally:
                session.unsubscribe(listen)

        def _event(self, ev):
            self.wfile.write(b"data: " + json.dumps(ev).encode("utf-8") + b"\n\n")
            self.wfile.flush()

    httpd = _listen(Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    session.server = httpd
    return f"http://127.0.0.1:{httpd.server_address[1]}/cc/?k={key}"
