"""ClipCrop - desktop app. Start with ClipCrop.bat (or ClipCrop.exe from the portable zip)."""
import os
import queue
import socket
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

from core import config, downloads, ff, fonts, library, paths, pipeline, thumbs, tts, winopen
from gui.page_batch import BatchPage
from gui.page_coded import CodedPage
from gui.page_create import CreatePage
from gui.page_downloads import DownloadsPage
from gui.page_footage import FootagePage
from gui.page_misc import HelpPage, PromptPage
from gui.page_settings import SettingsPage
from gui.page_studio import StudioPage
from gui.page_videos import VideosPage
from gui import widgets as W
from gui.widgets import C, F, FM, Btn, icon_label, install_wheel, label, voice_choices

APP_NAME = "ClipCrop"
NAV = [("create", "video", "New reel"), ("batch", "list", "Batch"), ("videos", "movie", "Videos"), ("prompt", "edit", "Write scripts"),
       ("studio", "play", "Studio"), ("footage", "cut", "Edit footage"), ("coded", "video", "Coded reel"), ("downloads", "download", "Downloads"), ("settings", "settings", "Settings")]
COMMON_FONTS = ["Arial Black", "Impact", "Segoe UI Black", "Bahnschrift", "Nirmala UI", "Arial", "Verdana",
                "Montserrat", "Montserrat Black", "Bebas Neue", "Anton", "Poppins", "Roboto"]


