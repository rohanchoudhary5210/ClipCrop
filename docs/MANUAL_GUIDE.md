# Making reels yourself (no Claude Code needed)

Everything is already installed on this PC: Python packages (`.venv`), FFmpeg, the offline Piper voice and a **ClipCrop** desktop shortcut.
You only need Claude/ChatGPT in a normal browser tab to *write* the scripts. The bot does the rest locally.

---

## A. The easy way – the desktop app

Open it: double-click **ClipCrop** on the desktop (or `ClipCrop.bat` in this folder; the first run installs everything).
If something looks wrong, run `ClipCrop.bat debug` to see errors (they are also saved to `error.log`).

### One reel – **New reel** page (storyboard, opens first)
Every part of the reel is a frame: **Hook**, each **Line**, and the **Ending**.
1. **Words**: click **Import script** to fill every frame at once, as plain text (one line per frame) or JSON
   (**Copy template** shows the format). Or click a frame and type.
2. **Each part** (click its frame): its own background clip (**Choose**), where the clip starts, zoom in/out/off,
   and under *More for this part*: pause after it, voice speed, zoom strength, caption position, clip fit,
   captions on or off. **Preview** renders just that part in a few seconds.
3. **Add line** adds a frame. The **×** on a frame, **Delete line**, or the Delete key removes one.
4. **Look** (right panel, whole reel): voice, music, captions (font, colours, outline, words on a dark box, hook title,
   watermark), landscape clips (fill or fit with blur), background for parts without a clip, post caption, quality.
   **Saved style → Save** keeps the look as e.g. "My brand"; pick it later to apply it in one click.
5. **Make reel**. Each video gets a `.txt` (post caption) and a `.srt` (subtitles for YouTube / Facebook).
   **Duplicate** makes a copy to try a variation. Your work is saved automatically and comes back if the app closes.

### Many reels – **Batch** page
1. **📄 Load JSON file**, **📁 Load folder** (every .json/.txt in it), or **{ } Paste JSON** (grey template + **📋 Copy template**).
2. Click a reel to select it. Click its ☐ box (or Ctrl+click) to select several.
3. **Style for selected**: switch a row on (font, colours, voice, music, background…) and press **Apply**.
   Only the selected reels change. Rows that are off use the defaults from Settings.
4. **▶ Make selected** or **Make all new**. The **Preview** tab plays a reel, copies its caption, shows the file or remakes it.

### Defaults – **Settings** page
One topic at a time (Voice, Captions, Background & music…). Changes save automatically. **Setup check** shows what's ready.
Hindi scripts (Devanagari) automatically use the Hindi voice and Hindi font.

### Extra voices – **Downloads** page
FFmpeg (required), the offline voice engine, 17 extra English voices and 3 offline Hindi voices.
Click **↓ Download** – a bar and percentage show the progress. If you're offline, ClipCrop shows a "No internet" message.
**Use as default** makes a downloaded voice the default offline voice.

### Where files go – **Settings → Folders**
Output, Music, Clips and Fonts can each be moved anywhere (another drive, OneDrive, USB…): **Change…**, **Open**, **Default**.
The Create and Batch pages also show **Saves to … Change**. Temporary files live in `%LOCALAPPDATA%\ClipCrop`
(**Clear temporary files** frees the space).

### Get scripts from AI – **Write scripts (AI)** page
Set the topic, number, language and tone → **📋 Copy prompt** → paste into chatgpt.com / claude.ai → copy the reply → **Paste the reply into Batch**.

### Post
Finished files are in `output\`: `DATE_ID.mp4` plus `DATE_ID.txt` (the caption with hashtags). Upload them yourself,
or set up Facebook auto-scheduling (README section 5) and press **⬆ Upload / schedule** on the Batch page.

---

## B. The command-line way (or for automation)

Open PowerShell in this folder:

```powershell
cd C:\Users\deadp\Downloads\ReelMaker
```

Save the AI's reply as a file, e.g. `scripts\week48.json`, then:

```powershell
.venv\Scripts\python cli.py import scripts\week48.json
```

```powershell
.venv\Scripts\python cli.py make
```

```powershell
.venv\Scripts\python cli.py list
```

Other commands: `cli.py upload` (Facebook upload/schedule) and `cli.py all` (make + upload).
To run fully automatically every week, set up Windows **Task Scheduler** → weekly → start `ClipCrop.bat` with the argument `auto`. The log goes to `autorun.log`.

---

## C. Script format (if you write scripts by hand)

You don't need an AI. You can write this JSON yourself in Notepad:

```json
[
  {
    "hook": "Stop scrolling: this one setting doubles your battery",
    "lines": ["First line spoken.", "Second line spoken.", "Third line spoken."],
    "cta": "Follow for more tips",
    "keywords": ["smartphone", "battery", "technology"],
    "caption": "Try this today #tech #tips"
  }
]
```

- `hook` = first spoken line, also shown as the title box at the top.
- `lines` = body. Each line gets its own background clip.
- `keywords` = Pexels search words (English, 1–3 words each).
- Aim for 60–90 words in total, which is about 20–35 seconds.

---

## D. If something breaks

| Problem | Fix |
|---|---|
| "FFmpeg not found" | Restart the PC once (winget PATH), or run **Check setup**. |
| Edge voice fails | No internet → switch to `piper` or `sapi`. |
| Piper error "is not a single codepoint" | The voice file is too new for piper.exe. Use voice files from the Hugging Face revision `e7229f7d33a1` (ClipCrop.bat does this). |
| NVENC error | Settings → Encoder → `libx264`. |
| Reel failed | Read the error in the list → fix → **Reset** → **Make selected**. |
| Plain coloured backgrounds | Pick your own files (My files ＋), add a Pexels key, or put clips in `clips\mine\`. |
