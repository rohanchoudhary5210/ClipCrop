"""Write scripts (make reels with an AI agent, or the AI prompt builder) and Help pages."""
import os
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from core import ai_agent, config, downloads, library, paths, style, tts

from .widgets import C, EDGE_VOICES, TEMPLATE_MANY_TEXT, Btn, Card, ScrollFrame, Seg, label, text_box

# online: only voices that read Hindi, Hinglish and English, the others send no sound for Devanagari. fill_voices adds the offline ones
AI_VOICES = {"": "AI chooses", **{v: name for v, name in EDGE_VOICES if style.speaks_hindi(v)}}

MODES = {  # what the card says, and what it asks the AI to begin with
    "ai": ("The AI writes the scripts and makes the videos by itself (it follows AGENTS.md). "
           "Uses your Claude or Antigravity plan. Nothing is posted.", "3 Hinglish reels explaining MCP"),
    "me": ("Choose a phone video of yourself talking (or only the sound). The AI makes one reel around your own words, "
           "voice and face. Nothing is posted.", "Make a reel from my recording"),
}


def build_prompt(niche, count, language, tone):
    lang_note = {"hindi": " Write the spoken text in Devanagari script.",
                 "hinglish": ' Write it in Roman letters, and add to every script: "style":{"tts_engine":"edge",'
                             '"voice":"hi-IN-MadhurNeural","voice_rate":"+15%"}.'}.get(language.lower(), "")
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

        self.tab = tk.StringVar(value="make")
        Seg(self, [("make", "Make with AI"), ("copy", "Copy a prompt")], self.tab, self.show_tab).pack(anchor="w", padx=24, pady=(0, 12))
        self.tabs = {"make": self._agent_card(), "copy": self._prompt_card()}
        self.show_tab()

    def show_tab(self, tab=None):
        self.tab.set(tab or self.tab.get())
        for name, card in self.tabs.items():
            if name == self.tab.get():
                card.pack(fill="both", expand=True, padx=24, pady=(0, 16))
            else:
                card.pack_forget()

    def _prompt_card(self):
        app = self.app
        k = Card(self, "Copy a prompt into any chatbot")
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
        b = tk.Frame(k.body, bg=C["card"])
        b.pack(side="bottom", fill="x", pady=(10, 0))  # before the text, so a small window can't push the buttons out
        self.copy_btn = Btn(b, "Copy prompt", lambda: app.copy(self.box.get("1.0", "end").strip(), "Prompt copied - paste it into "
                                                               "ChatGPT or Claude"), kind="primary")
        self.copy_btn.pack(side="left")
        Btn(b, "Paste the reply into Batch", lambda: (app.show("batch"), app.pages["batch"].toggle_paste()), icon="paste"
            ).pack(side="left", padx=6)
        Btn(b, "Copy JSON template", lambda: app.copy(TEMPLATE_MANY_TEXT, "JSON template copied"), icon="copy").pack(side="right")
        label(k.body, "Prompt", muted=True, size=9).pack(anchor="w", pady=(14, 2))
        self.box = text_box(k.body, 9, mono=True)
        self.box.pack(fill="both", expand=True)
        self.refresh_prompt()
        return k

    def _agent_card(self):
        """Type a request, pick Claude Code or Antigravity: it writes the scripts and makes the reels by itself."""
        k = Card(self, "Make reels with AI")
        self.mode = tk.StringVar(value="ai")
        top = tk.Frame(k.body, bg=C["card"])
        top.pack(fill="x", pady=(0, 8))
        self.mode_switch = Seg(top, [("ai", "AI voice"), ("me", "My face and voice")], self.mode,
                               lambda: self.set_mode(self.mode.get()))
        self.mode_switch.pack(side="left")
        self.voice_row = tk.Frame(top, bg=C["card"])
        self.voice_row.pack(side="left", padx=(16, 0))
        label(self.voice_row, "Voice").pack(side="left", padx=(0, 8))
        self.voice = tk.StringVar()
        self.voice_box = ttk.Combobox(self.voice_row, textvariable=self.voice, state="readonly", width=29, postcommand=self.fill_voices)
        self.fill_voices()
        self.voice_box.pack(side="left", padx=(0, 8))
        self.voice_box.bind("<<ComboboxSelected>>", self._voice_picked)
        self.hear_btn = Btn(self.voice_row, "Listen", self.hear, small=True, icon="volume")
        self.hear_btn.pack(side="left")
        self._hearing = False
        self.about = label(k.body, MODES["ai"][0], muted=True, size=9)
        self.about.pack(anchor="w")
        row = tk.Frame(k.body, bg=C["card"])
        row.pack(fill="x", pady=(8, 0))
        self.agent, self.model, self.effort = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.agent_box, self.model_box, self.effort_box = (
            ttk.Combobox(row, textvariable=v, state="readonly", width=w) for v, w in ((self.agent, 14), (self.model, 18), (self.effort, 17)))
        for box, picked in ((self.agent_box, self._agent_picked), (self.model_box, self._model_picked), (self.effort_box, self._model_picked)):
            box.pack(side="left", padx=(0, 8))
            box.bind("<<ComboboxSelected>>", picked)
        self.agent_box.configure(values=list(ai_agent.NAMES.values()))
        label(row, "Default = what is set in that tool", muted=True, size=9).pack(side="left")
        self.ai, self._models = ai_agent.chosen(self.app.cfg), {}  # each AI's models, once it has said them
        self.show_ai()
        row = tk.Frame(k.body, bg=C["card"])
        row.pack(fill="x", pady=(8, 0))
        self._requests = {m: ask for m, (_, ask) in MODES.items()}
        self._shown_mode = "ai"
        self.request = tk.StringVar(value=self._requests["ai"])
        self.recording = None  # his own voice (and face) for the next "me" reel
        self.rec_btn = Btn(row, "Choose your video", self._pick_recording)
        self.request_box = ttk.Entry(row, textvariable=self.request)
        self.request_box.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.coded = tk.BooleanVar(value=False)
        self.coded_box = ttk.Checkbutton(row, text="Coded animations", variable=self.coded)
        self.coded_box.pack(side="left", padx=(0, 8))
        self.go = Btn(row, "Make with AI", self._agent_toggle, kind="primary")
        self.go.pack(side="left")
        row2 = tk.Frame(k.body, bg=C["card"])
        row2.pack(fill="x", pady=(6, 0))
        self.studio, self.live = tk.BooleanVar(value=False), tk.BooleanVar(value=False)
        self.studio_box = ttk.Checkbutton(row2, text="Studio reel", variable=self.studio, command=self._studio_switch)
        self.studio_box.pack(side="left")
        self.live_box = ttk.Checkbutton(row2, text="Watch live", variable=self.live, state="disabled")
        self.live_box.pack(side="left", padx=(12, 0))
        self.sound = tk.BooleanVar(value=True)
        self.sound_box = ttk.Checkbutton(row2, text="Music, sounds", variable=self.sound, state="disabled")
        self.sound_box.pack(side="left", padx=(12, 0))
        self.captions = tk.BooleanVar(value=True)
        self.captions_box = ttk.Checkbutton(row2, text="Captions", variable=self.captions, state="disabled")
        self.captions_box.pack(side="left", padx=(12, 0))
        self.tidy = tk.BooleanVar(value=True)  # only for his own recording
        self.tidy_box = ttk.Checkbutton(row2, text="Cut umms and long pauses", variable=self.tidy)
        self.speed = tk.StringVar(value="Best")
        self.speed_box = ttk.Combobox(row2, textvariable=self.speed, values=["Best", "Fast"], state="disabled", width=6)
        self.speed_box.pack(side="left", padx=(12, 0))
        self.look = None  # None: the AI picks
        self.look_btn = Btn(row2, "Look: AI chooses", self._pick_look, small=True)
        self.open_studio = Btn(row2, "Open in Studio", self._studio_open)
        self.agent_log = text_box(k.body, 7, mono=True)
        self.agent_log.tag_configure("hint", foreground=C["muted"])
        self.agent_log.insert("1.0", "What the AI is doing shows up here.\n", "hint")
        self.agent_log.pack(fill="both", expand=True, pady=(8, 0))
        self._proc, self._session = None, None
        return k

    # ---- the voice of the AI's reels ----
    def fill_voices(self):
        """The list, with every voice downloaded by now. A picked one that was deleted is "AI chooses" again."""
        self.voices = AI_VOICES | {f"tools/piper/{name}.onnx": f"{disp} · {desc} · offline"
                                   for name, disp, desc in downloads.installed_voices()}
        self.voice_box.configure(values=list(self.voices.values()))
        self.voice.set(self.voices.get(self.app.cfg.get("ai_voice"), AI_VOICES[""]))

    def picked_voice(self):
        """The voice for the next reel. "" = the AI chooses, or Rohan speaks himself."""
        return "" if self.mode.get() == "me" else next(v for v, name in self.voices.items() if name == self.voice.get())

    def _voice_picked(self, _):
        self.app.cfg["ai_voice"] = self.picked_voice()
        config.save_config(self.app.cfg)

    def hear(self):
        """Play a sample of the picked voice, as fast as the AI's reels: in Hindi, if it speaks that."""
        if self._hearing:
            return
        self._hearing = True
        self.hear_btn.configure(text="Making it…")
        voice = self.picked_voice() or self.app.cfg["voice_hi"]
        text = tts.HINDI_SAMPLE if style.speaks_hindi(voice) else tts.ENGLISH_SAMPLE
        cfg = style.effective({"hook": text, "style": dict(library.voice_style(voice), voice_rate="+15%")}, self.app.cfg)

        def done(wav, error):
            self._hearing = False
            self.hear_btn.configure(text="Listen")
            if wav:
                self.app.open_path(wav)
            else:
                self.app.toast(f"Couldn't make the sample: {error[:120]}")

        def work():
            wav, error = None, ""
            try:
                wav = tts.test_voice(cfg, paths.HOME, os.path.join(paths.WORK, "voice_test"), text)
            except Exception as e:  # e.g. no internet
                error = str(e) or type(e).__name__
            self.app.call(lambda: done(wav, error))

        threading.Thread(target=work, daemon=True).start()

    # ---- which AI, model and effort ----
    def set_ai(self, agent, model="", effort=""):
        """Picked here or in the Studio: remembered for every reel after this."""
        self.ai = (agent, model, effort)
        self.app.cfg["ai"] = {"agent": agent, "model": model, "effort": effort}
        config.save_config(self.app.cfg)
        self.show_ai()

    def show_ai(self):
        agent = self.ai[0]
        self._fill_ai()

        def work():  # Antigravity takes a few seconds
            models = ai_agent.models(agent)
            self.app.call(lambda: (self._models.update({agent: models}), self._fill_ai()))

        threading.Thread(target=work, daemon=True).start()

    def _fill_ai(self):
        agent, model, effort = self.ai
        models = self._models.get(agent, [])
        now = next((m for m in models if m["id"] == model), {"name": model or "Default model", "efforts": [effort]})
        self.agent.set(ai_agent.NAMES[agent])
        self.model_box.configure(values=[m["name"] for m in models])
        self.model.set(now["name"])
        self.effort_box.configure(values=[ai_agent.EFFORTS[e] for e in now["efforts"]])
        self.effort.set(ai_agent.EFFORTS.get(effort, effort))

    def _agent_picked(self, _):
        self.set_ai(next(a for a, n in ai_agent.NAMES.items() if n == self.agent.get()))

    def _model_picked(self, _):
        m = next((m for m in self._models.get(self.ai[0], []) if m["name"] == self.model.get()), None)
        if m:
            effort = next((e for e, n in ai_agent.EFFORTS.items() if n == self.effort.get()), "")
            self.set_ai(self.ai[0], m["id"], effort if effort in m["efforts"] else "")

    def set_mode(self, mode):
        """"ai": the AI's words and voice. "me": Rohan's own recording, always as a Studio reel."""
        self._requests[self._shown_mode] = self.request.get()
        self._shown_mode = mode
        self.mode.set(mode)
        self.request.set(self._requests[mode])
        self.about.configure(text=MODES[mode][0])
        if mode == "me":
            self.voice_row.pack_forget()
            self.coded_box.pack_forget()
            self.studio_box.pack_forget()
            self.rec_btn.pack(side="left", padx=(0, 8), before=self.request_box)
            self.tidy_box.pack(side="left", padx=(12, 0), after=self.captions_box)
        else:
            self.rec_btn.pack_forget()
            self.tidy_box.pack_forget()
            self.voice_row.pack(side="left", padx=(16, 0))
            self.coded_box.pack(side="left", padx=(0, 8), before=self.go)
            self.studio_box.pack(side="left", before=self.live_box)
        self._studio_switch()

    def _in_studio(self):
        return self.mode.get() == "me" or self.studio.get()

    def _studio_switch(self):
        on = self._in_studio()
        for box in (self.live_box, self.sound_box, self.captions_box):
            box.configure(state="normal" if on else "disabled")
        self.speed_box.configure(state="readonly" if on else "disabled")
        if on:
            self.look_btn.pack(side="left", padx=(12, 0), after=self.speed_box)
        else:
            self.look_btn.pack_forget()

    def _pick_recording(self):
        """Choose the recording for the next reel; Cancel means none."""
        p = filedialog.askopenfilename(title="You, saying what the reel should say", filetypes=[
            ("Video or audio", "*.mp4 *.mkv *.mov *.webm *.avi *.mp3 *.wav *.m4a *.aac *.ogg *.flac"),
            ("All files", "*.*")])
        self._set_recording(os.path.abspath(p) if p else None)

    def _set_recording(self, path):
        self.recording = path
        name = os.path.basename(path or "")
        self.rec_btn.configure(text=(name if len(name) < 25 else name[:23] + "…") if path else "Choose your video")

    def _pick_look(self):
        from .style_picker import StylePicker

        def picked(look):
            self.look = look
            name = look["name"] if look else "AI chooses"
            self.look_btn.configure(text="Look: " + (name if len(name) < 19 else name[:17] + "…"))
        StylePicker(self.app, self.look, picked)

    def _studio_open(self):
        if self._session is not None:
            self.app.pages["studio"].open_session(self._session)

    def close_studio(self):
        """ClipCrop is closing: stop this run's agent."""
        if self._session is not None:
            self._session.stop()

    def running(self):
        return self._proc is not None

    def studio_session(self):
        return self._session

    def _studio_event(self, session, e):
        if session is not self._session:
            return  # an older Studio window; this card is on a newer run
        if e["type"] == "log":
            self._agent_say(e["text"])
        elif e["type"] == "state" and e["state"] == "running":  # also when Rohan writes to the AI after it finished
            self._proc = session
            self.go.configure(text="Stop")
        elif e["type"] == "paused":
            self._agent_say("The AI is paused. Press Resume in the Studio.")
        elif e["type"] == "state" and e["state"] in ("done", "failed", "stopped"):
            self._agent_done(e["state"] == "done")
        elif e["type"] == "progress" and self._proc is session:
            self.go.configure(text=f"Stop (video {e['pct']}%)")
        elif e["type"] == "rendered":
            self._agent_say(f"Video ready: {e['video']}")

    def _studio_start(self, req):
        from core.studio import sounds, styles
        from core.studio.session import Session
        if self.look:
            req = styles.ask_for(req, self.look)
        agent, model, effort = self.ai
        session = Session(agent, req if self.sound.get() else sounds.without(req), self.live.get(),
                          fast=self.speed.get() == "Fast", captions=self.captions.get(),
                          recording=self.recording if self.mode.get() == "me" else None, model=model, effort=effort, tidy=self.tidy.get(),
                          voice=self.picked_voice())
        if self.mode.get() == "me":
            self._set_recording(None)  # one recording, one reel
        self._session = session
        session.subscribe(lambda e: self.app.call(lambda e=e: self._studio_event(session, e)))
        self._proc = session  # Stop stops the session
        self.open_studio.pack(side="left", padx=(12, 0))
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
        req = self.request.get().strip() or (MODES["me"][1] if self.mode.get() == "me" else "")
        if not req:
            return
        if self.mode.get() == "me" and not self.recording:
            self._pick_recording()
            if not self.recording:
                return
        agent, model, effort = self.ai
        coded, voice = self.coded.get(), self.picked_voice()
        self.agent_log.delete("1.0", "end")
        self._agent_say(f"{ai_agent.NAMES[agent]} is working on: {req}  (this can take several minutes)")
        self.go.configure(text="Stop")
        self.open_studio.pack_forget()
        if self._in_studio():
            self._studio_start(req)
            return
        self._proc = False  # running, process not started yet
        say = lambda m: self.app.call(lambda m=m: self._agent_say(m))

        def keep(proc):
            self._proc = proc

        def work():
            try:
                ok = ai_agent.run(agent, req, coded, say, keep, model=model, effort=effort,
                                  env={library.VOICE_ENV: voice} if voice else None)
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
New here? Press Tutorial in the menu on the left: a two-minute tour of the whole program.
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
No scripts yet? Write scripts → Copy a prompt builds one for ChatGPT or Claude. Or let an AI agent do all of it:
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
4.  Umms and long pauses are cut out in My voice and Me. To keep them, turn off "Cut umms and long pauses".
5.  Make reel. A line marked ⚠ is left out; ClipCrop asks first.
Needs the speech engine (requirements-raw.txt). In a JSON script the same settings are style keys:
mode "raw", recording, layout (voice/me/screen/split), facecam, facecam_offset, raw_tidy (false keeps the pauses)."""),

    ("Let an AI make many reels  (Antigravity, Claude Code)", """\
