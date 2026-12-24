"""Settings: default style, one topic at a time, saved automatically, live caption preview."""
import os
import re
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core import ai_agent, config, downloads, ff, paths, style, tts, uploader, visuals, winopen
from .common import SIZES, rate_to_int
from .widgets import (C, EDGE_VOICES, F, Btn, Card, ColorField, PhonePreview, ScrollFrame, Seg, Slider, Toggle,
                      label)

SECTIONS = ["Page & watermark", "Folders", "Voice", "Captions", "Background & music", "Video output", "Upload", "Reel files (.clcp)", "API keys",
            "Setup check"]
QUALITY_OPTS = [("standard", "Standard"), ("high", "High"), ("best", "Best")]
QUALITY_NOTES = {
    "standard": "Standard: smallest files (up to 12 Mbps). Good for quick tests.",
    "high": "High: sharper picture, smoother zoom, better audio (up to 18 Mbps).",
    "best": "Best: sharpest picture, smoothest zoom, best audio (up to 25 Mbps, biggest files). "
            "Recommended for posting - Instagram/Facebook re-compress, so a better source looks better.",
}
EN_VOICES = {v: name for v, name in EDGE_VOICES if not v.startswith("hi-")}
HI_VOICES = {v: name for v, name in EDGE_VOICES if style.speaks_hindi(v)}
PIPER_VOICES = {f"tools/piper/{v}.onnx": f"{name} · {desc}" for v, (name, _, desc) in downloads.VOICES.items()}
AUTO_SAVED = "Default style for new reels. Changes are saved automatically."


class SettingsPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app, self._save_job = app, None
        cfg = app.cfg

        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", padx=24, pady=(18, 12))
        t = tk.Frame(head, bg=C["bg"])
        t.pack(side="left")
        label(t, "Settings", size=18, weight="bold").pack(anchor="w")
        self.saved = label(t, AUTO_SAVED, muted=True)
        self.saved.pack(anchor="w")
        Btn(head, "Check setup", lambda: (self.go("Setup check"), self.check()), icon="check").pack(side="right")

        body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True, padx=24, pady=(0, 16))

        nav = Card(body, None, pad=8)
        nav.pack(side="left", fill="y")
        self.nav = {}
        for s in SECTIONS:
            lb = tk.Label(nav.body, text=s, bg=C["card"], fg="#b9bfcc", font=F(10), anchor="w", padx=12, pady=8,
                          width=17, cursor="hand2")
            lb.pack(fill="x", pady=1)
            lb.bind("<Button-1>", lambda e, s=s: self.go(s))
            self.nav[s] = lb

        pvc = Card(body, None)
        pvc.pack(side="right", fill="y", padx=(12, 0))
        label(pvc.body, "Live preview", muted=True, size=9).pack(anchor="w", pady=(0, 6))
        self.pv = PhonePreview(pvc.body, 170)
        self.pv.pack()
        label(pvc.body, "Updates as you change\nfont, colours and position", muted=True, size=8,
              justify="center").pack(pady=(8, 0))

        form = Card(body, None, pad=0)
        form.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.sf = ScrollFrame(form.body, bg=C["card"])
        self.sf.pack(fill="both", expand=True, padx=(18, 4), pady=14)

        # ---- variables (key -> var) ----
        self.vars = {}

        def var(key, kind="s"):
            val = self._get(key)
            v = {"s": tk.StringVar, "b": tk.BooleanVar, "d": tk.DoubleVar, "i": tk.IntVar}[kind]()
            v.set(val)
            v.trace_add("write", lambda *a: self._changed())
            self.vars[key] = v
            return v

        self.sections = {}
        for s in SECTIONS:
            self.sections[s] = tk.Frame(self.sf.inner, bg=C["card"])

        # Page
        p = self._head("Page & watermark", "Your page name is shown small at the bottom of a reel. Studio reels don't use this section.")
        self._row(p, "Page name", lambda f: ttk.Entry(f, textvariable=var("page_name"), width=30))
        self._row(p, "Show watermark", lambda f: Toggle(f, var("show_watermark", "b")))
        self._row(p, "Show hook title on top", lambda f: Toggle(f, var("show_hook_text", "b")))

        # Folders
        p = self._head("Folders", "Where ClipCrop saves reels and looks for your music, clips and fonts. "
                                  "Pick any folder - another drive, OneDrive, a USB stick…")
        self.folder_rows = {}
        for key, (name, _) in app.FOLDERS.items():
            box = tk.Frame(p, bg=C["field"], highlightthickness=1, highlightbackground=C["line"])
            box.pack(fill="x", pady=5)
            top = tk.Frame(box, bg=C["field"])
            top.pack(fill="x", padx=12, pady=(9, 2))
            label(top, name, size=10, weight="bold", bg=C["field"]).pack(side="left")
            Btn(top, "Default", lambda k=key: app.set_folder(k, ""), small=True, kind="quiet", icon="reset").pack(side="right")
            Btn(top, "Open", lambda k=key: app.open_path(app.folder_path(k)), small=True, icon="folder").pack(side="right",
                                                                                                 padx=6)
            Btn(top, "Change", lambda k=key: app.change_folder(k), small=True, icon="edit").pack(side="right")
            pl = label(box, "", muted=True, size=9, bg=C["field"], wraplength=560)
            pl.pack(anchor="w", padx=12, pady=(0, 9))
            self.folder_rows[key] = pl
        app._folder_listeners.append(self._paint_folders)
        self._paint_folders()
        label(p, "Temporary files (work, thumbnails, stock-clip cache) are kept in your Windows app-data folder, "
                 "not in the ClipCrop folder.", muted=True, size=9, wraplength=560).pack(anchor="w", pady=(10, 0))
        b = tk.Frame(p, bg=C["card"])
        b.pack(anchor="w", pady=(8, 0))
        Btn(b, "Clear temporary files", self.clear_temp, small=True, icon="delete").pack(side="left")
        self.temp_lbl = label(b, "", muted=True, size=9)
        self.temp_lbl.pack(side="left", padx=8)
        b = tk.Frame(p, bg=C["card"])
        b.pack(anchor="w", pady=(8, 0))
        self.bring_btn = Btn(b, "Bring in an older ClipCrop folder", self.bring, small=True, icon="folder")
        self.bring_btn.pack(side="left")
        self.bring_lbl = label(b, "Copies its reels, settings and downloads. The older folder stays as it is.", muted=True, size=9)
        self.bring_lbl.pack(side="left", padx=8)

        # Voice
        p = self._head("Voice", "Who reads your script out loud.")
        self.engine = var("tts_engine")
        cards = tk.Frame(p, bg=C["card"])
        cards.pack(fill="x", pady=(0, 14))
        self.ecards = {}
        for i, (key, title, desc, tag, good) in enumerate([
                ("edge", "Edge", "Most natural. English & Hindi. Exact word timing.", "Needs internet", False),
                ("piper", "Piper", "Natural, fully offline. English & Hindi (Downloads page).", "Offline",
                 True),
                ("sapi", "Windows", "Built into Windows. Robotic, always works.", "Offline", True)]):
            fr = tk.Frame(cards, bg=C["field"], highlightthickness=2, highlightbackground=C["line"], cursor="hand2")
            fr.grid(row=0, column=i, sticky="nsew", padx=(0, 8))
            cards.columnconfigure(i, weight=1, uniform="e")
            for j, w in enumerate((label(fr, title, size=11, weight="bold", bg=C["field"]),
                                   label(fr, desc, muted=True, size=9, bg=C["field"], wraplength=165),
                                   tk.Label(fr, text=tag, bg=C["card2"],
                                            fg=C["amber"] if not good else C["green"], font=F(8), padx=6))):
                w.pack(anchor="w", padx=10, pady=(10 if j == 0 else 2, 2))
            tk.Frame(fr, bg=C["field"], height=6).pack()
            for w in [fr] + fr.winfo_children():
                w.bind("<Button-1>", lambda e, k=key: self.engine.set(k))
            self.ecards[key] = fr
        self.engine_note = label(p, "", size=9, wraplength=520)
        self.engine_note.configure(fg=C["amber"])
        self.engine_note.pack(anchor="w", pady=(0, 6))
        self.engine.trace_add("write", lambda *a: self._paint_engine())
        self._paint_engine()
        self._row(p, "English voice", lambda f: self._voice(f, var("voice"), EN_VOICES))
        self._row(p, "Hindi voice", lambda f: self._voice(f, var("voice_hi"), HI_VOICES))
        note = label(p, "Scripts written in Hindi (Devanagari) automatically use the Hindi voice and a Hindi font",
                     size=9, bg=C["card2"], wraplength=520)
        note.configure(fg=C["fg2"], padx=10, pady=7)
        note.pack(fill="x", pady=(4, 10))
        self.rate = tk.DoubleVar(value=rate_to_int(cfg.get("voice_rate", "+0%")))
        self.rate.trace_add("write", lambda *a: self._changed())
        self._slider(p, "Speed", self.rate, -30, 40, lambda v: f"{int(v):+d}%")
        b = tk.Frame(p, bg=C["card"])
        b.pack(anchor="w", pady=(10, 4))
        Btn(b, "Test voice", lambda: self.test_voice(False), kind="primary", icon="volume").pack(side="left")
        Btn(b, "Test Hindi voice", lambda: self.test_voice(True)).pack(side="left", padx=6)
        self.voice_out = label(p, "", muted=True, size=9)
        self.voice_out.pack(anchor="w")
        label(p, "Offline voices (Piper)", muted=True, size=9).pack(anchor="w", pady=(14, 2))
        self.pm = self._row(p, "Offline English voice", lambda f: self._voice(f, var("piper_model"), PIPER_VOICES))
        self.pmh = self._row(p, "Offline Hindi voice", lambda f: self._voice(f, var("piper_model_hi"), PIPER_VOICES))
        hb = tk.Frame(p, bg=C["card"])
        hb.pack(fill="x", pady=(2, 0))
        label(hb, "", width=20).pack(side="left")
        Btn(hb, "Get more voices", lambda: app.show("downloads"), small=True, icon="download").pack(side="left")
        self.refresh_piper()

        # Captions
        p = self._head("Captions", "How the words look on screen. Studio reels use these too, except the position (sizes over 84 "
                                   "are drawn at 84).")
        self._row(p, "Font", lambda f: app.font_box(f, var("font"), width=24))
        self._row(p, "Hindi font", lambda f: app.font_box(f, var("font_hi"), width=24))
        fr = tk.Frame(p, bg=C["card"])
        fr.pack(fill="x", pady=(0, 6))
        label(fr, "", width=20).pack(side="left")
        Btn(fr, "Fonts folder", lambda: app.open_path(paths.FONTS), small=True, icon="folder").pack(side="left")
        label(fr, "   Fonts you add are copied here and work without installing them.", muted=True,
              size=9).pack(side="left")
        self._row(p, "Size", lambda f: ttk.Combobox(f, textvariable=var("caption_size"), values=SIZES, width=8))
        self._row(p, "Text colour", lambda f: ColorField(f, var("caption_color")))
        self._row(p, "Highlight colour", lambda f: ColorField(f, var("highlight_color")))
        self.pos = tk.StringVar(value=style.position_name(cfg.get("caption_y", 1250)))
        self.pos.trace_add("write", lambda *a: self.vars["caption_y"].set(style.POSITIONS[self.pos.get()]))
        var("caption_y", "i")
        self._row(p, "Position", lambda f: Seg(f, ["Top", "Middle", "Bottom"], self.pos, small=True))
        self.words = var("caption_words_per_chunk", "i")
        self._row(p, "Words at a time", lambda f: Seg(f, [1, 2, 3, 4], self.words, small=True))
        self._row(p, "CAPITAL LETTERS", lambda f: Toggle(f, var("caption_uppercase", "b")))
        self.zoom = tk.DoubleVar(value=float(cfg.get("zoom_amount", 0.08)) * 100)
        self.zoom.trace_add("write", lambda *a: self._changed())

        # Background & music
        p = self._head("Background & music", "Used when a reel doesn't have its own background or music.")
        self._row(p, "Background", lambda f: Seg(f, [("mixed", "Mixed"), ("pexels", "Stock (Pexels)"),
                                                     ("mine", "My clips folder"), ("color", "Plain colour")],
                                                 var("visual_source"), small=True))
        self.vol = tk.DoubleVar(value=round(float(cfg.get("music_volume", 0.12)) * 100))
        self.vol.trace_add("write", lambda *a: self._changed())
        self._slider(p, "Music volume", self.vol, 0, 50, lambda v: f"{int(v)}%")
        self._slider(p, "Zoom effect", self.zoom, 0, 20, lambda v: f"{int(v)}%")
        b = tk.Frame(p, bg=C["card"])
        b.pack(anchor="w", pady=(12, 0))
        Btn(b, "My clips folder", lambda: app.open_path(paths.MY_CLIPS), icon="folder").pack(side="left")
        Btn(b, "Music folder", lambda: app.open_path(paths.MUSIC), icon="music").pack(side="left", padx=6)
        label(p, "Mixed = your clips folder and Pexels stock clips, alternating.", muted=True, size=9).pack(
            anchor="w", pady=(10, 0))

        # Video output
        p = self._head("Video output", "The finished file: 1080 × 1920 MP4 (H.264 High profile, AAC audio).")
        self.vars["quality"] = app.quality
        app.quality.trace_add("write", lambda *a: self._changed())
        self._row(p, "Quality", lambda f: Seg(f, QUALITY_OPTS, app.quality, small=True))
        self.q_note = label(p, "", muted=True, size=9, wraplength=520)
        self.q_note.pack(anchor="w", pady=(0, 10))
        app.quality.trace_add("write", lambda *a: self.q_note.configure(text=QUALITY_NOTES[app.quality.get()]))
        self.q_note.configure(text=QUALITY_NOTES.get(app.quality.get(), ""))
        self._row(p, "Encoder", lambda f: Seg(f, [("auto", "Auto"), ("h264_nvenc", "NVIDIA GPU"), ("libx264", "CPU")],
                                              var("encoder"), small=True))
        self.fps = var("fps", "i")
        self._row(p, "Frames per second", lambda f: Seg(f, [30, 60], self.fps, small=True))
        label(p, "Auto uses your NVIDIA GPU when available - much faster.\nStudio reels are always made at 30 frames per second "
                 "on the CPU.", muted=True, size=9).pack(anchor="w", pady=8)

        # Upload
        p = self._head("Upload", "Facebook Page posting (optional).")
        self._row(p, "Mode", lambda f: Seg(f, [("manual", "Manual"), ("schedule", "Schedule"),
                                               ("publish_now", "Publish now")], var("upload.mode"), small=True))
        self._row(p, "Post times (24h)", lambda f: ttk.Entry(f, textvariable=var("upload.post_times"), width=20))
        self._row(p, "Timezone", lambda f: ttk.Entry(f, textvariable=var("upload.timezone_offset"), width=10))
        b = tk.Frame(p, bg=C["card"])
        b.pack(anchor="w", pady=10)
        Btn(b, "Test Facebook connection", self.test_fb, icon="link").pack(side="left")
        self.fb_out = label(p, "Manual = you upload the files from the output folder yourself.", muted=True, size=9)
        self.fb_out.pack(anchor="w")

        # Reel files
        p = self._head("Reel files (.clcp)", "ClipCrop saves one next to every finished video: the whole reel, to edit it again here "
                                             "or on another PC.")
        self._row(p, "Password", lambda f: self._secret(f, var("sec.clcp_password")))
        label(p, "Without a password, anybody who has ClipCrop can open the file. With one, new files open only with it. "
                 "Files you already have don't change. A forgotten password can't be recovered, but your own reels stay "
                 "in ClipCrop.", muted=True, size=9, wraplength=520, justify="left").pack(anchor="w", pady=(4, 16))
        if sys.platform == "win32":
            self.dc_btn = Btn(p, "", self.double_click, icon="open")
            self.dc_btn.pack(anchor="w")
            self.dc_note = label(p, "", muted=True, size=9)
            self.dc_note.pack(anchor="w", pady=(6, 0))
            self._paint_double_click()

        # API keys
        p = self._head("API keys", "Optional. Stored only on this PC in secrets.yaml.")
        self._row(p, "Pexels API key", lambda f: self._secret(f, var("sec.pexels_api_key")))
        self._row(p, "Facebook Page ID", lambda f: ttk.Entry(f, textvariable=var("sec.fb_page_id"), width=30))
        self._row(p, "Facebook Page token", lambda f: self._secret(f, var("sec.fb_page_token")))
        label(p, "Free Pexels key: pexels.com/api   ·   Facebook setup: see README.md", muted=True, size=9).pack(
            anchor="w", pady=8)

        # Setup check
        p = self._head("Setup check", "Is everything installed and ready?")
        Btn(p, "Run check", self.check, kind="primary", icon="refresh").pack(anchor="w", pady=(0, 10))
        self.checks = tk.Frame(p, bg=C["card"])
        self.checks.pack(fill="x")

        for v in self.vars.values():
            v.trace_add("write", lambda *a: self.preview())
        self.go("Voice")
        self.preview()

    # ---------- layout helpers ----------
    def _head(self, name, sub):
        f = self.sections[name]
        label(f, name, size=14, weight="bold").pack(anchor="w")
        label(f, sub, muted=True, size=9, wraplength=560).pack(anchor="w", pady=(0, 14))
        return f

    def _row(self, parent, text, mk):
        r = tk.Frame(parent, bg=C["card"])
        r.pack(fill="x", pady=5)
        label(r, text, width=20).pack(side="left")
        w = mk(r)
        w.pack(side="left", fill="x", expand=isinstance(w, (ColorField, tk.Frame)) and not isinstance(w, Toggle))
        return w

    def _voice(self, parent, var, names):
        """A list of voices by name; the setting keeps the id. Another id can be typed, half of one is never saved."""
        shown = tk.StringVar()
        ids = {name: v for v, name in names.items()}

        def picked(*a):
            text = shown.get().strip()
            new = ids.get(text) or (text if re.fullmatch(r"[a-z]{2,3}-[A-Z]{2}-\w+Neural|.+\.onnx", text) else var.get())
            if new != var.get():
                var.set(new)

        def show(*a):
            if ids.get(shown.get().strip(), shown.get().strip()) != var.get():
                shown.set(names.get(var.get(), var.get()))
        show()
        shown.trace_add("write", picked)
        var.trace_add("write", show)
        box = ttk.Combobox(parent, textvariable=shown, values=list(ids), width=34)
        box.bind("<FocusOut>", show)
        return box

    def _slider(self, parent, text, var, lo, hi, fmt):
        r = tk.Frame(parent, bg=C["card"])
        r.pack(fill="x", pady=5)
        label(r, text, width=20).pack(side="left")
        v = label(r, fmt(float(var.get())), width=6)
        v.pack(side="right")
        Slider(r, var, lo, hi, width=260).pack(side="left", fill="x", expand=True)
        var.trace_add("write", lambda *a: v.configure(text=fmt(float(var.get() or 0))))

    def _file(self, parent, var):
        f = tk.Frame(parent, bg=C["card"])
        ttk.Entry(f, textvariable=var, width=30).pack(side="left", fill="x", expand=True)

        def browse():
            p = filedialog.askopenfilename(initialdir=paths.HOME)
            if p:
                try:
                    p = os.path.relpath(p, paths.HOME)
                except ValueError:
                    pass
                var.set(p.replace("\\", "/"))
        Btn(f, "…", browse, small=True).pack(side="left", padx=(6, 0))
        return f

    def _secret(self, parent, var):
        f = tk.Frame(parent, bg=C["card"])
        e = ttk.Entry(f, textvariable=var, width=30, show="•")
        e.pack(side="left", fill="x", expand=True)
        Btn(f, "Show", lambda: e.configure(show="" if e.cget("show") else "•"), small=True, kind="quiet").pack(side="left", padx=(6, 0))
        return f

    def _paint_folders(self):
        default = {k: paths.DEFAULT_FOLDERS[k] for k in self.folder_rows}
        for key, pl in self.folder_rows.items():
            p = self.app.folder_path(key)
            tag = "   (default)" if os.path.normcase(p) == os.path.normcase(default[key]) else ""
            pl.configure(text=os.path.normpath(p) + tag)

    def clear_temp(self):
        import shutil
        if self.app.busy or self.app.pages["prompt"].running():
            self.temp_lbl.configure(text="A reel is being made: try again when it is finished")
            return
        size = 0
        for d in (paths.WORK, paths.CACHE):
            for root, _, files in os.walk(d):
                size += sum(os.path.getsize(os.path.join(root, f)) for f in files)
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(d, exist_ok=True)
        os.makedirs(paths.PEXELS_CLIPS, exist_ok=True)
        self.app._thumbs.clear()
        self.temp_lbl.configure(text=f"Freed {size / 1e6:.0f} MB")

    def bring(self):
        from core import bring
        if self.app.busy or self.app.pages["prompt"].running():
            self.bring_lbl.configure(text="A reel is being made: try again when it is finished")
            return
        old = filedialog.askdirectory(title="The older ClipCrop folder", mustexist=True)
        if not old:
            return
        self.bring_btn.enable(False)
        say = lambda f, text: self.app.call(lambda: self.bring_lbl.configure(text=text))

        def work():
            try:
                n = bring.bring(old, say)
                self.app.call(lambda: self._brought(n))
            except (OSError, ValueError) as e:
                text = str(e)
                self.app.call(lambda: (self.bring_btn.enable(True), self.bring_lbl.configure(text=text)))
        threading.Thread(target=work, daemon=True).start()

    def _brought(self, n):
        messagebox.showinfo("ClipCrop", f"Done: {n} new reels and scripts. ClipCrop now closes and opens again.")
        self.app.restart()

    def double_click(self):
        (winopen.unregister if winopen.registered() else winopen.register)()
        self._paint_double_click()

    def _paint_double_click(self):
        on = winopen.registered()
        self.dc_btn.configure(text="Turn off double click" if on else "Open .clcp files with a double click")
        self.dc_note.configure(text="ClipCrop opens when you double-click a .clcp file." if on else
                               "For now, open them with Open a file on the Studio page.")

    def refresh_piper(self):
        for box, lang in ((self.pm, "en"), (self.pmh, "hi")):
            found = [f"tools/piper/{n}.onnx" for n, _, _ in downloads.installed_voices(lang)]
            box.configure(values=[PIPER_VOICES.get(v, v) for v in found])
        self._paint_engine()

    def _paint_engine(self):
        for k, fr in self.ecards.items():
            fr.configure(highlightbackground=C["fg"] if self.engine.get() == k else C["line"])
        missing = self.engine.get() == "piper" and not tts.piper_ready(self.app.cfg)
        self.engine_note.configure(text="Piper isn't installed, so reels use the Edge voice for now. Press Get more voices "
                                        "below to download it, or choose Edge." if missing else "")

    def go(self, name):
        for s, f in self.sections.items():
            f.pack_forget()
            self.nav[s].configure(bg=C["sel"] if s == name else C["card"], fg="#ffffff" if s == name else "#b9bfcc")
        self.sections[name].pack(fill="both", expand=True)
        self.sf.to_top()

    # ---------- values ----------
    def _get(self, key):
        cfg, sec = self.app.cfg, self.app.sec
        if key.startswith("sec."):
            return sec.get(key[4:], "")
        if key.startswith("upload."):
            v = cfg["upload"].get(key[7:], "")
            return ", ".join(v) if isinstance(v, list) else v
        return cfg.get(key, "")

    def _changed(self):
        if self._save_job:
            self.after_cancel(self._save_job)
        self._save_job = self.after(500, self.save)

    def close(self):
        """ClipCrop is closing: keep a change made a moment ago."""
        if self._save_job:
            self.after_cancel(self._save_job)
            self.save()

    @staticmethod
    def _refuse(key, val):
        """What is wrong with this value, or None. A bad one would only show up later, as a broken reel or upload."""
        if key == "caption_size" and not (val.isdecimal() and 30 <= int(val) <= 200):
            return "the caption size must be a number from 30 to 200"
        if key in ("caption_color", "highlight_color") and not re.fullmatch("#?[0-9A-Fa-f]{6}", val):
            return "a colour is 6 letters or digits, like FFE600"
        return None

    def save(self):
        self._save_job = None
        cfg, sec = self.app.cfg, self.app.sec
        num = {"caption_size": int, "caption_words_per_chunk": int, "caption_y": int, "fps": int}
        wrong = None
        times = [t.strip() for t in self.vars["upload.post_times"].get().split(",") if t.strip()]
        zone = self.vars["upload.timezone_offset"].get().strip()
        try:
            uploader.check_times(times, zone)
            cfg["upload"].update(post_times=times, timezone_offset=zone)
        except ValueError as e:
            wrong = str(e)
        for key, v in self.vars.items():
            try:
                val = v.get()
            except tk.TclError:
                continue
            if isinstance(val, str):
                val = val.strip()
            refused = self._refuse(key, val)
            if refused:
                wrong = refused
                continue
            if key in ("caption_color", "highlight_color"):
                val = val.strip("#").upper()
            if key.startswith("sec."):
                sec[key[4:]] = val
            elif key == "upload.mode":
                cfg["upload"]["mode"] = val
            elif key.startswith("upload."):
                pass  # the times are checked together, above
            else:
                try:
                    cfg[key] = num[key](float(val)) if key in num else val
                except (ValueError, TypeError):
                    continue
        cfg["voice_rate"] = f"{int(self.rate.get()):+d}%"
        cfg["music_volume"] = round(float(self.vol.get()) / 100, 3)
        cfg["zoom_amount"] = round(float(self.zoom.get()) / 100, 3)
        config.save_config(cfg)
        config.save_secrets(sec)
        if wrong:
            self.saved.configure(text=f"Not saved: {wrong}", fg=C["red"])
        else:
            self.saved.configure(text="Saved", fg=C["green"])
            self.after(1500, lambda: self.saved.cget("text") == "Saved" and
                       self.saved.configure(text=AUTO_SAVED, fg=C["muted"]))
        self.app.on_settings_saved()

    def preview(self):
        g = lambda k, d: self.vars[k].get() if k in self.vars else d
        try:
            size = int(float(g("caption_size", 90)))
        except (ValueError, tk.TclError):
            size = 90
        n = int(self.words.get() or 3)
        self.pv.draw(hook="Three Godot tricks that save hours", words=" ".join("Three Godot tricks save".split()[:n]),
                     font=g("font", "Arial Black"), size=size, color=g("caption_color", "FFFFFF"),
                     highlight=g("highlight_color", "FFE600"), y=style.POSITIONS.get(self.pos.get(), 1250),
                     upper=g("caption_uppercase", True), show_hook=g("show_hook_text", True),
                     watermark=g("page_name", "") if g("show_watermark", True) else "")

    # ---------- tests ----------
    def test_voice(self, hindi):
        self.save()
        text = tts.HINDI_SAMPLE if hindi else \
            tts.ENGLISH_SAMPLE
        cfg = style.effective({"hook": text}, self.app.cfg)  # the voice a reel with these words gets
        voice = {"edge": cfg["voice"], "sapi": "the Windows voice"}.get(cfg["tts_engine"], os.path.basename(cfg["piper_model"]))
        self.voice_out.configure(text="Making a voice sample…", fg=C["amber"])

        def work():
            try:
                wav = tts.test_voice(cfg, paths.HOME, os.path.join(paths.WORK, "voice_test"), text)
                self.app.call(lambda: (self.voice_out.configure(text=f"Playing: {voice}", fg=C["green"]),
                                       self.app.open_path(wav)))
            except Exception as e:
                msg = f"✖ {str(e)[:160]}"
                self.app.call(lambda: self.voice_out.configure(text=msg, fg=C["red"]))
        threading.Thread(target=work, daemon=True).start()

    def test_fb(self):
        self.save()
        if not (self.app.sec["fb_page_id"] and self.app.sec["fb_page_token"]):
            self.fb_out.configure(text="First enter the Page ID and Page token under API keys.", fg=C["amber"])
            return
        self.fb_out.configure(text="Connecting…", fg=C["amber"])

        def work():
            try:
                name = uploader.test_connection(self.app.sec, self.app.cfg)
                self.app.call(lambda: self.fb_out.configure(text=f"Connected to page: {name}", fg=C["green"]))
            except Exception as e:
                msg = f"✖ {str(e)[:160]}"
                self.app.call(lambda: self.fb_out.configure(text=msg, fg=C["red"]))
        threading.Thread(target=work, daemon=True).start()

    def check(self):
        self.save()
        for w in self.checks.winfo_children():
            w.destroy()
        label(self.checks, "Checking…", muted=True).pack(anchor="w")
        cfg, sec = dict(self.app.cfg), dict(self.app.sec)

        def work():
            res = []
            f = ff.find("ffmpeg")
            res.append((True if f else False, "FFmpeg (video engine)", f or "missing - double-click ClipCrop.bat"))
            if f:
                res.append((True, "Video encoder", ff.pick_encoder(cfg.get("encoder", "auto"))))
            try:
                import edge_tts  # noqa: F401
                res.append((True, "Edge voice", "installed (needs internet)"))
            except ImportError:
                res.append((False, "Edge voice", "missing - double-click ClipCrop.bat"))
            if tts.piper_ready(cfg):
                res.append((True, "Piper offline voice", "ready"))
            elif cfg["tts_engine"] == "piper":
                res.append((False, "Piper offline voice", "chosen under Voice but not installed: reels use Edge"))
            else:
                res.append(("warn", "Piper offline voice", "not installed (optional)"))
            gone = [d for d in (paths.OUTPUT, paths.MUSIC, paths.MY_CLIPS, paths.FONTS) if not os.path.isdir(d)]
            res.append((not gone, "Folders", "not found: " + ", ".join(gone) if gone else "all found"))
            for cid, name in (("hyperframes", "Studio reels"), ("raw", "My face and voice")):
                ok = downloads.installed(cid)
                res.append((True if ok else "warn", name, "ready" if ok else "not installed (Downloads page)"))
            agents = [n for a, n in ai_agent.NAMES.items() if ai_agent.find(a)]
            res.append((True if agents else "warn", "AI agent", ", ".join(agents) or "install Claude Code or Antigravity"))
            music = [m for m in paths.files(paths.MUSIC) if not m.startswith(".")]
            res.append((True if music else "warn", "Music tracks", f"{len(music)}" if music else "none - add mp3s"))
            res.append((True, "Your clips / images", str(len(visuals.my_media()))))
            res.append((True if sec["pexels_api_key"] else "warn", "Pexels key",
                        "set" if sec["pexels_api_key"] else "not set (optional)"))
            res.append((True if sec["fb_page_token"] else "info", "Facebook token",
                        "set" if sec["fb_page_token"] else "not set (optional)"))
            self.app.call(lambda: self._show_checks(res))
        threading.Thread(target=work, daemon=True).start()

    def _show_checks(self, res):
        for w in self.checks.winfo_children():
            w.destroy()
        for ok, name, detail in res:
            icon, col = {True: ("●", C["green"]), False: ("●", C["red"]), "warn": ("●", C["amber"]),
                         "info": ("•", C["muted"])}[ok]
            r = tk.Frame(self.checks, bg=C["card"])
            r.pack(fill="x", pady=3)
            tk.Label(r, text=icon, bg=C["card"], fg=col, font=F(11, "bold"), width=2).pack(side="left")
            label(r, name, width=22).pack(side="left")
            label(r, detail, muted=True, size=9).pack(side="left")
