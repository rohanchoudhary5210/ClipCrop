"""Custom widgets: theme (colours, fonts, line icons), buttons, cards, toggles, sliders, smooth scrolling,
phone preview. Look: quiet graphite surfaces, one red "record light" accent, an off-white main button."""
import json
import os
import tkinter as tk
from tkinter import colorchooser, font as tkfont, ttk

C = dict(
    deep="#0a0a0b", side="#0e0e0f", bg="#131314", card="#18181a", card2="#222224", field="#222224",
    line="#2a2a2c", hover="#2c2c2f", on="#343437",
    fg="#ededed", fg2="#a1a1a6", muted="#85858b", faint="#5f5f64",
    prim="#ededed", prim_fg="#141415", prim_h="#ffffff",
    acc="#ff5a5f", acc_h="#ff7276", acc_dim="#2c1b1c", sel="#29292c",
    green="#4cc38a", blue="#7aa7e8", red="#e5484d", amber="#e8b04b")
STATUS = {"new": ("New", C["fg2"]), "made": ("Made", C["green"]), "uploaded": ("Uploaded", C["blue"]),
          "failed": ("Failed", C["red"])}

# fonts - set by init_fonts() once Tk is running (Windows 11 families, Windows 10 fallbacks)
UI, UI_SEMI, DISPLAY, MONO, ICONF = "Segoe UI", "Segoe UI Semibold", "Segoe UI", "Consolas", "Segoe MDL2 Assets"


def flat_fields(root):
    """Give text boxes, drop-downs, spin boxes and lists a flat, colour-only field.
    The theme draws these fields by tiling small images across their width, which made every repaint of a
    wide field slow (about 150 ms each when the window is maximised or a page is shown). A colour fill with a
    hairline border looks the same in this design and draws instantly. The theme's own chevrons are kept."""
    st = ttk.Style(root)
    try:
        root.tk.call("ttk::style", "element", "create", "Plain.bg", "from", "default", "background")
        root.tk.call("ttk::style", "element", "create", "Plain.border", "from", "clam", "border")
        root.tk.call("ttk::style", "element", "create", "Plain.field", "from", "clam", "field")
    except tk.TclError:
        return  # already made, or the elements are missing: keep the theme's own fields

    def box(*kids):
        return [("Plain.bg", {"sticky": "nswe", "children": [
            ("Plain.border", {"sticky": "nswe", "border": "1", "children": list(kids)})]})]

    text = lambda w: (f"{w}.padding", {"sticky": "nswe", "children": [(f"{w}.textarea", {"sticky": "nswe"})]})
    st.layout("TEntry", box(text("Entry")))
    st.layout("TCombobox", box(("Combobox.arrow", {"side": "right", "sticky": "ns"}), text("Combobox")))
    st.layout("TSpinbox", box(("Spinbox.downarrow", {"side": "right", "sticky": "ns"}),
                              ("Spinbox.uparrow", {"side": "right", "sticky": "ns"}), text("Spinbox")))
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        # the field colour comes from Plain.bg; an empty fieldbackground keeps the arrows visible
        st.configure(name, background=C["field"], fieldbackground="", bordercolor=C["line"],
                     lightcolor=C["line"], darkcolor=C["line"], relief="solid", borderwidth=1,
                     foreground=C["fg"], insertcolor=C["fg"], padding=(8, 5))
        st.map(name, background=[("disabled", C["card"])], foreground=[("disabled", C["faint"])],
               bordercolor=[("focus", C["muted"]), ("hover", C["on"])],
               lightcolor=[("focus", C["muted"]), ("hover", C["on"])],
               darkcolor=[("focus", C["muted"]), ("hover", C["on"])],
               fieldbackground=[("readonly", "")])
    st.layout("Treeview", [("Plain.field", {"sticky": "nswe", "border": "1", "children": [
        ("Treeview.padding", {"sticky": "nswe", "children": [("Treeview.treearea", {"sticky": "nswe"})]})]})])
    st.configure("Treeview", fieldbackground=C["card"], bordercolor=C["line"], lightcolor=C["card"],
                 darkcolor=C["card"])


