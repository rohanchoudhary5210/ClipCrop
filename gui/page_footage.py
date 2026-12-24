"""Edit footage page: his own clips, a template and music. The AI plans the edit, ClipCrop makes the video. It also studies a video
he likes and keeps its style as a template."""
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core import ai_agent, paths
from core.footage import edit, jobs, media, plan, study, templates
from core.studio import sounds

from .common import AUDIO_TYPES, BgFiles, absp
from .template_window import TemplateWindow
from .widgets import C, F, Btn, Card, HScroll, Seg, label, text_box

NEW, AI, NONE, FILE = "A new video", "The AI chooses", "No music", "Choose a file…"
LENGTHS = {"As in the template": None, "15 seconds": 15, "30 seconds": 30, "45 seconds": 45, "60 seconds": 60, "90 seconds": 90, "3 minutes": 180}
COLOURS = {"vivid": ("#e4572e", "#f3a712", "#2e9e8f"), "teal-orange": ("#d9803f", "#1f6f78", "#e9c08c"), "film": ("#8d7b5a", "#5c6b5e", "#bfa77a"),
           "natural": ("#6d8b5a", "#7f9fbd", "#c5ad86"), "warm": ("#c9793a", "#a4503a", "#e2b878"), "moody": ("#2f4a57", "#5a7480", "#84513f"),
           "cool": ("#4a6fa5", "#7fa3c7", "#33485f"), "golden": ("#d99a2b", "#9c5a1e", "#f0cd7a"), "faded": ("#a39a8c", "#7f8a86", "#c9beb0"),
           "bw": ("#8a8a8d", "#4c4c4f", "#c4c4c6")}
STUDY = ("Cuts and rhythm", "Camera moves and speed", "Transitions", "Colours", "Text on screen", "Music and beat", "Story and order of shots")
TW, TH = 172, 78


class Clips(BgFiles):
    """The strip of chosen files. How many there are is said above it: beside it there is no room in a small window."""

    def __init__(self, parent, app, said):
        self.said = said
        super().__init__(parent, app)

    def render(self):
        super().render()
        self.info.pack_forget()
        n = len(self.files)
        self.said.configure(text=f"{n} clip{'' if n == 1 else 's'}" + (", the first 6 are shown" if n > 6 else "") if n else "Videos and photos")