Open this ClipCrop folder in Antigravity or Claude Code and ask, for example:
     "Make 7 reels about MCP for beginners, in Hinglish, energetic."
The agent reads AGENTS.md in this folder: it writes the scripts with whatever writing skills it has, saves them in
inbox\\, imports them and makes the videos. They appear on the Batch page, and the videos in output\\."""),

    ("Edit footage  (your own clips, edited by the AI)", """\
1.  Pick a template. The blocks show its rhythm: how long each shot is.
2.  Add your videos and photos, or a whole folder. Pick the music, or let the AI choose.
3.  Write in a few words what it is about (places, people, days). The AI doesn't invent names: what you don't write, it leaves out.
4.  Edit my video. ClipCrop looks at every clip, the AI plans the edit, and the video lands in output\\ and on the Videos page.
  •  Not happy? Choose the video in the list on the left of the button, write what should change ("start with the sunset",
     "slower", "other music") and press Change it with AI. Only the shots that change are made again.
  •  Study a style: choose a video you like and say what to study in it (nothing chosen = everything). The AI measures its cuts,
     rhythm and colours and keeps them as a template. It takes the style, not the clips. Give it a video file; a link doesn't work.
  •  View or edit (or a double click on a template) shows what the picked template tells the AI. Your own you can change or delete;
     a change to one that came with ClipCrop is kept as your own copy.
  •  Slow motion looks best in clips filmed at 60 or 120 pictures a second.
  •  Your clips are never changed, and they stay on this PC. Small pictures of them go to the AI you picked.
