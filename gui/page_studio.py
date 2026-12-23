"""Studio page: every HyperFrames reel, and its editor inside this window."""
import datetime
import os
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

from core import library, paths

from .widgets import C, F, Btn, ScrollFrame, label

COVER_W, COVER_H, GAP = 160, 284, 16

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
        self.rows = ScrollFrame(self.list)
        self.rows.pack(fill="both", expand=True, padx=(24, 8), pady=(0, 16))
        self.rows.bind("<Configure>", lambda e: self._arrange())
        self.tiles = []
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
        for w in self.rows.inner.winfo_children():
            w.destroy()
        reels, state = project.reels(), library.load_state()
        if not reels:
            label(self.rows.inner, "No Studio reels yet.", muted=True).pack(anchor="w", pady=20)
        self.tiles = [self._tile(r, state.get(r["id"]) or {}) for r in reels]
        self._arrange()

    def _arrange(self):
        """As many covers in a row as fit."""
        n = max((self.rows.winfo_width() - 16 + GAP) // (COVER_W + 4 + GAP), 1)  # 16: the scrollbar, 4: a cover's border
        for i, tile in enumerate(self.tiles):
            tile.grid(row=i // n, column=i % n, sticky="n", padx=(0, GAP), pady=(0, 20))

    def _tile(self, reel, info):
        tile = tk.Frame(self.rows.inner, bg=C["bg"], cursor="hand2")
        cover = tk.Canvas(tile, width=COVER_W, height=COVER_H, bg=C["card"], highlightthickness=2, highlightbackground=C["line"])
        video = info.get("video", "")
        if not os.path.exists(video):
            cover.create_text(COVER_W // 2, COVER_H // 2, text="No video yet", fill=C["muted"], font=F(9))
        self.app.thumb(video, COVER_W, COVER_H, lambda img: img and cover.winfo_exists() and
                       cover.create_image(2, 2, image=img, anchor="nw"))
        hook = reel["hook"]
        when = datetime.datetime.fromtimestamp(reel["changed"]).strftime("%d %b %Y")
        parts = [cover, label(tile, hook if len(hook) < 47 else hook[:45] + "…", wraplength=COVER_W),
                 label(tile, f"{info['duration']} s · {when}" if info.get("duration") else when, muted=True, size=9)]
        for w, gap in zip(parts, ((0, 6), 0, 0)):
            w.pack(anchor="w", pady=gap)
        for w in [tile, *parts]:
            w.bind("<Button-1>", lambda e: self.open_reel(reel["folder"]))
            w.bind("<Enter>", lambda e: cover.configure(highlightbackground=C["muted"]))
            w.bind("<Leave>", lambda e: cover.configure(highlightbackground=C["line"]))
        return tile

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