def init_fonts(root):
    global UI, UI_SEMI, DISPLAY, MONO, ICONF
    fams = set(tkfont.families(root))

    def pick(*names):
        return next((n for n in names if n in fams), names[-1])
    UI = pick("Segoe UI Variable Text", "Segoe UI")
    UI_SEMI = pick("Segoe UI Variable Text Semibold", "Segoe UI Semibold", "Segoe UI")
    DISPLAY = pick("Segoe UI Variable Display", "Segoe UI")
    MONO = pick("Cascadia Mono", "Consolas")
    ICONF = pick("Segoe Fluent Icons", "Segoe MDL2 Assets")


def F(size=10, weight="normal"):
    """weight 'bold' means semibold (600) - the interface never uses heavy bold."""
    return (UI_SEMI, size) if weight == "bold" else (UI, size)


def FM(size=9):
    return (MONO, size)


# Segoe Fluent / MDL2 line icons (same code points in both fonts)
ICONS = {"video": "", "list": "", "edit": "", "download": "", "settings": "",
         "help": "", "play": "", "stop": "", "add": "", "folder": "",
         "open": "", "copy": "", "delete": "", "refresh": "", "upload": "",
         "paste": "", "check": "", "color": "", "font": "", "mic": "",
         "music": "", "picture": "", "globe": "", "down": "", "up": "",
         "back": "", "next": "", "clear": "", "movie": "\ue8b2", "save": "", "file": "",
         "code": "", "volume": "", "link": "", "warn": "", "laptop": "",
         "cut": "\ue8c6", "info": "", "search": "", "close": "", "more": "", "reset": ""}


def icon_label(parent, name, size=12, fg=None, bg=None, **kw):
    return tk.Label(parent, text=ICONS.get(name, name), font=(ICONF, size), fg=fg or C["muted"],
                    bg=bg or parent["bg"], **kw)


# ---------- voices ----------
EDGE_VOICES = [
    ("en-US-GuyNeural", "Guy · English (US) · male"),
    ("en-US-AndrewNeural", "Andrew · English (US) · male"),
    ("en-US-ChristopherNeural", "Christopher · English (US) · male"),
    ("en-US-JennyNeural", "Jenny · English (US) · female"),
    ("en-US-AriaNeural", "Aria · English (US) · female"),
    ("en-GB-RyanNeural", "Ryan · English (UK) · male"),
    ("en-GB-SoniaNeural", "Sonia · English (UK) · female"),
    ("en-IN-PrabhatNeural", "Prabhat · English (India) · male"),
    ("en-IN-NeerjaNeural", "Neerja · English (India) · female"),
    ("hi-IN-MadhurNeural", "Madhur · Hindi · male"),
    ("hi-IN-SwaraNeural", "Swara · Hindi · female"),
    ("en-US-BrianMultilingualNeural", "Brian · Hindi + English · male"),
    ("en-US-AndrewMultilingualNeural", "Andrew · Hindi + English · male"),
    ("en-US-AvaMultilingualNeural", "Ava · Hindi + English · female"),
    ("en-US-EmmaMultilingualNeural", "Emma · Hindi + English · female"),
]


def voice_choices():
    """Online Edge voices + every installed offline Piper voice + the Windows voice."""
    from core import downloads
    out = [(("edge", v), lbl + " · online") for v, lbl in EDGE_VOICES]
    for name, disp, desc in downloads.installed_voices():
        out.append((("piper", f"tools/piper/{name}.onnx"), f"{disp} · {desc} · offline"))
    out.append((("sapi", ""), "Windows voice · offline, robotic"))
    return out


VOICE_CHOICES = voice_choices()


def voice_label(engine, voice):
    choices = voice_choices()
    for (e, v), lbl in choices:
        if e == engine and (e == "sapi" or os.path.basename(str(v)) == os.path.basename(str(voice))):
            return lbl
    if engine == "piper":  # model not given/found: first offline voice
        for (e, v), lbl in choices:
            if e == "piper":
                return lbl
        return "Offline voice (not downloaded)"
    return f"{voice} · online" if engine == "edge" else f"{engine}"


