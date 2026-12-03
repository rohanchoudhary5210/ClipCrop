"""Write scripts (AI prompt builder) and Help pages."""
import tkinter as tk
from tkinter import ttk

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
        label(head, "1. Fill these in   2. Copy the prompt   3. Paste it into ChatGPT or Claude   "
                    "4. Paste the reply into Batch", muted=True).pack(anchor="w")

        k = Card(self, None)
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

    def refresh_prompt(self):
        self.box.delete("1.0", "end")
        self.box.insert("1.0", build_prompt(self.niche.get(), self.count.get(), self.lang.get(), self.tone.get()))


HELP = r"""ONE REEL  (New reel page - the storyboard)
  Every part of the reel is a frame: Hook, each Line, and the Ending.
  1. Import script fills every frame at once: plain text (one line per frame) or JSON.
     Or click a frame and type its words. Add line adds a frame; the x on a frame removes it.
  2. Click a frame to set that part only: its own clip (Choose), where the clip starts, zoom,
     and under "More for this part": pause after it, voice speed, zoom strength,
     caption position, clip fit, captions on or off. Preview renders just that part.
  3. Look (right panel) is for the whole reel: voice, music, captions, landscape clips,
     background for parts without a clip, post caption, quality.
     Saved style -> Save keeps the look (e.g. "My brand"); pick it later to apply it.
  4. Make reel. Each video gets a .txt (post caption) and a .srt (subtitles).
     Duplicate makes a copy to try a variation. Your work is saved automatically.

MANY REELS  (Batch page)
  1. Load a JSON file, a whole folder of .json files, or Paste JSON (Copy template shows the format).
  2. Click a reel to select it. Click its box (or Ctrl+click) to select several.
  3. Style for selected: switch a row on (font, music, background...) and press Apply,
     or pick a Saved style and press Apply. Only the selected reels change.
  4. Make selected (or Make all new). The Preview tab plays a reel, copies its caption or remakes it.

JSON FORMAT
  [{"hook": "...", "lines": ["...", "..."], "cta": "...", "keywords": ["..."], "caption": "...",
    "style": {"font": "Arial Black", "highlight_color": "3ECF8E", "music": "music/song.mp3"}}]
  "style" is optional. Other style keys: caption_size, caption_color, caption_y, caption_words_per_chunk,
  caption_outline (0-16), caption_box (true/false), tts_engine (edge/piper/sapi), voice, voice_rate ("+8%"),
  music_volume (0-1), visual_source (pexels/mixed/mine/color), clip_fit (fill/blur).

HINDI
  Scripts written in Devanagari automatically use the Hindi voice and Hindi font (Settings -> Voice).
  Offline Hindi voices are on the Downloads page.

FOLDERS  (each can be moved: Settings -> Folders)
  output\    finished reels + a .txt caption and a .srt subtitle file for each
  music\     background tracks - one is picked at random when a reel has no music of its own
  clips\     your own clips and photos
  fonts\     extra .ttf / .otf fonts (or use the Font button next to any font box)

OFFLINE
  Voice = an offline voice (Downloads page) or the Windows voice; background = your clips or Colour.

PROBLEMS?
  Settings -> Setup check.  Errors are saved to error.log.  Run "ReelBot.bat debug" to see a console.
"""


class HelpPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", padx=24, pady=(18, 12))
        label(head, "Help", size=18, weight="bold").pack(anchor="w")
        k = Card(self, None)
        k.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        sf = ScrollFrame(k.body, bg=C["card"])
        sf.pack(fill="both", expand=True)
        tk.Label(sf.inner, text=HELP, bg=C["card"], fg=C["fg"], font=("Consolas", 10), justify="left",
                 anchor="w").pack(anchor="w")
