"""The tutorial: a small card that walks over ClipCrop's own pages and outlines the part it talks about."""
import tkinter as tk
from typing import Callable, NamedTuple

from core import config, paths

from .widgets import C, F, Btn, label

GAP = 14  # pixels between the card and what it points at
WIDTH = 380


class Step(NamedTuple):
    page: str
    title: str
    text: str
    target: Callable = lambda app: None  # the widget to outline
    mode: str = "ai"  # which way "Make reels with AI" is switched
    big: bool = False  # the target fills the page: the card sits on top of it


STEPS = [
    Step("create", "Welcome to ClipCrop",
         "A short tour of how a reel gets made. Nothing is made or posted while you look around.\n\n"
         "You can start it again any time: Tutorial, in the menu on the left."),
    Step("prompt", "Let the AI make it",
         "The easiest way to a reel. There are two ways to do it:\n\n"
         "AI voice: you type a topic, the AI does everything.\n"
         "My face and voice: you give a video of yourself talking, the AI builds the reel around it.\n\n"
         "No Claude Code or Antigravity on this PC? The Copy a prompt tab gives you a text for ChatGPT or any other chatbot.",
         lambda app: app.pages["prompt"].mode_switch),
    Step("prompt", "AI voice",
         "Type what you want, for example \"2 Hinglish reels about space\". Tick Studio reel below it for the best "
         "animation, and to be able to change the reel afterwards.\n\nVoice, above, is who speaks: Listen plays a sample.\n\n"
         "Then press Make with AI.",
         lambda app: app.pages["prompt"].request_box),
    Step("prompt", "My face and voice",
         "Choose one phone video of you talking, 20 to 35 seconds long. Hold the phone upright, keep your face in the "
         "middle, and pick a quiet, bright place.\n\nSaid a line wrong? Just say it again: the last one is used. "
         "Umms and long pauses are cut out for you.",
         lambda app: app.pages["prompt"].rec_btn, "me"),
    Step("prompt", "The options",
         "Watch live shows the Studio while the AI works.\nMusic, captions and the look can be changed for each reel.\n"
         "Fast is ready sooner, Best looks better.\nWhich AI, model and effort: the three lists above.",
         lambda app: app.pages["prompt"].live_box.master, "me"),
    Step("studio", "Change a finished reel",
         "Click a reel here, or under Recent reels on the left. Then:\n"
         "•  Drag, resize or retype anything you see.\n"
         "•  Click a scene's line at the bottom to change what is said (not in reels from your own recording).\n"
         "•  Or type to the AI what to change. Undo AI change takes it back.\n"
         "•  Finish makes the video again, with a .clcp file next to it. Open a file (top right) opens such a file, "
         "also one somebody sent you.",
         lambda app: app.pages["studio"].rows, big=True),
    Step("footage", "Edit your own clips",
         "For a trip or a day out: pick a template, add your clips and pick the music. The AI chooses the best moments and cuts them "
         "on the beat.\n\nSaw a video whose style you like? Study a style takes it apart and keeps the style here as a template.",
         lambda app: app.pages["footage"].strip),
    Step("create", "Make one yourself",
         "Prefer to do it by hand? Click a frame and type what is said in that part: the hook, the lines, the ending. "
         "The Look panel sets voice, music and captions.",
         lambda app: app.pages["create"].strip),
    Step("create", "Make reel",
         "ClipCrop speaks the words, adds clips, captions and music, and saves the video. Progress is shown at the "
         "bottom of the window.",
         lambda app: app.pages["create"].make_btn),
    Step("batch", "All your scripts",
         "Every script is listed here, with its video. Tick a few and press Make selected to make them in one go.\n\n"
         "Nothing is posted by itself: that needs Facebook set up in Settings, and you pressing Upload or schedule.",
         lambda app: app.pages["batch"].body, big=True),
    Step("videos", "Watch your videos",
         "Every finished video is here, the newest first. A click plays it inside ClipCrop.\n\n"
         "Open a video (top right) plays any other video from this PC. Edit this reel shows up when ClipCrop can change it.",
         lambda app: app.pages["videos"].covers, big=True),
    Step("settings", "Settings",
         "Voice, captions, folders and keys. What you change is saved by itself.\n\n"
         "Check setup, at the top right, shows if anything is missing on this PC.",
         lambda app: app.pages["settings"].nav["Voice"].master),
    Step("create", "That's all",
         "Your videos are saved in:\n{output}\n\nHelp, in the menu on the left, explains everything in more detail."),
]