def voice_from_label(label):
    for (e, v), lbl in voice_choices():
        if lbl == label:
            return e, v
    if "offline" in label and "Windows" not in label:
        return "piper", ""
    if label.endswith(" · online"):
        return "edge", label[:-len(" · online")].strip()
    return "edge", "en-US-GuyNeural"


# ---------- JSON templates (shown as placeholder text, copyable) ----------
TEMPLATE_ONE = {
    "hook": "Three Godot tricks that save hours",
    "lines": ["One. Use scene inheritance for every enemy type.",
              "Two. Signals beat get_node calls for clean code.",
              "Three. Autoloads keep your game state in one place."],
    "cta": "Follow for daily game dev tips",
    "keywords": ["coding", "computer screen", "video game"],
    "caption": "Save this for your next project #godot #gamedev",
}
TEMPLATE_MANY = [TEMPLATE_ONE, {
    "hook": "Your phone can run AI offline",
    "lines": ["Small AI models now fit in four gigabytes.", "They answer without any internet."],
    "cta": "Follow for more tech tips",
    "keywords": ["smartphone", "technology"],
    "caption": "Offline AI is here #tech #ai",
    "style": {"font": "Arial Black", "highlight_color": "3ECF8E", "music": "music/epic.mp3"},
}]
TEMPLATE_ONE_TEXT = json.dumps(TEMPLATE_ONE, indent=2, ensure_ascii=False)
TEMPLATE_MANY_TEXT = json.dumps(TEMPLATE_MANY, indent=2, ensure_ascii=False)


# ---------- basic pieces ----------
class Btn(tk.Frame):
    """Button with an optional line icon. kind: primary (off-white), ghost (raised), quiet (no fill),
    danger, record (red accent)."""
    KINDS = {"primary": (C["prim"], C["prim_fg"], C["prim_h"], None),
             "ghost": (C["card2"], C["fg"], C["hover"], C["line"]),
             "quiet": (None, C["fg2"], C["hover"], None),
             "flat": (None, C["fg2"], C["hover"], None),
             "danger": (C["card2"], C["red"], C["hover"], C["line"]),
             "record": (C["acc"], "#ffffff", C["acc_h"], None)}

    def __init__(self, parent, text="", command=None, kind="ghost", small=False, big=False, icon=None, **kw):
        bg, fg, self.hover, border = self.KINDS.get(kind, self.KINDS["ghost"])
        bg = bg or parent["bg"]
        self.base, self.fg, self.kind = bg, fg, kind
        super().__init__(parent, bg=bg, cursor="hand2", highlightthickness=1 if border else 0,
                         highlightbackground=border or bg, highlightcolor=border or bg)
        size = 9 if small else (11 if big else 10)
        padx, pady = (8, 3) if small else ((18, 10) if big else (12, 6))
        self._pad = (padx, pady)
        self.ic = None
        if icon:
            self.ic = tk.Label(self, text=ICONS.get(icon, icon), font=(ICONF, size), bg=bg,
                               fg=fg if kind in ("primary", "record") else C["fg2"])
            self.ic.pack(side="left", padx=(padx, 0 if text else padx), pady=pady)
        self.tx = tk.Label(self, text=text, font=F(size, "bold" if kind in ("primary", "record") else "normal"),
                           bg=bg, fg=fg)
        if text or not icon:
            self.tx.pack(side="left", padx=(8 if icon else padx, padx), pady=pady)
        self.command, self.enabled = command, True
        for w in (self, self.tx) + ((self.ic,) if self.ic else ()):
            w.bind("<Enter>", lambda e: self.enabled and self._bg(self.hover))
            w.bind("<Leave>", lambda e: self._bg(self.base))
            w.bind("<Button-1>", lambda e: self.enabled and self.command and self.command())

    def _bg(self, col):
        tk.Frame.configure(self, bg=col)
        for w in (self.tx, self.ic):
            if w:
                w.configure(bg=col)

    def configure(self, cnf=None, **kw):
        kw.update(cnf or {})
        if "text" in kw and hasattr(self, "tx"):
            self.tx.configure(text=kw.pop("text"))
            if not self.tx.winfo_manager():
                self.tx.pack(side="left", padx=(8, self._pad[0]), pady=self._pad[1])
        if "fg" in kw and hasattr(self, "tx"):
            self.tx.configure(fg=kw.pop("fg"))
        if "bg" in kw and hasattr(self, "tx"):
            self.base = kw.pop("bg")
            self._bg(self.base)
        if "font" in kw and hasattr(self, "tx"):
            self.tx.configure(font=kw.pop("font"))
        if kw:
            return tk.Frame.configure(self, **kw)

    config = configure

    def cget(self, key):
        return self.tx.cget(key) if key in ("text", "fg", "font") else tk.Frame.cget(self, key)

    def enable(self, on=True):
        self.enabled = on
        self.tx.configure(fg=self.fg if on else C["faint"])
        if self.ic:
            self.ic.configure(fg=(self.fg if self.kind in ("primary", "record") else C["fg2"]) if on else C["faint"])
        tk.Frame.configure(self, cursor="hand2" if on else "arrow")


