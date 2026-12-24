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
     "style": {"tts_engine": "edge", "voice": "hi-IN-MadhurNeural", "voice_rate": "+15%", "say": ["...", "...", "...", "..."]}}]
   ```

   - `style` is optional. Its keys are listed on the Help page (JSON format) and in `core/style.py` `STYLE_KEYS`.
   - **Hindi in Devanagari** gets the Hindi voice on its own.
   - **Hinglish in Roman letters** does not: always add `"style": {"tts_engine": "edge", "voice": "hi-IN-MadhurNeural",
     "voice_rate": "+15%", "say": [...]}`. `"say"` = every part (hook, each line, cta) again in Devanagari, English words too
     ("save karo" -> "सेव करो"), with exactly as many words; the screen keeps the Hinglish. Without it the voice
     mispronounces the words and sounds like a robot.
   - **Speed:** never above `"+20%"`, it sounds squeezed. Reel too long? Use fewer words. Write lines the way people talk:
     short, with commas where one would breathe, and `?` or `!` where the voice should rise.
   - **Rohan picked a voice** (`CLIPCROP_VOICE` is set): ClipCrop puts it in every script itself, whatever `"voice"` says. Write the
     rest as always, `"say"` too, and leave `"voices"` out unless several people talk.
   - **Several people talking** (one part = one person's line): give each part its own `"voices"`, `"pitches"` (Hz, so two people can
     share a voice) and `"say"` (the line in Devanagari with as many words; the screen keeps the Hinglish). Same person, same voice
     and pitch in every reel; Bunty, Meera and the others are in `docs\studio\CAST.md`.
   - **His own recording:** only if Rohan gives you one. Add `"mode": "raw"`, `"recording": "<full path>"` and
     `"layout": "voice" | "me" | "screen" | "split"` (split also needs `"facecam"`) to `style`. The script must match
     what he said in the recording. Umms and long pauses are cut out (not with `screen` and `split`);
     `"raw_tidy": false` keeps them.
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
     and follow it; install any packages it needs inside its own folder. Reels made
     with Opuscar's styles may be used for paid work too.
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

## Studio (HyperFrames reels Rohan can watch and edit)

When the prompt says "section 'Studio'":

1. Write the scripts as JSON into `inbox\<date>-<topic>.json` (same format as "Make reels"). If Rohan gave a
   length, check it now with `cli.py timings inbox\<file>.json` and fix the script first: every script you prepare
   gets its own project, and all of them are rendered. **Music:** unless Rohan asked for none, run
   `cli.py sounds`, choose the track whose mood fits, and set `"music": "<its path>"` in `style`.
2. Run `.venv\Scripts\python cli.py studio-prepare inbox\<file>.json`. It prints one project folder per script
   (`studio\<date>-<id>\`) with `voice.wav`, `timings.json` (when each part and word is spoken), `index.html`
   and one empty scene per part: `compositions\scene01.html`, `scene02.html`, ...
   **`inbox\CHANNEL.md`**, if it is there, says which format Rohan's own channel always has. It wins over steps 1 and 3.
3. **Read `docs\studio\STYLES.md` and follow it**: it picks the reel's look and techniques from the installed style
   libraries, and says how to check your work. Write the project's `LOOK.md` before the first scene.
4. Animate each scene: edit only `compositions\sceneNN.html` inside the printed folders. Keep the
   `<template>`, its `data-composition-id` and `data-duration`, and register the GSAP timeline in
   `window.__timelines["sceneNN"]`. Time word pops to `timings.json` (`words[].at` is seconds from the part's start).
   Portrait 1080x1920. If the script has music, its
   beat times are in `beats\*.json`: cut and hit on them. Don't edit `index.html`, `voice.wav` or `timings.json`.
5. Re-read a scene file right before you change it: Rohan may have edited it in the Studio.
6. Don't render and don't run `hyperframes render` (`cli.py studio-look` is how you see your work): ClipCrop renders every project when you finish.
   Never press or call HyperFrames "Share" (it puts the video online).
7. Helpers: you may split the work between up to 4 helpers named `script`, `motion`, `sound`, `review`.
   Give each helper its own scenes. Right before working on a scene (not all at once), append one line to `studio\<folder name>\.activity.jsonl` (inside that reel's folder):
   `{"project": "<folder name>", "agent": "motion", "scene": 2, "doing": "kinetic title"}`
   (agent is your helper name, or `main`). ClipCrop draws an arrow on that scene for it.
   Antigravity: don't start helpers here, do it all as one agent and use `main` (ClipCrop can't see what an
   Antigravity helper writes, so it couldn't tell Rohan's edits from the helper's).
   **His face** (reels with `face.mp4`): the `<video id="face-N">` clips in `index.html`. Change them only when he asks,
   for example "my face full screen in scene 2". `face-big` = full screen, before the scene layers, track 0, and that scene
   needs a transparent background. `face-half` = lower half, `face-card` = in the corner: both after the scene layers,
   track 8. `data-media-start` always equals `data-start`, or his lips leave his voice; two face clips never overlap.
8. Rohan can pause you, edit, and resume you, or send a sentence about a project ("selected" is what he clicked in
   the Studio). Do exactly that, and keep every change he made.

## Edit footage (his own clips, cut after a template)

When the prompt names `docs\studio\FOOTAGE.md`, or Rohan asks to change a video made on the Edit footage page: that file has the whole job.
ClipCrop makes the folder (`data\edits\...`, or `data\studies\...` for a style), you write one JSON file in it and run
`cli.py footage-make <folder>` or `cli.py style-keep <folder>`. Without such a folder, ask Rohan to choose the clips on that page.

## Rules

- Never open, print or commit `secrets.yaml` (API keys). Never commit `data\`, `output\`, `inbox\` or `.venv\`.
- Don't post or upload anything (`cli.py upload` / `all`) unless Rohan asks in so many words.
- Don't delete his scripts, reels or clips.
