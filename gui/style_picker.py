"""Pick the look of a Studio reel from its posters."""
import tkinter as tk
from tkinter import ttk

from core.studio import styles

from .widgets import C, F, Btn, ScrollFrame, label

W, H, COLS = 232, 130, 4


class StylePicker(tk.Toplevel):
    def __init__(self, app, chosen, on_pick):
        """on_pick(look or None): None means the AI chooses."""
        super().__init__(app, bg=C["bg"])
        self.app, self.chosen, self.on_pick = app, chosen, on_pick
        self.title("Choose a look")
        self.geometry(f"{(W + 16) * COLS + 60}x760")
        self.transient(app)
        self.bind("<Escape>", lambda e: self.destroy())
        self.all, self.cells = styles.looks(), []
        bar = tk.Frame(self, bg=C["bg"])
        bar.pack(fill="x", padx=20, pady=14)
        label(bar, "Search").pack(side="left", padx=(0, 8))
        self.query = tk.StringVar()
        box = ttk.Entry(bar, textvariable=self.query)
        box.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self.query.trace_add("write", lambda *a: self.show())
        Btn(bar, "Let the AI choose", lambda: self.pick(None)).pack(side="right")
        self.area = ScrollFrame(self)
        self.area.pack(fill="both", expand=True, padx=(20, 6), pady=(0, 14))
        self.none = label(self.area.inner, "", muted=True)
        self._build()
        self.show()
        box.focus_set()

    def _build(self):
        """Every cell is made once; searching only lays them out again."""
        for look in self.all:
            on = look["id"] == (self.chosen or {}).get("id")
            cell = tk.Frame(self.area.inner, bg=C["card"], cursor="hand2", takefocus=True, highlightthickness=2,
                            highlightbackground=C["acc"] if on else C["line"], highlightcolor=C["fg"])
            pic = tk.Canvas(cell, width=W, height=H, bg=C["card2"], highlightthickness=0)
            pic.pack()
            name = label(cell, look["name"], size=10)
            uses = tk.Label(cell, text=look["uses"], bg=C["card"], fg=C["muted"], font=F(8), anchor="nw", justify="left",
                            wraplength=W - 12, height=2)
            name.pack(fill="x", padx=6, pady=(4, 0))
            uses.pack(fill="x", padx=6, pady=(0, 4))
            for w in (cell, pic, name, uses):
                w.bind("<Button-1>", lambda e, x=look: self.pick(x))
            cell.bind("<Return>", lambda e, x=look: self.pick(x))
            self.app.thumb(look["poster"], W, H, lambda img, c=pic: img and c.winfo_exists() and
                           c.create_image(0, 0, image=img, anchor="nw"))
            self.cells.append((look, cell))
        self.heads = {g: label(self.area.inner, g, size=11, weight="bold") for g in {x["group"] for x in self.all}}

    def show(self):
        words = self.query.get().lower().split()
        for w in [self.none] + list(self.heads.values()) + [c for _, c in self.cells]:
            w.grid_forget()
        row, col, group = 0, 0, None
        for look, cell in self.cells:
            text = f"{look['name']} {look['group']} {look['uses']} {look['id']}".lower()
            if not all(w in text for w in words):
                continue
            if look["group"] != group:
                group, col, row = look["group"], 0, row + 2
                self.heads[group].grid(row=row - 1, column=0, columnspan=COLS, sticky="w", pady=(12, 6))
            cell.grid(row=row, column=col, padx=(0, 12), pady=(0, 12), sticky="n")
            col += 1
            if col == COLS:
                col, row = 0, row + 1
        if group is None:
            self.none.configure(text="Nothing found. Try a word like news, tech or paper." if self.all else
                                "Get Lemo-Opuscar on the Downloads page first (group: Animation styles).")
            self.none.grid(row=0, column=0, columnspan=COLS, sticky="w", pady=20)
        self.area.to_top()

    def pick(self, look):
        self.destroy()
        self.on_pick(look)
