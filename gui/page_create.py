"""New reel - storyboard. Every part of the reel (hook, each line, ending) is a 9:16 frame. Click a frame to
edit just that part: its words, its own background clip, where the clip starts and how it zooms. The Look
panel sets everything that applies to the whole reel."""
import json
import os
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from core import library, paths, presets, render, style
from .common import MEDIA_TYPES, SIZES, MusicField, absp, rel, to_style, values_from
from . import widgets as W
from .widgets import (C, F, FM, TEMPLATE_ONE_TEXT, Btn, Card, ColorField, HScroll, PhonePreview, Placeholder,
                      ScrollFrame, Seg, Slider, Toggle, label, text_box)

FRAME_W = 120
DEFAULT_BG = [("mine", "My clips"), ("pexels", "Stock"), ("mixed", "Mixed"), ("color", "Colour")]
ZOOMS = [("auto", "Auto"), ("in", "In"), ("out", "Out"), ("off", "Off")]
# per-part options: (label, value). The first entry means "use the reel's setting".
ZSTR = [("Reel default", None), ("None", 0.0), ("Light · 4%", 0.04), ("Normal · 8%", 0.08), ("Strong · 12%", 0.12),
        ("Very strong · 18%", 0.18)]
PAUSES = [("None", 0.0), ("0.25 s", 0.25), ("0.5 s", 0.5), ("1 s", 1.0), ("1.5 s", 1.5), ("2 s", 2.0)]
RATES = [("Reel speed", 0), ("Slower · -20%", -20), ("Slower · -10%", -10), ("Faster · +10%", 10),
         ("Faster · +20%", 20), ("Faster · +30%", 30)]
CPOS = [("Reel default", None), ("Top", 620), ("Middle", 960), ("Bottom", 1300)]
FITS = [("Reel default", None), ("Fill (crop)", "fill"), ("Fit with blur", "blur")]
DRAFT = os.path.join(paths.DATA, "draft.json")
PLAIN_HINT = """Three Godot tricks that save hours
One. Use scene inheritance for every enemy type.
Two. Signals beat get_node calls for clean code.
Three. Autoloads keep your game state in one place.
Follow for daily game dev tips"""


def opt_label(options, value):
    for lbl, v in options:
        if v == value:
            return lbl
    return options[0][0]


def opt_value(options, label):
    return dict(options).get(label, options[0][1])


def secs(text):
    """Rough speaking time of a part."""
    return len(text.split()) / 2.6 + 0.2 if text.strip() else 0.0


def clock(s):
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


