"""Write scripts (make reels with an AI agent, or the AI prompt builder) and Help pages."""
import threading
import tkinter as tk
from tkinter import ttk

from core import ai_agent

from .widgets import C, TEMPLATE_MANY_TEXT, Btn, Card, ScrollFrame, label, text_box


def build_prompt(niche, count, language, tone):
    lang_note = " Write the spoken text in Devanagari script." if language.lower() == "hindi" else ""
    return (f"Write {count} Instagram/Facebook reel scripts about: {niche}.\n"
            f"Language: {language}. Tone: {tone}.{lang_note}\n"
            "Each script: 20-35 seconds of speech (60-90 words), a strong scroll-stopping hook as the first line, "
            "a list or curiosity format, simple spoken words, no emojis in spoken text. Every script must be different.\n"
            "\"keywords\" are 2-3 word English stock-video searches.\n"
            "Return ONLY a JSON array, no other text:\n"
            '[{"hook":"...","lines":["...","...","..."],"cta":"...",'
            '"keywords":["...","..."],"caption":"post caption with #hashtags"}]')


class PromptPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", padx=24, pady=(18, 12))
        label(head, "Write scripts with AI", size=18, weight="bold").pack(anchor="w")
        label(head, "Let an AI make the reels for you, or copy a prompt and paste the reply into Batch",
              muted=True).pack(anchor="w")

        self._agent_card()

        k = Card(self, "Or copy a prompt into any chatbot")
        k.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        form = tk.Frame(k.body, bg=C["card"])
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        self.niche = tk.StringVar(value="game development tips for beginners")
        self.count = tk.StringVar(value="10")
        self.lang = tk.StringVar(value="English")
        self.tone = tk.StringVar(value="energetic, curious")
        for r, (lbl, var, ch) in enumerate([
                ("Topic / niche", self.niche, None), ("How many scripts", self.count, ["5", "7", "10", "14", "21", "30"]),
                ("Language", self.lang, ["English", "Hindi", "Hinglish"]),
                ("Tone", self.tone, ["energetic, curious", "funny, meme-style", "calm, informative", "motivational"])]):
            label(form, lbl, width=18).grid(row=r, column=0, sticky="w", pady=5)
            w = ttk.Combobox(form, textvariable=var, values=ch) if ch else ttk.Entry(form, textvariable=var)
            w.grid(row=r, column=1, sticky="ew", pady=5)
            var.trace_add("write", lambda *a: self.refresh_prompt())
        label(k.body, "Prompt", muted=True, size=9).pack(anchor="w", pady=(14, 2))
        self.box = text_box(k.body, 9, mono=True)
        self.box.pack(fill="both", expand=True)
        b = tk.Frame(k.body, bg=C["card"])
        b.pack(fill="x", pady=(10, 0))
        Btn(b, "Copy prompt", lambda: app.copy(self.box.get("1.0", "end").strip(), "Prompt copied - paste it into "
                                                                                     "ChatGPT or Claude"),
            kind="primary").pack(side="left")
        Btn(b, "Paste the reply into Batch", lambda: (app.show("batch"), app.pages["batch"].toggle_paste()), icon="paste"
            ).pack(side="left", padx=6)
        Btn(b, "Copy JSON template", lambda: app.copy(TEMPLATE_MANY_TEXT, "JSON template copied"), icon="copy").pack(side="right")
        self.refresh_prompt()

    def _agent_card(self):
        """Type a request, pick Claude Code or Antigravity: it writes the scripts and makes the reels by itself."""
        k = Card(self, "Make reels with AI")
        k.pack(fill="x", padx=24, pady=(0, 12))
        label(k.body, "The AI writes the scripts and makes the videos by itself (it follows AGENTS.md). "
                      "Uses your Claude or Antigravity plan. Nothing is posted.", muted=True, size=9).pack(anchor="w")
        row = tk.Frame(k.body, bg=C["card"])
        row.pack(fill="x", pady=(8, 0))
        found = [a for a in ai_agent.NAMES if ai_agent.find(a)]
        names = [ai_agent.NAMES[a] for a in ai_agent.NAMES]
        self.agent = tk.StringVar(value=ai_agent.NAMES[found[0]] if found else names[0])
        ttk.Combobox(row, textvariable=self.agent, values=names, state="readonly", width=14).pack(side="left")
        self.request = tk.StringVar(value="3 Hinglish reels explaining MCP")
        ttk.Entry(row, textvariable=self.request).pack(side="left", fill="x", expand=True, padx=8)
        self.coded = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="Coded animations", variable=self.coded).pack(side="left", padx=(0, 8))
        self.go = Btn(row, "Make with AI", self._agent_toggle, kind="primary")
        self.go.pack(side="left")
        row2 = tk.Frame(k.body, bg=C["card"])
        row2.pack(fill="x", pady=(6, 0))
        self.studio, self.live = tk.BooleanVar(value=False), tk.BooleanVar(value=True)
        ttk.Checkbutton(row2, text="Studio reel (HyperFrames, edit it yourself)", variable=self.studio,
                        command=self._studio_switch).pack(side="left")
        self.live_box = ttk.Checkbutton(row2, text="Live dekho", variable=self.live, state="disabled")
        self.live_box.pack(side="left", padx=(12, 0))
        self.open_studio = Btn(row2, "Studio mein kholo", self._studio_open)
        self.agent_log = text_box(k.body, 7, mono=True)
        self.agent_log.pack(fill="x", pady=(8, 0))
        self._proc, self._session, self._studio_url = None, None, None

    def _studio_switch(self):
        self.live_box.configure(state="normal" if self.studio.get() else "disabled")

    def _studio_open(self):
        from core.studio import server
        if self._session is None:
            return
        if not self._studio_url:
            self._studio_url = server.serve(self._session)
        server.open_window(self._studio_url)

    def _studio_event(self, e):
        if e["type"] == "log":
            self._agent_say(e["text"])
        elif e["type"] == "state" and e["state"] in ("done", "failed", "stopped"):
            self._agent_done(e["state"] == "done")
            self.open_studio.pack(side="left", padx=(12, 0))
        elif e["type"] == "rendered":
            self._agent_say(f"Video taiyaar: {e['video']}")

    def _studio_start(self, agent, req):
        from core.studio.session import Session
        self._session, self._studio_url = Session(agent, req, self.live.get()), None
        self._session.subscribe(lambda e: self.app.call(lambda e=e: self._studio_event(e)))
        self._proc = self._session  # Stop stops the session
        self._session.start()
        if self.live.get():
            self._studio_open()

    def _agent_say(self, msg):
        self.agent_log.insert("end", msg + "\n")
        self.agent_log.see("end")

    def _agent_toggle(self):
        if self._proc is not None:  # running: Stop
            if self._session is not None and self._proc is self._session:
                self._session.stop()
                return
            ai_agent.stop(self._proc)
            self._agent_say("Stopped.")
            return
        req = self.request.get().strip()
        if not req:
            return
        agent = next(a for a, n in ai_agent.NAMES.items() if n == self.agent.get())
        self.agent_log.delete("1.0", "end")
        self._agent_say(f"{ai_agent.NAMES[agent]} is working on: {req}  (this can take several minutes)")
        self.go.configure(text="Stop")
        self.open_studio.pack_forget()
        if self.studio.get():
            self._studio_start(agent, req)
            return
        self._proc = False  # running, process not started yet
        say = lambda m: self.app.call(lambda m=m: self._agent_say(m))

        def keep(proc):
            self._proc = proc

        def work():
            try:
                ok = ai_agent.run(agent, req, self.coded.get(), say, keep)
            except Exception as e:  # e.g. the agent couldn't start
                say(f"Couldn't run {ai_agent.NAMES[agent]}: {e}")
                ok = False
            self.app.call(lambda: self._agent_done(ok))

        threading.Thread(target=work, daemon=True).start()

    def _agent_done(self, ok):
        self._proc = None
        self.go.configure(text="Make with AI")
        self._agent_say("Finished - your new reels are in the output folder." if ok else "It didn't finish.")
        self.app.pages["batch"].refresh_if_changed()
        self.app.refresh_recent()

    def refresh_prompt(self):
        self.box.delete("1.0", "end")
        self.box.insert("1.0", build_prompt(self.niche.get(), self.count.get(), self.lang.get(), self.tone.get()))