def open_path(p):
    if sys.platform == "win32":
        os.startfile(p)
    else:
        subprocess.Popen(["xdg-open", p])


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        try:  # window + taskbar icon
            self._win_icon = tk.PhotoImage(file=os.path.join(paths.ASSETS, "logo_64.png"))
            self.iconphoto(True, self._win_icon)
            if sys.platform == "win32":
                self.iconbitmap(default=os.path.join(paths.ASSETS, "clipcrop.ico"))
        except tk.TclError:
            pass
        self.geometry("1360x860")
        self.minsize(1180, 740)
        W.init_fonts(self)
        try:
            import sv_ttk
            sv_ttk.set_theme("dark")
            self.update()  # the theme paints its colours once, now; every later style change would repaint over ours
            self.unbind_class(self.winfo_class(), "<<ThemeChanged>>")
        except Exception:
            ttk.Style(self).theme_use("clam")
        self.configure(bg=C["bg"])  # after the theme, which paints the window too
        W.flat_fields(self)  # fast-drawing fields: no lag when maximising or switching pages
        st = ttk.Style(self)
        st.configure(".", font=F(10))
        self.option_add("*TCombobox*Listbox.background", C["card2"])
        self.option_add("*TCombobox*Listbox.foreground", C["fg"])
        self.option_add("*TCombobox*Listbox.selectBackground", C["on"])
        self.option_add("*TCombobox*Listbox.font", F(10))

        self.cfg, self.sec = config.load_config(), config.load_secrets()  # first: it knows where his folders are
        self.custom_fonts = fonts.load_all()  # fonts\ folder: usable without installing them
        self._font_boxes, self._voice_boxes, self._folder_listeners = [], [], []
        self._build_font_list()
        self.q = queue.Queue()
        self.busy, self.stop_flag, self._done_cb = False, False, None
        self.job_total, self.job_done, self.job_step = 0, 0, 0.0
        self._thumbs, self._toast_job = {}, None
        self._thumb_slots = threading.Semaphore(4)  # each one runs FFmpeg; the look picker asks for 99 at once
        self.quality = tk.StringVar(value=self.cfg.get("quality", "best"))  # shared by Create + Settings

        self._sidebar()
        self.main = tk.Frame(self, bg=C["bg"])
        self.main.pack(side="left", fill="both", expand=True)
        self._jobbar()  # packed first so a tall page can never push it off the window
        self.pages_box = tk.Frame(self.main, bg=C["bg"])
        self.pages_box.pack(fill="both", expand=True)

        self.pages = {"create": CreatePage(self.pages_box, self), "batch": BatchPage(self.pages_box, self),
                      "prompt": PromptPage(self.pages_box, self), "settings": SettingsPage(self.pages_box, self),
                      "downloads": DownloadsPage(self.pages_box, self), "help": HelpPage(self.pages_box, self),
                      "coded": CodedPage(self.pages_box, self), "studio": StudioPage(self.pages_box, self),
                      "videos": VideosPage(self.pages_box, self)}
        self.pages["footage"] = FootagePage(self.pages_box, self)  # it shows the AI picked on Write scripts
        install_wheel(self)
        self.show("create")
        self._badge()
        self.refresh_recent()
        self.update_download_badge()
        self.after(900, self._offer_ffmpeg)
        self.tutorial = None
        self.after(1200, self._first_tutorial)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(120, self._drain)
        self.after(700, self._watch_files)
        threading.Thread(target=self._system_check, daemon=True).start()

    # ================= sidebar =================
    def _sidebar(self):
        side = tk.Frame(self, bg=C["side"], width=232, highlightthickness=0)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Frame(self, bg=C["line"], width=1).pack(side="left", fill="y")
        brand = tk.Frame(side, bg=C["side"])
        brand.pack(fill="x", padx=20, pady=(22, 24))
        try:
            self._logo = tk.PhotoImage(file=os.path.join(paths.ASSETS, "logo_34.png"))
            tk.Label(brand, image=self._logo, bg=C["side"]).pack(side="left")
        except tk.TclError:
            pass
        tk.Label(brand, text="ClipCrop", bg=C["side"], fg=C["fg"], font=(W.DISPLAY, 14)).pack(side="left", padx=(10, 0))
        self.nav = {}
        for key, icon, text in NAV:
            self.nav[key] = self._nav_row(side, key, icon, text)
        bottom = tk.Frame(side, bg=C["side"])
        bottom.pack(side="bottom", fill="x")  # before the recent reels: a small window cuts those short, never Help
        self.recent_box = tk.Frame(side, bg=C["side"])
        self.recent_box.pack(fill="x", padx=20, pady=(24, 0))
        # status: one quiet line per part, a dot shows ready / missing
        box = tk.Frame(bottom, bg=C["side"])
        box.pack(fill="x", padx=20, pady=(0, 8))
        self.sys_rows = {}
        for k, t in (("ffmpeg", "Video engine"), ("gpu", "GPU"), ("net", "Internet"), ("voice", "Voice")):
            r = tk.Frame(box, bg=C["side"])
            r.pack(fill="x", pady=2)
            dot = tk.Canvas(r, width=6, height=6, bg=C["side"], highlightthickness=0)
            dot.pack(side="left", padx=(0, 8))
            dot.create_oval(0, 0, 6, 6, fill=C["faint"], outline="", tags="d")
            tk.Label(r, text=t, bg=C["side"], fg=C["muted"], font=F(9)).pack(side="left")
            v = tk.Label(r, text="…", bg=C["side"], fg=C["fg2"], font=F(9))
            v.pack(side="right")
            self.sys_rows[k] = (dot, v)
        for w in self._nav_row(bottom, "tutorial", "info", "Tutorial", pady=(4, 0)):  # not a page: it walks over them
            w.bind("<Button-1>", lambda e: self.start_tutorial())
        self.nav["help"] = self._nav_row(bottom, "help", "help", "Help", pady=(0, 16))

    def start_tutorial(self):
        from gui.tutorial import Tutorial
        if self.tutorial:
            self.tutorial.close()
        self.tutorial = Tutorial(self)
        return self.tutorial

    def _first_tutorial(self):
        if not self.tutorial and not self.cfg.get("tutorial_seen") and downloads.installed("ffmpeg"):
            self.start_tutorial()

    def _nav_row(self, side, key, icon, text, pady=(0, 2)):
        row = tk.Frame(side, bg=C["side"], cursor="hand2", height=36)
        row.pack(fill="x", padx=12, pady=pady)
        row.pack_propagate(False)
        ic = icon_label(row, icon, size=12, fg=C["muted"], bg=C["side"], width=2)
        ic.pack(side="left", padx=(8, 6))
        tx = tk.Label(row, text=text, bg=C["side"], fg=C["fg2"], font=F(10), anchor="w")
        tx.pack(side="left", fill="x", expand=True)
        badge = tk.Label(row, text="", bg=C["side"], fg=C["muted"], font=FM(9))
        badge.pack(side="right", padx=10)
        for w in (row, ic, tx, badge):
            w.bind("<Button-1>", lambda e, k=key: self.show(k))
            w.bind("<Enter>", lambda e, r=(row, ic, tx, badge), k=key: self._nav_hover(r, k, True))
            w.bind("<Leave>", lambda e, r=(row, ic, tx, badge), k=key: self._nav_hover(r, k, False))
        return (row, ic, tx, badge)

    def _nav_hover(self, widgets, key, on):
        if getattr(self, "_page", None) == key:
            return
        for w in widgets:
            w.configure(bg=C["hover"] if on else C["side"])

    def refresh_recent(self):
        """Sidebar list of the last reels made: click one to open it on the New reel page."""
        for w in self.recent_box.winfo_children():
            w.destroy()
        st = library.load_state()
        scripts = {s["id"]: s for s in library.load_scripts()}
        made = sorted(((sid, i) for sid, i in st.items() if i.get("status") in ("made", "uploaded") and sid in scripts
                       and os.path.exists(i.get("video", ""))), key=lambda x: x[1].get("made_at", ""), reverse=True)[:4]
        if not made:
            return
        tk.Label(self.recent_box, text="Recent reels", bg=C["side"], fg=C["muted"], font=F(9)).pack(anchor="w",
                                                                                                 pady=(0, 6))
        import datetime
        today = datetime.date.today().isoformat()
        for sid, info in made:
            r = tk.Frame(self.recent_box, bg=C["side"], cursor="hand2")
            r.pack(fill="x", pady=3)
            cv = tk.Canvas(r, width=22, height=38, bg=C["card2"], highlightthickness=0)
            cv.pack(side="left")
            self.thumb(info["video"], 22, 38, lambda img, cv=cv: img and cv.winfo_exists() and
                       cv.create_image(0, 0, image=img, anchor="nw"))
            t = tk.Frame(r, bg=C["side"])
            t.pack(side="left", fill="x", expand=True, padx=(10, 0))
            hook = scripts[sid]["hook"]
            tk.Label(t, text=hook if len(hook) < 24 else hook[:22] + "…", bg=C["side"], fg=C["fg2"], font=F(9),
                     anchor="w").pack(fill="x")
            when = "today" if info.get("made_at", "").startswith(today) else info.get("made_at", "")[:10]
            tk.Label(t, text=f"{info.get('duration', '?')} s · {when}", bg=C["side"], fg=C["muted"], font=FM(8),
                     anchor="w").pack(fill="x")
            for w in (r, cv, t) + tuple(t.winfo_children()):
                w.bind("<Button-1>", lambda e, sid=sid: self.open_recent(sid))

    def open_recent(self, sid):
        """A Studio reel opens in the Studio: on the New reel page its frames would be empty."""
        from core.studio import project
        folder = next((r["folder"] for r in project.reels() if r["id"] == sid), None)
        if folder:
            self.show("studio")
            self.pages["studio"].open_reel(folder)
        else:
            self.show("create")
            self.pages["create"].open_script(sid)

    HIDE = "offscreen"  # hidden pages stay laid out but parked off screen ("unmap" takes them off entirely)
    OFF = -30000

    def show(self, key):
        """Switch page. Pages are built once. The new page is sized first and moved into view in one go,
        then the old one is parked off screen: nothing is rebuilt, nothing jumps while it appears, and
        resizing or maximising only lays out and paints the page you can see."""
        old = getattr(self, "_page", None)
        self._page = key
        if not getattr(self, "_stacked", False):
            self.pages_box.bind("<Configure>", self._box_resized)
            self._stacked = True
            if self.HIDE == "offscreen":
                w, h = self._size_now()
                for p in self.pages.values():
                    p.place(in_=self.pages_box, x=self.OFF, y=0, width=w, height=h)
                    p._size = (w, h)
        if key == "batch":
            self.pages["batch"].refresh_if_changed()  # update the list before it is shown, only if needed
        elif key == "studio":
            self.pages["studio"].refresh()
        elif key == "videos":
            self.pages["videos"].refresh()
        if old == "videos" and key != old:
            self.pages["videos"].stop()
        page = self.pages[key]
        self._place(page)
        page.tkraise()
        if old and old != key and old in self.pages:
            if self.HIDE == "offscreen":
                self.pages[old].place_configure(x=self.OFF)
            else:
                self.pages[old].place_forget()
        for k, (row, ic, tx, badge) in self.nav.items():
            on = k == key
            bg = C["sel"] if on else C["side"]
            for w in (row, ic, tx):
                w.configure(bg=bg)
            badge.configure(bg=bg)
            ic.configure(fg=C["fg"] if on else C["muted"])
            tx.configure(fg=C["fg"] if on else C["fg2"])

    def _size_now(self):
        return getattr(self, "_box_size", None) or (max(self.pages_box.winfo_width(), 1),
                                                     max(self.pages_box.winfo_height(), 1))

    def _place(self, page):
        w, h = self._size_now()
        if not page.winfo_manager():
            page.place(in_=self.pages_box, x=0, y=0, width=w, height=h)
            page._size = (w, h)
        else:
            self._fit_page(page)
            page.place_configure(x=0)

    def _box_resized(self, e):
        self._box_size = (e.width, e.height)
        page = self.pages.get(getattr(self, "_page", ""))
        if page is not None:
            self._fit_page(page)
        if self.HIDE == "offscreen":
            # once resizing has stopped, quietly bring the hidden pages to the new size, one at a time,
            # so switching to them later only has to move them into view
            if getattr(self, "_fit_job", None):
                self.after_cancel(self._fit_job)
            self._fit_job = self.after(400, self._fit_hidden)

    def _fit_hidden(self):
        self._fit_job = None
        for p in self.pages.values():
            if getattr(p, "_size", None) != getattr(self, "_box_size", None):
                self._fit_page(p)
                self._fit_job = self.after(60, self._fit_hidden)  # next page a moment later
                return

    def _fit_page(self, page):
        size = self._size_now()
        if size[0] > 1 and getattr(page, "_size", None) != size:
            page.place_configure(width=size[0], height=size[1])
            page._size = size

    def _badge(self):
        n = len(library.load_scripts())
        row, ic, tx, badge = self.nav["batch"]
        badge.configure(text=str(n) if n else "")

    def _on_close(self):
        try:
            self.pages["create"].save_draft()  # never lose the reel you were working on
            self.pages["settings"].close()
            self.pages["prompt"].close_studio()
            self.pages["studio"].close()
            self.pages["footage"].close()
        finally:
            self.destroy()

    def restart(self):
        """Close without saving anything, the files on disk are newer than this window, and open again."""
        self.pages["studio"].close()
        subprocess.Popen([sys.executable] + ([] if getattr(sys, "frozen", False) else [os.path.join(paths.BASE, "app.py")]))
        self.destroy()

    def update_download_badge(self):
        row, ic, tx, badge = self.nav["downloads"]
        missing = not downloads.installed("ffmpeg")
        badge.configure(text="needed" if missing else "", fg=C["acc"] if missing else C["muted"])

    def _watch_files(self):
        """A .clcp file was double-clicked while this window is open."""
        self.after(700, self._watch_files)
        path = winopen.asked()
        if path:
            self.deiconify()
            self.lift()
            self.focus_force()
            self.pages["studio"].open_file(path)

    def _offer_ffmpeg(self):
        if downloads.installed("ffmpeg"):
            return
        if messagebox.askyesno(APP_NAME, "ClipCrop needs FFmpeg (the video engine, ≈ 115 MB) to make videos.\n\n"
                                         "Download it now?"):
            self.show("downloads")
            self.pages["downloads"].start("ffmpeg")
        else:
            self.toast("You can download FFmpeg any time on the Downloads page")

    def recheck_system(self):
        threading.Thread(target=self._system_check, daemon=True).start()
        self.update_download_badge()

    def _system_check(self):
        f = ff.find("ffmpeg")
        enc = ff.pick_encoder(self.cfg.get("encoder", "auto")) if f else None
        try:
            socket.create_connection(("speech.platform.bing.com", 443), timeout=3).close()
            net = True
        except OSError:
            net = False
        self.call(lambda: self._set_sys(f, enc, net))

    def _set_sys(self, f, enc, net):
        rows = (("ffmpeg", bool(f), "ready" if f else "missing"),
                ("gpu", enc == "h264_nvenc", "NVENC" if enc == "h264_nvenc" else ("CPU" if enc else "–")),
                ("net", net, "online" if net else "offline"))
        for k, ok, txt in rows:
            dot, v = self.sys_rows[k]
            dot.itemconfigure("d", fill=C["green"] if ok else (C["amber"] if k != "ffmpeg" else C["red"]))
            v.configure(text=txt)
        if not f:
            self.log("FFmpeg not found - double-click ClipCrop.bat, then restart ClipCrop.", "err")
        self.net = net
        self.on_settings_saved()

    def on_settings_saved(self):
        eng = self.cfg.get("tts_engine", "edge")
        dot, v = self.sys_rows["voice"]
        missing = eng == "piper" and not tts.piper_ready(self.cfg)
        v.configure(text="online for now" if missing else  # Edge speaks until Piper is there
                    {"edge": "online", "piper": "offline", "sapi": "Windows"}.get(eng, eng))
        dot.itemconfigure("d", fill=C["amber"] if missing else C["green"])
        cp = self.pages.get("create") if hasattr(self, "pages") else None
        if cp:
            cp.changed()

    # ================= job bar + log =================
    # step key in the log -> (index, start fraction, end fraction) of one reel
    STEP_MARKS = [(" voice (", 0, 0.03, 0.25), (" visuals (", 1, 0.25, 0.33), (" cutting ", 1, 0.33, 0.80),
                  (" captions + music", 2, 0.80, 0.98)]
    STEP_NAMES = ["Voice", "Clips", "Captions & music"]

    def _jobbar(self):
        self.logbox = tk.Text(self.main, height=9, bg=C["field"], fg="#c8ccd4", bd=0, padx=10, pady=6,
                              font=FM(9), highlightthickness=1, highlightbackground=C["line"])
        self.logbox.tag_configure("err", foreground=C["red"])
        self.logbox.tag_configure("ok", foreground=C["green"])
        box = self._jobbar_frame = tk.Frame(self.main, bg=C["bg"])
        box.pack(side="bottom", fill="x", padx=24, pady=(0, 10))
        self._slim = tk.Frame(box, bg=C["bg"])  # shown while nothing is being made
        label(self._slim, "Ready", muted=True, size=9).pack(side="left")
        self._bar = tk.Frame(box, bg=C["card"], highlightthickness=1, highlightbackground=C["line"])
        inner = tk.Frame(self._bar, bg=C["card"])
        inner.pack(fill="x", padx=14, pady=10)
        self.jb_icon = tk.Canvas(inner, width=34, height=34, bg=C["card"], highlightthickness=0)
        self.jb_icon.pack(side="left")
        # fixed-size text block: changing text never moves the rest of the bar
        txt = tk.Frame(inner, bg=C["card"], width=400, height=46)
        txt.pack(side="left", padx=(12, 8))
        txt.pack_propagate(False)
        self.jb_title = label(txt, "", size=10, weight="bold", bg=C["card"])
        self.jb_title.pack(anchor="w")
        self.jb_time = label(txt, "", muted=True, size=9, bg=C["card"])
        self.jb_time.place(relx=1.0, x=0, y=2, anchor="ne")
        self.jb_sub = label(txt, "", muted=True, size=9, bg=C["card"])
        self.jb_sub.pack(anchor="w")
        self.log_btns = [Btn(p, "Log", self.toggle_log, small=True, kind="quiet") for p in (self._slim, inner)]
        for b in self.log_btns:
            b.pack(side="right", padx=(6, 0))
        self.stop_btn = Btn(inner, "Stop", self.stop, small=True, icon="stop")
        self.stop_btn.pack(side="right")
        self.jb_pct = tk.Label(inner, text="", bg=C["card"], fg=C["fg"], font=FM(14), width=5, anchor="e")
        self.jb_pct.pack(side="right", padx=(10, 14))
        self.prog = tk.Canvas(inner, height=14, bg=C["card"], highlightthickness=0)
        self.prog.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.prog.bind("<Configure>", lambda e: self._draw_prog())
        self.stop_btn.enable(False)
        self._spin, self._spin_job, self._t0, self._fails, self._stage = 0, None, 0, 0, (-1, 0, 0)
        self._idle()

    def _idle(self):
        self.job_total = self.job_done = 0
        self.job_step = 0.0
        self._bar.pack_forget()
        self._slim.pack(fill="x")

    def _icon(self, kind):
        c = self.jb_icon
        c.delete("all")
        if kind == "busy":
            c.create_oval(9, 9, 25, 25, outline="#2c2c2f", width=2)
            c.create_arc(9, 9, 25, 25, start=self._spin, extent=100, style="arc", outline=C["fg"], width=2)
            c.create_oval(14, 14, 20, 20, fill=C["acc"], outline="")
        else:
            col = {"done": C["green"], "fail": C["red"]}[kind]
            c.create_oval(13, 13, 21, 21, fill=col, outline="")

    def _frac(self):
        return 0.0 if not self.job_total else min((self.job_done + self.job_step) / self.job_total, 1.0)

    def _draw_prog(self):
        p = self.prog
        p.delete("all")
        w = max(p.winfo_width(), 40)
        p.create_line(4, 7, w - 4, 7, fill="#2c2c2f", width=4, capstyle="round")
        frac = self._frac()
        if frac > 0:
            p.create_line(4, 7, 4 + frac * (w - 8), 7, fill=C["acc"], width=4, capstyle="round")
        if self.job_total:
            self.jb_pct.configure(text=f"{int(frac * 100)}%")

    @staticmethod
    def _clock(s):
        s = int(max(s, 0))
        return f"{s // 60}:{s % 60:02d}"

    def _tick(self):
        """Animate the spinner, creep the bar forward inside the current step, update the time."""
        if not self.busy:
            self._spin_job = None
            return
        import time
        self._spin = (self._spin - 18) % 360
        self._icon("busy")
        idx, lo, hi = self._stage
        if self.job_total and idx >= 0 and self.job_step < hi:
            self.job_step += (hi - self.job_step) * 0.015
        if self.job_total:
            el = time.time() - self._t0
            frac = self._frac()
            left = f"  ·  ~{self._clock(el / frac - el)} left" if frac > 0.08 else ""
            marks = "    ".join(("✓ " if i < idx else "● " if i == idx else "○ ") + n
                                for i, n in enumerate(self.STEP_NAMES))
            self.jb_sub.configure(text=marks)
            self.jb_time.configure(text=f"⏱ {self._clock(el)}{left}")
            self._draw_prog()
        self._spin_job = self.after(60, self._tick)

    def toggle_log(self):
        if self.logbox.winfo_manager():
            self.logbox.pack_forget()
        else:
            self.logbox.pack(side="bottom", fill="x", padx=24, pady=(0, 8), before=self._jobbar_frame)
            self.logbox.see("end")
        for b in self.log_btns:
            b.configure(text="Hide log" if self.logbox.winfo_manager() else "Log")

    def run_make(self, ids, on_done=None):
        n = len(ids)
        if self.run_job("Making your reel" if n == 1 else f"Making reel 1 of {n}", pipeline.make_many, ids,
                        self.log, lambda: self.stop_flag, on_done=on_done):
            self.job_total, self.job_done, self.job_step = n, 0, 0.0

    def run_job(self, text, fn, *args, on_done=None):
        if self.busy:
            messagebox.showinfo(APP_NAME, "Already working - wait, or press Stop.")
            return False
        import time
        self.busy, self.stop_flag, self._done_cb = True, False, on_done
        self._t0, self._fails, self._stage = time.time(), 0, (-1, 0, 0)
        self.job_total = self.job_done = 0
        self.job_step = 0.0
        self.jb_title.configure(text=text, fg=C["fg"])
        self.jb_sub.configure(text="Starting…")
        self.jb_pct.configure(text="")
        self.stop_btn.enable(True)
        self._slim.pack_forget()
        self._bar.pack(fill="x")
        self._draw_prog()
        if not self._spin_job:
            self._tick()

        def job():
            try:
                fn(*args)
            except Exception as e:
                self.log(f"ERROR: {e}", "err")
            finally:
                self.q.put(("done", None))
        threading.Thread(target=job, daemon=True).start()
        return True

    def stop(self):
        if self.busy:
            self.stop_flag = True
            self.log("Stopping after the current reel…")
            self.jb_title.configure(text="Stopping after this reel…")

    def log(self, msg, tag=None):
        self.q.put(("log", (msg, tag)))

    def call(self, fn):
        self.q.put(("call", fn))

    def _on_log(self, msg, tag):
        if tag is None:
            tag = "err" if ("FAILED" in msg or "ERROR" in msg) else ("ok" if "done ->" in msg else None)
        self.logbox.insert("end", msg + "\n", tag or ())
        self.logbox.see("end")
        if self.job_total:
            if msg.startswith("["):
                for key, idx, lo, hi in self.STEP_MARKS:
                    if key in msg:
                        self._stage = (idx, lo, hi)
                        self.job_step = max(self.job_step, lo)
            if "done ->" in msg or "FAILED" in msg:
                self._fails += "FAILED" in msg
                self.job_done += 1
                self.job_step, self._stage = 0.0, (-1, 0, 0)
                if self.job_done < self.job_total:
                    self.jb_title.configure(text=f"Making reel {self.job_done + 1} of {self.job_total}")
                self.pages["batch"].refresh()
            self._draw_prog()
        if tag == "err" and not self.logbox.winfo_manager():
            self.toggle_log()

    def _drain(self):
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "log":
                    self._on_log(*data)
                elif kind == "done":
                    self._job_finished()
                elif kind == "call":
                    data()
        except queue.Empty:
            pass
        self.after(100, self._drain)

    def _job_finished(self):
        import time
        self.busy = False
        self.stop_btn.enable(False)
        took = self._clock(time.time() - self._t0)
        self.jb_time.configure(text="")
        if self.job_total:
            made = self.job_done - self._fails
            if self._fails:
                self._icon("fail")
                self.jb_title.configure(text=f"{made} made, {self._fails} failed", fg=C["red"])
                self.jb_sub.configure(text=f"Took {took}   ·   open the Log to see why")
            else:
                self._icon("done")
                self.jb_title.configure(text="Your reel is ready" if made == 1 else f"{made} reels made",
                                        fg=C["fg"])
                self.jb_sub.configure(text=f"Took {took}   ·   saved to {self.short_path(paths.OUTPUT, 34)}")
            self.job_step = 0.0
            self.job_done = self.job_total if not self.stop_flag else self.job_done
            self._draw_prog()
            self.after(8000, self._reset_prog)
        else:
            self._icon("done")
            self.jb_title.configure(text="Finished", fg=C["fg"])
            self.jb_sub.configure(text=f"Took {took}")
            self.after(5000, self._reset_prog)
        self.pages["batch"].refresh()
        self._badge()
        cb, self._done_cb = self._done_cb, None
        if cb:
            cb()

    def _reset_prog(self):
        if not self.busy:
            self._idle()

    # ================= folders (changeable) =================
    FOLDERS = {"output": ("Output - finished reels", "OUTPUT"), "music": ("Music", "MUSIC"),
               "clips": ("My clips & photos", "MY_CLIPS"), "fonts": ("Fonts", "FONTS")}

    def folder_path(self, key):
        return getattr(paths, self.FOLDERS[key][1])

    @staticmethod
    def short_path(p, n=38):
        p = os.path.normpath(p)
        if len(p) <= n:
            return p
        parts = p.split(os.sep)
        return parts[0] + os.sep + "…" + os.sep + os.sep.join(parts[-2:])

    def change_folder(self, key):
        d = filedialog.askdirectory(initialdir=self.folder_path(key), mustexist=False,
                                    title=f"Choose the folder for: {self.FOLDERS[key][0]}")
        if d:
            self.set_folder(key, d)

    def set_folder(self, key, d):
        """d = new folder, or '' for the default (inside the ClipCrop folder)."""
        self.cfg.setdefault("folders", {})[key] = os.path.normpath(d) if d else ""
        config.save_config(self.cfg)  # also switches paths.* to the new folder
        if key == "fonts":
            self.custom_fonts = fonts.load_all()
            self._build_font_list()
            for cb in self._font_boxes:
                if cb.winfo_exists():
                    cb.configure(values=self.fonts)
        for fn in list(self._folder_listeners):
            fn()
        self.toast(f"{self.FOLDERS[key][0]}: {self.short_path(self.folder_path(key), 50)}")

    def folder_chip(self, parent, key="output", text="Saves to", stacked=False, n=30):
        """'Saves to  D:\\…\\Reels   Change' line that follows the setting everywhere.
        stacked=True puts the path on its own line (for narrow places)."""
        f = tk.Frame(parent, bg=parent["bg"])
        top = tk.Frame(f, bg=parent["bg"])
        top.pack(fill="x")
        label(top, text, muted=True, size=9).pack(side="left")
        lbl = tk.Label(f if stacked else top, text="", bg=parent["bg"], fg=C["fg"], font=F(9, "bold"),
                       cursor="hand2", anchor="w")
        if stacked:
            Btn(top, "Change", lambda: self.change_folder(key), small=True).pack(side="right")
            lbl.pack(fill="x", pady=(3, 0))
        else:
            lbl.pack(side="left", padx=(6, 6))
            Btn(top, "Change", lambda: self.change_folder(key), small=True).pack(side="left")
        lbl.bind("<Button-1>", lambda e: open_path(self.folder_path(key)))

        def upd():
            if lbl.winfo_exists():
                lbl.configure(text=self.short_path(self.folder_path(key), n))
        self._folder_listeners.append(upd)
        upd()
        return f

    # ================= voices =================
    def voice_box(self, parent, var):
        cb = ttk.Combobox(parent, textvariable=var, values=[l for _, l in voice_choices()], state="readonly")
        self._voice_boxes.append(cb)
        return cb

    def refresh_voices(self):
        vals = [l for _, l in voice_choices()]
        for cb in self._voice_boxes:
            if cb.winfo_exists():
                cb.configure(values=vals)
        if "settings" in getattr(self, "pages", {}):
            self.pages["settings"].refresh_piper()

    # ================= fonts =================
    def _build_font_list(self):
        fams = sorted({f for f in tkfont.families(self) if not f.startswith("@")})
        mine = list(self.custom_fonts)
        self.fonts = mine + [f for f in COMMON_FONTS if f in fams and f not in mine] + ["──────────"] + \
            [f for f in fams if f not in mine]

    def font_box(self, parent, var, width=None):
        """Font dropdown + 'Add font' button that imports a .ttf/.otf file."""
        fr = tk.Frame(parent, bg=parent["bg"])
        kw = {"width": width} if width else {}
        cb = ttk.Combobox(fr, textvariable=var, values=self.fonts, **kw)
        cb.pack(side="left", fill="x", expand=True)
        Btn(fr, "Font", lambda: self.add_font(var), small=True, icon="add").pack(side="left", padx=(6, 0))
        self._font_boxes.append(cb)
        fr.cb = cb
        return fr

    def add_font(self, var=None):
        p = filedialog.askopenfilename(title="Add a font (.ttf / .otf)",
                                       filetypes=[("Fonts", "*.ttf *.otf *.ttc"), ("All files", "*.*")])
        if not p:
            return
        try:
            name = fonts.import_font(p)
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Could not add that font:\n{e}")
            return
        if name not in self.custom_fonts:
            self.custom_fonts.insert(0, name)
        self._build_font_list()
        for cb in self._font_boxes:
            if cb.winfo_exists():
                cb.configure(values=self.fonts)
        if var is not None:
            var.set(name)
        self.toast(f"Font added: {name}, saved in the fonts folder")

    # ================= helpers used by pages =================
    def thumb(self, path, w, h, cb):
        """Load a thumbnail in the background, then call cb(PhotoImage or None) on the UI thread."""
        key = (path, w, h, bool(path) and os.path.exists(path) and os.path.getmtime(path))  # rendered again: a new picture
        if key in self._thumbs:
            cb(self._thumbs[key])
            return

        def work():
            with self._thumb_slots:
                p = thumbs.get(path, w, h)
            self.call(lambda: self._thumb_done(key, p, cb))
        threading.Thread(target=work, daemon=True).start()

    def _thumb_done(self, key, p, cb):
        img = None
        if p:
            try:
                img = tk.PhotoImage(file=p)
            except tk.TclError:
                img = None
        self._thumbs[key] = img
        cb(img)

    def video_of(self, sid):
        v = library.load_state().get(sid, {}).get("video")
        return v if v and os.path.exists(v) else None

    def open_video(self, sid):
        v = self.video_of(sid)
        if v:
            self.pages["videos"].play(v)
        else:
            messagebox.showinfo(APP_NAME, "This reel isn't made yet.")

    def show_file(self, sid):
        self.show_in_folder(self.video_of(sid))

    def show_in_folder(self, v):
        if v and sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(v)])
        else:
            open_path(paths.OUTPUT)

    def open_path(self, p):
        open_path(p)

    def copy(self, text, msg="Copied"):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.toast(msg)

    def toast(self, msg):
        if not hasattr(self, "_toast"):
            self._toast = tk.Label(self, bg=C["card2"], fg=C["fg"], font=F(10), padx=14, pady=8,
                                   highlightthickness=1, highlightbackground=C["line"])
        self._toast.configure(text=msg)
        self._toast.place(relx=1.0, rely=1.0, x=-30, y=-74, anchor="se")
        self._toast.lift()
        if self._toast_job:
            self.after_cancel(self._toast_job)
        self._toast_job = self.after(3500, self._toast.place_forget)


