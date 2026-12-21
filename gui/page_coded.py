"""Coded reel page: edit the on-screen text of a HyperFrames reel project, preview a frame, render the MP4."""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core import config, coded_reel as cr
from .widgets import C, FM, Btn, Card, label, text_box

DEFAULT_HF = os.path.expandvars(r"%USERPROFILE%\.gemini\antigravity\brain\d78b3b81-9fa4-4724-881f-3e56b5fc8a8f"
                                r"\scratch\hf_tool\node_modules\.bin\hyperframes.cmd")


class CodedPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        st = app.cfg.setdefault("coded_reel", {})
        self.project = tk.StringVar(value=st.get("project", ""))
        self.hf = tk.StringVar(value=st.get("hyperframes", DEFAULT_HF))
        self.out = tk.StringVar(value=st.get("output", ""))
        self.gpu = tk.BooleanVar(value=st.get("gpu", True))
        self.scenes, self.els, self.img = [], [], None

        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", padx=24, pady=(18, 12))
        label(head, "Coded reel editor", size=18, weight="bold").pack(anchor="w")
        label(head, "Preview a second, then drag any text on the frame to move it (saves itself). "
                    "Click a text to edit its words, size or colour. Render when done.",
              muted=True).pack(anchor="w")

        top = Card(self, None)
        top.pack(fill="x", padx=24, pady=(0, 10))
        top.body.columnconfigure(1, weight=1)
        for r, (lbl, var, pick) in enumerate([("Project folder", self.project, self._pick_project),
                                              ("hyperframes tool", self.hf, self._pick_hf),
                                              ("Save MP4 as", self.out, self._pick_out)]):
            label(top.body, lbl, width=16).grid(row=r, column=0, sticky="w", pady=3)
            ttk.Entry(top.body, textvariable=var).grid(row=r, column=1, sticky="ew", pady=3)
            Btn(top.body, "Browse", pick, small=True).grid(row=r, column=2, padx=(6, 0))
        Btn(top.body, "Load", self.load, kind="primary").grid(row=0, column=3, padx=(6, 0))

        main = tk.Frame(self, bg=C["bg"])
        main.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        left = Card(main, "Scenes & texts")
        left.pack(side="left", fill="both", expand=True)
        self.scene_cb = ttk.Combobox(left.body, state="readonly")
        self.scene_cb.pack(fill="x")
        self.scene_cb.bind("<<ComboboxSelected>>", lambda e: self._load_scene())
        self.lst = tk.Listbox(left.body, bg=C["field"], fg=C["fg"], font=FM(9), bd=0, highlightthickness=0,
                              selectbackground="#3a3a3d", exportselection=False)
        self.lst.pack(fill="both", expand=True, pady=(8, 0))
        self.lst.bind("<<ListboxSelect>>", lambda e: self._pick_el())

        mid = Card(main, "Edit")
        mid.pack(side="left", fill="both", padx=10)
        tabs = ttk.Notebook(mid.body)
        tabs.pack(fill="both", expand=True)
        self.tabs = tabs
        style, anim, draw = (tk.Frame(tabs, bg=C["card"], padx=8, pady=8) for _ in range(3))
        for f, name in ((style, "Style"), (anim, "Animate"), (draw, "Draw")):
            tabs.add(f, text=name)

        # Style: the text's words and look for its whole time on screen
        label(style, "Text (HTML ok, e.g. <span class=\"red\">word</span>)", muted=True, size=9).pack(anchor="w")
        self.txt = text_box(style, 4)
        self.txt.pack(fill="x")
        self.v = {k: tk.StringVar() for k in ("dx", "dy", "size", "color")}
        self.hidden = tk.BooleanVar()
        self._fields(style, self.v, [("dx", "Move right (px, - = left)"), ("dy", "Move down (px, - = up)"),
                                     ("size", "Font size px (blank = scene's)"), ("color", "Colour (blank = scene's)")])
        ttk.Checkbutton(style, text="Hide this text", variable=self.hidden).pack(anchor="w", pady=4)
        Btn(style, "Save", self.save, kind="primary").pack(anchor="w")

        # Animate: from the preview second, move / resize / recolour / fade the selected text
        label(anim, "From the preview second, animate the selected text to:", muted=True, size=9).pack(anchor="w")
        self.k = {k: tk.StringVar() for k in ("x", "y", "size", "color", "opacity", "dur")}
        self.k["dur"].set("0.5")
        self._fields(anim, self.k, [("x", "Move right px (from its place)"), ("y", "Move down px (from its place)"),
                                    ("size", "Font size px"), ("color", "Colour"), ("opacity", "Opacity 0-1 (0 = gone)"),
                                    ("dur", "Over seconds (0 = cut)")])
        Btn(anim, "Add keyframe", self.add_kf, kind="primary").pack(anchor="w")
        self.kf_list = self._list(anim)
        Btn(anim, "Delete keyframe", lambda: self._remove(self.kf_list), kind="quiet").pack(anchor="w")

        # Draw: paint on the frame (right) and show it for some frames from the preview second
        label(draw, "Draw on the frame with the mouse, then add it.", muted=True, size=9).pack(anchor="w")
        self.d = {"color": tk.StringVar(value="#ff3b3b"), "width": tk.StringVar(value="10"),
                  "frames": tk.StringVar(value="15")}
        self._fields(draw, self.d, [("color", "Brush colour"), ("width", "Brush size px"),
                                    ("frames", "Show for frames (30 = 1s)")])
        b = tk.Frame(draw, bg=C["card"])
        b.pack(fill="x")
        Btn(b, "Add drawing", self.add_drawing, kind="primary").pack(side="left")
        Btn(b, "Add picture…", self.add_picture).pack(side="left", padx=6)
        Btn(b, "Clear", self._clear_strokes, kind="quiet").pack(side="left")
        self.ov_list = self._list(draw)
        Btn(draw, "Delete overlay", lambda: self._remove(self.ov_list), kind="quiet").pack(anchor="w")

        b = tk.Frame(mid.body, bg=C["card"])
        b.pack(fill="x", pady=(10, 0))
        self.at = tk.StringVar()
        label(b, "Preview at second", muted=True, size=9).pack(side="left")
        ttk.Entry(b, textvariable=self.at, width=7).pack(side="left", padx=6)
        Btn(b, "Preview", self.preview, icon="play").pack(side="left")
        Btn(b, "Undo scene edits", self.restore, kind="quiet").pack(side="left", padx=6)
        ttk.Checkbutton(mid.body, text="Render with GPU (NVIDIA, faster)", variable=self.gpu).pack(anchor="w",
                                                                                                   pady=(12, 0))
        Btn(mid.body, "Render MP4", self.render, kind="record", big=True).pack(fill="x", pady=(6, 0))

        right = Card(main, "Frame")
        right.pack(side="left", fill="y")
        self.pic = tk.Canvas(right.body, bg="#000", width=360, height=640, highlightthickness=0)
        self.pic.pack()
        self.hits, self.drag, self.shown_t = [], None, 0.0  # hits: [(element i, canvas item id)] for the texts on the frame
        self.strokes = []  # [(colour, width, [(x, y) in canvas px])]
        self.pic.bind("<ButtonPress-1>", self._pen_down)
        self.pic.bind("<B1-Motion>", self._pen_move)
        self.pic.bind("<ButtonRelease-1>", self._drop)
        if self.project.get():
            self.after(50, lambda: self.load(quiet=True))

    def _fields(self, parent, vars_, rows):
        g = tk.Frame(parent, bg=C["card"])
        g.pack(fill="x", pady=6)
        for r, (k, lbl) in enumerate(rows):
            label(g, lbl, width=28).grid(row=r, column=0, sticky="w", pady=2)
            ttk.Entry(g, textvariable=vars_[k], width=10).grid(row=r, column=1, sticky="w", pady=2)

    def _list(self, parent):
        lb = tk.Listbox(parent, height=4, bg=C["field"], fg=C["fg"], font=FM(8), bd=0, highlightthickness=0,
                        selectbackground="#3a3a3d", exportselection=False)
        lb.pack(fill="x", pady=(8, 4))
        lb.items = []
        return lb

        # ---- choosers ----
    def _pick_project(self):
        d = filedialog.askdirectory(title="HyperFrames project folder (has index.html)")
        if d:
            self.project.set(os.path.normpath(d))
            self.load()

    def _pick_hf(self):
        f = filedialog.askopenfilename(title="hyperframes tool", filetypes=[("hyperframes", "hyperframes*")])
        if f:
            self.hf.set(os.path.normpath(f))
            self._remember()

    def _pick_out(self):
        f = filedialog.asksaveasfilename(defaultextension=".mp4", filetypes=[("MP4", "*.mp4")])
        if f:
            self.out.set(os.path.normpath(f))
            self._remember()

    def _remember(self):
        self.app.cfg["coded_reel"] = {"project": self.project.get(), "hyperframes": self.hf.get(),
                                      "output": self.out.get(), "gpu": self.gpu.get()}
        config.save_config(self.app.cfg)

    # ---- editing ----
    def load(self, quiet=False):
        p = self.project.get()
        if not os.path.exists(os.path.join(p, "index.html")):
            if not quiet:
                messagebox.showerror("Coded reel", "That folder has no index.html.")
            return
        self.scenes = cr.scenes(p)
        if not self.scenes:
            if not quiet:
                messagebox.showerror("Coded reel", "This folder's index.html has no scenes "
                                     "(data-composition-src).\nPick the reel project folder, e.g. hf_reel_v2.")
            return
        problems = cr.check(p)
        if problems and not quiet:
            messagebox.showwarning("Coded reel", "Some parts of this reel can't be edited here:\n\n"
                                   + "\n".join(problems[:12]))
        self.scene_cb["values"] = [f"{s:5.1f}s  {os.path.basename(f)[:-5]}" for f, s, d in self.scenes]
        self.scene_cb.current(0)
        if not self.out.get():
            self.out.set(os.path.join(p, "renders", "edited_reel.mp4"))
        self._remember()
        self._load_scene()

    def _scene(self):
        return self.scenes[self.scene_cb.current()]

    def _load_scene(self, keep=None):
        f, s, d = self._scene()
        self.els = cr.elements(f, s)
        self.lst.delete(0, "end")
        for e in self.els:
            self.lst.insert("end", ("[hidden] " if e["hidden"] else "") + e["text"][:60])
        i = keep if keep is not None and keep < len(self.els) else 0
        if self.els:
            self.lst.selection_set(i)
            self._pick_el()

    def _sel(self):
        s = self.lst.curselection()
        return self.els[s[0]] if s else None

    def _pick_el(self):
        e = self._sel()
        if not e:
            return
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", e["html"])
        self.v["dx"].set(f"{e['dx']:g}")
        self.v["dy"].set(f"{e['dy']:g}")
        self.v["size"].set(e["size"])
        self.v["color"].set(e["color"])
        self.hidden.set(e["hidden"])
        self.at.set(f"{e['at']:g}")
        self._fill(self.kf_list, cr.keyframes(self._scene()[0], e["id"]))
        self._fill(self.ov_list, cr.overlays(self._scene()[0]))

    def save(self):
        e = self._sel()
        if not e:
            return False
        html = self.txt.get("1.0", "end").strip()
        try:
            cr.save_element(self._scene()[0], e["i"], html=None if html == e["html"] else html,
                            dx=float(self.v["dx"].get() or 0), dy=float(self.v["dy"].get() or 0),
                            size=self.v["size"].get().strip(), color=self.v["color"].get(), hidden=self.hidden.get())
        except ValueError as ex:
            messagebox.showerror("Coded reel", f"Check the numbers.\n{ex}")
            return False
        self._load_scene(keep=e["i"])
        self.app.toast("Saved")
        return True

    def restore(self):
        f = self._scene()[0]
        if messagebox.askyesno("Coded reel", f"Undo every edit made here to {os.path.basename(f)}?"):
            cr.restore_scene(f)
            self._load_scene()

    # ---- preview / render ----
    def preview(self):
        if not self.scenes:
            return
        try:
            t = float(self.at.get())
        except ValueError:
            return messagebox.showerror("Coded reel", "Preview second must be a number.")
        out_dir = os.path.join(self.project.get(), "renders", "clipcrop_preview")

        def work():
            png = cr.preview(self.project.get(), self.hf.get(), t, out_dir)
            self.app.call(lambda: self._show(png, t))
            self.app.log(f"Preview at {t:g}s ready")
        self.app.run_job(f"Preview at {t:g}s", work)

    def _show(self, png, t):
        img = tk.PhotoImage(file=png)
        f = max(1, round(img.width() / 360))
        self.img = img.subsample(f, f)
        W, H = self.img.width(), self.img.height()
        self.pic.configure(width=W, height=H)
        self.pic.delete("all")
        self.pic.create_image(0, 0, image=self.img, anchor="nw")
        self.strokes = []
        self.shown_t = t
        # jump to the scene on screen at t, then outline each of its texts so it can be dragged
        here = next((k for k, (_, s, d) in enumerate(self.scenes) if s <= t < s + d), None)
        if here is not None and here != self.scene_cb.current():
            self.scene_cb.current(here)
            self._load_scene()
        self.hits = []
        sel = self._sel()
        for text, (x0, y0, x1, y1) in cr.text_boxes(os.path.dirname(png)):
            e = next((e for e in self.els if cr.same_text(e["text"], text)), None)
            if e:
                on = sel is not None and e["i"] == sel["i"]
                self.hits.append((e["i"], self.pic.create_rectangle(
                    x0 * W - 2, y0 * H - 2, x1 * W + 2, y1 * H + 2, width=2 if on else 1,
                    outline="#ffd23f" if on else "#7fd3ff", dash=() if on else (3, 2))))

    def _hit(self, x, y):
        """The smallest text box under the mouse: (element i, item) or None."""
        under = [(i, r) for i, r in self.hits if (lambda b: b[0] <= x <= b[2] and b[1] <= y <= b[3])(self.pic.coords(r))]
        area = lambda r: (lambda b: (b[2] - b[0]) * (b[3] - b[1]))(self.pic.coords(r))
        return min(under, key=lambda h: area(h[1]), default=None)

    def _drop(self, ev):
        if not self.drag:
            return
        i, r, x0, y0 = self.drag[:4]
        self.drag = None
        if abs(ev.x - x0) + abs(ev.y - y0) > 2 and self.save():  # a real drag: save it and show the same frame again
            self.at.set(f"{self.shown_t:g}")
            self.preview()

    def render(self):
        if not self.scenes:
            return
        last = self.out.get()
        out = filedialog.asksaveasfilename(title="Where should the MP4 be saved?", defaultextension=".mp4",
                                           filetypes=[("MP4", "*.mp4")], initialdir=os.path.dirname(last) or None,
                                           initialfile=os.path.basename(last) or "edited_reel.mp4")
        if not out:
            return
        out = os.path.normpath(out)
        self.out.set(out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        self._remember()
        self.app.run_job("Rendering coded reel", cr.render, self.project.get(), self.hf.get(), out, self.app.log,
                         self.gpu.get())

    # ---- animate / draw ----
    def _fill(self, lb, items):
        lb.items = items
        lb.delete(0, "end")
        for it in items:
            lb.insert("end", it.replace("    ", "")[:90])

    def _remove(self, lb):
        s = lb.curselection()
        if s:
            cr.remove_line(self._scene()[0], lb.items[s[0]])
            self._load_scene(keep=self._sel()["i"] if self._sel() else None)

    def _local_t(self):
        """The preview second as a time inside the chosen scene, or None (after telling why)."""
        f, start, dur = self._scene()
        try:
            t = round(float(self.at.get()) - start, 3)
        except ValueError:
            t = -1
        if not 0 <= t < dur:
            messagebox.showerror("Coded reel", f"Set 'Preview at second' inside this scene: "
                                               f"{start:g} to {start + dur:g}.")
            return None
        return t

    def add_kf(self):
        e, t = self._sel(), self._local_t()
        if not e or t is None:
            return
        k = {n: v.get().strip() for n, v in self.k.items()}
        try:
            cr.add_keyframe(self._scene()[0], e["i"], t, float(k["dur"] or 0),
                            x=float(k["x"]) if k["x"] else None, y=float(k["y"]) if k["y"] else None,
                            size=k["size"] or None, color=k["color"] or None,
                            opacity=float(k["opacity"]) if k["opacity"] else None)
        except ValueError as ex:
            return messagebox.showerror("Coded reel", str(ex))
        self._load_scene(keep=e["i"])
        self.app.toast("Keyframe added - Preview to check")

    def _pen_down(self, ev):
        if self.tabs.index("current") != 2:  # outside the Draw tab, the mouse picks and drags texts
            h = self._hit(ev.x, ev.y)
            if h:
                self.lst.selection_clear(0, "end")
                self.lst.selection_set(h[0])
                self.lst.see(h[0])
                self._pick_el()
                self.at.set(f"{self.shown_t:g}")  # keep previewing the frame on screen
                for i, r in self.hits:
                    on = r == h[1]
                    self.pic.itemconfigure(r, outline="#ffd23f" if on else "#7fd3ff", width=2 if on else 1,
                                           dash=() if on else (3, 2))
                e = self._sel()
                self.drag = (h[0], h[1], ev.x, ev.y, e["dx"], e["dy"], ev.x, ev.y)
            return
        try:
            w = float(self.d["width"].get())
        except ValueError:
            w = 10
        self.strokes.append((self.d["color"].get().strip() or "#ff3b3b", w, [(ev.x, ev.y)]))

    def _pen_move(self, ev):
        if self.drag:
            i, r, x0, y0, dx, dy, lx, ly = self.drag
            self.pic.move(r, ev.x - lx, ev.y - ly)
            self.drag = (i, r, x0, y0, dx, dy, ev.x, ev.y)
            k = 1080 / self.pic.winfo_width()  # canvas px -> reel px
            self.v["dx"].set(f"{round(dx + (ev.x - x0) * k):g}")
            self.v["dy"].set(f"{round(dy + (ev.y - y0) * k):g}")
            return
        if self.tabs.index("current") != 2 or not self.strokes:
            return
        c, w, pts = self.strokes[-1]
        k = self.pic.winfo_width() / 1080
        self.pic.create_line(*pts[-1], ev.x, ev.y, fill=c, width=max(1, w * k), capstyle="round", tags="ink")
        pts.append((ev.x, ev.y))

    def _clear_strokes(self):
        self.strokes = []
        self.pic.delete("ink")

    def _frames(self):
        try:
            return max(1, int(self.d["frames"].get())) / 30
        except ValueError:
            return 0.5

    def add_drawing(self):
        t = self._local_t()
        if t is None:
            return
        k = 1080 / self.pic.winfo_width()
        strokes = [(c, w, [(x * k, y * k) for x, y in pts]) for c, w, pts in self.strokes]
        try:
            cr.add_overlay(self._scene()[0], t, self._frames(), strokes=strokes)
        except ValueError as ex:
            return messagebox.showerror("Coded reel", str(ex))
        self._clear_strokes()
        self._load_scene(keep=self._sel()["i"] if self._sel() else None)
        self.app.toast("Drawing added - Preview to check")

    def add_picture(self):
        t = self._local_t()
        if t is None:
            return
        f = filedialog.askopenfilename(title="Picture to put on the frame (PNG keeps see-through parts)",
                                       filetypes=[("Pictures", "*.png *.jpg *.jpeg *.webp")])
        if f:
            cr.add_overlay(self._scene()[0], t, self._frames(), image=f, project=self.project.get())
            self._load_scene(keep=self._sel()["i"] if self._sel() else None)
            self.app.toast("Picture added - Preview to check")
