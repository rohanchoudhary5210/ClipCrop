# ClipCrop

Turns weekly scripts (written by Claude or ChatGPT) into finished 9:16 reels with a voiceover, clips, word-by-word captions and music. It can also upload or schedule them on your Facebook Page.
Everything runs on your laptop. FFmpeg uses the GTX 1650's GPU encoder (NVENC) when it's available.

## 1. One-time setup (Windows)

1. Unzip this folder somewhere, e.g. `D:\ClipCrop`.
2. Double-click **ClipCrop.bat**. This is the only file you need. The first time, it installs everything automatically, then opens the app:
   - Python 3.12 (if missing) and FFmpeg, using winget
   - the bot's Python packages (in a private `.venv` folder)
   - the offline **Piper** voice (about 80 MB)
   - a **ClipCrop** shortcut on your desktop
3. After that, double-click the desktop shortcut (or ClipCrop.bat again). It opens straight away.
4. Go to **Settings → Check setup** and fix anything marked ✖.

If it says Python was just installed, close it and double-click ClipCrop.bat again.
If FFmpeg was just installed but the app can't find it, restart the PC once.

### Extra options (run from a command prompt in this folder)
| Command | What it does |
|---|---|
| `ClipCrop.bat debug` | opens the app with a console that shows errors (also saved to `error.log`) |
| `ClipCrop.bat make` | makes all new reels without opening the app |
| `ClipCrop.bat auto` | makes and uploads/schedules everything (for Task Scheduler; log: `autorun.log`) |
| `ClipCrop.bat installer` | creates **releases\ClipCrop_Setup_1.0.0.exe** (~27 MB): the full app for any Windows 10/11 PC, with its own Python, a Start menu entry and an uninstaller. The user's reels and settings are in `C:\Users\<name>\ClipCrop`. New version: raise the number in `installer\clipcrop.iss` |
| `ClipCrop.bat share` | creates **ClipCrop_Share.zip** (small): the other person unzips it and double-clicks ClipCrop.bat |
| `ClipCrop.bat release` | creates **ClipCrop.zip** (~18 MB) to share: `ClipCrop.exe` + `Setup - run this first.bat` (downloads FFmpeg with a progress bar). Offline voices are on the app's **Downloads** page |
| `ClipCrop.bat setup` | re-checks and reinstalls anything missing |

Your `secrets.yaml` (keys and tokens) is never put in the installer or a zip, and the release zip uses default settings, not yours.

**Downloads page (in the app):** FFmpeg (required), the offline voice engine, extra English voices and offline Hindi voices. Click ⬇ to download; if you're offline, ClipCrop shows a "No internet" message.

## 2. Folders

