"""Downloads: optional / required parts with a Download button, progress bar + percentage, no-internet popup."""
import threading
import tkinter as tk
from tkinter import messagebox

import requests

from core import downloads
from .widgets import C, F, ICONS, Btn, Card, ScrollFrame, icon_label, label

ACTION_W = 170  # fixed width of the right-hand column: the progress bar never runs into the button


class Row:
    def __init__(self, page, parent, comp, first):
        self.page, self.comp, self.cid = page, comp, comp["id"]
        if not first:
            tk.Frame(parent, bg=C["line"], height=1).pack(fill="x", padx=16)
        f = tk.Frame(parent, bg=C["card"])
        f.pack(fill="x", padx=16, pady=12)
        f.columnconfigure(1, weight=1)
        self.icon = icon_label(f, "download", 13, width=3, height=1)
        self.icon.grid(row=0, column=0, rowspan=2, sticky="nw", padx=(0, 14), ipady=5)

        top = tk.Frame(f, bg=C["card"])
        top.grid(row=0, column=1, sticky="w")
        label(top, comp["name"], size=11, weight="bold").pack(side="left")
        if comp.get("required"):
            tk.Label(top, text="Required", bg="#3a1f27", fg=C["red"], font=F(8, "bold"), padx=6).pack(side="left",
                                                                                                    padx=8)
        label(top, "   " + comp["size"], muted=True, size=9).pack(side="left")
        label(f, comp["desc"], muted=True, size=9).grid(row=1, column=1, sticky="w", pady=(2, 0))

        # progress line: [ bar ............ ]  42%   12 / 63 MB   (only while downloading)
        self.pline = tk.Frame(f, bg=C["card"])
        self.prog = tk.Canvas(self.pline, height=12, bg=C["card"], highlightthickness=0)
        self.prog.pack(side="left", fill="x", expand=True)
        self.prog.bind("<Configure>", lambda e: self._draw())
        self._frac = 0.0
        self.pct = tk.Label(self.pline, text="", bg=C["card"], fg="#ffffff", font=F(10, "bold"), width=5, anchor="e")
        self.pct.pack(side="left", padx=(10, 0))
        self.ptext = label(f, "", muted=True, size=9)

        act = tk.Frame(f, bg=C["card"], width=ACTION_W, height=36)
        act.grid(row=0, column=2, rowspan=3, sticky="ne", padx=(24, 0))
        act.grid_propagate(False)
        act.pack_propagate(False)
        self.act = act
        self.btn = Btn(act, "Download", lambda: page.start(self.cid), kind="primary" if comp.get("required") else "ghost",
                       icon="download")
        self.fill = self.btn.base
        self.done_lbl = label(act, "Installed", size=10)
        self.done_lbl.configure(fg=C["green"])
        self.use = None
        if self.cid.startswith("voice:") or self.cid == "piper":
            self.use = Btn(act, "Use as default", self.use_default, small=True)
        self.refresh()

    def refresh(self):
        ok = downloads.installed(self.cid)
        for w in (self.btn, self.done_lbl) + ((self.use,) if self.use else ()):
            w.pack_forget()
        self.done_lbl.configure(text="Installed", fg=C["green"])
        if not ok and self.comp.get("unavailable"):  # e.g. raw footage in the .exe: can't pip-install there
            self.icon.configure(text=ICONS["download"], bg=C["card2"], fg=C["muted"])
            self.act.configure(height=36)
            self.done_lbl.configure(text=self.comp["unavailable"], fg=C["muted"])
            self.done_lbl.pack(side="top", anchor="e")
        elif ok:
            self.icon.configure(text=ICONS["check"], bg=C["card2"], fg=C["green"])
            self.act.configure(height=64 if self.use else 36)
            self.done_lbl.pack(side="top", anchor="e")
            if self.use:
                self.use.pack(side="top", anchor="e", pady=(6, 0))
        else:
            self.icon.configure(text=ICONS["download"], bg=C["card2"], fg=C["fg2"])
            self.act.configure(height=36)
            self.btn.configure(text="Download", bg=self.fill)
            self.btn.enable(True)
            self.btn.pack(side="top", anchor="e")
        self.pline.grid_forget()
        self.ptext.grid_forget()

    def show_progress(self, frac, text):
        frac = max(min(frac, 1), 0)
        if not self.pline.winfo_manager():
            self.pline.grid(row=2, column=1, sticky="ew", pady=(10, 0))
            self.ptext.grid(row=3, column=1, sticky="w", pady=(3, 0))
            self.btn.enable(False)
        pct = int(frac * 100)
        self.btn.configure(text=f"Downloading {pct}%", bg=C["card2"], fg=C["fg"])
        self.btn.base = C["card2"]
        self.pct.configure(text=f"{pct}%")
        self.ptext.configure(text=text)
        self._frac = frac
        self._draw()

    def _draw(self):
        p = self.prog
        p.delete("all")
        w = p.winfo_width()
        if w < 20:
            return
        p.create_line(6, 6, w - 6, 6, fill="#2f343f", width=12, capstyle="round")
        if self._frac > 0:
            p.create_line(6, 6, 6 + self._frac * (w - 12), 6, fill=C["acc"], width=12, capstyle="round")

    def use_default(self):
        name = "en_US-ryan-medium" if self.cid == "piper" else self.cid[6:]
        key = "piper_model_hi" if name.startswith("hi_") else "piper_model"
        s = self.page.app.pages["settings"]
        s.vars[key].set(f"tools/piper/{name}.onnx")
        s.engine.set("piper")
        disp = downloads.VOICES.get(name, (name,))[0]
        self.page.app.toast(f"{disp} is now the default offline {'Hindi' if key.endswith('hi') else 'English'} "
                            "voice")


class DownloadsPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app, self.busy = app, False
        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", padx=24, pady=(18, 12))
        t = tk.Frame(head, bg=C["bg"])
        t.pack(side="left")
        label(t, "Downloads", size=18, weight="bold").pack(anchor="w")
        label(t, "Extra parts ClipCrop can download when you need them. Needs internet",
              muted=True).pack(anchor="w")
        Btn(head, "Refresh", self.refresh, kind="quiet", icon="refresh").pack(side="right")
        self.summary = label(head, "", muted=True, size=9)
        self.summary.pack(side="right", padx=12)
        sf = ScrollFrame(self, bg=C["bg"])
        sf.pack(fill="both", expand=True, padx=(24, 12), pady=(0, 12))
        self.rows, groups = {}, {}
        for comp in downloads.COMPONENTS:
            g = comp["group"]
            if g not in groups:
                label(sf.inner, g, size=11, weight="bold", bg=C["bg"]).pack(anchor="w", pady=(6 if groups else 0, 6))
                card = Card(sf.inner, None, pad=0)
                card.pack(fill="x", pady=(0, 14), padx=(0, 10))
                groups[g] = [card.body, True]
            body, first = groups[g]
            self.rows[comp["id"]] = Row(self, body, comp, first)
            groups[g][1] = False
        self._summary()

    def _summary(self):
        n = sum(downloads.installed(c) for c in self.rows)
        self.summary.configure(text=f"{n} of {len(self.rows)} installed")

    def refresh(self):
        for r in self.rows.values():
            r.refresh()
        self._summary()
        self.app.update_download_badge()

    def start(self, cid):
        if self.busy:
            messagebox.showinfo("ClipCrop", "Another download is running - please wait for it to finish.")
            return
        if not downloads.online():
            self.no_internet()
            return
        chain = [cid]
        comp = self.rows[cid].comp
        if comp.get("needs") and not downloads.installed(comp["needs"]):
            chain.insert(0, comp["needs"])  # e.g. a voice needs the voice engine first
        self.busy = True
        for c in chain:
            self.rows[c].show_progress(0, "Starting…")

        def work():
            try:
                for c in chain:
                    downloads.install(c, lambda f, t, c=c: self.app.call(lambda: self.rows[c].show_progress(f, t)))
                self.app.call(lambda: self._finished(chain, None))
            except Exception as e:
                err = e
                self.app.call(lambda: self._finished(chain, err))
        threading.Thread(target=work, daemon=True).start()

    def _finished(self, chain, err):
        self.busy = False
        self.refresh()
        self.app.refresh_voices()
        if err is None:
            self.app.toast("Downloaded: " + ", ".join(self.rows[c].comp["name"] for c in chain))
            if "ffmpeg" in chain:
                self.app.recheck_system()
        elif isinstance(err, (requests.ConnectionError, requests.Timeout)) or not downloads.online():
            self.no_internet()
        else:
            messagebox.showerror("ClipCrop", f"The download failed:\n\n{str(err)[:300]}\n\nPlease try again.")

    def no_internet(self):
        messagebox.showwarning("No internet",
                               "You're not connected to the internet.\n\n"
                               "Connect to Wi-Fi or mobile data, then click Download again.")