HELP = [
    ("Start here", """\
ClipCrop makes reels in two ways. Pick the one that fits what you have:
  •  Faceless: you have only a script. ClipCrop speaks it with an AI voice and puts stock clips under it.
  •  Your own voice or video: you recorded yourself reading the script. ClipCrop cuts out the mistakes and repeats,
     keeps your best take of each line, and adds captions and music. See "Your recording" below.
Then press Make reel. The video lands in output\\ with a .txt (post caption) and a .srt (subtitles)."""),

    ("One reel  (New reel page)", """\
1.  Import script fills every frame at once: plain text (one line per frame) or JSON.
     Or click a frame and type. Add line adds a frame; the x on a frame removes it.
2.  Click a frame to set that part only: its own clip, where the clip starts, zoom, and under
     "More for this part": pause, voice speed, caption position, clip fit, captions on or off.
     Preview renders just that part.
3.  Look (right panel) is for the whole reel: voice, music, captions, background, post caption, quality.
     Saved style → Save keeps the look (e.g. "My brand") so you can apply it later.
4.  Make reel. Duplicate makes a copy to try a variation. Your work is saved automatically."""),

    ("Many reels  (Batch page)", """\
1.  Load a JSON file, a folder of .json files, or Paste JSON (Copy template shows the format).
2.  Click a reel to select it; click its box (or Ctrl+click) to select several.
3.  Style for selected: switch a row on (font, music, background…) and press Apply, or apply a Saved style.
4.  Make selected (or Make all new). The Preview tab plays a reel, copies its caption or remakes it.
No scripts yet? The Write scripts page builds a prompt for ChatGPT or Claude. Or let an AI agent do all of it:
see "Let an AI make many reels"."""),

    ("Your recording  (raw footage)", """Record yourself reading the script, line by line. Fluffed a line? Just say it again: the last take is kept.
1.  New reel page: write or import the script, then switch Faceless → Raw footage at the top.
2.  Look → Your recording → Choose your file, and pick a layout:
       My voice   only your voice (phone or PC mic is fine); clips play under it, as in faceless reels
       Me         you on camera, filling the frame
       Screen + face   a screen recording with a small webcam box, on a blurred background
       Split      screen on top, a separate face cam file below (Face cam offset fixes files that
                  didn't start together)
3.  ClipCrop listens to the recording (a minute or two the first time) and each frame shows "take found",
     "take 2 of 3" or ⚠ not found. Click a frame to see what was heard, switch takes, and move its
     Start / End by 0.1 s. Preview plays that part.
4.  Make reel. A line marked ⚠ is left out; ClipCrop asks first.
Needs the speech engine (requirements-raw.txt). In a JSON script the same settings are style keys:
mode "raw", recording, layout (voice/me/screen/split), facecam, facecam_offset."""),

    ("Let an AI make many reels  (Antigravity, Claude Code)", """\
Open this ClipCrop folder in Antigravity or Claude Code and ask, for example:
     "Make 7 reels about MCP for beginners, in Hinglish, energetic."
The agent reads AGENTS.md in this folder: it writes the scripts with whatever writing skills it has, saves them in
inbox\\, imports them and makes the videos. They appear on the Batch page, and the videos in output\\."""),

    ("Studio reels  (watch the AI build it, edit it yourself)", """\
On the Prompt page, in "Make reels with AI", tick Studio reel. The AI builds a HyperFrames project for each reel
(one scene per script part) and ClipCrop renders it into output\\ when the AI is done.
  •  Live dekho: a Studio window opens at once. Coloured arrows show which scene each AI helper is working on.
  •  Edit anything yourself in the Studio (text, colours, timing). Your edit pauses the AI; press Resume when done.
  •  Finish renders the reel again after your edits.
  •  Never press HyperFrames' Share button: it puts the video online."""),

    ("JSON format", """\
[{"hook": "...", "lines": ["...", "..."], "cta": "...", "keywords": ["..."], "caption": "...",
  "style": {"font": "Arial Black", "highlight_color": "3ECF8E", "music": "music/song.mp3"}}]
"style" is optional. Other keys: caption_size, caption_color, caption_y, caption_words_per_chunk,
caption_outline (0-16), caption_box (true/false), tts_engine (edge/piper/sapi), voice, voice_rate ("+8%"),
music_volume (0-1), visual_source (pexels/mixed/mine/color), clip_fit (fill/blur),
and for your own recording: mode, recording, layout, facecam, facecam_offset."""),

    ("Hindi and Hinglish", """\
Scripts in Devanagari automatically get the Hindi voice and Hindi font (Settings → Voice).
Hinglish in Roman letters ("ye kaam karta hai") does NOT switch on its own: the English voice will mangle it.
Set a Hindi voice for it in Look → Voice, or add  "style": {"tts_engine": "edge", "voice": "hi-IN-MadhurNeural"}.
Offline Hindi voices are on the Downloads page."""),

    ("Folders  (move them in Settings → Folders)", """\
output\\   finished reels, each with a .txt caption and a .srt subtitle file
music\\    background tracks; one is picked at random when a reel has no music of its own
clips\\    your own clips and photos
fonts\\    extra .ttf / .otf fonts (or use the Font button next to any font box)"""),

    ("Offline", """\
Voice: an offline voice (Downloads page) or the Windows voice. Background: your clips or Colour."""),

    ("Problems?", """\
•  Something won't work: Settings → Setup check.
•  A reel failed: the reason is in error.log in this folder. Run "ClipCrop.bat debug" to watch a console.
•  "No speech found in the recording": the mic wasn't recorded. Play the file and check you can hear yourself.
•  Slow or failing encode: set Settings → Video output → Encoder to CPU."""),
]


class HelpPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", padx=24, pady=(18, 12))
        label(head, "Help", size=18, weight="bold").pack(anchor="w")
        sf = ScrollFrame(self, bg=C["bg"])
        sf.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        for title, body in HELP:
            k = Card(sf.inner, None)
            k.pack(fill="x", pady=(0, 10))
            label(k.body, title, size=12, weight="bold").pack(anchor="w", pady=(0, 4))
            label(k.body, body, wraplength=900).pack(anchor="w", fill="x")