def label(parent, text="", muted=False, size=10, weight="normal", bg=None, **kw):
    kw.setdefault("anchor", "w")
    kw.setdefault("justify", "left")
    return tk.Label(parent, text=text, bg=bg or parent["bg"], fg=C["muted"] if muted else C["fg"],
                    font=F(size, weight), **kw)


class Card(tk.Frame):
    def __init__(self, parent, title=None, num=None, pad=16, bg=None):
        bg = bg or C["card"]
        super().__init__(parent, bg=bg, highlightthickness=1, highlightbackground=C["line"])
        self.right = None
        if title:
            h = tk.Frame(self, bg=bg)
            h.pack(fill="x", padx=pad, pady=(14, 10))
            label(h, title, size=11, weight="bold").pack(side="left")
            self.right = tk.Label(h, text="", bg=bg, fg=C["muted"], font=FM(9))
            self.right.pack(side="right")
        self.body = tk.Frame(self, bg=bg)
        self.body.pack(fill="both", expand=True, padx=pad, pady=(0 if title else pad, pad))


class Seg(tk.Frame):
    """Segmented choice. options: list of values or (value, text). The chosen one is a lighter step,
    not a colour."""

    def __init__(self, parent, options, var, command=None, small=False):
        super().__init__(parent, bg=C["field"], highlightthickness=1, highlightbackground=C["line"])
        self.var, self.command, self.items, self.fs = var, command, [], 9 if small else 10
        for o in options:
            val, txt = o if isinstance(o, tuple) else (o, str(o))
            lb = tk.Label(self, text=txt, bg=C["field"], fg=C["fg2"], font=F(self.fs),
                          padx=8 if small else 12, pady=3 if small else 5, cursor="hand2")
            lb.pack(side="left", fill="x", expand=True, padx=2, pady=2)
            lb.bind("<Button-1>", lambda e, v=val: self._pick(v))
            self.items.append((val, lb))
        var.trace_add("write", lambda *a: self._paint())
        self._paint()

    def _pick(self, v):
        self.var.set(v)
        if self.command:
            self.command()

    def _paint(self):
        cur = str(self.var.get())
        for val, lb in self.items:
            on = str(val) == cur
            lb.configure(bg=C["on"] if on else C["field"], fg=C["fg"] if on else C["fg2"])


