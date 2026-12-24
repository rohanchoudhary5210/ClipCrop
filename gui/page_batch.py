"""Batch: load many scripts, tick reels, give the ticked ones their own style, make them."""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core import library, paths, pipeline, presets, uploader
from .common import BG_MODES, GROUPS, SIZES, BgFiles, MusicField, to_style, values_from
from .widgets import (C, F, STATUS, TEMPLATE_MANY_TEXT, Btn, Card, ColorField, PhonePreview,
                      Placeholder, ScrollFrame, Seg, Slider, Toggle, label, text_box)



class BatchPage(tk.Frame):
    TW, TH = 36, 64

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app, self.imgs, self._loading = app, {}, False
        self.blank = tk.PhotoImage(width=self.TW, height=self.TH)
        self.blank.put(C["card2"], to=(0, 0, self.TW, self.TH))

        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", padx=24, pady=(18, 10))
        t = tk.Frame(head, bg=C["bg"])
        t.pack(side="left")
        label(t, "Batch", size=18, weight="bold").pack(anchor="w")
        label(t, "Load many scripts, style the ones you pick, make them.", muted=True).pack(anchor="w")
        app.folder_chip(t, "output").pack(anchor="w", pady=(4, 0))
        self.make_btn = Btn(head, "Make selected", self.make_selected, kind="primary", icon="play")
        self.make_btn.pack(side="right", padx=(8, 0))
        Btn(head, "Make all new", self.make_all).pack(side="right", padx=(8, 0))
        Btn(head, "Upload or schedule", self.upload, icon="upload").pack(side="right")

        src = tk.Frame(self, bg=C["bg"])
        src.pack(fill="x", padx=24, pady=(0, 10))
        self.src_lbl = label(src, "  No file loaded yet. Load a JSON file or a folder, or paste JSON",
                             muted=True, bg=C["field"])
        self.src_lbl.configure(highlightthickness=1, highlightbackground=C["line"], pady=7)
        self.src_lbl.pack(side="left", fill="x", expand=True)
        Btn(src, "Paste JSON", self.toggle_paste, icon="paste").pack(side="right", padx=(6, 0))
        Btn(src, "Load folder", self.load_folder, icon="folder").pack(side="right", padx=(6, 0))
        Btn(src, "Load JSON file", self.load_file, icon="file").pack(side="right", padx=(6, 0))

        # inline paste panel with the template as placeholder
        self.paste = Card(self, None, pad=12)
        label(self.paste.body, "Paste the reply from ChatGPT / Claude (a JSON list). The grey text is the format - "
              "\"style\" is optional.", muted=True, size=9).pack(anchor="w")
        self.ptext = text_box(self.paste.body, 9, mono=True)
        self.ptext.pack(fill="x", pady=6)
        self.pph = Placeholder(self.ptext, TEMPLATE_MANY_TEXT)
        pb = tk.Frame(self.paste.body, bg=C["card"])
        pb.pack(fill="x")
        Btn(pb, "Copy template", lambda: self.app.copy(TEMPLATE_MANY_TEXT, "JSON template copied"), icon="copy").pack(side="left")
        Btn(pb, "Cancel", self.toggle_paste).pack(side="right", padx=(6, 0))
        Btn(pb, "Import", self.import_paste, kind="primary").pack(side="right")

        self.body = tk.Frame(self, bg=C["bg"])
        self.body.pack(fill="both", expand=True, padx=24, pady=(0, 12))
        self.body.columnconfigure(0, weight=13, uniform="x")
        self.body.columnconfigure(1, weight=10, uniform="x")
        self.body.rowconfigure(0, weight=1)

        # ---- list ----
        lc = Card(self.body, None, pad=0)
        lc.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        bar = tk.Frame(lc.body, bg=C["card"])
        bar.pack(fill="x", padx=10, pady=8)
        self.all_lbl = tk.Label(bar, text="☐", bg=C["card"], fg=C["fg"], font=F(13), cursor="hand2")
        self.all_lbl.pack(side="left")
        self.all_lbl.bind("<Button-1>", lambda e: self.select_all())
        self.count = label(bar, "", size=9)
        self.count.pack(side="left", padx=(6, 0))
        Btn(bar, "", self.delete, kind="quiet", small=True, icon="delete").pack(side="right", padx=(6, 0))
        self.filter = tk.StringVar(value="all")
        Seg(bar, [("all", "All"), ("new", "New"), ("made", "Made"), ("failed", "Failed")], self.filter,
            self.refresh, small=True).pack(side="right")
        tk.Frame(lc.body, bg=C["line"], height=1).pack(fill="x")
        st = ttk.Style()
        st.configure("Reels.Treeview", rowheight=self.TH + 8, background=C["card"], fieldbackground=C["card"],
                     foreground=C["fg"], font=F(10), borderwidth=0)
        st.map("Reels.Treeview", background=[("selected", C["on"])], foreground=[("selected", C["fg"])])
        tf = tk.Frame(lc.body, bg=C["card"])
        tf.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tf, columns=("status",), show="tree", selectmode="extended", style="Reels.Treeview")
        self.tree.column("#0", stretch=True, width=300)
        self.tree.column("status", width=96, stretch=False, anchor="center")
        self.tree.tag_configure("failed", foreground=C["red"])
        sb = ttk.Scrollbar(tf, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Button-1>", self._click, add="+")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_select())
        self.tree.bind("<Double-1>", lambda e: self.sel() and self.app.open_video(self.sel()[0]))
        label(lc.body, "Click a reel to select it · click the ☐ box (or Ctrl+click) to select several",
              muted=True, size=8).pack(anchor="w", padx=10, pady=4)

        # ---- right panel ----
        rc = Card(self.body, None, pad=0)
        rc.grid(row=0, column=1, sticky="nsew")
        self.tab = tk.StringVar(value="style")
        tabs = tk.Frame(rc.body, bg=C["card"])
        tabs.pack(fill="x", padx=10, pady=8)
        self.tabseg = Seg(tabs, [("style", "Style for selected"), ("edit", "Edit script"), ("preview", "Preview")],
                          self.tab, self.show_tab, small=True)
        self.tabseg.pack(fill="x")
        self.panes = {"style": self._style_pane(rc.body), "edit": self._edit_pane(rc.body),
                      "preview": self._preview_pane(rc.body)}
        self.show_tab()
        self.refresh()

    # ================= list =================
    def sel(self):
        return list(self.tree.selection())

    def _click(self, e):
        item = self.tree.identify_row(e.y)
        if item and e.x < 90:  # the checkbox / thumbnail area toggles without clearing others
            self.tree.selection_toggle(item)
            return "break"

    def select_all(self):
        kids = self.tree.get_children()
        if kids and len(self.sel()) == len(kids):
            self.tree.selection_set(())
        else:
            self.tree.selection_set(kids)

    def _sig(self):
        out = []
        for f in (paths.LIBRARY, paths.STATE):
            try:
                st = os.stat(f)
                out.append((f, st.st_mtime_ns, st.st_size))
            except OSError:
                out.append((f, None, None))
        return tuple(out)

    def refresh_if_changed(self):
        """Rebuild the list only when the library or its state changed on disk since the last rebuild."""
        if getattr(self, "_last_sig", None) != self._sig():
            self.refresh()

    def refresh(self):
        self._last_sig = self._sig()
        keep = set(self.sel())
        self.tree.delete(*self.tree.get_children())
        st = self._state = library.load_state()
        self.scripts = {s["id"]: s for s in library.load_scripts()}
        want = self.filter.get()
        for sid, s in self.scripts.items():
            info = st.get(sid, {})
            status = info.get("status", "new")
            if want != "all" and status != want:
                continue
            self.tree.insert("", "end", iid=sid, image=self.blank, text=self._text(sid, sid in keep),
                             values=("● " + STATUS.get(status, (status,))[0],), tags=(status,))
            v = info.get("video")
            if status in ("made", "uploaded") and v and os.path.exists(v):
                self.app.thumb(v, self.TW, self.TH, lambda img, sid=sid: img and self.tree.exists(sid)
                               and self.tree.item(sid, image=img))
        for i in keep:
            if self.tree.exists(i):
                self.tree.selection_add(i)
        self.on_select()

    def _text(self, sid, checked):
        s = self.scripts[sid]
        info = getattr(self, "_state", {}).get(sid, {})
        status = info.get("status", "new")
        if status == "failed":
            d = "failed: " + (info.get("error") or "")[:70]
        elif info.get("duration"):
            d = f"{info['duration']} s · {status}"
        else:
            n = len((s["hook"] + " " + " ".join(s["lines"]) + " " + s.get("cta", "")).split())
            d = f"≈ {n / 2.6:.0f} s · {status}"
        if s.get("style"):
            d += "   ·   own style"
        hook = s["hook"] if len(s["hook"]) < 60 else s["hook"][:58] + "…"
        return f" {'☑' if checked else '☐'}   {hook}\n       {d}"

    def on_select(self):
        sel = set(self.sel())
        for i in self.tree.get_children():
            self.tree.item(i, text=self._text(i, i in sel))
        n, total = len(sel), len(self.tree.get_children())
        self.count.configure(text=f"{n} of {total} selected" if total else "No scripts - load some above")
        self.all_lbl.configure(text="☑" if total and n == total else ("▣" if n else "☐"))
        self.make_btn.configure(text=f"Make selected ({n})" if n else "Make selected")
        self.tabseg.items[0][1].configure(text=f"Style for {n} selected" if n else "Style for selected")
        self._load_style()
        self._load_edit()
        self._load_preview()

    # ================= right panes =================
    def show_tab(self):
        for k, p in self.panes.items():
            p.pack_forget()
        self.panes[self.tab.get()].pack(fill="both", expand=True)

    def _style_pane(self, parent):
        outer = tk.Frame(parent, bg=C["card"])
        self.st_note = label(outer, "", muted=True, size=9, wraplength=430)
        self.st_note.pack(anchor="w", padx=14)
        pr = tk.Frame(outer, bg=C["card"])
        pr.pack(fill="x", padx=14, pady=(8, 2))
        label(pr, "Saved style", muted=True, size=9, bg=C["card"]).pack(side="left")
        self.bpreset = tk.StringVar()
        self.bpreset_cb = ttk.Combobox(pr, textvariable=self.bpreset, state="readonly", values=presets.names(),
                                       width=18)
        self.bpreset_cb.pack(side="left", padx=8)
        Btn(pr, "Apply", self.apply_saved_style, small=True, icon="check").pack(side="left")
        sf = ScrollFrame(outer, bg=C["card"])
        sf.pack(fill="both", expand=True, padx=(14, 4), pady=6)
        g = sf.inner
        g.columnconfigure(2, weight=1)
        self.on = {k: tk.BooleanVar() for k in GROUPS}
        self.sv = {"voice": tk.StringVar(), "rate": tk.DoubleVar(), "music": tk.StringVar(),
                   "music_volume": tk.DoubleVar(), "font": tk.StringVar(), "size": tk.StringVar(),
                   "color": tk.StringVar(), "highlight": tk.StringVar(), "position": tk.StringVar(),
                   "words": tk.IntVar(value=3), "upper": tk.BooleanVar(), "bg_mode": tk.StringVar()}
        self.rows = {}
        r = 0

        def row(group, text, widget_fn):
            nonlocal r
            Toggle(g, self.on[group], lambda: self._dim()).grid(row=r, column=0, sticky="w", pady=5)
            lb = label(g, text, size=10, width=12)
            lb.grid(row=r, column=1, sticky="w", padx=(8, 6))
            w = widget_fn(g)
            w.grid(row=r, column=2, sticky="ew", pady=5, padx=(0, 10))
            self.rows[group] = (lb, w)
            r += 1

        def combo(var, values, ro=False):
            def mk(p):
                cb = ttk.Combobox(p, textvariable=var, values=values, state="readonly" if ro else "normal")
                return cb
            return mk

        def slider(var, lo, hi, fmt):
            def mk(p):
                f = tk.Frame(p, bg=C["card"])
                v = label(f, "", size=9, width=5)
                v.pack(side="right")
                Slider(f, var, lo, hi, width=140).pack(side="left", fill="x", expand=True)
                var.trace_add("write", lambda *a: v.configure(text=fmt(float(var.get() or 0))))
                return f
            return mk

        row("font", "Font", lambda p: self.app.font_box(p, self.sv["font"], width=14))
        row("size", "Size", combo(self.sv["size"], SIZES))
        row("color", "Text colour", lambda p: ColorField(p, self.sv["color"]))
        row("highlight", "Highlight", lambda p: ColorField(p, self.sv["highlight"]))
        row("position", "Position", lambda p: Seg(p, ["Top", "Middle", "Bottom"], self.sv["position"], small=True))
        row("words", "Words at once", lambda p: Seg(p, [1, 2, 3, 4], self.sv["words"], small=True))
        row("upper", "CAPITALS", lambda p: Toggle(p, self.sv["upper"]))
        row("voice", "Voice", lambda p: self.app.voice_box(p, self.sv["voice"]))
        row("rate", "Speed", slider(self.sv["rate"], -30, 40, lambda v: f"{int(v):+d}%"))
        row("music", "Music", lambda p: MusicField(p, self.sv["music"]))
        row("music_volume", "Music volume", slider(self.sv["music_volume"], 0, 50, lambda v: f"{int(v)}%"))

        def bgw(p):
            f = tk.Frame(p, bg=C["card"])
            Seg(f, BG_MODES, self.sv["bg_mode"], small=True).pack(fill="x", pady=(0, 6))
            self.bgfiles = BgFiles(f, self.app, lambda: self.on["background"].set(True))
            self.bgfiles.pack(fill="x")
            return f
        row("background", "Background", bgw)

        # touching a value switches its override on
        for grp, keys in (("font", "font"), ("size", "size"), ("color", "color"), ("highlight", "highlight"),
                          ("position", "position"), ("words", "words"), ("upper", "upper"), ("voice", "voice"),
                          ("rate", "rate"), ("music", "music"), ("music_volume", "music_volume"),
                          ("background", "bg_mode")):
            self.sv[keys].trace_add("write", lambda *a, grp=grp: (not self._loading) and self.on[grp].set(True))

        b = tk.Frame(outer, bg=C["card"])
        b.pack(fill="x", padx=14, pady=(4, 12))
        self.apply_btn = Btn(b, "Apply to selected", self.apply_style, kind="primary", icon="check")
        self.apply_btn.pack(side="left")
        Btn(b, "Reset to default", self.reset_style).pack(side="left", padx=6)
        return outer

    def _dim(self):
        for grp, (lb, w) in self.rows.items():
            lb.configure(fg=C["fg"] if self.on[grp].get() else "#646b79")

    def _load_style(self):
        sel = self.sel()
        self._loading = True
        try:
            s = self.scripts.get(sel[0]) if sel else None
            own = (s or {}).get("style") or {}
            merged = dict(self.app.cfg)
            merged.update({k: v for k, v in own.items() if v not in (None, "")})
            vals = values_from(merged)
            for k, var in self.sv.items():
                var.set(vals[k])
            self.bgfiles.set(vals["bg_files"])
            for grp, keys in GROUPS.items():
                self.on[grp].set(any(k in own for k in keys))
        finally:
            self._loading = False
        self._dim()
        n = len(sel)
        self.st_note.configure(text=("Switch a row on to override the default for the selected reels only. "
                                     "Switched-off rows use Settings." if n else
                                     "Select one or more reels on the left first."))
        self.apply_btn.configure(text=f"Apply to {n} reel{'s' if n != 1 else ''}" if n else "Apply to selected")

    def apply_style(self):
        ids = set(self.sel())
        if not ids:
            messagebox.showinfo("ClipCrop", "Select one or more reels first.")
            return
        vals = {k: var.get() for k, var in self.sv.items()}
        vals["bg_files"] = self.bgfiles.files
        on = [g for g in GROUPS if self.on[g].get()]
        new = to_style(vals, only=on)

        def upd(s):
            st = {k: v for k, v in (s.get("style") or {}).items() if not any(k in GROUPS[g] for g in GROUPS)}
            st.update(new)
            if st:
                s["style"] = st
            else:
                s.pop("style", None)
        library.update_many(ids, upd)
        self._mark_changed(ids)
        self.app.toast(f"Style saved for {len(ids)} reel(s) - press Make selected to (re)make them.")
        self.refresh()

    def reset_style(self):
        ids = set(self.sel())
        if not ids:
            return
        library.update_many(ids, lambda s: s.pop("style", None))
        self._mark_changed(ids)
        self.refresh()

    def refresh_presets(self):
        self.bpreset_cb.configure(values=presets.names())

    def apply_saved_style(self):
        ids, name = set(self.sel()), self.bpreset.get()
        st = presets.load().get(name)
        if not ids or not st:
            messagebox.showinfo("ClipCrop", "Pick a saved style and select one or more reels first.")
            return
        # the saved look is added on top; each reel keeps its own per-part settings and words
        library.update_many(ids, lambda s: s.__setitem__("style", dict(s.get("style") or {}, **st)))
        self._mark_changed(ids)
        self.app.toast(f"{name} applied to {len(ids)} reel(s). Make selected to remake them")
        self.refresh()

    def _mark_changed(self, ids):
        st = library.load_state()
        for i in ids:
            if st.get(i, {}).get("status") in ("made", "failed"):
                library.set_state(i, status="new", error="")

    # ---- edit ----
    def _edit_pane(self, parent):
        f = tk.Frame(parent, bg=C["card"])
        self.ed_note = label(f, "", muted=True, size=9)
        self.ed_note.pack(anchor="w", padx=14)
        self.ed = {}
        box = tk.Frame(f, bg=C["card"])
        box.pack(fill="both", expand=True, padx=14, pady=6)
        for key, text, h in (("hook", "Hook", 2), ("lines", "Lines (one per line)", 6), ("cta", "Call to action", 1),
                             ("keywords", "Stock search words (comma separated)", 1), ("caption", "Post caption", 2)):
            label(box, text, muted=True, size=9).pack(anchor="w")
            t = text_box(box, h)
            t.pack(fill="x", pady=(2, 6))
            self.ed[key] = t
        b = tk.Frame(f, bg=C["card"])
        b.pack(fill="x", padx=14, pady=(0, 12))
        Btn(b, "Save script", self.save_edit, kind="primary", icon="save").pack(side="left")
        return f

    def _load_edit(self):
        sel = self.sel()
        s = self.scripts.get(sel[0]) if len(sel) == 1 else None
        self.ed_note.configure(text="Editing the selected reel." if s else "Select exactly one reel to edit its text.")
        vals = {"hook": s["hook"], "lines": "\n".join(s["lines"]), "cta": s.get("cta", ""),
                "keywords": ", ".join(s.get("keywords", [])), "caption": s.get("caption", "")} if s else {}
        for k, t in self.ed.items():
            t.configure(state="normal")
            t.delete("1.0", "end")
            t.insert("1.0", vals.get(k, ""))
            t.configure(state="normal" if s else "disabled")

    def save_edit(self):
        sel = self.sel()
        if len(sel) != 1:
            return
        raw = {k: t.get("1.0", "end").strip() for k, t in self.ed.items()}
        raw["style"] = self.scripts[sel[0]].get("style")
        item, err = library.clean_item(raw)
        if err:
            messagebox.showerror("ClipCrop", err)
            return
        library.update_many({sel[0]}, lambda s: (s.clear(), s.update(dict(item, id=sel[0], added=s.get("added", "")))))
        self._mark_changed({sel[0]})
        self.app.toast("Script saved - press Make selected to remake it.")
        self.refresh()

    # ---- preview ----
    def _preview_pane(self, parent):
        f = tk.Frame(parent, bg=C["card"])
        top = tk.Frame(f, bg=C["card"])
        top.pack(fill="x", padx=14, pady=6)
        self.ppv = PhonePreview(top, 160)
        self.ppv.pack(side="left")
        self.ppv.bind("<Button-1>", lambda e: self.sel() and self.app.open_video(self.sel()[0]))
        m = tk.Frame(top, bg=C["card"])
        m.pack(side="left", fill="both", expand=True, padx=(14, 0))
        self.p_title = label(m, "", size=12, weight="bold", wraplength=230)
        self.p_title.pack(anchor="w")
        self.p_meta = label(m, "", muted=True, size=9)
        self.p_meta.pack(anchor="w", pady=6)
        self.p_cap = label(m, "", size=9, wraplength=230, bg=C["field"])
        self.p_cap.configure(padx=8, pady=6)
        self.p_cap.pack(anchor="w", fill="x", pady=(0, 8))
        b = tk.Frame(m, bg=C["card"])
        b.pack(anchor="w")
        Btn(b, "Play", lambda: self.sel() and self.app.open_video(self.sel()[0]), kind="primary", icon="play",
            small=True).grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=2)
        Btn(b, "Copy caption", self.copy_caption, small=True, icon="copy").grid(row=0, column=1, sticky="ew", pady=2)
        Btn(b, "Show file", lambda: self.sel() and self.app.show_file(self.sel()[0]), icon="folder",
            small=True).grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=2)
        Btn(b, "Remake", lambda: self.sel() and self.app.run_make(self.sel()[:1]), icon="refresh",
            small=True).grid(row=1, column=1, sticky="ew", pady=2)
        return f

    def _load_preview(self):
        sel = self.sel()
        s = self.scripts.get(sel[0]) if sel else None
        self.ppv.bg_img = None
        if not s:
            self.p_title.configure(text="Select a reel")
            self.p_meta.configure(text="")
            self.p_cap.configure(text="")
            self.ppv.draw()
            return
        info = library.load_state().get(s["id"], {})
        self.p_title.configure(text=s["hook"])
        v = info.get("video")
        made = v and os.path.exists(v)
        meta = [f"Status  {info.get('status', 'new')}"]
        if made:
            meta += [f"Length  {info.get('duration', '?')} s", f"Voice  {info.get('voice', '-')}",
                     f"Music  {info.get('music') or '-'}", f"File  {os.path.basename(v)}"]
        else:
            meta.append("Not made yet - press Make selected")
        self.p_meta.configure(text="\n".join(meta))
        self.p_cap.configure(text=s.get("caption") or s["hook"])
        self.ppv.draw(play=bool(made))
        if made:
            def set_img(img):
                if img:
                    self.ppv.bg_img = img
                    self.ppv.draw(play=True)
            self.app.thumb(v, self.ppv.W, self.ppv.H, set_img)

    def copy_caption(self):
        sel = self.sel()
        if sel:
            s = self.scripts[sel[0]]
            self.app.copy(s.get("caption") or s["hook"], "Caption copied")

    # ================= loading =================
    def _import(self, items, errs, source):
        n = library.import_items(items)
        self.src_lbl.configure(text=f"  {source}   ·   {len(items)} script(s), {n} new", fg=C["fg"])
        msg = f"Added {n} new script(s)" + (f" ({len(items) - n} already there)" if len(items) > n else "")
        if errs:
            msg += ".  Skipped: " + "; ".join(errs)[:200]
        self.app.toast(msg)
        self.filter.set("all")
        self.refresh()

    def load_file(self):
        p = filedialog.askopenfilename(initialdir=paths.DOCS,
                                       filetypes=[("JSON or text", "*.json *.txt"), ("All files", "*.*")])
        if not p:
            return
        try:
            with open(p, encoding="utf-8") as f:
                items, errs = library.parse_pasted(f.read())
        except Exception as e:
            messagebox.showerror("ClipCrop", f"Could not read that file:\n{e}")
            return
        self._import(items, errs, p)

    def load_folder(self):
        d = filedialog.askdirectory(initialdir=paths.DOCS)
        if d:
            items, errs = library.load_folder(d)
            if not items:
                messagebox.showinfo("ClipCrop", "No scripts found in .json / .txt files in that folder.")
                return
            self._import(items, errs, d)

    def toggle_paste(self):
        if self.paste.winfo_manager():
            self.paste.pack_forget()
        else:
            self.paste.pack(fill="x", padx=24, pady=(0, 10), before=self.body)

    def import_paste(self):
        raw = self.pph.get()
        if not raw:
            messagebox.showinfo("ClipCrop", "Paste your JSON first. Click 'Copy template' to get the format.")
            return
        try:
            items, errs = library.parse_pasted(raw)
        except Exception as e:
            messagebox.showerror("ClipCrop", f"That isn't valid JSON:\n{e}")
            return
        self.pph.set("")
        self.paste.pack_forget()
        self._import(items, errs, "pasted JSON")

    # ================= actions =================
    def make_selected(self):
        ids = self.sel()
        if not ids:
            messagebox.showinfo("ClipCrop", "Select one or more reels first (or use Make all new).")
            return
        self.app.run_make(ids)

    def make_all(self):
        ids = pipeline.new_ids()
        if not ids:
            self.app.toast("No new scripts - load or paste some first.")
            return
        self.app.run_make(ids)

    def upload(self):
        self.app.pages["settings"].close()  # a mode he changed a moment ago counts too
        ids, up = self.sel() or pipeline.made_ids(), self.app.cfg["upload"]
        todo = uploader.ready(ids, library.load_state())
        if up["mode"] != "manual" and todo:
            if not self._sure(todo, up):
                return
            ids = todo  # exactly what he said yes to
        self.app.run_job("Uploading…", pipeline.upload_many, ids, self.app.log)

    def _sure(self, ids, up):
        """Posting can't be taken back quietly: name the reels and ask first."""
        hooks = {s["id"]: s["hook"] for s in library.load_scripts()}
        n = f"{len(ids)} reel{'s' if len(ids) > 1 else ''}"
        now = up["mode"] == "publish_now"
        text = (f"Are you sure? This posts {n} on your Facebook Page now, for everyone to see." if now else
                f"Are you sure? This schedules {n} on your Facebook Page. They go online by themselves at your post times "
                f"({', '.join(up['post_times'])}).")
        if not self.sel():
            text += "\n\nYou didn't select any, so this is every reel that is made."
        text += "\n\n" + "\n".join(f"•  {hooks.get(i, i)}" for i in ids[:8])
        if len(ids) > 8:
            text += f"\n… and {len(ids) - 8} more"
        return messagebox.askyesno("ClipCrop", text, icon="warning", default="no")

    def delete(self):
        ids = self.sel()
        if ids and messagebox.askyesno("ClipCrop", f"Delete {len(ids)} script(s) from the list?\n\nStudio reels among them leave "
                                                  "the Studio too: their folders go to the Recycle Bin.\n"
                                                  "Videos already in the output folder are kept."):
            self.app.pages["studio"].remove(ids)
            self.refresh()
