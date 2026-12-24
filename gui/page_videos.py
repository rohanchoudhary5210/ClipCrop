"""Videos page: every finished video, and any other one from this PC, played inside ClipCrop's window."""
import datetime
import os
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

from core import library, paths, thumbs

from .widgets import C, Btn, Covers, label


class VideosPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.path, self._from, self._web = None, "videos", None
        self.list = tk.Frame(self, bg=C["bg"])
        head = tk.Frame(self.list, bg=C["bg"])
        head.pack(fill="x", padx=24, pady=(18, 12))
        Btn(head, "Open a video", self.open_file, kind="quiet", icon="open", small=True).pack(side="right")
        label(head, "Videos", size=18, weight="bold").pack(anchor="w")
        label(head, "Click a video to watch it here. Open a video plays any other one from this PC.", muted=True).pack(anchor="w")
        self.covers = Covers(self.list, app)
        self.covers.pack(fill="both", expand=True, padx=(24, 8), pady=(0, 16))
        self.player = tk.Frame(self, bg=C["bg"])
        bar = tk.Frame(self.player, bg=C["bg"])
        bar.pack(fill="x", padx=8, pady=6)
        Btn(bar, "Back", self.back, kind="quiet", icon="back", small=True).pack(side="left")
        Btn(bar, "Show in folder", lambda: app.show_in_folder(self.path), kind="quiet", icon="folder", small=True).pack(side="right")
        self.edit_btn = Btn(bar, "Edit this reel", self.edit, kind="quiet", icon="edit", small=True)
        self.name = label(bar, "", muted=True)
        self.name.pack(side="left", padx=8)
        self.list.pack(fill="both", expand=True)

    # ---- the list ----
    def refresh(self):
        """Read the output folder again (when the page is shown)."""
        if not self.list.winfo_manager():
            return  # a video is playing
        found = [os.path.join(paths.OUTPUT, f) for f in paths.files(paths.OUTPUT) if f.lower().endswith(thumbs.VIDEO_EXT)]
        reels = self._reels()
        self.covers.fill([self._item(v, reels) for v in sorted(found, key=os.path.getmtime, reverse=True)], "No videos yet.")

    def _item(self, video, reels):
        when = datetime.datetime.fromtimestamp(os.path.getmtime(video)).strftime("%d %b %Y")
        return video, reels.get(os.path.normcase(video), (None, os.path.basename(video)))[1], when, lambda: self.play(video)

    def _reels(self):
        """{video: (id, hook)} of the reels ClipCrop can still edit."""
        from core.studio import project
        hooks = {s["id"]: s["hook"] for s in library.load_scripts()} | {r["id"]: r["hook"] for r in project.reels()}
        return {os.path.normcase(i["video"]): (sid, hooks[sid]) for sid, i in library.load_state().items()
                if i.get("video") and sid in hooks}

    def open_file(self):
        path = filedialog.askopenfilename(title="Open a video", initialdir=paths.OUTPUT, filetypes=[
            ("Videos", " ".join("*" + e for e in thumbs.VIDEO_EXT)), ("All files", "*.*")])
        if path:
            self.play(path)

    # ---- the player ----
    def play(self, path):
        self._from = self.app._page  # Back returns there
        self.path = os.path.normpath(path)
        self.name.configure(text=os.path.basename(path))
        self.edit_btn.pack_forget()
        if self._reel() or os.path.exists(self._clcp()):
            self.edit_btn.pack(side="right", padx=6)
        self.list.pack_forget()
        self.player.pack(fill="both", expand=True)
        self.app.show("videos")
        if self._web is None:
            try:
                from . import webframe
                self._web = webframe.WebFrame(self.player, lambda: self.app.call(self._no_web), bg=C["bg"])
                self._web.pack(fill="both", expand=True)
            except Exception:  # noqa: BLE001 - pywebview, .NET or WebView2 missing: Windows' own player still works
                self._web = False
        if not self._web:
            return self._no_web()
        self._web.go(Path(paths.ASSETS, "player.html").as_uri() + "#" + Path(self.path).as_uri())

    def _no_web(self):
        self._web = False
        self.app.open_path(self.path)
        self.back()

    def stop(self):
        """Back to the list; the video must not go on talking on a page nobody sees."""
        self.player.pack_forget()
        self.list.pack(fill="both", expand=True)
        if self._web:
            self._web.go("about:blank")

    def back(self):
        self.stop()
        self.app.show(self._from)

    def _reel(self):
        return self._reels().get(os.path.normcase(self.path), (None,))[0]

    def _clcp(self):
        return os.path.splitext(self.path)[0] + ".clcp"

    def edit(self):
        sid = self._reel()
        if sid:
            self.app.open_recent(sid)
        else:
            self.app.pages["studio"].open_file(self._clcp())
