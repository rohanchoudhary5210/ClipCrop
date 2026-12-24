"""One template of the Edit footage page: see what it says, change it, delete it."""
import tkinter as tk
from tkinter import messagebox, ttk

from core.footage import looks, templates

from .widgets import C, Btn, ScrollFrame, Seg, label, text_box

OWN = "its own numbers"  # a studied style can have a look that has no name
LONG = (("story", "Story, one line for each part"), ("order", "Order of the shots"), ("rhythm", "Rhythm"), ("moves", "Camera moves"),
        ("cuts", "Transitions"), ("speed", "Speed"), ("note", "What is written, where and when"), ("sound", "The clips' own sound"), ("music", "Music"))


def _numbers(text, what):
    try:
        return [int(x) if x == int(x) else x for x in map(float, text.replace(",", " ").split())]
    except (ValueError, OverflowError):  # OverflowError: "inf"
        raise ValueError(f"{what}: write only numbers with spaces between them, such as 4 1 1 2")


class TemplateWindow(tk.Toplevel):
    def __init__(self, page, t, on_save, on_delete):
        """on_save(the saved template), on_delete(this window)."""
        super().__init__(page, bg=C["card"])
        self.t, self.on_save = t, on_save
        self.title("Template")
        self.geometry("760x780")
        self.minsize(620, 420)
        self.transient(page.winfo_toplevel())
        self.bind("<Escape>", lambda e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        foot = tk.Frame(self, bg=C["card"])
        foot.pack(side="bottom", fill="x", padx=20, pady=14)
        self.save_btn = Btn(foot, "Save" if t.get("mine") else "Save as my own copy", self.save, kind="primary")
        self.save_btn.pack(side="right")
        Btn(foot, "Close", self.close).pack(side="right", padx=(0, 8))
        self.delete_btn = Btn(foot, "Delete", lambda: on_delete(self), kind="danger", icon="delete")
        if t.get("mine"):
            self.delete_btn.pack(side="left")
        else:
            label(foot, "Came with ClipCrop: it stays as it is.", muted=True, size=9).pack(side="left")
        area = ScrollFrame(self)
        area.pack(fill="both", expand=True, padx=(20, 6), pady=(14, 0))
        self.form = area.inner
        self.vars = {k: tk.StringVar(self, v) for k, v in (
            ("name", t["name"]), ("about", t["about"]), ("shape", t["shape"]), ("seconds", " ".join(map(str, t["seconds"]))),
            ("beats", " ".join(map(str, t["beats"]))), ("look", t["look"] if isinstance(t["look"], str) else OWN), ("style", t["text"]["style"]))}
        self.boxes = {}
        entry = lambda parent, k: ttk.Entry(parent, textvariable=self.vars[k])
        choice = lambda parent, k, values: ttk.Combobox(parent, textvariable=self.vars[k], values=values, state="readonly", width=16)
        self._field("Name", entry, "name")
        self._field("What it feels like", entry, "about")
        self._field("Shape", lambda p, k: Seg(p, [("9:16", "Reel 9:16"), ("16:9", "Wide 16:9")], self.vars[k], small=True), "shape", fill="none")
        self._field("Shortest and longest video, in seconds", entry, "seconds")
        self._field("Length of the shots in beats, in order", entry, "beats")
        self._field("Colours", choice, "look", list(looks.LOOKS) + ([OWN] if self.vars["look"].get() == OWN else []), fill="none")
        self._field("Text style", choice, "style", list(looks.TEXTS), fill="none")
        for k, title in LONG:
            value = t["text"]["note"] if k == "note" else "\n".join(t["story"]) if k == "story" else t[k]
            self.boxes[k] = self._field(title, text_box, min(sum(len(line) // 90 + 1 for line in value.split("\n")), 9))
            self.boxes[k].insert("1.0", value)
        self.before = self._typed()

    def _field(self, title, make, *args, fill="x"):
        label(self.form, title, muted=True, size=9).pack(anchor="w", pady=(0, 3))
        w = make(self.form, *args)
        w.pack(anchor="w", fill=fill, pady=(0, 11), padx=(0, 8))
        return w

    def _typed(self):
        return {k: v.get().strip() for k, v in self.vars.items()} | {k: b.get("1.0", "end").strip() for k, b in self.boxes.items()}

    def changed(self):
        """The template as it is in the form, checked. Raises ValueError."""
        f = self._typed()
        if not self.t.get("mine") and f["name"] == self.t["name"]:
            f["name"] += " (mine)"  # two with the same name can't be told apart in the list
        return templates.check(dict(
            self.t, **{k: f[k] for k in ("name", "shape") + templates.WORDS}, story=[s.strip() for s in f["story"].splitlines() if s.strip()],
            seconds=sorted(_numbers(f["seconds"], "Seconds")), beats=_numbers(f["beats"], "Length of the shots"),
            look=self.t["look"] if f["look"] == OWN else f["look"], text=dict(self.t["text"], style=f["style"], note=f["note"])))

    def save(self):
        try:
            saved = templates.save(self.changed(), self.t["id"] if self.t.get("mine") else None)
        except (ValueError, OSError) as e:
            messagebox.showerror("ClipCrop", f"Not saved yet.\n\n{e}", parent=self)
            return
        self.destroy()
        self.on_save(saved)

    def close(self):
        if self._typed() == self.before or messagebox.askyesno("ClipCrop", "Close without saving your changes?", parent=self):
            self.destroy()
