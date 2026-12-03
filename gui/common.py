"""Pieces shared by the Create and Batch pages: music picker, background files strip, style <-> form values."""
import os
import tkinter as tk
from tkinter import filedialog

from core import paths, style
from .widgets import C, F, Btn, label, voice_from_label, voice_label

AUDIO_TYPES = [("Audio", "*.mp3 *.wav *.m4a *.ogg *.aac *.flac"), ("All files", "*.*")]
MEDIA_TYPES = [("Videos and images", "*.mp4 *.mov *.mkv *.webm *.avi *.jpg *.jpeg *.png *.webp"), ("All files", "*.*")]
BG_MODES = [("files", "My files"), ("pexels", "Stock"), ("mixed", "Mixed"), ("color", "Colour")]
SIZES = ["60", "70", "80", "90", "100", "110", "120"]


def rel(p):
    """Store paths inside the bot folder as relative (portable), others as absolute."""
    try:
        r = os.path.relpath(p, paths.BASE)
        return p if r.startswith("..") else r.replace("\\", "/")
    except ValueError:
        return p


def absp(p):
    return p if not p or os.path.isabs(p) else os.path.join(paths.BASE, p)


def rate_to_int(r):
    try:
        return int(str(r).replace("%", "").replace("+", ""))
    except ValueError:
        return 0


def values_from(cfg):
    """Form values from a (merged) config dict."""
    return {
        "voice": voice_label(cfg.get("tts_engine", "edge"),
                             (cfg.get("voice") if str(cfg.get("voice", "")).endswith(".onnx") else
                              cfg.get("piper_model")) if cfg.get("tts_engine") == "piper" else
                             cfg.get("voice", "en-US-GuyNeural")),
        "rate": rate_to_int(cfg.get("voice_rate", "+0%")),
        "music": cfg.get("music", "") or "",
        "music_volume": round(float(cfg.get("music_volume", 0.12)) * 100),
        "font": cfg.get("font", "Arial Black"),
        "size": str(cfg.get("caption_size", 90)),
        "color": str(cfg.get("caption_color", "FFFFFF")),
        "highlight": str(cfg.get("highlight_color", "FFE600")),
        "position": style.position_name(cfg.get("caption_y", 1250)),
        "words": int(cfg.get("caption_words_per_chunk", 3)),
        "upper": bool(cfg.get("caption_uppercase", True)),
        "bg_mode": cfg.get("visual_source", "mixed"),
        "bg_files": list(cfg.get("backgrounds") or []),
    }


# form value name -> style keys it controls
GROUPS = {
    "voice": ["tts_engine", "voice"], "rate": ["voice_rate"], "music": ["music"], "music_volume": ["music_volume"],
    "font": ["font"], "size": ["caption_size"], "color": ["caption_color"], "highlight": ["highlight_color"],
    "position": ["caption_y"], "words": ["caption_words_per_chunk"], "upper": ["caption_uppercase"],
    "background": ["visual_source", "backgrounds"],  # per-part lists (bg_starts, zooms, pauses...) are
    # set on the New reel page and never touched by Batch
}


def to_style(v, only=None):
    """Form values -> style dict. `only`: list of GROUPS names to include."""
    eng, voice = voice_from_label(v["voice"])
    out = {
        "tts_engine": eng, "voice": voice or None,
        "voice_rate": f"{int(v['rate']):+d}%",
        "music": v["music"], "music_volume": round(float(v["music_volume"]) / 100, 3),
        "font": v["font"], "caption_size": int(float(v["size"] or 90)),
        "caption_color": str(v["color"]).strip("#").upper(), "highlight_color": str(v["highlight"]).strip("#").upper(),
        "caption_y": style.POSITIONS.get(v["position"], 1250), "caption_words_per_chunk": int(v["words"]),
        "caption_uppercase": bool(v["upper"]),
        "visual_source": v["bg_mode"], "backgrounds": list(v["bg_files"]),
    }
    if only is not None:
        keys = {k for g in only for k in GROUPS[g]}
        out = {k: val for k, val in out.items() if k in keys}
    return {k: val for k, val in out.items() if val is not None}