class Toggle(tk.Canvas):
    def __init__(self, parent, var, command=None):
        super().__init__(parent, width=34, height=20, bg=parent["bg"], highlightthickness=0, cursor="hand2")
        self.var, self.command = var, command
        self.bind("<Button-1>", self._click)
        var.trace_add("write", lambda *a: self._draw())
        self._draw()

    def _click(self, e=None):
        self.var.set(not self.var.get())
        if self.command:
            self.command()

    def _draw(self):
        self.delete("all")
        on = bool(self.var.get())
        col = C["fg"] if on else "#3a3a3d"
        self.create_oval(1, 2, 17, 18, fill=col, outline="")
        self.create_oval(17, 2, 33, 18, fill=col, outline="")
        self.create_rectangle(9, 2, 25, 18, fill=col, outline="")
        x = 17 if on else 3
        self.create_oval(x, 4, x + 12, 16, fill=C["card"] if on else C["muted"], outline="")


class Slider(tk.Canvas):
    def __init__(self, parent, var, from_, to, command=None, fmt="{:.0f}", width=200):
        super().__init__(parent, height=22, width=width, bg=parent["bg"], highlightthickness=0, cursor="hand2")
        self.var, self.lo, self.hi, self.command = var, from_, to, command
        self._cw = None
        self.bind("<Configure>", self._cfg)
        self.bind("<Button-1>", self._set)
        self.bind("<B1-Motion>", self._set)
        self.bind("<ButtonRelease-1>", lambda e: self.command and self.command())
        var.trace_add("write", lambda *a: self._draw())

    def _cfg(self, e):
        if e.width != self._cw:  # redraw only when the width really changed
            self._cw = e.width
            self._draw()

    def _set(self, e):
        w = max(self.winfo_width() - 16, 1)
        f = min(max((e.x - 8) / w, 0), 1)
        self.var.set(round(self.lo + f * (self.hi - self.lo), 3))

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        try:
            v = float(self.var.get())
        except (tk.TclError, ValueError):
            v = self.lo
        f = (min(max(v, self.lo), self.hi) - self.lo) / ((self.hi - self.lo) or 1)
        x = 8 + f * (w - 16)
        self.create_line(8, 11, w - 8, 11, fill="#2c2c2f", width=4, capstyle="round")
        self.create_line(8, 11, x, 11, fill=C["fg2"], width=4, capstyle="round")
        self.create_oval(x - 7, 4, x + 7, 18, fill=C["fg"], outline="")


class ColorField(tk.Frame):
    def __init__(self, parent, var, command=None):
        super().__init__(parent, bg=parent["bg"])
        self.var, self.command = var, command
        self.sw = tk.Label(self, width=2, bg="#ffffff", cursor="hand2", relief="flat",
                           highlightthickness=1, highlightbackground=C["line"])
        self.sw.pack(side="left", padx=(0, 6), ipady=2)
        e = ttk.Entry(self, textvariable=var, width=7, font=FM(9))
        e.pack(side="left", fill="x", expand=True)
        Btn(self, "", self._pick, small=True, icon="color").pack(side="left", padx=(6, 0))
        self.sw.bind("<Button-1>", lambda ev: self._pick())
        var.trace_add("write", lambda *a: self._paint())
        self._paint()

    def _paint(self):
        h = str(self.var.get()).strip("#")
        if len(h) == 6:
            try:
                self.sw.configure(bg="#" + h)
            except tk.TclError:
                pass

    def _pick(self):
        c = colorchooser.askcolor(color="#" + str(self.var.get()).strip("#"))[1]
        if c:
            self.var.set(c.strip("#").upper())
            if self.command:
                self.command()


def text_box(parent, height, mono=False):
    t = tk.Text(parent, height=height, wrap="word", bd=0, relief="flat", padx=10, pady=8,
                bg=C["field"], fg=C["fg"], insertbackground=C["fg"], selectbackground="#3a3a3d",
                highlightthickness=1, highlightbackground=C["line"], highlightcolor=C["muted"],
                font=FM(9) if mono else F(10), undo=True, spacing1=1, spacing3=1)
    return t