class CreatePage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app, self.sid, self.sel, self._job, self._loading = app, None, 0, None, False
        self.parts = []
        self.frames = []

        # ---------- header ----------
        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", padx=24, pady=(18, 12))
        # buttons are packed first so they always keep their space; a long title is cut short instead
        self.make_btn = Btn(head, "Make reel", self.make, kind="primary", icon="play")
        self.make_btn.pack(side="right")
        Btn(head, "New", self.clear, kind="quiet", icon="add").pack(side="right", padx=(0, 4))
        Btn(head, "Duplicate", self.duplicate, kind="quiet", icon="copy").pack(side="right", padx=(0, 4))
        Btn(head, "Open saved", self.open_saved, kind="quiet", icon="open").pack(side="right", padx=(0, 4))
        Btn(head, "Import script", self.import_script, icon="paste").pack(side="right", padx=(0, 8))
        left = tk.Frame(head, bg=C["bg"])
        left.pack(side="left", padx=(0, 16))
        # raw footage: your own recording is the voice (and the video, except for My voice)
        self.mode, self.layout = tk.StringVar(value="faceless"), tk.StringVar(value="voice")
        self.tidy = tk.BooleanVar(value=True)  # cut umms and long pauses
        self.rec = {"recording": "", "facecam": "", "offset": 0.0}
        self.heard, self.takes, self._reading = None, [], ""
        self.mode_switch = Seg(left, [("faceless", "Faceless"), ("raw", "Raw footage")], self.mode, self._apply_mode, small=True)
        self.mode_switch.pack(side="right", padx=(16, 0))
        self.title = label(left, "New reel", size=18, weight="bold")
        self.title.pack(anchor="w")
        self.subtitle = label(left, "", muted=True)
        self.subtitle.pack(anchor="w")

        # ---------- storyboard ----------
        board = tk.Frame(self, bg=C["deep"], highlightthickness=1, highlightbackground=C["line"])
        board.pack(fill="x", padx=24)
        self.meta = tk.Frame(board, bg=C["deep"], width=150)
        self.meta.pack(side="right", fill="y", padx=(8, 20), pady=16)
        self.meta.pack_propagate(False)
        self.total = tk.Label(self.meta, text="0:00", bg=C["deep"], fg=C["fg"], font=FM(24), anchor="e")
        self.total.pack(fill="x")
        self.count = tk.Label(self.meta, text="", bg=C["deep"], fg=C["muted"], font=F(9), anchor="e")
        self.count.pack(fill="x")
        self.made_box = tk.Frame(self.meta, bg=C["deep"])
        self.fmt = tk.Label(self.meta, text="", bg=C["deep"], fg=C["muted"], font=F(9), anchor="e")
        self.fmt.pack(side="bottom", fill="x")
        self.strip = HScroll(board, C["deep"], height=FRAME_W * 16 // 9 + 40)
        self.strip.pack(side="left", fill="x", expand=True, padx=(20, 0), pady=16)

        # ---------- lower: part editor + look ----------
        lower = tk.Frame(self, bg=C["bg"])
        lower.pack(fill="both", expand=True, padx=24, pady=(12, 16))
        lower.columnconfigure(0, weight=5, uniform="l")
        lower.columnconfigure(1, weight=4, uniform="l")
        lower.rowconfigure(0, weight=1)
        self._part_editor(lower)
        self._look_panel(lower)

        self.clear()
        self._copy = False
        self._last_draft = None
        self._restore_draft()
        self.after(3000, self._autosave)
        self.winfo_toplevel().bind("<Delete>", self._delete_key, add="+")

    def _delete_key(self, e):
        focus = self.focus_get()
        if getattr(self.app, "_page", "") != "create" or isinstance(focus, (tk.Text, tk.Entry, ttk.Entry, ttk.Spinbox,
                                                           ttk.Combobox)):
            return
        self.delete_part()

    # ================= part editor =================
    def _part_editor(self, parent):
        k = Card(parent, None, pad=0)
        k.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        esf = ScrollFrame(k.body, bg=C["card"])
        esf.pack(fill="both", expand=True, padx=(16, 4), pady=16)
        b = tk.Frame(esf.inner, bg=C["card"])
        b.pack(fill="both", expand=True, padx=(0, 12))
        top = tk.Frame(b, bg=C["card"])
        top.pack(fill="x")
        self.p_name = label(top, "Hook", size=11, weight="bold", bg=C["card"])
        self.p_name.pack(side="left")
        self.p_time = tk.Label(top, text="", bg=C["card"], fg=C["muted"], font=FM(9))
        self.p_time.pack(side="left", padx=10)
        self.p_del = Btn(top, "Delete line", lambda: self.delete_part(), kind="quiet", small=True, icon="delete")
        self.p_prev = Btn(top, "Preview", self.preview_part, small=True, icon="play")
        self.p_prev.pack(side="right", padx=(0, 12))
        self.p_del.pack(side="right")
        self.p_right = Btn(top, "", lambda: self.move_part(1), kind="quiet", small=True, icon="next")
        self.p_right.pack(side="right", padx=(0, 4))
        self.p_left = Btn(top, "", lambda: self.move_part(-1), kind="quiet", small=True, icon="back")
        self.p_left.pack(side="right")
        self.p_hint = label(b, "", muted=True, size=9, bg=C["card"])
        self.p_hint.pack(anchor="w", pady=(2, 8))
        self.p_text = text_box(b, 2)
        self.p_text.configure(font=F(11))
        self.p_text.pack(fill="x")
        self.p_text.bind("<KeyRelease>", lambda e: self._text_changed())

        # raw footage: what was heard, which take, and the cut's edges
        self.raw_part = tk.Frame(self._holder(b), bg=C["card"])
        label(self.raw_part, "Heard in your recording", muted=True, size=9, bg=C["card"]).pack(anchor="w",
                                                                                           pady=(12, 4))
        self.r_heard = label(self.raw_part, "", size=10, bg=C["card"], wraplength=440)
        self.r_heard.pack(anchor="w", fill="x")
        self.r_takes = tk.Frame(self.raw_part, bg=C["card"])
        self.r_takes.pack(fill="x", pady=(8, 0))
        nr = tk.Frame(self.raw_part, bg=C["card"])
        nr.pack(fill="x", pady=(10, 0))
        self.r_nudge = {}
        for key, text in (("tin", "Start"), ("tout", "End")):
            label(nr, text, muted=True, size=9, bg=C["card"]).pack(side="left", padx=(0 if key == "tin" else 16, 6))
            Btn(nr, "−0.1 s", lambda k=key: self._nudge(k, -0.1), small=True).pack(side="left")
            self.r_nudge[key] = tk.Label(nr, text="0.0", bg=C["card"], fg=C["fg2"], font=FM(9), width=5)
            self.r_nudge[key].pack(side="left")
            Btn(nr, "+0.1 s", lambda k=key: self._nudge(k, 0.1), small=True).pack(side="left")
        label(self.raw_part, "Preview plays this part with the chosen take", muted=True, size=8,
              bg=C["card"]).pack(anchor="w", pady=(6, 0))

        b0, b = b, tk.Frame(self._holder(b), bg=C["card"])  # the background controls, hidden for raw video
        self.p_bgsec = b
        b.pack(fill="x")
        label(b, "Background for this part", muted=True, size=9, bg=C["card"]).pack(anchor="w", pady=(12, 6))
        row = tk.Frame(b, bg=C["field"], highlightthickness=1, highlightbackground=C["line"])
        row.pack(fill="x")
        self.p_thumb = tk.Canvas(row, width=26, height=46, bg=C["card2"], highlightthickness=0)
        self.p_thumb.pack(side="left", padx=8, pady=6)
        info = tk.Frame(row, bg=C["field"])
        info.pack(side="left", fill="x", expand=True)
        self.p_file = label(info, "", size=10, bg=C["field"])
        self.p_file.pack(anchor="w")
        self.p_fmeta = tk.Label(info, text="", bg=C["field"], fg=C["muted"], font=FM(9), anchor="w")
        self.p_fmeta.pack(anchor="w")
        self.p_clear = Btn(row, "", self.clear_bg, kind="quiet", small=True, icon="close")
        self.p_clear.pack(side="right", padx=(0, 8))
        Btn(row, "Choose", self.choose_bg, small=True, icon="open").pack(side="right", padx=(0, 4))

        g = tk.Frame(b, bg=C["card"])
        g.pack(fill="x", pady=(12, 0))
        g.columnconfigure(1, weight=1)
        label(g, "Clip starts at", muted=True, size=9, bg=C["card"]).grid(row=0, column=0, sticky="w")
        label(g, "Zoom", muted=True, size=9, bg=C["card"]).grid(row=0, column=1, sticky="w", padx=(16, 0))
        self.p_start = tk.StringVar(value="0")
        sp = ttk.Spinbox(g, from_=0, to=3600, increment=0.5, textvariable=self.p_start, width=8, font=FM(10))
        sp.grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.p_start.trace_add("write", lambda *a: self._part_opt("start"))
        self.p_zoom = tk.StringVar(value="auto")
        Seg(g, ZOOMS, self.p_zoom, lambda: self._part_opt("zoom"), small=True).grid(
            row=1, column=1, sticky="ew", padx=(16, 0), pady=(4, 0))
        self.p_startlbl = label(g, "seconds into the clip", muted=True, size=8, bg=C["card"])
        self.p_startlbl.grid(row=2, column=0, sticky="w", pady=(2, 0))

        b = b0
        label(b, "More for this part", size=10, weight="bold", bg=C["card"]).pack(anchor="w", pady=(18, 8))
        m = tk.Frame(b, bg=C["card"])
        m.pack(fill="x")
        m.columnconfigure(0, weight=1, uniform="m")
        m.columnconfigure(1, weight=1, uniform="m")
        self.p_opts, self.p_optw = {}, {}

        def opt(r, c, text, key, options):
            lb = label(m, text, muted=True, size=9, bg=C["card"])
            lb.grid(row=r, column=c, sticky="w", padx=(0 if c == 0 else 12, 0), pady=(0, 4))
            var = tk.StringVar(value=options[0][0])
            cb = ttk.Combobox(m, textvariable=var, values=[l for l, _ in options], state="readonly")
            cb.grid(row=r + 1, column=c, sticky="ew", padx=(0 if c == 0 else 12, 0), pady=(0, 12))
            cb.bind("<<ComboboxSelected>>", lambda e, k=key: self._part_opt(k))
            self.p_opts[key] = (var, options)
            self.p_optw[key] = (lb, cb)

        opt(0, 0, "Pause after it", "pause", PAUSES)
        opt(0, 1, "Voice speed", "rate", RATES)
        opt(2, 0, "Zoom strength", "zamt", ZSTR)
        opt(2, 1, "Caption position", "cpos", CPOS)
        opt(4, 0, "Clip fit", "fit", FITS)
        cr = tk.Frame(b, bg=C["card"])
        cr.pack(fill="x")
        self.p_cap = tk.BooleanVar(value=True)
        Toggle(cr, self.p_cap, lambda: self._part_opt("cap")).pack(side="left")
        label(cr, "  Show captions for this part", size=10, bg=C["card"]).pack(side="left")

    # ================= look panel =================
    def _look_panel(self, parent):
        k = Card(parent, None, pad=0)
        k.grid(row=0, column=1, sticky="nsew")
        h = tk.Frame(k.body, bg=C["card"])
        h.pack(fill="x", padx=20, pady=(16, 4))
        label(h, "Look", size=11, weight="bold", bg=C["card"]).pack(side="left")
        label(h, "Whole reel", muted=True, size=9, bg=C["card"]).pack(side="right")
        sf = ScrollFrame(k.body, bg=C["card"])
        sf.pack(fill="both", expand=True, padx=(20, 4), pady=(8, 16))
        b = sf.inner
        self.v = {"voice": tk.StringVar(), "rate": tk.DoubleVar(), "music": tk.StringVar(),
                  "music_volume": tk.DoubleVar(), "font": tk.StringVar(), "size": tk.StringVar(),
                  "color": tk.StringVar(), "highlight": tk.StringVar(), "position": tk.StringVar(),
                  "words": tk.IntVar(value=3), "upper": tk.BooleanVar(), "bg_mode": tk.StringVar()}
        self.caption, self.keywords = tk.StringVar(), tk.StringVar()

        def lab(text, top=12, parent=None):
            label(parent or b, text, muted=True, size=9, bg=C["card"]).pack(anchor="w", pady=(top, 4))

        # ---- raw footage: the recording (shown only in Raw footage mode) ----
        rc = self.rec_card = tk.Frame(self._holder(b), bg=C["card"])
        label(rc, "Your recording", size=10, weight="bold", bg=C["card"]).pack(anchor="w")
        fr = tk.Frame(rc, bg=C["card"])
        fr.pack(fill="x", padx=(0, 12), pady=(6, 0))
        self.r_file = label(fr, "No recording picked", size=10, bg=C["card"])
        self.r_file.pack(side="left", fill="x", expand=True)
        Btn(fr, "Choose", self.choose_recording, small=True, icon="open").pack(side="right")
        lab("Layout", 10, rc)
        Seg(rc, [("voice", "My voice"), ("me", "Me"), ("screen", "Screen + face"), ("split", "Split")], self.layout,
            self._apply_mode, small=True).pack(fill="x", padx=(0, 12))
        self.r_lhint = label(rc, "", muted=True, size=8, bg=C["card"], wraplength=340)
        self.r_lhint.pack(anchor="w", pady=(4, 0))
        tr = self.tidy_box = tk.Frame(self._holder(rc), bg=C["card"])
        Toggle(tr, self.tidy, self.changed).pack(side="left", pady=(10, 0))
        label(tr, "  Cut umms and long pauses", size=10, bg=C["card"]).pack(side="left", pady=(10, 0))
        cam = self.cam_box = tk.Frame(self._holder(rc), bg=C["card"])
        lab("Face cam file", 10, cam)
        cr = tk.Frame(cam, bg=C["card"])
        cr.pack(fill="x", padx=(0, 12))
        self.r_cam = label(cr, "None", size=10, bg=C["card"])
        self.r_cam.pack(side="left", fill="x", expand=True)
        Btn(cr, "", lambda: self._set_cam(""), kind="quiet", small=True, icon="close").pack(side="right")
        Btn(cr, "Choose", self.choose_facecam, small=True, icon="open").pack(side="right", padx=(0, 4))
        orow = tk.Frame(cam, bg=C["card"])
        orow.pack(fill="x", pady=(8, 0))
        label(orow, "Face cam offset", muted=True, size=9, bg=C["card"]).pack(side="left")
        Btn(orow, "+0.1 s", lambda: self._cam_offset(0.1), small=True).pack(side="right", padx=(0, 12))
        self.r_off = tk.Label(orow, text="0.0 s", bg=C["card"], fg=C["fg2"], font=FM(9), width=6)
        self.r_off.pack(side="right")
        Btn(orow, "−0.1 s", lambda: self._cam_offset(-0.1), small=True).pack(side="right")
        self.r_status = label(rc, "", muted=True, size=9, bg=C["card"], wraplength=340)
        self.r_status.pack(anchor="w", pady=(10, 14))

        lab("Saved style", 0)
        pr = tk.Frame(b, bg=C["card"])
        pr.pack(fill="x", padx=(0, 12))
        self.preset = tk.StringVar()
        self.preset_cb = ttk.Combobox(pr, textvariable=self.preset, state="readonly", values=presets.names())
        self.preset_cb.pack(side="left", fill="x", expand=True)
        self.preset_cb.bind("<<ComboboxSelected>>", lambda e: self.apply_preset())
        Btn(pr, "", self.delete_preset, kind="quiet", small=True, icon="delete").pack(side="right", padx=(4, 0))
        Btn(pr, "Save", self.save_preset, small=True, icon="save").pack(side="right", padx=(6, 0))
        vs = self.voice_sec = tk.Frame(self._holder(b), bg=C["card"])
        vs.pack(fill="x")
        lab("Voice", 16, vs)
        cb = self.app.voice_box(vs, self.v["voice"])
        cb.pack(fill="x", padx=(0, 12))
        cb.bind("<<ComboboxSelected>>", lambda e: self.changed())
        self._slider(vs, "Speed", self.v["rate"], -30, 40, lambda v: f"{int(v):+d}%")
        lab("Music")
        MusicField(b, self.v["music"], self.changed).pack(fill="x", padx=(0, 12))
        self._slider(b, "Volume", self.v["music_volume"], 0, 50, lambda v: f"{int(v)}%")

        lab("Captions", 20)
        g = tk.Frame(b, bg=C["card"])
        g.pack(fill="x", padx=(0, 12))
        g.columnconfigure(0, weight=3, uniform="g")
        g.columnconfigure(1, weight=2, uniform="g")
        fbox = self.app.font_box(g, self.v["font"], width=10)
        fbox.grid(row=0, column=0, sticky="ew")
        sc = ttk.Combobox(g, textvariable=self.v["size"], values=SIZES, width=5, font=FM(10))
        sc.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        label(g, "Text", muted=True, size=9, bg=C["card"]).grid(row=1, column=0, sticky="w", pady=(10, 4))
        label(g, "Highlight", muted=True, size=9, bg=C["card"]).grid(row=1, column=1, sticky="w", padx=(8, 0),
                                                                     pady=(10, 4))
        ColorField(g, self.v["color"], self.changed).grid(row=2, column=0, sticky="ew")
        ColorField(g, self.v["highlight"], self.changed).grid(row=2, column=1, sticky="ew", padx=(8, 0))
        Seg(b, ["Top", "Middle", "Bottom"], self.v["position"], self.changed, small=True).pack(
            fill="x", padx=(0, 12), pady=(10, 0))
        wr = tk.Frame(b, bg=C["card"])
        wr.pack(fill="x", padx=(0, 12), pady=(10, 0))
        label(wr, "Words at a time", muted=True, size=9, bg=C["card"]).pack(side="left")
        Seg(wr, [1, 2, 3, 4], self.v["words"], self.changed, small=True).pack(side="right")
        ur = tk.Frame(b, bg=C["card"])
        ur.pack(fill="x", pady=(10, 0))
        Toggle(ur, self.v["upper"], self.changed).pack(side="left")
        label(ur, "  Capital letters", size=10, bg=C["card"]).pack(side="left")
        self.x = {"outline": tk.DoubleVar(value=7), "box": tk.BooleanVar(), "hook": tk.BooleanVar(value=True),
                  "mark": tk.BooleanVar(value=True)}
        self._slider(b, "Outline", self.x["outline"], 0, 16, lambda v: f"{int(v)}")
        for key, text in (("box", "Words on a dark box"), ("hook", "Hook as a title at the top"),
                          ("mark", "Page name watermark")):
            r = tk.Frame(b, bg=C["card"])
            r.pack(fill="x", pady=(10, 0))
            Toggle(r, self.x[key], self.changed).pack(side="left")
            label(r, "  " + text, size=10, bg=C["card"]).pack(side="left")

        b0, b = b, tk.Frame(self._holder(b), bg=C["card"])  # backgrounds: hidden when your video is the picture
        self.bg_sec = b
        b.pack(fill="x")
        lab("Landscape clips", 20, b)
        self.fit = tk.StringVar(value="fill")
        Seg(b, [("fill", "Fill, crop the sides"), ("blur", "Fit with blur")], self.fit, self.changed,
            small=True).pack(fill="x", padx=(0, 12))
        lab("Background for parts without a clip", 20, b)
        Seg(b, DEFAULT_BG, self.v["bg_mode"], self.changed, small=True).pack(fill="x", padx=(0, 12))
        self.kwrow = tk.Frame(b, bg=C["card"])
        label(self.kwrow, "Stock search words, comma separated", muted=True, size=9, bg=C["card"]).pack(
            anchor="w", pady=(8, 4))
        ttk.Entry(self.kwrow, textvariable=self.keywords).pack(fill="x")
        self.kwanchor = tk.Frame(b, bg=C["card"])
        self.kwanchor.pack(fill="x")
        b = b0

        lab("Post caption and hashtags", 20)
        ttk.Entry(b, textvariable=self.caption).pack(fill="x", padx=(0, 12))
        lab("Quality", 20)
        Seg(b, [("standard", "Standard"), ("high", "High"), ("best", "Best")], self.app.quality,
            small=True).pack(fill="x", padx=(0, 12))
        self.app.folder_chip(b, "output", stacked=True, n=34).pack(fill="x", padx=(0, 12), pady=(14, 0))

        for w in (fbox.cb, sc):
            w.bind("<<ComboboxSelected>>", lambda e: self.changed())
            w.bind("<KeyRelease>", lambda e: self.changed())
        for key in ("font", "color", "highlight"):
            self.v[key].trace_add("write", lambda *a: self.changed())
        self.app.quality.trace_add("write", lambda *a: self._meta())

    def _slider(self, parent, text, var, lo, hi, fmt):
        row = tk.Frame(parent, bg=C["card"])
        row.pack(fill="x", pady=(8, 0), padx=(0, 12))
        label(row, text, muted=True, size=9, width=8, bg=C["card"]).pack(side="left")
        val = tk.Label(row, text="", bg=C["card"], fg=C["fg2"], font=FM(9), width=5, anchor="e")
        val.pack(side="right")
        Slider(row, var, lo, hi, self.changed, width=120).pack(side="left", fill="x", expand=True)
        var.trace_add("write", lambda *a: val.configure(text=fmt(float(var.get() or 0))))

    @staticmethod
    def _holder(parent):
        """An always-packed slot, so a section inside it can hide and come back in the same place."""
        h = tk.Frame(parent, bg=parent["bg"])
        h.pack(fill="x")
        return h

    # ================= raw footage =================
    def raw(self):
        return self.mode.get() == "raw"

    def _apply_mode(self, *_):
        raw, layout = self.raw(), self.layout.get()
        own_video = raw and layout != "voice"
        for w, on in ((self.rec_card, raw), (self.voice_sec, not raw), (self.bg_sec, not own_video),
                      (self.p_bgsec, not own_video), (self.raw_part, raw), (self.cam_box, raw and layout == "split"),
                      (self.tidy_box, layout in ("voice", "me"))):
            if on and not w.winfo_manager():
                w.pack(fill="x")
            elif not on and w.winfo_manager():
                w.pack_forget()
        for key in ("pause", "rate"):  # your own voice sets its own pace
            for w in self.p_optw[key]:
                w.grid_remove() if raw else w.grid()
        self.r_lhint.configure(text={
            "voice": "Only your voice is used (phone or PC mic is fine). Clips play under it, as in faceless reels.",
            "me": "You on camera, filling the frame.",
            "screen": "A screen recording with a small webcam box, on a blurred background.",
            "split": "Screen on top, a separate face cam file below."}[layout])
        rec = self.rec["recording"]
        self.r_file.configure(text=os.path.basename(rec) if rec else "No recording picked")
        if raw and rec and self.heard is None and not self._reading:
            self._read_recording()
        self._match()
        if self.parts and len(self.frames) == len(self.parts):
            self.select(self.sel, save=False)  # typed text is already saved on every key

    def choose_recording(self):
        p = filedialog.askopenfilename(title="Your recording of this script", filetypes=[
            ("Video or audio", "*.mp4 *.mkv *.mov *.webm *.avi *.mp3 *.wav *.m4a *.aac *.ogg *.flac"),
            ("All files", "*.*")])
        if not p:
            return
        self.rec["recording"] = os.path.abspath(p)
        self.heard = None
        for q in self.parts:  # takes and nudges belonged to the old recording
            q.update(take=None, tin=0.0, tout=0.0)
        self._apply_mode()

    def choose_facecam(self):
        p = filedialog.askopenfilename(title="Face cam file", filetypes=[
            ("Video", "*.mp4 *.mkv *.mov *.webm *.avi"), ("All files", "*.*")])
        if p:
            self._set_cam(os.path.abspath(p))

    def _set_cam(self, path):
        self.rec["facecam"] = path
        self.r_cam.configure(text=os.path.basename(path) if path else "None")

    def _cam_offset(self, d):
        self.rec["offset"] = round(self.rec["offset"] + d, 2)
        self.r_off.configure(text=f"{self.rec['offset']:+.1f} s")

    def _read_recording(self):
        import threading
        path = self.rec["recording"]
        if not os.path.exists(path):
            self.r_status.configure(text="The recording isn't there any more. Choose it again.", fg=C["red"])
            return
        self._reading = path
        self.r_status.configure(text="Reading your recording… the first time takes a minute or two.", fg=C["muted"])

        def work():
            words, msg = None, ""
            try:
                from core.raw.cache import words_for
                words = words_for(path)
            except Exception as e:  # NoSpeech, SpeechEngineMissing, a broken file: all shown on the card
                msg = str(e)
            self.app.call(lambda: self._heard_ready(path, words, msg))
        threading.Thread(target=work, daemon=True).start()

    def _heard_ready(self, path, words, msg):
        self._reading = ""
        if path != self.rec["recording"]:
            return self._apply_mode()  # another recording was picked meanwhile: read that one
        self.heard = words
        self.r_status.configure(text=msg or f"{len(words)} words heard. Each frame shows the take it uses.",
                                fg=C["red"] if msg else C["muted"])
        self._match()
        if len(self.frames) == len(self.parts):
            self.select(self.sel, save=False)

    def _match(self, only=None):
        if not self.raw() or not self.heard:
            self.takes = []
            return
        from core.raw.match import match_script
        # all parts at once: one line's takes depend on the others (a take inside another line's speech is dropped)
        self.takes = match_script([p["text"] if p["text"].strip() else "" for p in self.parts], self.heard)

    def _take(self, i):
        """The chosen take of part i, or None."""
        if i >= len(self.takes) or not self.takes[i]:
            return None
        from core.raw.match import pick
        return pick(self.takes[i], self.parts[i]["take"])

    def _span(self, i):
        from core.raw.match import span
        p = self.parts[i]
        return span(self._take(i), self.heard, p["tin"], p["tout"])

    def _raw_part(self):
        p, i = self.parts[self.sel], self.sel
        for w in self.r_takes.winfo_children():
            w.destroy()
        for k in ("tin", "tout"):
            self.r_nudge[k].configure(text=f"{p[k]:+.1f}")
        if not self.rec["recording"]:
            return self.r_heard.configure(text="Choose your recording in the Look panel.", fg=C["muted"])
        if self.heard is None:
            return self.r_heard.configure(text="Reading your recording…" if self._reading else
                                          "The recording couldn't be read. See the Look panel.", fg=C["muted"])
        take = self._take(i)
        if take is None:
            return self.r_heard.configure(text="⚠ Not found in the recording. It will be left out. Check that the "
                                               "words here match what you said.", fg=C["red"])
        self.r_heard.configure(text=" ".join(w.text for w in self.heard[take.first:take.last + 1]), fg=C["fg"])
        takes = self.takes[i]
        if len(takes) > 1:
            var = tk.IntVar(value=takes.index(take))
            Seg(self.r_takes, [(n, f"Take {n + 1} · {clock(t.start)}") for n, t in enumerate(takes)], var,
                lambda: self._pick_take(var.get()), small=True).pack(anchor="w")

    def _pick_take(self, n):
        self.parts[self.sel].update(take=n, tin=0.0, tout=0.0)
        self._raw_part()
        self._paint_sel()
        self._part_time()

    def _nudge(self, key, d):
        p = self.parts[self.sel]
        p[key] = round(p[key] + d, 2)
        self.r_nudge[key].configure(text=f"{p[key]:+.1f}")
        self._paint_sel()
        self._part_time()

    # ================= parts =================
    @staticmethod
    def _part(kind, text="", bg="", start=0.0, zoom="auto", pause=0.0, rate=0, zamt=None, cpos=None, cap=True,
              fit=None, take=None, tin=0.0, tout=0.0, voice="", pitch=0, say=""):
        return {"kind": kind, "text": text, "bg": bg, "start": start, "zoom": zoom, "pause": pause, "rate": rate,
                "zamt": zamt, "cpos": cpos, "cap": cap, "fit": fit, "take": take, "tin": tin, "tout": tout,
                "voice": voice, "pitch": pitch, "say": (text.strip(), say)}  # say belongs to this text only

    def part_name(self, i):
        p = self.parts[i]
        if p["kind"] == "hook":
            return "Hook"
        if p["kind"] == "end":
            return "Ending"
        return f"Line {i}"

    def _times(self):
        out, t = [], 0.0
        for i, p in enumerate(self.parts):
            if self.takes:  # raw footage: the real length of the chosen take
                d = (lambda s: s[1] - s[0])(self._span(i)) if self._take(i) else 0.0
            else:
                d = secs(p["text"])
            out.append((t, t + d))
            t += d
        return out

    def _style_opts(self, text, hook=False, part=None):
        v = {k: var.get() for k, var in self.v.items()}
        words = " ".join(text.split()[: int(v["words"] or 3)]) or " "
        if part is not None and not part.get("cap", True):
            words = ""
        font = v["font"] or "Arial Black"
        if style.is_hindi({"hook": text, "lines": []}) and font == "Arial Black":
            font = self.app.cfg.get("font_hi", "Nirmala UI")
        try:
            size = int(float(v["size"]))
        except ValueError:
            size = 90
        hk = self.parts[0]["text"] if self.parts else ""
        y = (part or {}).get("cpos") or style.POSITIONS.get(v["position"], 1250)
        return dict(hook=hk if hook else "", words=words, font=font, size=size, color=v["color"],
                    highlight=v["highlight"], y=y, upper=v["upper"], show_hook=hook and self.x["hook"].get(),
                    watermark=self.app.cfg.get("page_name", "") if self.x["mark"].get() else "",
                    outline=int(self.x["outline"].get()), box=self.x["box"].get())

    def render_board(self):
        """Rebuild the strip of frames (after adding, removing or moving parts)."""
        for w in self.strip.inner.winfo_children():
            w.destroy()
        self.frames = []
        for i, p in enumerate(self.parts):
            f = tk.Frame(self.strip.inner, bg=C["deep"])
            f.pack(side="left", padx=(0, 16), anchor="n")
            pv = PhonePreview(f, FRAME_W)
            pv.configure(bg=C["deep"], highlightthickness=2, highlightbackground=C["deep"], cursor="hand2")
            pv.pack()
            lb = tk.Frame(f, bg=C["deep"])
            lb.pack(fill="x", pady=(8, 0))
            nm = tk.Label(lb, text=self.part_name(i), bg=C["deep"], fg=C["fg2"], font=F(9, "bold"))
            nm.pack(side="left")
            tm = tk.Label(lb, text="", bg=C["deep"], fg=C["muted"], font=FM(8))
            tm.pack(side="right")
            for w in (pv, nm, tm, f, lb):
                w.bind("<Button-1>", lambda e, i=i: self.select(i))
            if p["kind"] == "line":
                x = tk.Label(pv, text=W.ICONS["close"], font=(W.ICONF, 8), bg="#000000", fg="#d0d0d0",
                             cursor="hand2", padx=4, pady=3)
                x.place(relx=1.0, x=-8, y=8, anchor="ne")
                x.bind("<Button-1>", lambda e, i=i: (self.delete_part(i), "break")[1])
                x.bind("<Enter>", lambda e, x=x: x.configure(fg="#ffffff", bg=C["red"]))
                x.bind("<Leave>", lambda e, x=x: x.configure(fg="#d0d0d0", bg="#000000"))
            self.frames.append((pv, nm, tm))
        add = tk.Canvas(self.strip.inner, width=112, height=FRAME_W * 16 // 9, bg=C["deep"], highlightthickness=0,
                        cursor="hand2")
        add.pack(side="left", anchor="n")
        add.create_rectangle(2, 2, 110, FRAME_W * 16 // 9 - 2, outline="#3a3a3d", dash=(4, 4))
        add.create_text(56, FRAME_W * 8 // 9 - 10, text="", font=(W.ICONF, 14),
                        fill=C["fg2"])
        add.create_text(56, FRAME_W * 8 // 9 + 14, text="Add line", font=F(9), fill=C["fg2"])
        add.bind("<Button-1>", lambda e: self.add_line())
        self._match()  # parts were added, removed or moved
        self.refresh_frames()

    def refresh_frames(self):
        """Redraw every frame (after a Look change or a new background)."""
        for i in range(len(self.frames)):
            self._draw_frame(i)
        self._paint_sel()

    def _draw_frame(self, i):
        pv = self.frames[i][0]
        p = self.parts[i]
        opts = self._style_opts(p["text"] or ("Add an ending" if p["kind"] == "end" else ""), p["kind"] == "hook", p)
        if not p["bg"]:
            pv.bg_img = None
        pv.draw(**opts)  # with a clip, the current picture stays until the (cached) thumbnail is set
        if p["bg"]:
            self.app.thumb(absp(p["bg"]), pv.W, pv.H, pv.set_bg)

    def _paint_sel(self):
        """Only the outline, names and times change when you click a frame - no redraw, no jitter."""
        times = self._times()
        for i, (pv, nm, tm) in enumerate(self.frames):
            p = self.parts[i]
            on = i == self.sel
            pv.configure(highlightbackground=C["fg"] if on else C["deep"])
            nm.configure(fg=C["fg"] if on else C["fg2"], text=self.part_name(i))
            if self.takes and p["text"].strip():
                from core.raw.status import frame_status
                st = frame_status(self.takes[i], p["take"])
                tm.configure(text=st, fg=C["red"] if not self.takes[i] else C["muted"])
            else:
                tm.configure(text=clock(times[i][1] - times[i][0]) if p["text"].strip() else "–", fg=C["muted"])
        self._meta()

    def _meta(self):
        times = self._times()
        total = times[-1][1] if times else 0
        words = sum(len(p["text"].split()) for p in self.parts)
        n = sum(1 for p in self.parts if p["text"].strip())
        self.total.configure(text=clock(total))
        self.count.configure(text=f"{n} parts · {words} words")
        q = {"standard": "Standard", "high": "High", "best": "Best"}.get(self.app.quality.get(), "")
        self.fmt.configure(text=f"1080 × 1920 · {q}")
        hook = self.parts[0]["text"].strip() if self.parts else ""
        self.title.configure(text=(hook[:24] + "…" if len(hook) > 25 else hook) or "New reel")
        self.subtitle.configure(text="Type or import it" if not hook else "Saved" if self.sid else "New reel")

    def select(self, i, save=True):
        if save:
            self._save_text()
        self.sel = max(0, min(i, len(self.parts) - 1))
        p = self.parts[self.sel]
        self._loading = True
        self.p_text.delete("1.0", "end")
        self.p_text.insert("1.0", p["text"])
        self.p_start.set(f"{p['start']:g}")
        self.p_zoom.set(p["zoom"])
        for key, (var, options) in self.p_opts.items():
            var.set(opt_label(options, p[key]))
        self.p_cap.set(p["cap"])
        self._loading = False
        self.p_name.configure(text=self.part_name(self.sel))
        hints = {"hook": "Spoken first and shown as the title at the top",
                 "end": "Call to action, spoken last. Leave it empty to end without one",
                 "line": "One spoken line"}
        self.p_hint.configure(text=hints[p["kind"]])
        line = p["kind"] == "line"
        for b in (self.p_left, self.p_right, self.p_del):
            b.enable(line)
        self._bg_row()
        if self.raw():
            self._raw_part()
        self._part_time()
        self._paint_sel()

    def _part_time(self):
        a, b = self._times()[self.sel]
        self.p_time.configure(text=f"{clock(a)} – {clock(b)}")

    def _save_text(self):
        if self.parts and 0 <= self.sel < len(self.parts):
            self.parts[self.sel]["text"] = self.p_text.get("1.0", "end").strip()

    def _text_changed(self):
        if self._loading:
            return
        self._save_text()
        self._part_time()
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(150, self._refresh_one)

    def _refresh_one(self):
        self._job = None
        if self.takes:  # the words changed: find this part again in the recording
            self._match(only=self.sel)
            self._raw_part()
            self._part_time()
        if 0 <= self.sel < len(self.frames):
            self._draw_frame(self.sel)
        self._paint_sel()

    def _part_opt(self, what):
        if self._loading or not self.parts:
            return
        p = self.parts[self.sel]
        if what == "start":
            try:
                p["start"] = max(float(self.p_start.get() or 0), 0.0)
            except ValueError:
                return
        elif what == "zoom":
            p["zoom"] = self.p_zoom.get()
        elif what == "cap":
            p["cap"] = bool(self.p_cap.get())
            self._draw_frame(self.sel)
        else:
            var, options = self.p_opts[what]
            p[what] = opt_value(options, var.get())
            if what == "cpos":
                self._draw_frame(self.sel)
            if what in ("pause", "rate"):
                self._paint_sel()

    def _bg_row(self):
        p = self.parts[self.sel]
        self.p_thumb.delete("all")
        if p["bg"]:
            self.p_file.configure(text=os.path.basename(p["bg"]))
            self.p_fmeta.configure(text="own clip for this part" if p["bg"].lower().endswith(
                (".mp4", ".mov", ".mkv", ".webm", ".avi")) else "own picture for this part")
            self.p_clear.enable(True)
            self.app.thumb(absp(p["bg"]), 26, 46, lambda img: img and self.p_thumb.create_image(
                0, 0, image=img, anchor="nw"))
        else:
            mode = dict(DEFAULT_BG).get(self.v["bg_mode"].get(), "My clips")
            self.p_file.configure(text="Default background")
            self.p_fmeta.configure(text=f"{mode} · set in Look")
            self.p_clear.enable(False)
        video = p["bg"].lower().endswith((".mp4", ".mov", ".mkv", ".webm", ".avi"))
        self.p_startlbl.configure(text="seconds into the clip" if video else "only for video clips")

    def choose_bg(self):
        p = filedialog.askopenfilename(initialdir=paths.MY_CLIPS, filetypes=MEDIA_TYPES,
                                       title=f"Background for {self.part_name(self.sel)}")
        if p:
            self.parts[self.sel]["bg"] = rel(p)
            self._bg_row()
            self._draw_frame(self.sel)

    def clear_bg(self):
        self.parts[self.sel]["bg"] = ""
        self.parts[self.sel]["start"] = 0.0
        self.p_start.set("0")
        self._bg_row()
        self._draw_frame(self.sel)

    def add_line(self):
        self._save_text()
        at = len(self.parts) - 1  # before the ending
        self.parts.insert(at, self._part("line"))
        self.render_board()
        self.select(at)
        self.p_text.focus_set()
        self.after(50, lambda: self.strip.canvas.xview_moveto(1.0))

    def delete_part(self, i=None):
        self._save_text()
        i = self.sel if i is None else i
        if not (0 <= i < len(self.parts)) or self.parts[i]["kind"] != "line":
            return
        if sum(p["kind"] == "line" for p in self.parts) <= 1:
            self.parts[i].update(text="", bg="", start=0.0, zoom="auto")  # keep one, just empty it
            self.render_board()
            self.select(i, save=False)
            self.app.toast("A reel needs at least one line, so it was emptied instead")
            return
        if self.parts[i]["text"].strip() and not messagebox.askyesno(
                "ClipCrop", f"Delete {self.part_name(i)}?\n\n\"{self.parts[i]['text'][:80]}\""):
            return
        del self.parts[i]
        self.render_board()
        self.select(min(i, len(self.parts) - 2), save=False)

    def move_part(self, d):
        i, j = self.sel, self.sel + d
        if self.parts[i]["kind"] != "line" or not (0 <= j < len(self.parts)) or self.parts[j]["kind"] != "line":
            return
        self._save_text()
        self.parts[i], self.parts[j] = self.parts[j], self.parts[i]
        self.sel = j
        self.render_board()
        self.select(j)

    # ================= load / save =================
    def fill(self, s):
        st = s.get("style") or {}
        lines = list(s.get("lines", [])) or [""]
        texts = [s.get("hook", "")] + lines + [s.get("cta", "")]
        kinds = ["hook"] + ["line"] * len(lines) + ["end"]
        has_cta = bool(s.get("cta"))
        n_seg = len(lines) + 1 + (1 if has_cta else 0)
        bgs = list(st.get("backgrounds") or [])
        if st.get("visual_source") == "files" and bgs and all(bgs) and len(bgs) < n_seg:
            bgs = [bgs[i % len(bgs)] for i in range(n_seg)]  # older reels: files repeated in order
        starts, zooms = list(st.get("bg_starts") or []), list(st.get("zooms") or [])
        pauses, rates = list(st.get("pauses") or []), list(st.get("rates") or [])
        zamts, cys, hide = list(st.get("zoom_amts") or []), list(st.get("cap_ys") or []), list(st.get("cap_hide") or [])
        fits = list(st.get("fits") or [])
        rts = list(st.get("raw_takes") or [])
        seg_idx = list(range(len(lines) + 1)) + ([len(lines) + 1] if has_cta else [None])
        self.parts = []
        for k, t, si in zip(kinds, texts, seg_idx):
            get = (lambda lst: lst[si] if si is not None and si < len(lst) else None)
            z = get(zooms)
            za = get(zamts)
            rt = get(rts) if isinstance(get(rts), dict) else {}
            self.parts.append(self._part(k, t, get(bgs) or "", float(get(starts) or 0),
                                         z if z in ("in", "out", "off") else "auto",
                                         pause=float(get(pauses) or 0), rate=int(get(rates) or 0),
                                         zamt=None if za in (None, "") else float(za),
                                         cpos=int(get(cys)) if get(cys) else None, cap=not get(hide),
                                         voice=get(st.get("voices") or []) or "", pitch=int(get(st.get("pitches") or []) or 0),
                                         say=get(st.get("say") or []) or "",
                                         fit=get(fits) if get(fits) in ("fill", "blur") else None,
                                         take=rt.get("take"), tin=float(rt.get("in") or 0),
                                         tout=float(rt.get("out") or 0)))
        self.caption.set(s.get("caption", ""))
        self.keywords.set(", ".join(s.get("keywords", [])))
        self._load_look(st)
        rec = st.get("recording") or ""
        if rec != self.rec["recording"]:
            self.heard = None
        self.rec = {"recording": rec, "facecam": "", "offset": 0.0}
        self._set_cam(st.get("facecam") or "")
        self._cam_offset(float(st.get("facecam_offset") or 0))
        self.layout.set(st.get("layout") if st.get("layout") in ("voice", "me", "screen", "split") else "voice")
        self.mode.set("raw" if st.get("mode") == "raw" else "faceless")
        self.tidy.set(st.get("raw_tidy") is not False)
        self.sel = 0
        self.render_board()
        self._apply_mode()  # shows the raw controls, starts reading the recording and selects the hook

    def _load_look(self, st):
        """Set the Look panel from a style (missing values come from Settings)."""
        merged = dict(self.app.cfg)
        merged.update({k: v for k, v in (st or {}).items() if v not in (None, "")})
        vals = values_from(merged)
        if vals["bg_mode"] == "files":
            vals["bg_mode"] = "mine"
        for k, var in self.v.items():
            if k in vals:
                var.set(vals[k])
        self.x["outline"].set(int(merged.get("caption_outline", 7)))
        self.x["box"].set(bool(merged.get("caption_box", False)))
        self.x["hook"].set(bool(merged.get("show_hook_text", True)))
        self.x["mark"].set(bool(merged.get("show_watermark", True)))
        self.fit.set(merged.get("clip_fit", "fill") if merged.get("clip_fit") in ("fill", "blur") else "fill")

    def unsaved(self):
        """Is there text here that isn't in the library yet?"""
        self._save_text()
        return self.sid is None and any(p["text"].strip() for p in self.parts)

    def clear(self):
        self.sid = None
        self.fill({"lines": [""]})
        self.made_box.pack_forget()

    def changed(self, *_):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(150, self._refresh)

    def _refresh(self):
        self._job = None
        stock = self.v["bg_mode"].get() in ("pexels", "mixed")
        if stock and not self.kwrow.winfo_manager():
            self.kwrow.pack(fill="x", padx=(0, 12), before=self.kwanchor)
        elif not stock and self.kwrow.winfo_manager():
            self.kwrow.pack_forget()
        if self.parts:
            self._bg_row()
            self.refresh_frames()

    def build_item(self):
        self._save_text()
        hook = self.parts[0]["text"].strip()
        lines = [p for p in self.parts if p["kind"] == "line" and p["text"].strip()]
        end = self.parts[-1]
        segs = [self.parts[0]] + lines + ([end] if end["text"].strip() else [])
        v = {k: var.get() for k, var in self.v.items()}
        v["bg_files"] = []
        st = to_style(v)
        st["backgrounds"] = [p["bg"] for p in segs]
        st["bg_starts"] = [round(p["start"], 2) for p in segs]
        st["zooms"] = [p["zoom"] if p["zoom"] != "auto" else "" for p in segs]
        if not any(st["backgrounds"]):
            st.pop("backgrounds")
            st.pop("bg_starts")
        if not any(st["zooms"]):
            st.pop("zooms")
        per = {"fits": [p["fit"] or "" for p in segs],
               "pauses": [p["pause"] for p in segs], "rates": [p["rate"] for p in segs],
               "voices": [p["voice"] for p in segs], "pitches": [p["pitch"] for p in segs],
               "say": [p["say"][1] if p["say"][0] == p["text"].strip() else "" for p in segs],
               "zoom_amts": [p["zamt"] if p["zamt"] is not None else "" for p in segs],
               "cap_ys": [p["cpos"] or 0 for p in segs], "cap_hide": [not p["cap"] for p in segs]}
        for key, lst in per.items():
            if any(x not in (0, 0.0, "", None, False) for x in lst):
                st[key] = lst
        st["caption_outline"] = int(self.x["outline"].get())
        st["caption_box"] = bool(self.x["box"].get())
        st["show_hook_text"] = bool(self.x["hook"].get())
        st["show_watermark"] = bool(self.x["mark"].get())
        st["clip_fit"] = self.fit.get()
        if self.raw():
            st.update(mode="raw", recording=self.rec["recording"], layout=self.layout.get())
            if self.layout.get() == "split":
                st.update(facecam=self.rec["facecam"], facecam_offset=self.rec["offset"])
            if not self.tidy.get():
                st["raw_tidy"] = False
            rts = [{"take": p["take"], "in": p["tin"], "out": p["tout"]} for p in segs]
            if any(r["take"] is not None or r["in"] or r["out"] for r in rts):
                st["raw_takes"] = rts
        return {"hook": hook, "lines": [p["text"].strip() for p in lines], "cta": end["text"].strip(),
                "caption": self.caption.get().strip(),
                "keywords": [x.strip() for x in self.keywords.get().split(",") if x.strip()], "style": st}

    def make(self):
        item = self.build_item()
        if not item["hook"] or not item["lines"]:
            messagebox.showinfo("ClipCrop", "Write a hook and at least one line first.")
            return
        if self.raw():
            if self._still_reading():
                return
            if not self.rec["recording"]:
                messagebox.showinfo("ClipCrop", "Choose your recording first (Look panel, Your recording).")
                return
            if self.layout.get() == "split" and not self.rec["facecam"]:
                messagebox.showinfo("ClipCrop", "The Split layout needs a face cam file. Pick one, or choose "
                                               "Screen + face.")
                return
            lost = sum(1 for i, p in enumerate(self.parts) if p["text"].strip() and self.takes and not self.takes[i])
            if lost and not messagebox.askyesno("ClipCrop", (f"{lost} lines weren't found and will be left out."
                                                           if lost > 1 else "1 line wasn't found and will be left out.") + " Make the reel anyway?"):
                return
        if self._copy:
            self.sid, self._copy = library.new_id(item), False
        self.sid = library.save_one(item, self.sid)
        library.set_state(self.sid, status="new", error="")
        self.made_box.pack_forget()
        self._meta()
        self.app.run_make([self.sid], on_done=self._done)

    def _done(self):
        st = library.load_state().get(self.sid, {})
        if st.get("status") != "made":
            if st.get("error"):
                messagebox.showerror("ClipCrop", "The reel failed:\n\n" + st["error"][:400])
            return
        for w in self.made_box.winfo_children():
            w.destroy()
        tk.Label(self.made_box, text=f"Made · {st.get('duration', '?')} s", bg=C["deep"], fg=C["green"],
                 font=F(9), anchor="e").pack(fill="x")
        br = tk.Frame(self.made_box, bg=C["deep"])
        br.pack(anchor="e", pady=(6, 0))
        Btn(br, "", lambda: self.app.show_file(self.sid), small=True, icon="folder").pack(side="right")
        Btn(br, "Play", lambda: self.app.open_video(self.sid), small=True, icon="play").pack(side="right",
                                                                                             padx=(0, 4))
        self.made_box.pack(fill="x", pady=(16, 0))
        self.app.refresh_recent()

    def open_saved(self):
        scripts = library.load_scripts()
        if not scripts:
            messagebox.showinfo("ClipCrop", "No saved scripts yet.")
            return
        win = tk.Toplevel(self)
        win.title("Open a saved script")
        win.configure(bg=C["bg"])
        win.geometry("640x440")
        win.transient(self.winfo_toplevel())
        label(win, "Double-click a script to open it", size=11, weight="bold").pack(anchor="w", padx=16,
                                                                                     pady=(14, 8))
        lb = tk.Listbox(win, bg=C["card"], fg=C["fg"], selectbackground=C["on"], selectforeground=C["fg"], bd=0,
                        highlightthickness=1, highlightbackground=C["line"], font=F(10), activestyle="none")
        lb.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        st = library.load_state()
        for s in scripts:
            lb.insert("end", f"  {library.get_status(st, s['id']).capitalize():9}  {s['hook']}")

        def pick(e=None):
            if lb.curselection():
                self.open_script(scripts[lb.curselection()[0]]["id"])
                win.destroy()
        lb.bind("<Double-1>", pick)
        lb.bind("<Return>", pick)

    def open_script(self, sid):
        s = next((x for x in library.load_scripts() if x["id"] == sid), None)
        if not s:
            return
        self.fill(s)
        self.sid = sid
        self.made_box.pack_forget()
        self._meta()
        if library.get_status(library.load_state(), sid) == "made":
            self._done()

    def import_script(self):
        """Fill the whole storyboard at once: plain text (one line per frame) or JSON."""
        win = tk.Toplevel(self)
        win.title("Import a script")
        win.configure(bg=C["bg"])
        win.geometry("660x560")
        win.transient(self.winfo_toplevel())
        mode = tk.StringVar(value="text")
        top = tk.Frame(win, bg=C["bg"])
        top.pack(fill="x", padx=16, pady=(14, 8))
        label(top, "Import a script", size=12, weight="bold").pack(side="left")
        Seg(top, [("text", "Plain text"), ("json", "JSON")], mode, lambda: swap(), small=True).pack(side="right")
        hint = label(win, "", muted=True, size=9)
        hint.pack(anchor="w", padx=16, pady=(0, 8))
        box = tk.Frame(win, bg=C["bg"])
        box.pack(fill="both", expand=True, padx=16)
        t_text, t_json = text_box(box, 16), text_box(box, 16, mono=True)
        ph_text, ph_json = Placeholder(t_text, PLAIN_HINT), Placeholder(t_json, TEMPLATE_ONE_TEXT)
        opts = tk.Frame(win, bg=C["bg"])
        opts.pack(fill="x", padx=16, pady=(8, 0))
        last_cta = tk.BooleanVar(value=True)
        Toggle(opts, last_cta).pack(side="left")
        label(opts, "  The last line is the call to action (Ending)", size=10).pack(side="left")
        b = tk.Frame(win, bg=C["bg"])
        b.pack(fill="x", padx=16, pady=12)
        copy_btn = Btn(b, "Copy template", lambda: self.app.copy(
            TEMPLATE_ONE_TEXT if mode.get() == "json" else PLAIN_HINT, "Template copied"), icon="copy")
        copy_btn.pack(side="left")

        def swap():
            js = mode.get() == "json"
            (t_text if js else t_json).pack_forget()
            (t_json if js else t_text).pack(fill="both", expand=True)
            hint.configure(text="Paste one reel as JSON from ChatGPT or Claude. The grey text shows the format" if js
                           else "One line per frame: the first line is the hook, then one line per spoken line")
            if js:
                opts.pack_forget()
            else:
                opts.pack(fill="x", padx=16, pady=(8, 0), before=b)

        def use():
            if mode.get() == "text":
                rows = [r.strip() for r in ph_text.get().splitlines() if r.strip()]
                if len(rows) < 2:
                    messagebox.showinfo("ClipCrop", "Write at least two lines: a hook and one spoken line.", parent=win)
                    return
                cta = rows[-1] if last_cta.get() and len(rows) > 2 else ""
                body = rows[1:-1] if cta else rows[1:]
                item = {"hook": rows[0], "lines": body, "cta": cta}
            else:
                raw = ph_json.get()
                if not raw:
                    messagebox.showinfo("ClipCrop", "Paste your JSON first. Copy template shows the format.", parent=win)
                    return
                try:
                    items, errs = library.parse_pasted(raw)
                except Exception as e:
                    messagebox.showerror("ClipCrop", f"That isn't valid JSON:\n{e}", parent=win)
                    return
                if not items:
                    messagebox.showerror("ClipCrop", "No reel found in the JSON. " + "; ".join(errs), parent=win)
                    return
                item = items[0]
                if len(items) > 1:
                    self.app.toast(f"Loaded the first of {len(items)} reels. Batch makes all of them")
            # keep the current look (voice, music, captions...). Per-part settings belonged to the old parts,
            # so they are dropped unless the JSON brings its own.
            per_part = ("backgrounds", "bg_starts", "zooms", "pauses", "rates", "zoom_amts", "cap_ys", "cap_hide", "voices", "pitches", "say",
                        "recording", "facecam", "facecam_offset", "raw_takes", "raw_tidy")  # another script's recording
            cur = {k: v for k, v in self.build_item()["style"].items() if k not in per_part}
            item = dict(item, style=dict(cur, **(item.get("style") or {})),
                        caption=item.get("caption") or self.caption.get())
            self.sid = None
            self.fill(item)
            self.made_box.pack_forget()
            win.destroy()
        Btn(b, "Import", use, kind="primary", icon="next").pack(side="right")
        swap()
        self._import = {"win": win, "mode": mode, "text": ph_text, "json": ph_json, "last_cta": last_cta,
                        "use": use}  # lets the background test drive the dialog

    # ================= saved styles =================
    def save_preset(self):
        name = simpledialog.askstring("Save style", "Name for this style (e.g. My brand):", parent=self,
                                      initialvalue=self.preset.get())
        if not name or not name.strip():
            return
        presets.save(name.strip(), self.build_item()["style"])
        self.refresh_presets()
        self.preset.set(name.strip())
        self.app.toast(f"Style saved: {name.strip()}")

    def apply_preset(self):
        st = presets.load().get(self.preset.get())
        if st:
            self._load_look(st)
            self.changed()
            self.app.toast(f"Style applied: {self.preset.get()}")

    def delete_preset(self):
        name = self.preset.get()
        if name and messagebox.askyesno("ClipCrop", f"Delete the saved style \"{name}\"?"):
            presets.delete(name)
            self.preset.set("")
            self.refresh_presets()

    def refresh_presets(self):
        self.preset_cb.configure(values=presets.names())
        if "batch" in getattr(self.app, "pages", {}):
            self.app.pages["batch"].refresh_presets()

    # ================= quick preview =================
    def _still_reading(self):
        if self.raw() and self._reading:  # a render now would read the recording a second time, at the same time
            messagebox.showinfo("ClipCrop", "Still reading your recording. Wait for the frames to show their takes.")
            return True
        return False

    def preview_part(self):
        if self._still_reading():
            return
        self._save_text()
        p = self.parts[self.sel]
        if not p["text"].strip():
            messagebox.showinfo("ClipCrop", "Write some words for this part first.")
            return
        item = self.build_item()
        if not item["hook"]:
            item["hook"] = p["text"]
        kept = [self.parts[0]] + [q for q in self.parts if q["kind"] == "line" and q["text"].strip()] + \
            ([self.parts[-1]] if self.parts[-1]["text"].strip() else [])
        idx = next((n for n, q in enumerate(kept) if q is p), 0)
        script = dict(item, id="preview")
        name = self.part_name(self.sel)

        def work():
            out = render.make_preview(script, idx, self.app.cfg, self.app.sec, self.app.log)
            self.app.call(lambda: self.app.open_path(out))
        self.app.run_job(f"Previewing {name}", work)

    # ================= duplicate =================
    def duplicate(self):
        self._save_text()
        self._copy = True
        self.sid = None
        self.made_box.pack_forget()
        self._meta()
        self.subtitle.configure(text="Copy, not saved yet")
        self.app.toast("Copy made. Change anything, then Make reel saves it as a new reel")

    # ================= autosave =================
    def save_draft(self):
        try:
            data = {"sid": self.sid, "copy": self._copy, "item": self.build_item()}
            text = json.dumps(data, ensure_ascii=False)
            if text != self._last_draft:
                tmp = DRAFT + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(text)
                os.replace(tmp, DRAFT)
                self._last_draft = text
        except Exception:
            pass  # autosave must never interrupt work

    def _autosave(self):
        self.save_draft()
        self.after(3000, self._autosave)

    def _restore_draft(self):
        try:
            with open(DRAFT, encoding="utf-8") as f:
                data = json.load(f)
            item = data.get("item") or {}
            if (item.get("hook") or "").strip() or any((x or "").strip() for x in item.get("lines", [])):
                self.fill(item)
                self.sid, self._copy = data.get("sid"), bool(data.get("copy"))
                self._meta()
                self.after(1200, lambda: self.app.toast("Your last reel was restored"))
        except (OSError, ValueError):
            pass