def music_text(m):
    if m == "none":
        return "No music"
    if not m:
        return "Random from music folder"
    return os.path.basename(m)


class MusicField(tk.Frame):
    def __init__(self, parent, var, command=None):
        super().__init__(parent, bg=C["field"], highlightthickness=1, highlightbackground=C["line"])
        self.var, self.command = var, command
        b = Btn(self, "Change", self._menu, small=True, icon="down")
        b.pack(side="right", padx=4)
        self.lbl = label(self, "", bg=C["field"], width=1)
        self.lbl.pack(side="left", fill="x", expand=True, padx=10, pady=6)
        self.menu = tk.Menu(self, tearoff=0, bg=C["card2"], fg=C["fg"], activebackground=C["acc"], bd=0)
        self.menu.add_command(label="Choose a music file…", command=self._choose)
        self.menu.add_command(label="Random track from music folder", command=lambda: self._set(""))
        self.menu.add_command(label="No music", command=lambda: self._set("none"))
        self.btn = b
        var.trace_add("write", lambda *a: self.lbl.configure(text=music_text(var.get())))
        self.lbl.configure(text=music_text(var.get()))

    def _menu(self):
        self.menu.tk_popup(self.btn.winfo_rootx(), self.btn.winfo_rooty() + self.btn.winfo_height())

    def _choose(self):
        p = filedialog.askopenfilename(initialdir=paths.MUSIC, filetypes=AUDIO_TYPES)
        if p:
            self._set(rel(p))

    def _set(self, v):
        self.var.set(v)
        if self.command:
            self.command()


class BgFiles(tk.Frame):
    """Strip of chosen background files with thumbnails, an add tile and a clear link."""
    TW, TH = 46, 82

    def __init__(self, parent, app, command=None):
        super().__init__(parent, bg=parent["bg"])
        self.app, self.command, self.files, self.imgs = app, command, [], {}
        self.strip = tk.Frame(self, bg=parent["bg"])
        self.strip.pack(side="left")
        self.info = label(self, "", muted=True, size=9)
        self.info.pack(side="left", padx=10)
        self.render()

    def set(self, files):
        self.files = list(files or [])
        self.render()

    def add(self):
        ps = filedialog.askopenfilenames(initialdir=paths.MY_CLIPS, filetypes=MEDIA_TYPES)
        if ps:
            self.files += [rel(p) for p in ps]
            self.render()
            self.command and self.command()

    def clear(self):
        self.files = []
        self.render()
        self.command and self.command()

    def render(self):
        for w in self.strip.winfo_children():
            w.destroy()
        for i, f in enumerate(self.files[:6]):
            cv = tk.Canvas(self.strip, width=self.TW, height=self.TH, bg=C["card2"], highlightthickness=0)
            cv.pack(side="left", padx=(0, 6))
            cv.create_text(self.TW / 2, self.TH / 2, text="…", fill=C["muted"])
            self.app.thumb(absp(f), self.TW, self.TH, lambda img, cv=cv: img and cv.winfo_exists() and
                           cv.create_image(0, 0, image=img, anchor="nw"))
        add = tk.Canvas(self.strip, width=self.TW - 2, height=self.TH - 2, bg=C["field"], cursor="hand2",
                        highlightthickness=1, highlightbackground="#4a5060")
        add.create_text(self.TW / 2, self.TH / 2, text="+", fill=C["muted"], font=F(14))
        add.pack(side="left")
        add.bind("<Button-1>", lambda e: self.add())
        n = len(self.files)
        more = f" (+{n - 6} more)" if n > 6 else ""
        self.info.configure(text=(f"{n} file(s){more} · used in order,\none per spoken line\n" if n else
                                  "Add videos or images.\nNone chosen = your clips folder\n"))
        self.info.bind("<Button-1>", lambda e: self.files and self.clear())
        self.info.configure(cursor="hand2" if n else "")
        if n:
            self.info.configure(text=self.info.cget("text") + "Click here to clear")
