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

## Coded animations (Manim, HyperFrames, Remotion)

When Rohan asks for an animated or "coded" reel, make one animation per part (hook, each line, cta) and use it as
that part's background. ClipCrop still adds the voice, captions and music on top.

1. **Check the tool is installed** (Downloads page, group "Coded animations"). If not, ask Rohan to install it there.
   - **Manim** (maths, graphs, diagrams): `.venv\Scripts\python -m manimlib`. Use `Text`, not `Tex` (no LaTeX here).
     Render with `-w -r 1080x1920 --video_dir <folder>`; leave out `--fps` (its default is 30, and the flag is broken).
   - **HyperFrames** (text and UI motion as HTML): `tools\hyperframes\node_modules\.bin\hyperframes.cmd`.
   - **Remotion** (React designs): `tools\remotion\node_modules\.bin\remotion.cmd`. Put each Remotion project in
     `tools\remotion\projects\<topic>\` with no package.json of its own (so it uses the installed packages and
     browser), and run `remotion.cmd render` from `tools\remotion`. With "3D physics" installed,
     `@react-three/rapier`, `@react-three/fiber`, `three` and `@remotion/three` are in the same `node_modules`.
   - **librosa** (beats of a music track, to time cuts and hits): `.venv\Scripts\python -c "import librosa"`.
   - **Style libraries** (group "Animation styles (for AI)"): `tools\opuscar` (99 film styles), `tools\pixelfx`
     (pixel-art effects), `tools\shotcraft` (Remotion shot recipes), `tools\ghosteditor` (video editing recipes),
     `tools\motionskills` (56 motion graphics skills), `tools\threejsskills` (three.js 3D scenes), `tools\cinetic`
     (cinematic launch films), `tools\motionmaxxing` (motion design taste rules). Read each one's README / SKILL.md / AGENTS.md
     and follow it; install any packages it needs inside its own folder. Opuscar's style texts are non-commercial
     (CC BY-NC): tell Rohan if a reel is for paid work.
2. **Write the script JSON** in `inbox\` as above, then **get the exact timing** before animating:

   ```
   .venv\Scripts\python cli.py timings inbox\<file>.json inbox\anim\<topic>\timings.json
   ```

   It makes only the voice (same voice and speed as the final reel) and saves, per script, one entry per part:
   `{"part", "text", "start", "end", "duration", "words": [{"text", "at", "end"}]}`. `duration` is exactly how long
   that part's background plays. Word `at` times are seconds from the part's start: use them to sync motion to speech
   (e.g. show "USB-C" when `at` of that word arrives).
3. **Render each part** to `inbox\anim\<topic>\part<N>.mp4`: 1080x1920, 30 fps, no audio needed, and **0.3 s longer
   than its `duration`** (extra is cut; a shorter clip would loop). Keep text and key visuals out of y 1100-1450 px,
   where the captions sit. If the animation already shows the spoken words, set that part to `true` in
   `"cap_hide": [false, true, ...]` (one entry per part) so captions don't repeat it.
4. **Point the script at them** in its `style`, one entry per part in order, full paths:
   `"backgrounds": ["C:\\...\\part0.mp4", ...], "zooms": ["off", ...]` (zoom off keeps the animation steady).
   Then import and make as usual. Don't change the script's text or voice after step 2, or the timing changes.

## Rules

- Never open, print or commit `secrets.yaml` (API keys). Never commit `data\`, `output\`, `inbox\` or `.venv\`.
- Don't post or upload anything (`cli.py upload` / `all`) unless Rohan asks in so many words.
- Don't delete his scripts, reels or clips.
