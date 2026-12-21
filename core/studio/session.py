"""One Studio run: an AI agent builds HyperFrames projects, then ClipCrop renders each one.
Everything the page or the app shows comes through subscribe(fn) as small dict events."""
import os
import threading
import time

from .. import ai_agent, paths
from . import project


class Session:
    def __init__(self, agent, request, live):
        self.agent, self.request, self.live = agent, request, live
        self.state, self.log, self.history = "new", [], []
        self.proc, self.started, self._subs, self._thread = None, 0.0, [], None
        self._lock = threading.Lock()

    # ---- events ----
    def subscribe(self, fn):
        self._subs.append(fn)

    def emit(self, ev):
        with self._lock:
            if ev["type"] == "log":
                self.log = (self.log + [ev["text"]])[-500:]
            self.history = (self.history + [ev])[-2000:]
            subs = list(self._subs)
        for fn in subs:
            try:
                fn(ev)
            except Exception:
                pass  # a closed page must not stop the run

    def say_log(self, text):
        self.emit({"type": "log", "text": text})

    def _set(self, state):
        self.state = state
        self.emit({"type": "state", "state": state})

    # ---- projects ----
    def projects(self):
        """Studio folders the agent made or changed since this run started."""
        if not os.path.isdir(paths.STUDIO):
            return []
        out = []
        for name in sorted(os.listdir(paths.STUDIO)):
            f = os.path.join(paths.STUDIO, name)
            if not os.path.isdir(f):
                continue
            stamps = [os.path.getmtime(f)]
            comp = os.path.join(f, "compositions")
            if os.path.isdir(comp):
                stamps += [os.path.getmtime(comp)] + [os.path.getmtime(os.path.join(comp, x)) for x in os.listdir(comp)]
            if max(stamps) >= self.started - 1:
                out.append(f)
        return out

    def _projects_changed(self):
        self.emit({"type": "projects", "list": [os.path.basename(p) for p in self.projects()]})

    # ---- run ----
    def start(self):
        self.started = time.time()
        self._set("running")
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()

    def join(self, timeout=None):
        if self._thread:
            self._thread.join(timeout)

    def _keep(self, proc):
        self.proc = proc

    def _on_event(self, e):
        pass  # arrows hook in here

    def _work(self):
        try:
            ai_agent.run(self.agent, self.request, False, self.say_log, keep=self._keep, on_event=self._on_event,
                         studio=True)
        except Exception as e:  # noqa: BLE001 - shown to Rohan, never silent
            self.say_log(f"Agent error: {e}")
        if self.state == "stopped":
            return
        self.render_all()

    def render_all(self):
        found = self.projects()
        self._projects_changed()
        if not found:
            self.say_log("AI ne koi project nahi banaya")
            self._set("failed")
            return
        self._set("rendering")
        bad = 0
        for folder in found:
            try:
                out = project.finish(folder, log=self.say_log)
                self.emit({"type": "rendered", "project": os.path.basename(folder), "video": out})
            except Exception as e:  # noqa: BLE001 - one broken reel must not stop the others
                bad += 1
                self.say_log(f"{os.path.basename(folder)}: {e}")
        self._set("failed" if bad else "done")

    def stop(self):
        self._set("stopped")
        ai_agent.stop(self.proc)
