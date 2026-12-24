"""One Studio run: an AI agent builds HyperFrames projects, then ClipCrop renders each one.
Everything the page or the app shows comes through subscribe(fn) as small dict events."""
import os
import threading
import time

from .. import ai_agent, library, paths
from . import captions as captions_layer
from . import clcp, editable, project, undo
from . import recording as recording_layer
from .activity import Tracker

SETTLE = 2.0  # wait this long before judging a changed file: the agent's own event may still be on its way

_apart = set()  # old reels opened on their own: a run making new reels must not watch or render them


class Session:
    def __init__(self, agent, request, live, fast=False, captions=False, recording=None, model="", effort="",
                 tidy=True, voice=""):
        self.model, self.effort, self.tidy, self.voice = model, effort, tidy, voice
        self.agent, self.request, self.live, self.fast = agent, request, live, fast
        self.captions, self.recording = captions, recording
        self.state, self.log, self.history = "new", [], []
        self.proc, self.started, self._subs, self._thread = None, 0.0, [], None
        self._lock = threading.RLock()
        self.tracker = Tracker(agent)
        self.chat = None  # the agent's conversation id, to resume exactly that one
        self.edited = set()  # files Rohan changed since the agent last heard about them
        self._queue, self._said = [], set()  # sentences waiting for the agent, and the projects they are about
        self._touching = set()  # reels the next turn is about: a copy is kept before the AI changes them
        self._undone = set()  # reels whose files were swapped by an undo since the AI last heard
        self._jobs = []  # (folder, project.Job) of the renders going on
        self._turn = 0  # a stopped or paused run's thread must not act for the run after it
        self._seen, self._read, self._known = {}, {}, []  # file times, activity file positions, project list
        self._paused_at = 0.0
        self.only = None  # the one project of a reopened reel

    @classmethod
    def reopen(cls, agent, folder, model="", effort=""):
        """A session for one reel that is already made: edit it, tell the AI, render again."""
        editable.fix(folder)
        s = cls(agent, "", True, model=model, effort=effort)
        s.state, s.started, s.only = "done", time.time(), folder
        _apart.add(folder)
        return s

    @property
    def locked(self):
        """True for a reel from a file whose sender Rohan hasn't said he trusts."""
        return bool(self.only) and clcp.locked(self.only)

    # ---- which AI ----
    @property
    def ai(self):
        return {"agent": self.agent, "model": self.model, "effort": self.effort}

    def choose(self, agent, model, effort):
        """What the AI's next turn runs on. Another AI can't go on with this one's conversation: it starts its own."""
        if not ai_agent.allowed(agent, model, effort):
            raise ValueError("That model or effort isn't available")
        if agent != self.agent and self.state not in ("running", "rendering", "paused"):
            self.join(15)  # the last words of a stopped AI belong to its own conversation
        with self._lock:
            if agent != self.agent:
                if self.state in ("running", "rendering", "paused"):
                    raise ValueError("Switch to another AI when this one is done")
                self.agent, self.chat, self.tracker = agent, None, Tracker(agent)
            self.model, self.effort = model, effort
        self.emit(dict(self.ai, type="ai"))

    # ---- events ----
    def subscribe(self, fn):
        self._subs.append(fn)

    def unsubscribe(self, fn):
        if fn in self._subs:
            self._subs.remove(fn)

    def emit(self, ev):
        with self._lock:
            if ev["type"] == "log":
                self.log = (self.log + [ev["text"]])[-500:]
            if ev["type"] != "progress":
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
    def projects(self, since=None):
        """Studio folders the agent made or changed since this run (or the given time) started."""
        if not os.path.isdir(paths.STUDIO):
            return []
        if self.only and since is None:
            return [self.only] if os.path.isdir(self.only) else []
        since = self.started if since is None else since
        out = []
        for name in sorted(os.listdir(paths.STUDIO)):
            f = os.path.join(paths.STUDIO, name)
            if not os.path.exists(os.path.join(f, "index.html")):
                continue  # studio-prepare writes it last: not ready yet
            if f != self.only if self.only else f in _apart or clcp.locked(f):
                continue
            stamps = [os.path.getmtime(f)]
            comp = os.path.join(f, "compositions")
            if os.path.isdir(comp):
                stamps += [os.path.getmtime(comp)] + [os.path.getmtime(os.path.join(comp, x)) for x in os.listdir(comp)]
            if max(stamps) >= since - 1:
                out.append(f)
        return out

    def _projects_changed(self):
        names = [os.path.basename(p) for p in self.projects()]
        if names != self._known:
            self._known = names
            self.emit({"type": "projects", "list": names})

    # ---- run ----
    def start(self):
        self.started = time.time()
        self._begin(self._whole_request(), None, self.started)

    def _whole_request(self):
        return captions_layer.ask_for(self.request) if self.captions else self.request

    def _begin(self, text, chat, since):
        """Start a turn of the agent in the background. Projects changed after `since` are rendered at its end."""
        with self._lock:
            self._turn += 1
            turn, before = self._turn, self._thread
            self._set("running")
            self._thread = threading.Thread(target=self._work, daemon=True,
                                            args=(turn, before, text, chat, since, self.model, self.effort))
            self._thread.start()

    def join(self, timeout=None):
        if self._thread:
            self._thread.join(timeout)

    def _going(self, turn):
        return turn == self._turn and self.state in ("running", "rendering")

    def _on_event(self, e):
        self.chat = ai_agent.conversation_id(e) or self.chat
        for ev in self.tracker.feed_event(e):
            self.emit(ev)
        for step, state in ai_agent.steps(e):
            self.emit({"type": "step", "id": step, "state": state})

    def _work(self, turn, before, text, chat, since, model, effort):
        if before:
            before.join(15)  # the stopped agent must be gone before its conversation goes on

        def keep(proc):
            self.proc = proc
            if not self._going(turn):  # paused or stopped while the agent was starting
                ai_agent.stop(proc)

        threading.Thread(target=self._watch, args=(turn,), daemon=True).start()
        mode = "edit" if self._said and not chat else True
        env = {}
        if self.captions:
            env[captions_layer.ENV] = "1"
        if self.voice:
            env[library.VOICE_ENV] = self.voice
        if self.recording:
            env[recording_layer.ENV] = self.recording
            if not self.tidy:
                env[recording_layer.KEEP_PAUSES] = "1"
            if not chat and mode is True:
                self.say_log("Listening to your recording (the first time takes a minute or two)…")
                try:
                    text = recording_layer.ask_for(text, self.recording)
                except Exception as e:  # noqa: BLE001 - e.g. no speech in it; shown to Rohan
                    self.say_log(f"Can't use this recording: {e}")
                    if self._going(turn):
                        self._set("failed")
                    return
        while self._going(turn):
            self._seen = {}
            self._keep_copies()
            ok = False
            try:
                ok = ai_agent.run(self.agent, text, False, self.say_log, keep=keep, on_event=self._on_event,
                             studio=mode, resume=chat, fast=self.fast, env=env,
                             model=model, effort=effort)
            except Exception as e:  # noqa: BLE001 - shown to Rohan, never silent
                self.say_log(f"Agent error: {e}")
            if not ok and self._going(turn):
                self.say_log("The AI stopped early: parts of the reel may be unfinished. Write to it to go on.")
            text = self._next(turn)
            if text is None and self._going(turn):
                self.render_all(since, ok)
                text = self._next(turn)  # said while it was rendering
                since = time.time()
            if text is None:
                return
            chat, mode, model, effort = self.chat, "edit", self.model, self.effort
            self._set("running")

    def render_all(self, since=None, ok=True):
        self._projects_changed()
        said = [os.path.join(paths.STUDIO, n) for n in self._said]
        found = sorted(set(self.projects(since)) | {p for p in said if os.path.isdir(p)})
        self._said = set()
        if not found:
            self.say_log("The AI didn't make any project")
            self._set("failed")
            return
        self._set("rendering")
        bad = 0
        for folder in found:
            if self.state != "rendering":
                return  # stopped
            try:
                if self.captions and since == self.started and not captions_layer.on(folder):
                    captions_layer.put(folder)  # the agent's commands didn't get the setting
            except Exception as e:  # noqa: BLE001 - one broken reel must not stop the others
                bad += 1
                self.say_log(f"{os.path.basename(folder)}: {e}")
                continue
            job = self._job(folder)
            with self._lock:
                if self.state != "rendering":
                    return
                self._jobs.append((folder, job))
            bad += not self._render(folder, job)
        if self.state == "rendering":
            self._set("done" if ok and not bad else "failed")

    def finish(self, folder):
        """Render this reel again, in the background. False if that is going on already."""
        job = self._job(folder)
        with self._lock:
            if any(f == folder for f, _ in self._jobs):
                return False
            self._jobs.append((folder, job))
        threading.Thread(target=self._render, args=(folder, job), daemon=True).start()
        return True

    def _job(self, folder):
        name = os.path.basename(folder)
        return project.Job(lambda pct: self.emit({"type": "progress", "project": name, "pct": pct}))

    def _render(self, folder, job):
        """Render one reel and tell the page how it went. True if there is a video."""
        name = os.path.basename(folder)
        self.emit({"type": "rendering", "project": name})
        editable.fix(folder)
        self.own_change(folder)
        try:
            end = {"type": "rendered", "project": name, "video": project.finish(folder, log=self.say_log, job=job)}
        except project.Stopped:
            end = {"type": "render_failed", "project": name, "error": ""}
        except Exception as e:  # noqa: BLE001 - shown on the page
            self.say_log(f"{name}: {e}")
            end = {"type": "render_failed", "project": name, "error": str(e)}
        with self._lock:
            self._jobs.remove((folder, job))
        self.emit(end)
        return end["type"] == "rendered"

    def stop(self):
        with self._lock:
            self._set("stopped")
            self._queue, self._said, self._touching = [], set(), set()
            self.emit({"type": "queue", "items": []})
            jobs = [job for _, job in self._jobs]
        for job in jobs:
            job.stop()
        ai_agent.stop(self.proc)

    # ---- pause and resume ----
    def pause(self, reason="button"):
        with self._lock:
            if self.state != "running":
                return False
            self.state, self._paused_at = "paused", time.time()
            self.emit({"type": "paused", "reason": reason})
        ai_agent.stop(self.proc)
        return True

    def resume(self, extra=""):
        """Go on after a pause, telling the agent what Rohan changed. False if not paused."""
        with self._lock:
            if self.state != "paused":
                return False
            text = "\n".join(t for t in (self._changes(), extra) if t)
            if self.chat:
                self._begin(text or "Continue where you stopped.", self.chat, self.started)
            else:  # paused before the agent even started a conversation
                self._begin("\n".join(t for t in (self._whole_request(), text) if t), None, self.started)
            return True

    def _changes(self):
        """A sentence about the files Rohan changed, or "" if none."""
        files = self.edited | {p for f in self.projects() for p, m in self._files(f) if m > self._paused_at}
        self.edited = set()
        if not files:
            return ""
        names = ", ".join(sorted(os.path.relpath(p, paths.STUDIO) for p in files))
        return (f"Rohan changed these files while you were paused: {names}. Re-read them, keep his changes, "
                "and continue. If index.html is in the list, scene lengths may have changed: re-read timings.json.")

    # ---- watching the project files ----
    @staticmethod
    def _files(folder):
        """(path, mtime) of the files an edit can touch: index.html and the scenes."""
        comp = os.path.join(folder, "compositions")
        names = [os.path.join(comp, x) for x in os.listdir(comp)] if os.path.isdir(comp) else []
        out = []
        for p in [os.path.join(folder, "index.html")] + names:
            try:
                out.append((p, os.path.getmtime(p)))
            except OSError:
                pass  # deleted, or being replaced right now
        return out

    def _watch(self, turn):
        while self._going(turn):
            try:
                if self.state == "running":
                    self._projects_changed()
                    self.read_activity()
                    self.check_edits()
            except OSError:
                pass  # a folder went away while we looked
            time.sleep(0.5)

    def read_activity(self):
        """New whole lines of every project's .activity.jsonl become arrows."""
        for folder in self.projects():
            path = os.path.join(folder, ".activity.jsonl")
            if not os.path.exists(path):
                continue
            with open(path, "rb") as f:
                f.seek(self._read.get(path, 0))
                lines = f.read().split(b"\n")
            self._read[path] = self._read.get(path, 0) + sum(len(x) + 1 for x in lines[:-1])
            for line in lines[:-1]:
                for ev in self.tracker.feed_activity(line.decode("utf-8", "replace")):
                    self.emit(dict(ev, project=os.path.basename(folder)))

    def own_change(self, folder):
        """ClipCrop changed this project itself (e.g. captions on): not a hand edit that should pause the AI."""
        self._seen.update(self._files(folder))

    def check_edits(self, now=None):
        """Pause the AI when a file changed and the agent didn't do it."""
        now = now or time.time()
        for folder in self.projects():
            for path, mtime in self._files(folder):
                if self._seen.setdefault(path, mtime) == mtime or now - mtime < SETTLE:
                    continue
                self._seen[path] = mtime
                if not self.tracker.explains(path, mtime):
                    self.edited.add(path)
        if self.edited:
            self.pause("hand edit")

    # ---- undo ----
    def _keep_copies(self):
        with self._lock:
            names, self._touching = self._touching, set()
        for name in sorted(names):
            try:
                undo.keep(os.path.join(paths.STUDIO, name))
            except OSError as e:
                self.say_log(f"Couldn't keep a copy of {name}, so this change can't be undone: {e}")

    def undo(self, name):
        """Take back what the AI did for the last sentence about this reel; the same again brings it back."""
        if self.state in ("running", "rendering"):
            raise ValueError("The AI is still working. Try again when it's done")
        undo.undo(os.path.join(paths.STUDIO, name))
        self._undone.add(name)

    # ---- Tell the AI ----
    def say(self, text, name):
        """Send Rohan's sentence to the agent: now, or after the current run if it is busy."""
        try:
            selected = project.selection(os.path.join(paths.STUDIO, name))
        except Exception:  # noqa: BLE001 - the sentence matters more than the selection
            selected = ""
        text = f"Rohan says about studio\\{name} (selected: {selected or 'nothing'}): {text}"
        with self._lock:
            if name in self._undone:
                self._undone.remove(name)
                text = f"Rohan undid your last change in studio\\{name}, or brought it back: re-read its files first.\n{text}"
            self._said.add(name)
            self._touching.add(name)
            if self.state in ("running", "rendering"):
                self._queue.append(text)
                self.emit({"type": "queue", "items": list(self._queue)})
            elif not self.resume(text):
                self._begin(text, self.chat, time.time())

    def _next(self, turn):
        """The queued sentences as one turn, or None."""
        with self._lock:
            if turn != self._turn or self.state in ("paused", "stopped") or not self._queue:
                return None
            text, self._queue = "\n".join(self._queue), []
            self.emit({"type": "queue", "items": []})
            return text