class Placeholder:
    """Grey placeholder text in a tk.Text that disappears when you type."""

    def __init__(self, text_widget, placeholder):
        self.t, self.ph, self.on = text_widget, placeholder, False
        text_widget.tag_configure("ph", foreground="#5d6473")
        text_widget.bind("<FocusIn>", lambda e: self._clear(), add="+")
        text_widget.bind("<FocusOut>", lambda e: self.show(), add="+")
        self.show()

    def show(self):
        if not self.t.get("1.0", "end").strip():
            self.t.insert("1.0", self.ph, "ph")
            self.on = True

    def _clear(self):
        if self.on:
            self.t.delete("1.0", "end")
            self.on = False

    def get(self):
        return "" if self.on else self.t.get("1.0", "end").strip()

    def set(self, text):
        self._clear()
        self.t.delete("1.0", "end")
        if text:
            self.t.insert("1.0", text)
        else:
            self.show()


# ---------- smooth scrolling ----------
class ScrollFrame(tk.Frame):
    """Scrollable frame that glides to the target position instead of jumping (no jitter)."""

    def __init__(self, parent, bg=None):
        bg = bg or parent["bg"]
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, yscrollincrement=1)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        # Reserve the scrollbar's width from the start: when content grows and the scrollbar appears,
        # it takes this space instead of squeezing the page (which made everything jump left).
        self.gap = tk.Frame(self, bg=bg, width=self.vsb.winfo_reqwidth())
        self.gap.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.configure(yscrollcommand=self._sb)
        self.inner.bind("<Configure>", self._inner_cfg)
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self._sr, self._target, self._job, self._shown = None, None, None, False
        self.canvas._smooth = self.inner._smooth = self

    def _sb(self, lo, hi):
        # Show the scrollbar once content is taller than the view and keep it (hiding it again
        # changes the width, which can make the layout flip back and forth = jitter).
        if not self._shown and (float(lo) > 0 or float(hi) < 1):
            self._shown = True
            self.gap.pack_forget()
            self.vsb.pack(side="right", fill="y", before=self.canvas)
        self.vsb.set(lo, hi)

    def _inner_cfg(self, e):
        sr = (0, 0, e.width, e.height)
        if sr != self._sr:
            self._sr = sr
            self.canvas.configure(scrollregion=sr)

    def wheel(self, delta):
        h, view = self.inner.winfo_height(), self.canvas.winfo_height()
        top = max(h - view, 0)
        if top <= 0:
            return
        base = self._target if self._target is not None else self.canvas.canvasy(0)
        self._target = min(max(base - delta / 120 * 80, 0), top)
        if not self._job:
            self._step()

    def _step(self):
        h = max(self.inner.winfo_height(), 1)
        cur = self.canvas.canvasy(0)
        diff = self._target - cur
        if abs(diff) < 1.5:
            self.canvas.yview_moveto(self._target / h)
            self._target, self._job = None, None
            return
        move = diff * 0.28
        if abs(move) < 1:
            move = 1 if diff > 0 else -1
        self.canvas.yview_moveto((cur + move) / h)
        self._job = self.after(12, self._step)

    def to_top(self):
        self.canvas.yview_moveto(0)
        self._target = None


class HScroll(tk.Frame):
    """Horizontally scrollable strip (the storyboard). The mouse wheel scrolls it sideways, smoothly."""

    def __init__(self, parent, bg, height):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, height=height, xscrollincrement=1)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.pack(fill="x", expand=True)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=(0, 0, e.width, e.height)))
        self.canvas._smooth = self.inner._smooth = self
        self._target, self._job = None, None

    def wheel(self, delta):
        w, view = self.inner.winfo_width(), self.canvas.winfo_width()
        top = max(w - view, 0)
        if top <= 0:
            return
        base = self._target if self._target is not None else self.canvas.canvasx(0)
        self._target = min(max(base - delta / 120 * 120, 0), top)
        if not self._job:
            self._step()

    def _step(self):
        w = max(self.inner.winfo_width(), 1)
        cur = self.canvas.canvasx(0)
        diff = self._target - cur
        if abs(diff) < 1.5:
            self.canvas.xview_moveto(self._target / w)
            self._target, self._job = None, None
            return
        move = diff * 0.28 if abs(diff * 0.28) >= 1 else (1 if diff > 0 else -1)
        self.canvas.xview_moveto((cur + move) / w)
        self._job = self.after(12, self._step)