class Tutorial:
    def __init__(self, app):
        self.app, self.i, self.target = app, 0, None
        self.was = (app._page, app.pages["prompt"].mode.get(), app.pages["prompt"].tab.get())
        self.edges = [tk.Frame(app, bg=C["acc"]) for _ in range(4)]
        self.card = tk.Frame(app, bg=C["card2"], highlightthickness=1, highlightbackground=C["muted"])
        body = tk.Frame(self.card, bg=C["card2"])
        body.pack(padx=18, pady=14)
        self.title = label(body, "", size=13, weight="bold")
        self.title.pack(anchor="w")
        self.text = label(body, "", wraplength=WIDTH - 36)
        self.text.configure(fg=C["fg2"])
        self.text.pack(anchor="w", pady=(6, 14))
        tk.Frame(body, bg=C["card2"], width=WIDTH - 36).pack()  # every step is equally wide
        row = tk.Frame(body, bg=C["card2"])
        row.pack(fill="x")
        self.count = label(row, "", muted=True, size=9)
        self.count.pack(side="left")
        self.next_btn = Btn(row, "Next", self.next, kind="primary", small=True)
        self.next_btn.pack(side="right")
        self.back_btn = Btn(row, "Back", self.back, small=True)
        self.back_btn.pack(side="right", padx=6)
        Btn(row, "Close", self.close, kind="quiet", small=True).pack(side="right")
        self._job = None
        self.show()

    def next(self):
        if self.i + 1 == len(STEPS):
            self.close()
        else:
            self.i += 1
            self.show()

    def back(self):
        if self.i:
            self.i -= 1
            self.show()

    def show(self):
        step = STEPS[self.i]
        if step.page == "studio":
            self.app.pages["studio"].show_list()  # an open editor would cover the card; it stays open behind the list
        self.app.show(step.page)
        self.app.pages["prompt"].show_tab("make")
        self.app.pages["prompt"].set_mode(step.mode)
        self.target = step.target(self.app)
        self.title.configure(text=step.title)
        self.text.configure(text=step.text.format(output=paths.OUTPUT))
        self.count.configure(text=f"{self.i + 1} of {len(STEPS)}")
        self.next_btn.configure(text="Next" if self.i + 1 < len(STEPS) else "Done")
        self.back_btn.enable(self.i > 0)
        self.app.update_idletasks()
        self._follow()

    def _follow(self):
        """Stay beside the target when the window is resized, and let go of it when he opens another page himself."""
        if self._job:
            self.app.after_cancel(self._job)
        self.place()
        self._job = self.app.after(250, self._follow)

    def place(self):
        app, step = self.app, STEPS[self.i]
        w, h = app.winfo_width(), app.winfo_height()
        cw, ch = self.card.winfo_reqwidth(), self.card.winfo_reqheight()
        x, y = (w - cw) // 2, (h - ch) // 2
        on = self.target is not None and app._page == step.page and self.target.winfo_exists()
        if on:
            tx, ty = self.target.winfo_rootx() - app.winfo_rootx(), self.target.winfo_rooty() - app.winfo_rooty()
            tw, th = self.target.winfo_width(), self.target.winfo_height()
            sides = ((3, th + 6, tx - 3, ty - 3), (3, th + 6, tx + tw, ty - 3), (tw + 6, 3, tx - 3, ty - 3), (tw + 6, 3, tx - 3, ty + th))
            for e, (ew, eh, ex, ey) in zip(self.edges, sides):
                e.place(x=ex, y=ey, width=ew, height=eh)
                e.lift()
            if step.big:
                x, y = w - cw - 40, h - ch - 40
            elif ty + th + GAP + ch <= h:  # below it, else above it, else beside it
                x, y = tx, ty + th + GAP
            elif ty - GAP - ch >= 0:
                x, y = tx, ty - GAP - ch
            else:
                x, y = tx + tw + GAP, ty
        else:
            for e in self.edges:
                e.place_forget()
        self.card.place(x=max(8, min(x, w - cw - 8)), y=max(8, min(y, h - ch - 8)))
        self.card.lift()

    def close(self):
        if self._job:
            self.app.after_cancel(self._job)
        for w in [*self.edges, self.card]:
            w.destroy()
        page, mode, tab = self.was
        self.app.pages["prompt"].set_mode(mode)
        self.app.pages["prompt"].show_tab(tab)
        if self.app._page == STEPS[self.i].page:  # else he went somewhere himself
            self.app.show(page)
        self.app.tutorial = None
        if not self.app.cfg.get("tutorial_seen"):
            self.app.cfg["tutorial_seen"] = True
            config.save_config(self.app.cfg)
