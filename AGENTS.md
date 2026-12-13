# ClipCrop: instructions for AI agents (Antigravity, Claude Code, Codex)

ClipCrop turns reel scripts into finished vertical videos (voice, clips, captions, music). Your job, when Rohan asks
for reels ("make 7 reels about X"), is to write the scripts and have ClipCrop make the videos. Don't edit ClipCrop's
code unless he asks for that.

## Make reels

1. **Write the scripts.** Use any writing skill you have for this (hook writers, reel or short-video script skills,
   brag, research skills for facts). Each script:
   - 20-35 seconds spoken (60-90 words): a scroll-stopping hook, 3-6 short lines, a call to action.
   - Simple spoken words, no emojis or hashtags in spoken text. Every script different.
   - Facts must be true; if you used sources, say which in your reply to Rohan.
2. **Save them** as one JSON array in `inbox\<yyyy-mm-dd>-<topic>.json` (create `inbox\` if missing):

   ```json
   [{"hook": "...", "lines": ["...", "..."], "cta": "...",
     "keywords": ["2-3 word English stock-video search", "..."],
     "caption": "post caption with #hashtags",
     "style": {"tts_engine": "edge", "voice": "hi-IN-MadhurNeural"}}]
   ```

   - `style` is optional. Its keys are listed on the Help page (JSON format) and in `core/style.py` `STYLE_KEYS`.
   - **Hindi in Devanagari** gets the Hindi voice on its own.
   - **Hinglish in Roman letters** does not: always add `"style": {"tts_engine": "edge", "voice": "hi-IN-MadhurNeural"}`.
   - **His own recording:** only if Rohan gives you one. Add `"mode": "raw"`, `"recording": "<full path>"` and
     `"layout": "voice" | "me" | "screen" | "split"` (split also needs `"facecam"`) to `style`. The script must match
     what he said in the recording.
3. **Import, then make** (from this folder):

   ```
   .venv\Scripts\python cli.py import inbox\<file>.json
   .venv\Scripts\python cli.py make
   ```

   `make` renders every script that is new or failed, one to a few minutes each. It needs internet for the edge
   voice and Pexels clips. Run it in the background if your tool allows that.
4. **Check and report.** `.venv\Scripts\python cli.py list` shows each script's status. Videos are in `output\`, each
   with a `.txt` caption and `.srt`. If one failed, read the end of `error.log` and tell Rohan why.

## Rules

- Never open, print or commit `secrets.yaml` (API keys). Never commit `data\`, `output\`, `inbox\` or `.venv\`.
- Don't post or upload anything (`cli.py upload` / `all`) unless Rohan asks in so many words.
- Don't delete his scripts, reels or clips.