def install_wheel(root):
    """One global mouse-wheel handler: scroll the widget under the pointer, smoothly."""
    root.unbind_class("TCombobox", "<MouseWheel>")  # stop dropdowns changing value while scrolling

    def on_wheel(e):
        try:
            w = root.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):
            return  # pointer is over an open dropdown list (Tk-internal window): let it scroll itself
        while w is not None:
            if isinstance(w, (tk.Text, ttk.Treeview, tk.Listbox)):
                lo, hi = w.yview()
                if lo > 0 or hi < 1:
                    return  # it scrolls itself
            sf = getattr(w, "_smooth", None)
            if sf:
                sf.wheel(e.delta)
                return
            w = w.master

    root.bind_all("<MouseWheel>", on_wheel)


# ---------- phone preview ----------
class PhonePreview(tk.Canvas):
    """9:16 preview of the reel: background, hook box, highlighted caption, watermark."""

    def __init__(self, parent, w=180):
        self.W, self.H = w, int(w * 16 / 9)
        super().__init__(parent, width=self.W + 6, height=self.H + 6, bg=parent["bg"], highlightthickness=0)
        self.bg_img = None
        self.opts = {}

    def set_bg(self, img):
        if not self.winfo_exists():  # thumbnail arrived after this frame was rebuilt
            return
        self.bg_img = img
        self.draw(**self.opts)

    def draw(self, hook="", words="", font="Arial Black", size=90, color="FFFFFF", highlight="FFE600",
             y=1250, upper=True, show_hook=True, watermark="", play=False, outline=7, box=False, **_):
        self.opts = dict(hook=hook, words=words, font=font, size=size, color=color, highlight=highlight,
                         y=y, upper=upper, show_hook=show_hook, watermark=watermark, play=play,
                         outline=outline, box=box)
        self.delete("all")
        W, H, o = self.W, self.H, 3
        s = W / 1080
        self.create_rectangle(0, 0, W + 6, H + 6, fill="#2c303a", outline="")
        if self.bg_img:
            self.create_image(o, o, image=self.bg_img, anchor="nw")
        else:
            a, b, c = (46, 49, 54), (32, 34, 38), (18, 19, 21)  # neutral: "default background"
            n = 48
            for i in range(n):
                t = i / (n - 1)
                p, q, f = (a, b, t * 2) if t < .5 else (b, c, (t - .5) * 2)
                col = "#%02x%02x%02x" % tuple(int(p[k] + (q[k] - p[k]) * f) for k in range(3))
                self.create_rectangle(o, o + H * i / n, o + W, o + H * (i + 1) / n + 1, fill=col, outline="")

        def safe(c):
            c = str(c).strip("#")
            return "#" + c if len(c) == 6 else "#ffffff"

        if show_hook and hook:
            fh = tkfont.Font(family=font, size=-max(int(70 * s), 8), weight="bold")
            tid = self.create_text(o + W / 2, o + 238 * s, text=hook, fill="white", font=fh,
                                   width=W - 140 * s, justify="center", anchor="n")
            x1, y1, x2, y2 = self.bbox(tid)
            r = self.create_rectangle(x1 - 18 * s, y1 - 10 * s, x2 + 18 * s, y2 + 10 * s, fill="black", outline="")
            self.tag_raise(tid, r)
        if words:
            ws = (words.upper() if upper else words).split()
            px = max(int(int(size) * s * 1.0), 7)
            fnt = tkfont.Font(family=font, size=-px, weight="bold")
            gap = fnt.measure(" ")
            widths = [fnt.measure(w) for w in ws]
            total = sum(widths) + gap * (len(ws) - 1)
            while total > W - 16 and px > 7:
                px -= 1
                fnt = tkfont.Font(family=font, size=-px, weight="bold")
                gap = fnt.measure(" ")
                widths = [fnt.measure(w) for w in ws]
                total = sum(widths) + gap * (len(ws) - 1)
            x = o + (W - total) / 2
            cy = o + int(y) * s
            hi_i = min(1, len(ws) - 1)
            if box:  # words on a dark box
                pad = max(4, int(int(outline or 10) * s * 2))
                self.create_rectangle(x - pad, cy - px * 0.62 - pad / 2, x + total + pad, cy + px * 0.62 + pad / 2,
                                      fill="#000000", outline="", stipple="gray75")
            k = max(1, round(int(outline) * s * 3.5)) if outline and not box else 0  # outline thickness
            ring = [(-k, 0), (k, 0), (0, -k), (0, k), (-k, -k), (k, k), (-k, k), (k, -k)] if k else []
            for i, (w, wd) in enumerate(zip(ws, widths)):
                for dx, dy in ring:
                    self.create_text(x + dx, cy + dy, text=w, font=fnt, fill="black", anchor="w")
                self.create_text(x, cy, text=w, font=fnt, anchor="w",
                                 fill=safe(highlight) if i == hi_i else safe(color))
                x += wd + gap
        if watermark:
            fw = tkfont.Font(family=UI, size=-max(int(38 * s), 7), weight="bold")
            self.create_text(o + W / 2, o + H - 140 * s, text=watermark, fill="#d0d0d0", font=fw)
        if play:
            self.create_oval(o + W / 2 - 24, o + H / 2 - 24, o + W / 2 + 24, o + H / 2 + 24, fill="#000000",
                             outline="", stipple="gray50")
            self.create_polygon(o + W / 2 - 7, o + H / 2 - 11, o + W / 2 - 7, o + H / 2 + 11, o + W / 2 + 12,
                                o + H / 2, fill="white")


