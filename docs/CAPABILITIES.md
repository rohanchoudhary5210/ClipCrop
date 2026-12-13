# What ClipCrop can and can't do

## ✅ What it does

| Feature | Details |
|---|---|
| Script → finished reel | 1080×1920 (9:16), 30 fps, H.264 + AAC MP4. Works for FB/IG Reels, YouTube Shorts and TikTok. |
| AI voiceover | 4 engines: **edge** (Microsoft neural voices), **piper** (offline neural), **sapi** (Windows built-in), **silent** |
| Languages | English (US/UK/Indian accents) and Hindi via edge; any Piper voice you download (40+ languages) |
| Word-by-word captions | Bold, highlighted word in yellow, with a pop animation. Font, size, colour, position and upper-case are configurable. |
| Hook title box | The first line is shown as a title at the top of the reel |
| Watermark | Your page name at the bottom |
| Backgrounds | Pexels stock clips (searched by keyword), your own clips/photos, or plain colours. Slow zoom-in/out on each cut. |
| Background music | A random track from `music\` per reel, ducked under the voice, with a fade-out at the end |
| Audio levelling | Voice is loudness-normalised (−15 LUFS) |
| GPU encoding | Uses NVENC on the GTX 1650 (tested ✔). Falls back to the CPU automatically. |
| Batch work | Import a week of scripts at once and make them all with one click |
| Edit & redo | Edit any script in the app and re-render it |
| Captions file | A `.txt` with the post caption + hashtags next to each video |
| Facebook auto-post | Publish now, or schedule across your chosen times (e.g. 13:00 and 19:30 IST) |
| Full automation | `ClipCrop.bat auto` + Windows Task Scheduler |
| Prompt builder | Generates the exact prompt to paste into Claude/ChatGPT |
| Your own recording (Raw footage) | Finds each script line in your recording and keeps the last take. Layouts: My voice (your voice over clips), Me, Screen + face, Split. Captions use your script's spelling. Needs the Raw footage download (≈ 1.7 GB, `ClipCrop.bat` version only). |
| AI agents make batches | Antigravity or Claude Code, opened in this folder, follow `AGENTS.md`: write the scripts, import them and make the reels |

## ❌ What it does NOT do

- It does **not write scripts by itself**. You paste in a reply from Claude/ChatGPT, or write the scripts by hand. No AI API key is built in.
- It does **not generate AI images or AI video** (no Stable Diffusion, Runway or similar). It only uses stock clips and your own clips.
- It does **not auto-post to Instagram, YouTube or TikTok**. Only Facebook Pages are supported; upload to the others manually.
- No voice cloning. To use your own voice, record it (Raw footage mode); the bot can't imitate it.
- No automatic music selection or copyright check. You supply royalty-free music.

---

## 🌐 What needs internet vs. works offline

| Part | Internet? | Notes |
|---|---|---|
| Rendering video (FFmpeg) | ❌ Offline | |
| Captions, music, zoom effects | ❌ Offline | |
| **edge** voice | ✅ **Needs internet** | Free, no key, best quality, exact word timing |
| **piper** voice | ❌ Offline | Model already downloaded |
| **sapi** voice | ❌ Offline | Windows built-in |
| **Pexels** stock clips | ✅ Needs internet + free API key | Clips are cached in `clips\pexels\` after the first download |
| Your own clips (`mine`) / `color` | ❌ Offline | |
| Writing scripts (Claude/ChatGPT) | ✅ Needs internet | Done in your browser |
| Facebook upload/schedule | ✅ Needs internet + page token | |
| Raw footage (reading your recording) | ❌ Offline | After the one-time download. Runs on the GPU, or the CPU if CUDA is missing |

**Fully offline setup:** voice `piper` + visuals `mine` (or `color`) + your own music. No internet is needed at all.

---

## 🧠 Models / engines / keys used

| Thing | What it is | Size / location | Cost | Installed? |
|---|---|---|---|---|
| **FFmpeg 9.1** | Video engine (does all the editing) | winget package | Free | ✅ |
| **Python 3.13 + .venv** | Runs the bot | `.venv\` | Free | ✅ |
| **edge-tts** | Microsoft Edge neural voices (cloud) | Python package, no model file | Free, no key | ✅ tested |
| **Piper + en_US-ryan-medium** | Offline neural TTS model (ONNX) | `piper\`, ~63 MB | Free | ✅ tested |
| **pyttsx3 / SAPI** | Windows offline voice | Built into Windows | Free | ✅ tested |
| **NVENC** | GPU H.264 encoder on the GTX 1650 | Driver 610.88 | Free | ✅ tested |
| Pexels API | Stock video search | Key from pexels.com/api | Free | ⬜ add the key in Settings |
| Facebook Graph API | Page upload/schedule | Page ID + long-lived token | Free | ⬜ optional, README §5 |
| Claude / ChatGPT | Writes the weekly scripts | Your browser | Free tier is fine | — |
| Extra Piper voices | More offline voices/languages | huggingface.co/rhasspy/piper-voices (`.onnx` + `.onnx.json`) | Free | optional |

No large AI model runs on your GPU. The GTX 1650 is only used to encode video, so 4 GB of VRAM is plenty.

---

## 📁 Demo files added during setup (safe to delete)

- `music\demo_ambient_pad.mp3`: a synthesized placeholder music track
- `clips\mine\_demo\`: three animated gradient backgrounds
- `output\20261124_*.mp4`: the two sample reels