Your own templates are in data\\templates\\."""),

    ("Studio reels  (watch the AI build it, edit it yourself)", """\
On the Write scripts page, in "Make reels with AI", tick Studio reel. The AI builds a HyperFrames project for each reel
(one scene per script part) and ClipCrop renders it into output\\ when the AI is done.
  •  Watch live: the Studio page opens at once. Coloured arrows show which scene each AI helper is working on.
  •  Edit anything yourself in the Studio (text, colours, timing). Your edit pauses the AI; press Resume when done.
  •  Tell the AI: type what to change ("make the text in scene 2 bigger"). What you selected in the Studio goes with it.
  •  Which AI, model and effort: pick them on the Write scripts page, or next to "Tell the AI" in the Studio. The choice is
     remembered. It counts from your next message; another AI can be picked once the current one is done. More effort is
     slower and uses more of your plan. Default uses what is set in that tool. Fast means low effort, unless you pick one.
  •  +0.5 / −0.5 on a scene adds or removes silence after its line; the voice and later scenes move along.
  •  Click a scene's line to change what is said: the voice, times and captions are remade, the design stays.
     Then you can ask the AI to fit the scene to the new words.
  •  Library: click a photo, clip, music or sound to put it in the reel's Assets, then drag it in. Your sound
     effects go in the sounds\\ folder.
  •  Look: choose one of 99 film styles from its picture, or let the AI pick one that fits the topic.
  •  Captions: the spoken words over the reel, in the font and colours of your Settings. The Captions button in the
     Studio switches them on or off for a reel; you can restyle them there too.
  •  My face and voice (the switch at the top of the card): choose a phone video of yourself talking, or only the
     sound. One recording makes one reel, in your own voice. Your face changes place from scene to scene: the full
     screen, the lower half or a corner. Ask for it your way ("my face in the corner all the time"), or move, resize or
     hide it in the Studio like any clip. Said a line wrong? Say it again: the last one is used.
  •  Cut umms and long pauses: on unless you untick it. An umm that runs into the next word stays, so no word gets cut.
  •  Best or Fast: Fast thinks less, draws simpler and checks its work once or twice.
  •  Music and sounds: the AI picks a track that fits and puts sounds on the big moments. Your own files in
     music\\ and sounds\\ come first.
  •  The Studio page (left menu) lists every Studio reel: open one to change it later. The bin under a reel deletes it,
     as Delete on the Batch page does: its folder goes to the Recycle Bin, the finished video stays.
  •  Undo AI change: takes back what the AI did for your last sentence. Press it again to bring that back.
  •  Finish renders the reel again after your edits. The old video stays until the new one is ready.
  •  Never press HyperFrames' Share button: it puts the video online."""),

    ("Videos", """\
The Videos page (left menu) lists every finished video, the newest first. Click one to watch it inside ClipCrop.
  •  Open a video plays any other video from this PC. MP4, MOV, MKV and WebM play; for a kind that doesn't, use Show in folder.
  •  Edit this reel opens it in the Studio or on the New reel page. For a video from somebody else, keep the .clcp file
     they sent next to it."""),

    ("Reel files  (.clcp)", """\
Every finished video gets a .clcp file next to it: the whole reel, to edit it again. Keep it as a backup, or send it to
somebody who has ClipCrop.
  •  Open one with a double click, or with Open a file on the Studio page. A Studio reel opens in the Studio, any other on
     the New reel page. Your own reels never change: a different version comes in beside them.
  •  Only ClipCrop opens it, but anyone with ClipCrop can. For a private file, set a password in Settings → Reel files.
  •  For a Studio reel from somebody else, ClipCrop asks if you trust the sender. Until you say Yes, the AI stays off for it.
  •  It holds the reel's music and clips and, for a Raw footage reel, your whole recording with the retakes."""),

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
To sound natural, also add  "say": [...]  to the style: every part again in Devanagari, with as many words.
Offline Hindi voices are on the Downloads page."""),

    ("Folders  (move them in Settings → Folders)", """\
output\\   finished reels, each with a .txt caption and a .srt subtitle file, and a .clcp to edit it again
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