class Covers(ScrollFrame):
    """Videos as covers, as many in a row as fit."""
    W, H, GAP = 160, 284, 16

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app, self.tiles = app, []
        self.bind("<Configure>", lambda e: self._arrange())

    def fill(self, items, empty):
        """items: (video, title, the small line below it, what a click does[, what its delete button does]).
        empty: said when there are none."""
        for w in self.inner.winfo_children():
            w.destroy()
        if not items:
            label(self.inner, empty, muted=True).pack(anchor="w", pady=20)
        self.tiles = [self._tile(*i) for i in items]
        self._arrange()

    def _arrange(self):
        n = max((self.winfo_width() - 16 + self.GAP) // (self.W + 4 + self.GAP), 1)  # 16: the scrollbar, 4: a cover's border
        for i, tile in enumerate(self.tiles):
            tile.grid(row=i // n, column=i % n, sticky="n", padx=(0, self.GAP), pady=(0, 20))

    def _tile(self, video, title, note, click, delete=None):
        tile = tk.Frame(self.inner, bg=C["bg"], cursor="hand2")
        cover = tk.Canvas(tile, width=self.W, height=self.H, bg=C["card"], highlightthickness=2, highlightbackground=C["line"])
        if not os.path.exists(video):
            cover.create_text(self.W // 2, self.H // 2, text="No video yet", fill=C["muted"], font=F(9))
        self.app.thumb(video, self.W, self.H, lambda img: img and cover.winfo_exists() and
                       cover.create_image(2, 2, image=img, anchor="nw"))
        name = label(tile, title if len(title) < 47 else title[:45] + "…", wraplength=self.W)
        foot = tk.Frame(tile, bg=C["bg"])
        small = label(foot, note, muted=True, size=9)
        small.pack(side="left")
        if delete:
            tile.delete_btn = Btn(foot, "", delete, kind="quiet", small=True, icon="delete")
            tile.delete_btn.pack(side="right")
        for w, gap in zip((cover, name, foot), ((0, 6), 0, 0)):
            w.pack(anchor="w", fill="x", pady=gap)
        for w in (tile, cover, name, foot, small):
            w.bind("<Button-1>", lambda e: click())
            w.bind("<Enter>", lambda e: cover.configure(highlightbackground=C["muted"]))
            w.bind("<Leave>", lambda e: cover.configure(highlightbackground=C["line"]))
        return tile