| Folder | What it's for | Can be moved? |
|---|---|---|
| `output\` | finished reels, each with a `.txt` file holding its caption and a `.clcp` file, which ClipCrop opens for editing (double click, or Studio → Open a file) | ✅ Settings → Folders (or "Saves to … Change" on Create / Batch) |
| `music\` | royalty-free background tracks (mp3/wav). One is picked at random per reel | ✅ Settings → Folders |
| `clips\` | your own clips and photos (mp4/jpg/png), used when a reel has no files of its own | ✅ Settings → Folders |
| `fonts\` | extra .ttf/.otf fonts (the **＋ Font** button copies fonts here) | ✅ Settings → Folders |
| `data\` | your script list and reel status | – |
| `tools\` | downloaded engines: FFmpeg and the offline voices (Downloads page) | – |
| `docs\` | guides, `TEST_SCRIPTS.txt`, example scripts | – |
| `releases\` | made by `ClipCrop.bat installer` / `share` / `release` | – |

Temporary files (work, thumbnails, stock-clip cache) are kept in `%LOCALAPPDATA%\ClipCrop`, not in this folder.
**Settings → Folders → Clear temporary files** frees that space.

## 3. Weekly routine (about 15 min)

1. **Write scripts** → **Copy a prompt**: set your niche, press **Copy prompt**, then paste it into Claude or ChatGPT.
2. Copy the whole reply → **Scripts & Reels → Paste scripts → Import**.
3. **Make all new**. Each reel takes about 1–2 minutes.
4. Select a reel → **Play** to check it (the **Videos** page has them all). Edit the text on the right → **Save** → **Make selected** to redo it.
5. Upload:
   - **manual** mode (default): schedule the files from `output\` in Meta Business Suite.
   - **schedule** mode: **Upload / schedule made** spreads the reels across your post times (e.g. 13:00 and 19:30 daily).

## 4. Settings explained

- **Voice engine**
  - `edge`: best voice, free, needs internet. Exact word timing for captions.
  - `piper`: fully offline. ClipCrop.bat downloads it with the `en_US-ryan-medium` voice. For other voices, put the `.onnx` + `.onnx.json` files from huggingface.co/rhasspy/piper-voices into `tools\piper\` (or use the Downloads page) and pick them in Settings. If Piper is chosen but not installed, reels use `edge` and the log says so. Use **Test voice** to hear any voice.
  - `sapi`: fully offline Windows voice (more robotic).
  - `silent`: no voice, for testing the look.
- **Visuals:** `mixed` alternates your clips and Pexels clips, `pexels` uses stock only, `mine` uses your folder only (offline), `color` uses plain backgrounds.
  Pexels needs a free API key from pexels.com/api. Downloaded clips are cached in `clips\pexels\`.
- **Encoder:** `auto` uses NVENC on your GPU if possible, otherwise the CPU (libx264).

## 5. Facebook auto-upload (optional)

1. developers.facebook.com → **Create app** (type: Business).
2. Tools → **Graph API Explorer** → select your app → *User token* → add the permissions
   `pages_show_list`, `pages_read_engagement`, `pages_manage_posts` → Generate token.
3. Call `me/accounts` in the Explorer. Copy your page's **id** and **access_token**.
4. Make the token long-lived: open **Access Token Debugger** → *Extend access token*, then call `me/accounts` again with the extended user token. The page token you get then does not expire.
5. Paste the page ID and token into **Settings** → **Test Facebook connection**.
6. Set the upload mode to `schedule` or `publish_now`.

Instagram: post manually, or use Meta Business Suite (it can post the same reel to FB + IG).

## 6. Fully automatic (optional)

Windows **Task Scheduler** → Create Basic Task → weekly → action: start `ClipCrop.bat`, arguments: `auto`.
It makes all new scripts and schedules them. The log is written to `autorun.log`.
Command line: `python cli.py make | upload | all | list | import file.json`

## Raw footage: your own voice or video

Record yourself, and ClipCrop cuts it into a reel: it finds each script line, keeps your best take, and adds captions and music.

1. **Install once:** Downloads page → **Raw footage (speech engine + model)**, about 1.7 GB. It only works in the `ClipCrop.bat` version, not the `.exe`.
2. **Record** yourself reading the script, line by line. If you fluff a line, just say it again: the last take is used.
   - In OBS, check that the **mic is on**. A silent recording can't be used.
   - For **Split**, record the webcam as its own file, next to the screen recording.
   - For **My voice**, a phone voice memo is fine.
3. **New reel** → write or import the script → switch **Faceless → Raw footage**.
4. **Look → Your recording → Choose** your file, then pick a layout: **My voice**, **Me**, **Screen + face** or **Split**.
5. **Check the frames.** Each one says *take found*, *take 2 of 3* or **⚠ not found**. Click a frame to switch takes or move its start or end by 0.1 s, and **Preview** to hear it.
6. **Make reel.** A line marked ⚠ is left out, and ClipCrop asks first.

To check a recording from the command line: `.venv\Scripts\python cli.py raw-check <recording> <script id>`.

## Edit footage: your own clips, edited by the AI

1. Open **Edit footage** and pick a **template**. There are 8, plus the ones you add.
2. Add your clips or a whole folder, and pick the **music** (or let the AI choose).
3. Write in a few words what it is about, choose Claude Code or Antigravity, and press **Edit my video**.
4. To change it later, choose the video in the list, write what should change, and press **Change it with AI**.

**Study a style…** takes a video you like and asks what to study in it (cuts, colours, text…, or your own words; empty = everything). The AI works out its cuts, rhythm, colours and text and keeps that as a new template (in `data\templates`).
**View or edit** (or a double click on a template) shows everything the template says. Change or delete your own; a change to one of the 8 ready ones is saved as your own copy. Videos you already made stay as they are.
Your clips are never changed. The AI gets small pictures of them; the videos stay on your PC. The guide the AI follows is `docs\studio\FOOTAGE.md`.

## Claude MCP server

`mcp_server.py` lets a Claude chat outside ClipCrop make reels (no upload tool, on purpose):

- **Quick reels:** import scripts, make all or only some of them, follow the progress, stop.
- **Studio reels:** list the music and sounds, prepare a project, check it with pictures, render it.
- **Your own voice or face:** hear your recording, then build the Studio reel around it.

A reel from somebody else's `.clcp` file stays out of Claude's reach until you say you trust it.

Install once: `.venv\Scripts\python -m pip install -r requirements-mcp.txt`. Claude Code picks it up from `.mcp.json`
when opened in this folder. For Claude Desktop, add the same entry with full paths to `claude_desktop_config.json`.

## 7. Tips

- Keep reels 20–35 seconds. Retention matters more than length.
- Mix in your own clips or voice regularly so Meta treats the page as original content.
- Never post the same reel on two pages.
- `secrets.yaml` holds your keys. Don't share it.

## Troubleshooting

- **FFmpeg not found**: restart the PC after installing, or download it on the app's Downloads page.
- **Captions in the wrong font**: install the font in Windows, or drop the .ttf into `fonts\` and use its exact name.
- **NVENC error**: set Encoder to `libx264`.
- **Edge voice fails**: check your internet, or switch to `piper` or `sapi`.
- Failed reels show the error in the list. Fix it, then use **Reset status** → **Make selected**.