def _log_error(*exc):
    import datetime
    import traceback
    with open(os.path.join(paths.HOME, "error.log"), "a", encoding="utf-8") as f:
        f.write(f"\n--- {datetime.datetime.now():%Y-%m-%d %H:%M:%S} ---\n")
        f.write("".join(traceback.format_exception(*exc)))


def selftest():
    """ClipCrop.exe --selftest : make a tiny reel without the window, write the result to selftest.log."""
    import traceback
    from core import render
    script = {"id": "selftest", "hook": "ClipCrop self test", "lines": ["If you can hear this, everything works."],
              "cta": "", "keywords": [], "caption": "",
              "style": {"visual_source": "color", "music": "none"}}
    log = []
    try:
        out = render.make_reel(script, config.load_config(), config.load_secrets(), log.append)
        result = f"OK {out} ({os.path.getsize(out) // 1024} KB)"
    except Exception:
        result = "FAIL\n" + traceback.format_exc()
    st = library.load_state()
    st.pop("selftest", None)
    library.save_state(st)
    with open(os.path.join(paths.HOME, "selftest.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(log + [result]) + "\n")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    if sys.platform == "win32":
        try:  # sharp text on high-DPI screens + own taskbar icon (not Python's)
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ClipCrop.App")
        except Exception:
            pass
    sys.excepthook = _log_error
    clcp_file = winopen.argument(sys.argv)
    winopen.leave_folder()
    if winopen.hand_over(clcp_file):
        sys.exit(0)
    paths.for_the_ai()  # also for an AI he opens in that folder himself
    app = App()
    if clcp_file:
        app.after(1000, lambda: app.pages["studio"].open_file(clcp_file))
    if sys.platform == "win32":
        try:  # dark window title bar (Windows 10 2004+ / 11)
            import ctypes
            app.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(app.winfo_id())
            val = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
        except Exception:
            pass

    def report(*exc):
        _log_error(*exc)
        messagebox.showerror("ClipCrop error", f"{exc[1]}\n\nDetails saved to error.log")

    app.report_callback_exception = report
    app.mainloop()