class FootagePage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app, self.tiles, self.template = app, {}, templates.READY[0]["id"]
        self._proc, self._busy, self._stopped, self._jobs, self.video = None, False, False, {}, None
        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", padx=24, pady=(18, 10))
        label(head, "Edit footage", size=18, weight="bold").pack(anchor="w")
        label(head, "Your own clips, edited by the AI after a template. The clips stay on this PC: the AI only gets small pictures of them.",
              muted=True).pack(anchor="w")
        self._templates().pack(fill="x", padx=24)
        self._choices().pack(fill="x", padx=24, pady=(12, 0))
        self._work().pack(fill="both", expand=True, padx=24, pady=(12, 16))
        self.show_templates()
        self.refresh()

    # ---- templates ----
    def _templates(self):
        k = Card(self, pad=14)
        top = tk.Frame(k.body, bg=C["card"])
        top.pack(fill="x", pady=(0, 8))
        self.study_btn = Btn(top, "Study a style…", self.study, small=True, icon="add")
        self.study_btn.pack(side="right")
        self.open_btn = Btn(top, "View or edit", self.open_template, small=True, icon="edit")
        self.open_btn.pack(side="right", padx=8)
        label(top, "Template", size=11, weight="bold").pack(side="left")
        label(top, "Like a video? The AI takes it apart and keeps its style here.", muted=True, size=9).pack(side="right", padx=2)
        self.strip = HScroll(k.body, C["card"], TH + 74)
        self.strip.pack(fill="x")
        return k

    def show_templates(self):
        for w in self.strip.inner.winfo_children():
            w.destroy()
        self.tiles = {t["id"]: self._tile(t) for t in templates.every()}
        self.pick(self.template if self.template in self.tiles else templates.READY[0]["id"])

    def _tile(self, t):
        tile = tk.Frame(self.strip.inner, bg=C["card2"], cursor="hand2", takefocus=True, highlightthickness=2, highlightbackground=C["line"],
                        highlightcolor=C["fg"])
        tile.pack(side="left", padx=(0, 10), fill="y")
        cover = tk.Canvas(tile, width=TW, height=TH, bg=C["deep"], highlightthickness=0)
        cover.pack()
        poster = templates.picture(t)
        if poster:
            self.app.thumb(poster, TW, TH, lambda img: img and cover.winfo_exists() and cover.create_image(0, 0, image=img, anchor="nw"))
        self._rhythm(cover, t, 8 if poster else TH)
        foot = tk.Frame(tile, bg=C["card2"])
        foot.pack(fill="x", padx=8, pady=(6, 0))
        name = label(foot, t["name"] if len(t["name"]) < 24 else t["name"][:22] + "…")
        name.pack(side="left")
        if t.get("mine"):
            Btn(foot, "", lambda: self.delete(t["id"]), kind="quiet", small=True, icon="delete").pack(side="right")
        about = tk.Label(tile, text=t["about"] if len(t["about"]) < 74 else t["about"][:72] + "…", bg=C["card2"], fg=C["muted"], font=F(8), anchor="nw",
                         justify="left", wraplength=TW - 14)
        about.pack(fill="x", padx=8, pady=(0, 6))
        for w in (tile, cover, foot, name, about):
            w.bind("<Button-1>", lambda e: self.pick(t["id"]))
            w.bind("<Double-1>", lambda e: self.open_template())
        tile.bind("<Return>", lambda e: self.pick(t["id"]))
        return tile

    def _rhythm(self, cover, t, high):
        """The shots of the template as a row of blocks, as long as they are on screen."""
        colours = COLOURS.get(t["look"] if isinstance(t["look"], str) else "", COLOURS["natural"])
        x, unit = 0.0, TW / sum(t["beats"])
        for i, b in enumerate(t["beats"]):
            cover.create_rectangle(x, TH - high, x + b * unit - 2, TH, fill=colours[i % len(colours)], outline="")
            x += b * unit

    def pick(self, id_):
        self.template = id_
        for i, tile in self.tiles.items():
            tile.configure(highlightbackground=C["acc"] if i == id_ else C["line"])
        self.shape.set(templates.get(id_)["shape"])

    def open_template(self):
        """See, change or delete the picked one."""
        self.template_win = TemplateWindow(self, templates.get(self.template), self._saved, lambda win: self.delete(win.t["id"], win))

    def _saved(self, t):
        self.template = t["id"]
        self.show_templates()
        self.app.toast(f"Saved \"{t['name']}\"")

    def delete(self, id_, win=None):
        """win: the open window of this template."""
        name = templates.get(id_)["name"]
        if messagebox.askyesno("ClipCrop", f"Delete the template \"{name}\"? It goes to the Recycle Bin. Videos made with it stay.", parent=win or self):
            templates.delete(id_)
            if win:
                win.destroy()
            self.show_templates()

    # ---- clips, music, form ----
    def _choices(self):
        k = Card(self, pad=14)
        left, right = tk.Frame(k.body, bg=C["card"]), tk.Frame(k.body, bg=C["card"])
        right.pack(side="right", anchor="n")
        left.pack(side="left", fill="x", expand=True, anchor="n")
        top = tk.Frame(left, bg=C["card"])
        top.pack(fill="x", pady=(0, 8), padx=(0, 20))
        label(top, "Your clips", size=11, weight="bold").pack(side="left")
        Btn(top, "Clear", lambda: self.clips.clear(), kind="quiet", small=True).pack(side="right")
        self.folder_btn = Btn(top, "Add a folder", self._add_folder, small=True, icon="folder")
        self.folder_btn.pack(side="right", padx=(0, 4))
        said = label(top, "", muted=True, size=9)
        said.pack(side="left", padx=8)
        self.clips = Clips(left, self.app, said)
        self.clips.pack(anchor="w")
        row = lambda text: (label(right, text, width=8).grid(row=right.grid_size()[1], column=0, sticky="w", pady=3), right.grid_size()[1] - 1)[1]
        n = row("Music")
        self.music = tk.StringVar(value=AI)
        self.music_box = ttk.Combobox(right, textvariable=self.music, state="readonly", width=36, postcommand=self.fill_music)
        self.music_box.grid(row=n, column=1, columnspan=2, sticky="w", pady=4)
        self.music_box.bind("<<ComboboxSelected>>", self._music_picked)
        self._tracks = {}
        self.fill_music()
        Btn(right, "Listen", self._listen, small=True, icon="volume").grid(row=n, column=3, padx=(8, 0))
        n = row("Shape")
        self.shape = tk.StringVar(value="9:16")
        Seg(right, [("9:16", "Reel 9:16"), ("16:9", "Wide 16:9")], self.shape, small=True).grid(row=n, column=1, sticky="w", pady=4)
        self.length = tk.StringVar(value=next(iter(LENGTHS)))
        ttk.Combobox(right, textvariable=self.length, values=list(LENGTHS), state="readonly", width=18).grid(row=n, column=2, sticky="e")
        self.own_sound = tk.BooleanVar(value=True)
        ttk.Checkbutton(right, text="Use the clips' own sound where it is nice (waves, laughter, talking)", variable=self.own_sound).grid(
            row=n + 1, column=1, columnspan=3, sticky="w", pady=(3, 0))
        return k

    def _add_folder(self):
        folder = filedialog.askdirectory(title="A folder with your clips", initialdir=paths.MY_CLIPS)
        if folder:
            found = jobs.expand([folder])
            self.clips.set(self.clips.files + [f for f in found if f not in self.clips.files])
            if not found:
                self.app.toast("No videos or photos in that folder.")

    def fill_music(self):
        self._tracks = {}
        for path, about in sounds.music():
            name = os.path.splitext(os.path.basename(path))[0].replace("-", " ")
            self._tracks[f"{name}  ·  {about}"[:70]] = path
        self.music_box.configure(values=[AI, NONE, FILE, *self._tracks])

    def _music_picked(self, _):
        if self.music.get() == FILE:
            path = filedialog.askopenfilename(title="Music", initialdir=paths.MUSIC, filetypes=AUDIO_TYPES)
            self.music.set(os.path.normpath(path) if path else AI)

    def picked_music(self):
        """What jobs.create wants."""
        m = self.music.get()
        return {AI: "", NONE: "none", FILE: ""}.get(m, self._tracks.get(m, m))

    def _listen(self):
        path = self.picked_music()
        if os.path.isfile(path):
            self.app.open_path(path)
        else:
            self.app.toast("Pick a music track first.")

    # ---- the AI ----
    def _work(self):
        k = Card(self, pad=14)
        row = tk.Frame(k.body, bg=C["card"])
        row.pack(fill="x")
        self.job, self.ask = tk.StringVar(value=NEW), tk.StringVar()
        self.job_box = ttk.Combobox(row, textvariable=self.job, state="readonly", width=24, postcommand=self.refresh)
        self.job_box.pack(side="left", padx=(0, 10))
        self.job_box.bind("<<ComboboxSelected>>", self._job_picked)
        self.asks = label(row, "")
        self.asks.pack(side="left", padx=(0, 8))
        self.go = Btn(row, "Edit my video", self.toggle, kind="primary")
        self.go.pack(side="right")
        self.watch_btn = Btn(row, "Watch", lambda: self.app.pages["videos"].play(self.video), icon="play")
        self.ask_box = ttk.Entry(row, textvariable=self.ask)
        self.ask_box.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.ask_box.bind("<Return>", lambda e: self._busy or self.toggle())
        row = tk.Frame(k.body, bg=C["card"])
        row.pack(fill="x", pady=(8, 0))
        p = self.app.pages["prompt"]  # one choice of AI for the whole program
        self.agent_box, self.model_box, self.effort_box = (self._same(row, box, var, width, picked) for box, var, width, picked in (
            (p.agent_box, p.agent, 14, p._agent_picked), (p.model_box, p.model, 18, p._model_picked), (p.effort_box, p.effort, 17, p._model_picked)))
        label(row, "The same choice as on Write scripts", muted=True, size=9).pack(side="left")
        self.log = text_box(k.body, 4, mono=True)
        self.log.tag_configure("hint", foreground=C["muted"])
        self.log.insert("1.0", "What the AI is doing shows up here.\n", "hint")
        self.log.pack(fill="both", expand=True, pady=(8, 0))
        return k

    def _same(self, row, theirs, var, width, picked):
        box = ttk.Combobox(row, textvariable=var, state="readonly", width=width, postcommand=lambda: box.configure(values=theirs.cget("values")))
        box.pack(side="left", padx=(0, 8))
        box.bind("<<ComboboxSelected>>", picked)
        return box

    def refresh(self):
        """The videos that can be changed, the newest first."""
        self._jobs = {}
        for folder, job in jobs.every():
            if job.get("video") and os.path.exists(job["video"]):
                self._jobs.setdefault(os.path.splitext(os.path.basename(job["video"]))[0], folder)
        self.job_box.configure(values=[NEW, *self._jobs])
        if self.job.get() not in self._jobs:
            self.job.set(NEW)
        self._job_picked()

    def _job_picked(self, _=None):
        folder = self._jobs.get(self.job.get())
        self.asks.configure(text="What should change?" if folder else "What is it about?")
        if not self._busy:
            self.go.configure(text="Change it with AI" if folder else "Edit my video")
        self.video = jobs.load(folder)["video"] if folder else None
        if folder:
            self.watch_btn.pack(side="right", padx=(0, 8), after=self.go)
        else:
            self.watch_btn.pack_forget()

    def running(self):
        return self._busy

    def close(self):
        """ClipCrop is closing."""
        self._stopped = True
        if self._proc:
            ai_agent.stop(self._proc)

    def _say(self, text):
        self.app.call(lambda: (self.log.insert("end", text + "\n"), self.log.see("end")))

    def toggle(self):
        if self._busy:
            self.close()
            self.go.configure(text="Stopping…")
            return
        ask, folder = self.ask.get().strip(), self._jobs.get(self.job.get())
        if folder and not ask:
            self.app.toast("Write what should change, for example: a slower start, and the sunset last.")
            return
        if not folder and not self.clips.files:
            self.clips.add()
            return
        chosen = None if folder else ([absp(f) for f in self.clips.files], templates.get(self.template), self.picked_music(), ask, self.shape.get(),
                                      LENGTHS[self.length.get()], self.own_sound.get())
        self._start(lambda: self._edit(folder, chosen, ask))

    def study(self):
        if self._busy:
            self.app.toast("The AI is still working. Wait for it, or press Stop.")
            return
        video = filedialog.askopenfilename(title="A video whose style you like", filetypes=[
            ("Videos", " ".join("*" + e for e in media.VIDEOS)), ("All files", "*.*")])
        if video:
            self._ask_study(os.path.normpath(video))

    def _ask_study(self, video):
        """What should the AI look at most in this video? Nothing chosen = everything."""
        win = self.study_win = tk.Toplevel(self)
        win.title("Study a style")
        win.configure(bg=C["card"])  # the tick boxes are painted in it
        win.transient(self.winfo_toplevel())
        win.bind("<Escape>", lambda e: win.destroy())
        body = tk.Frame(win, bg=C["card"])
        body.pack(fill="both", expand=True, padx=20, pady=16)
        label(body, "What should the AI study in this video?", size=12, weight="bold").pack(anchor="w")
        label(body, os.path.basename(video), muted=True, size=9, wraplength=440).pack(anchor="w", pady=(2, 10))
        self.study_ticks = {name: tk.BooleanVar(win, value=False) for name in STUDY}
        for name, var in self.study_ticks.items():
            ttk.Checkbutton(body, text=name, variable=var).pack(anchor="w", pady=1)
        label(body, "Anything specific? For example: how the text appears on the beat").pack(anchor="w", pady=(12, 4))
        self.study_words = tk.StringVar(win)
        box = ttk.Entry(body, textvariable=self.study_words, width=60)
        box.pack(fill="x")
        label(body, "Leave it all empty to study everything.", muted=True, size=9).pack(anchor="w", pady=(6, 14))

        def start(_=None):
            if self._busy:  # an edit was started while this window was open
                self.app.toast("The AI is still working. Wait for it, or press Stop.")
                return
            parts, words = [n for n, v in self.study_ticks.items() if v.get()], self.study_words.get().strip()
            win.destroy()
            self._start(lambda: self._study(video, parts, words))
        self.study_go = Btn(body, "Study it", start, kind="primary")
        self.study_go.pack(side="right")
        Btn(body, "Cancel", win.destroy).pack(side="right", padx=(0, 8))
        box.bind("<Return>", start)
        box.focus_set()

    def _start(self, work):
        """Run work in the background. It returns what to do on the page when it is done."""
        self._busy, self._stopped, self._proc = True, False, None
        self.go.configure(text="Stop")
        self.log.delete("1.0", "end")

        def job():
            after = None
            try:
                after = work()
            except Exception as e:  # noqa: BLE001 - said on the page; the page must work again whatever it was
                if not self._stopped:
                    self._say(f"It didn't work: {e}")
            self.app.call(lambda: self._done(after))
        threading.Thread(target=job, daemon=True).start()

    def _done(self, after):
        self._busy, self._proc = False, None
        if self._stopped:
            self._say("Stopped.")
        elif after:
            after()
        self._job_picked()

    def _run_ai(self, request, kind):
        agent, model, effort = self.app.pages["prompt"].ai
        if self._stopped:
            return False
        self._say(f"{ai_agent.NAMES[agent]} is working (this can take several minutes)…")

        def keep(proc):
            self._proc = proc
            if self._stopped:  # pressed while it was starting
                ai_agent.stop(proc)
        return ai_agent.run(agent, request, False, self._say, keep, studio=kind, model=model, effort=effort)

    def _edit(self, folder, chosen, ask):
        new = folder is None
        if new:
            folder = jobs.create(*chosen)
            jobs.look(folder, self._say)
        written = lambda name: os.path.getmtime(name) if name and os.path.exists(name) else 0
        plan_file, before = os.path.join(folder, "edit.json"), written(jobs.load(folder).get("video"))
        wrote = written(plan_file)
        self._run_ai(f'"{folder}". ' + (f"Rohan says about it: {ask}" if ask else "Rohan didn't add anything.") if new else
                     f'"{folder}". The video exists already. Rohan asks for this change: {ask}', "footage")
        if self._stopped:
            return None
        if written(plan_file) > wrote and written(jobs.load(folder).get("video")) < written(plan_file):
            try:  # the AI stopped before it made the video of its last plan
                edit.make(folder, self._say)
            except plan.Wrong as e:
                self._say(f"The plan can't work yet:\n{e}")
        video = jobs.load(folder).get("video")
        if written(video) <= before:
            self._say("It didn't finish. Press the button to try again.")
            return None

        def show():
            self._say(f"Ready: {video}")
            self.ask.set("")
            self.job.set(os.path.splitext(os.path.basename(video))[0])
            self.refresh()
        return show

    def _study(self, video, parts, words):
        before = {t["id"] for t in templates.mine()}
        folder = study.look(video, self._say)
        self._run_ai(f'"{folder}".' + (f" Rohan wants you to study above all: {', '.join(parts)}." if parts else "")
                     + (f" Rohan says about it: {words}" if words else ""), "style")
        new = [t for t in templates.mine() if t["id"] not in before]
        if not new and not self._stopped and os.path.exists(os.path.join(folder, "template.json")):
            new = [study.keep(folder)]
        if not new:
            self._say("It didn't finish. Try again.")
            return None

        def show():
            self._say(f"Kept as the template \"{new[0]['name']}\".")
            self.template = new[0]["id"]
            self.show_templates()
        return show
