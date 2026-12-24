"""Studio page: every HyperFrames reel, and its editor inside this window."""
import datetime
import os
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

from core import library, paths

from .widgets import C, Btn, Covers, label

TRUST = """This reel came from a file. Do you trust the person who sent it?

Yes: everything works. The AI reads the reel and can run commands on this PC, so a bad file could misuse it.

No: you can still edit it by hand. The AI and your Library stay off for this reel."""


class StudioPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self._open = {}  # session -> its page URL
        self._url, self._web = None, None
        self.list = tk.Frame(self, bg=C["bg"])
        head = tk.Frame(self.list, bg=C["bg"])
        head.pack(fill="x", padx=24, pady=(18, 12))
        Btn(head, "Open a file", self.open_file, kind="quiet", icon="open", small=True).pack(side="right")
        label(head, "Studio", size=18, weight="bold").pack(anchor="w")
        label(head, "Click a reel to edit it yourself or tell the AI what to change. New ones come from "
                    "Write scripts, with Studio reel or My face and voice.", muted=True).pack(anchor="w")
        self.rows = Covers(self.list, app)
        self.rows.pack(fill="both", expand=True, padx=(24, 8), pady=(0, 16))
        self.editor = tk.Frame(self, bg=C["bg"])
        bar = tk.Frame(self.editor, bg=C["bg"])
        bar.pack(fill="x", padx=8, pady=6)
        Btn(bar, "All reels", self.show_list, kind="quiet", icon="back", small=True).pack(side="left")
        Btn(bar, "Open in a separate window", self._window, kind="quiet", icon="open", small=True).pack(side="right")
        self.note = label(self.editor, "The Studio is open in its own window.", muted=True)
        self.list.pack(fill="both", expand=True)

    # ---- the list ----
    def show_list(self):
        self.editor.pack_forget()
        self.list.pack(fill="both", expand=True)
        self.refresh()

    def refresh(self):
        """Read the reels again (when the page is shown)."""
        if not self.list.winfo_manager():
            return  # the editor is open
        from core.studio import project
        state = library.load_state()
        self.rows.fill([self._item(r, state.get(r["id"]) or {}) for r in project.reels()], "No Studio reels yet.")

    def _item(self, reel, info):
        when = datetime.datetime.fromtimestamp(reel["changed"]).strftime("%d %b %Y")
        return (info.get("video", ""), reel["hook"], f"{info['duration']} s · {when}" if info.get("duration") else when,
                lambda: self.open_reel(reel["folder"]), lambda: self._delete(reel))

    # ---- deleting ----
    def _delete(self, reel):
        if messagebox.askyesno("ClipCrop", f"Delete this reel?\n\n{reel['hook']}\n\nIts Studio folder goes to the Recycle Bin. "
                                           "The finished video stays in the output folder.", icon="warning", default="no"):
            self.remove([reel["id"]])

    def remove(self, ids):
        """Take these reels off every list, and their Studio folders to the Recycle Bin. False if one had to stay."""
        from core.studio import project, server
        reels = [r for r in project.reels() if r["id"] in ids]
        folders = {r["folder"] for r in reels}
        sessions = [s for s in [self.app.pages["prompt"].studio_session(), *self._open] if s]
        if any(s.state in ("running", "rendering", "paused") and folders & set(s.projects()) for s in sessions):
            messagebox.showinfo("ClipCrop", "This reel is being made or changed right now. Stop that first, then delete it.")
            return False
        for s in [s for s in self._open if s.only in folders]:
            s.stop()
            del self._open[s]
        stuck = {}
        for r in reels:
            try:
                server.delete(r["folder"])
            except OSError as e:
                stuck[r["id"]] = str(e)
        library.delete_many([i for i in ids if i not in stuck])
        self.refresh()
        self.app.refresh_recent()
        self.app._badge()
        if stuck:
            messagebox.showerror("ClipCrop", "\n\n".join(stuck.values()))
        return not stuck

    def open_file(self, path=None):
        """A reel from a .clcp file: ClipCrop saves one next to every video."""
        from core.studio import clcp
        path = path or filedialog.askopenfilename(title="Open a reel to edit", initialdir=paths.OUTPUT,
                                                  filetypes=[("ClipCrop reel", "*.clcp")])
        password, got = None, None
        while path and not got:
            try:
                got = clcp.open_file(path, password)
            except clcp.Locked as e:
                password = simpledialog.askstring("ClipCrop", str(e), show="•", parent=self)
                if not password:
                    return
            except (OSError, ValueError) as e:
                return messagebox.showerror("ClipCrop", str(e))
        if got and os.path.isabs(got):
            self.open_reel(got)
        elif got:
            self._open_frames(got)

    def _open_frames(self, sid):
        """A reel from New reel or Batch is edited on the New reel page."""
        page = self.app.pages["create"]
        if page.unsaved() and not messagebox.askyesno("ClipCrop", "The New reel page has a reel you haven't made yet. Replace it "
                                                      "with this one?\n\nNo: keep it. This one waits under Open saved.", default="no"):
            return
        page.open_script(sid)
        self.app.show("create")

    # ---- the editor ----
    def open_reel(self, folder):
        from core.studio import clcp
        from core.studio.session import Session
        trusted = clcp.locked(folder) and messagebox.askyesno("ClipCrop", TRUST, icon="warning", default="no")
        if trusted:
            clcp.trust(folder)
        mine = self.app.pages["prompt"].studio_session()  # the run that is making it, if any
        session = next((s for s in [mine] + list(self._open) if s and folder in s.projects()), None)
        if session is None:
            agent, model, effort = self.app.pages["prompt"].ai
            session = Session.reopen(agent, folder, model, effort)
            session.subscribe(lambda e: e["type"] == "rendered" and self.app.call(self.app.refresh_recent))
        if trusted:
            session.emit({"type": "locked", "on": False})  # its page may be open already
        self.open_session(session)

    def open_session(self, session):
        """Show this session's Studio on this page (or in an Edge window where WebView2 is missing)."""
        from core.studio import server
        if session not in self._open:
            self._open[session] = server.serve(session)
            session.subscribe(lambda e: e["type"] == "ai" and self.app.call(  # what he picks there is his choice everywhere
                lambda: self.app.pages["prompt"].set_ai(e["agent"], e["model"], e["effort"])))
        url = self._open[session]
        self.list.pack_forget()
        self.editor.pack(fill="both", expand=True)
        self.app.show("studio")
        if self._web is None:
            try:
                from .webframe import WebFrame
                self._web = WebFrame(self.editor, lambda: self.app.call(self._no_web), bg=C["bg"])
                self._web.pack(fill="both", expand=True)
            except Exception:  # noqa: BLE001 - pywebview, .NET or WebView2 missing: the Edge window still works
                self._url = url
                return self._no_web()
        if self._web is False:
            self._url = url
            return self._window()
        if url != self._url:
            self._web.go(url)
        self._url = url

    def _no_web(self):
        if self._web:
            self._web.pack_forget()
        self._web = False
        self.note.pack(pady=40)
        self._window()

    def _window(self):
        from core.studio import server
        if self._url:
            server.open_window(self._url)

    def close(self):
        """ClipCrop is closing: stop every Studio agent and HyperFrames' background previews."""
        if self._open:
            from core.studio import server
            for s in self._open:
                s.stop()
            server.stop_previews()
