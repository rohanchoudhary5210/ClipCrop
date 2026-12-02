# Reel Studio for ClipCrop — design

Status: approved by owner · 2026-12-02 · phase 1 plan: `docs/superpowers/plans/2026-12-02-reel-studio-phase1.md`

## 1. Intent

The owner wants to automate making short vertical videos (Reels, Shorts, TikTok). ClipCrop already plans content, writes scripts and captions in the brand's voice, and gates everything behind owner approval, driven by whichever AI agent is at hand. It cannot produce a video. Reel Studio adds the video half inside ClipCrop so that **one system** goes from idea to a finished, edited MP4.

Day to day, the owner wants to:

1. Open an app window over the browser.
2. Set up a **reel type** once, either from a reference reel ("make them like this one") or by description.
3. Press **Create reel** and get that type, made either
   - **from their own footage**: clips they drop in, edited to the type's recipe, or
   - **fully automatically**: ClipCrop picks or takes the idea, writes the script, and builds the video with no camera footage.
4. Choose per reel which "brain" does the thinking: **Local** (open models on this laptop, no internet or subscription), **Claude**, or **Antigravity**.

## 2. Goals

- A reusable **recipe** per reel type, extracted from a reference video and/or written by hand: hook length, cut rhythm, caption style, zooms, B-roll moments, music behaviour, total length, aspect.
- **Footage mode:** raw clips + a ClipCrop script + a recipe → an edited 9:16 MP4 with silences and bad takes removed, burned-in captions, zoom punch-ins, B-roll inserts and a music bed.
- **Split-screen layouts in footage mode:** the frame can be divided, for example the owner's recording in the bottom half and a **generated** visual in the top half. The generated half is built by the automatic-mode engine from the script (§7.6), synced to what the owner is saying, and the owner can direct it ("top half: show the steps as cards").
- **Owner can edit before final render:** generated parts are a list of beats (text, visual, timing). The owner can change any beat in the dashboard and re-render.
- **Captions in Roman letters**, including Hindi/Hinglish speech ("kya haal hai", not Devanagari).
- **Automatic mode:** an idea (given or generated) → script → storyboard → rendered MP4 built from text, motion graphics and the owner's own media library. It follows the pipeline the Brag skill uses: concept → script → storyboard → HyperFrames brief → validate → render.
- A **brain switch** (Local / Claude / Antigravity) behind one interface, chosen per reel with a default in settings.
- **One button** in the dashboard starts a reel, shows progress, and lands the result in review.
- Revision by instruction ("shorter hook", "bigger captions") re-renders from the same inputs.
- Every reel is an ordinary ClipCrop content item, so brand isolation, history, approval and calendar all apply unchanged.

## 3. Non-goals (this design)

- **Voice cloning / AI voiceover.** Parked by the owner. Narration is the owner's own recorded audio dropped in with the clips. Automatic reels without supplied audio are text-on-screen reels with music.
- Publishing to any platform. External publishing stays disabled as it is today.
- Fetching stock footage or music from the internet. Media comes from the owner's library.
- Generating photoreal video with AI video models (Veo/Kling-style). These are cloud-only and paid, and can't run on a 4 GB laptop GPU. The "generated" half of a split screen is motion graphics, text, and the owner's library images and clips. A cloud AI-video adapter may be added later as an optional brain-like plug-in.
- A frame-by-frame timeline editor. Editing works at the beat level (text, visual, timing per beat), plus instructions and recipe tweaks.

## 4. Anti-goals (failure even if it "works")

- Two systems that drift: a separate studio with its own copy of brands, settings or state.
- An approval that can be bypassed: a reel re-rendered after approval must not still count as approved.
- The Local brain silently turning into a cloud call, or any cloud brain being required to use the product.
- Lost footage: the system never modifies or deletes the owner's original clips.
- Brand leakage: a recipe, asset or style from one brand used for another without the owner choosing it.

## 5. Constraints

- **Hardware:** RTX 3050 Laptop (4 GB VRAM), 15 GB RAM, Windows 11. Local models must fit that: small speech-to-text, a small local language model, CPU/GPU FFmpeg.
- **Already installed:** FFmpeg 9.0.2, Python 3.14 project venv, Node 26. HyperFrames and Brag are available as agent skills.
- **ClipCrop principles hold** (AGENTS.md): local-first, JSON records validated by `schemas/`, changes through `creatoros` tools, owner approval before scheduling, multi-brand isolation, portable workspace folder.
- **Long jobs:** a render takes minutes. The dashboard must not block, and an interrupted job must be resumable or cleanly failed. It must never leave a half-written record (use the existing transaction journal).
- **Licensing:** any local model chosen must allow commercial use, because the reels may earn money.

## 6. Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | **Grow ClipCrop**: a video module, reel records and dashboard screens inside ClipCrop | More work inside an existing, tested codebase. Truly one system that reuses brands, approval, history and tests. | **Chosen** |
| B | Separate Viral Reel Studio app that talks to ClipCrop | Simpler start and can't break ClipCrop, but two apps, duplicated state, drift | Rejected: works against "one system" |
| C | HTML-to-video renderer (HyperFrames) as the whole engine | Great for captions and motion graphics, poor at cutting long raw footage | Used **inside A** for automatic reels and graphic overlays |

The owner picked A, with HyperFrames (C) used where it helps and Brag's pipeline as the model for automatic mode.

## 7. Design

### 7.1 Pieces

```
                 ┌─────────────── ClipCrop dashboard (app window) ───────────────┐
                 │  Reel types   ·   Create reel [brain ▾]   ·   Jobs   ·  Review │
                 └───────────────────────────────┬────────────────────────────────┘
                                                 │ FastAPI (existing)
   ┌───────────────┐   ┌──────────────┐   ┌──────┴───────┐   ┌──────────────────┐
   │ Brain adapter │◄──│ Reel planner │◄──│  Job runner  │──►│  Render engines  │
   │ Local/Claude/ │   │ (script,     │   │ (queue,      │   │  FFmpeg (cuts)   │
   │ Antigravity   │   │  edit plan)  │   │  progress)   │   │  HyperFrames(gfx)│
   └───────────────┘   └──────────────┘   └──────┬───────┘   └──────────────────┘
                                                 │
                 data/ (reel types, reels, jobs) · assets/reels/ (raw, style, export)
```

### 7.2 Records (new schemas, validated like every other record)

- **Reel type**: brand-scoped. Name, mode default (footage/automatic), recipe, source reference file(s), and the brain that analysed it.
- **Recipe** (stored inside the reel type): aspect and resolution (default 1080×1920), **layout** (full-frame, or split: which region is the owner's footage and which is generated, e.g. top 50% generated / bottom 50% footage, plus where captions sit), target length range, hook length, cut rhythm (average shot length plus a cut-point pattern), caption style (font, size, colour, position, words per line, word-by-word highlight on/off), zoom behaviour, B-roll frequency, music behaviour (bed volume, ducking under speech, cut on beat on/off), intro/outro cards. It is human-editable, so the owner can tweak it without re-analysing.
- **Reel job**: links a content item, a reel type, the chosen brain, its inputs (clip list, audio, music) and status (`queued → analysing → planning → rendering → done | failed`), with progress and logs.
- **Edit plan**: the intermediate, machine-readable timeline the planner produces and the renderer consumes: segments with source file, in/out times, caption text and timing, zooms, overlays and music. Saved, so a re-render with an instruction edits the plan rather than starting over.
- **Content item**: unchanged in kind (`format: short_video_script`). The rendered MP4 is attached as an asset. **Approval must cover the rendered file's hash**, so re-rendering invalidates an earlier approval.

### 7.3 Media folders

Inside the workspace, for portability: `assets/reels/<brand>/raw/`, `style/`, `music/`, `library/` (images, logos, B-roll), `export/`. The empty `Documents/Viral Reel Studio` folders are superseded. Original clips are read-only to the system. All intermediate files go to a per-job working folder that is cleaned after success.

### 7.4 Reference analysis ("study this reel")

1. **Measured locally by FFmpeg:** shot cuts (scene detection), length, aspect, audio loudness and beats, speech vs music regions.
2. **Speech-to-text locally** (a small Whisper-family model on the GPU): spoken words and timing, used to infer captions-per-word pacing.
3. **Looked at by the brain:** sampled keyframes go to the brain, which describes caption look, framing, zoom habits and overlay style, then writes the recipe. With the **Local** brain, this visual step is limited to what a small local vision model can do, or is skipped, leaving the measured parts plus the owner's edits. The UI says so.

### 7.5 Footage mode

1. Transcribe every raw clip locally.
2. The brain matches transcript to the ClipCrop script: picks the best take of each line, drops silences, filler and retakes, and orders segments. Output: an edit plan shaped by the recipe (hook within the recipe's hook length, cut rhythm, zoom cues, B-roll slots filled from `library/`).
3. FFmpeg renders the cut, the reframe to 9:16, zooms, music bed with ducking and burned-in captions. Caption styling and graphic overlays may be rendered by HyperFrames as a transparent layer and composited, if that gives a clearly better look than FFmpeg's subtitle styling.
4. **Split layout:** if the recipe has a generated region, the brain storyboards that region from the transcript of the chosen takes (beats timed to the owner's words), HyperFrames renders it at the region's size, and FFmpeg stacks it with the cropped footage. The owner's direction for that region is an input to the job.
5. **Captions:** speech-to-text output is converted to Roman letters (Hinglish as people type it) before styling. Hindi speech is transcribed and then transliterated, never translated.
6. The result attaches to the content item and the item moves to `review`.

### 7.6 Automatic mode

Follows Brag's pipeline, adapted to creator reels:

1. **Idea:** the owner gives one, or ClipCrop's existing idea/research flow proposes one for the brand.
2. **Script:** the existing drafting flow, in brand voice, saved as the content item.
3. **Storyboard:** the brain splits the script into beats with on-screen text, visual per beat (motion graphic, library image or clip, text card) and timing from the recipe.
4. **Compose and render** with HyperFrames, using the brand's colours, fonts and logo, with music from `music/`. If the owner supplies a narration recording, timing follows it. Otherwise text timing follows the recipe.
5. Validate (length, safe zones, caption readability), attach, move to `review`.

Automatic mode runs straight through with no stop: given the content (or an idea it picks), it completes the whole reel and the owner sees it in review.

### 7.7 Brain switch

One adapter interface: "given this prompt, files and images, return text/JSON". Three implementations:

- **Local:** a local model runner (e.g. Ollama) with a small instruction model that fits 4 GB VRAM, plus local Whisper. Works fully offline. Scripts and plans are noticeably weaker than cloud brains, and the UI says so.
- **Claude:** runs Claude Code in non-interactive mode against this workspace, using the owner's existing subscription. No API keys stored by ClipCrop.
- **Antigravity (handoff):** the installed Antigravity IDE (1.107.0) ships a launcher, `antigravity-ide.cmd` (in `%LOCALAPPDATA%\Programs\Antigravity IDE\_\bin\`), with `chat --mode agent "<prompt>"`. Run with the workspace as the working folder, it opens Antigravity on the ClipCrop folder and starts its agent, which reads `AGENTS.md`/`GEMINI.md` for full context. The adapter writes a **job brief** file into the job folder, launches `antigravity-ide chat --mode agent --reuse-window "Run ClipCrop reel job <id>: follow <brief path>"`, and sets the job to `waiting_for_agent`. The agent submits its result through a `creatoros reel` command. That command validates it and moves the job on. This is visible, not headless, so the job shows "Waiting for Antigravity" and can be cancelled. Not yet verified end to end. Verify it when building phase 2, including that the prompt reaches Antigravity's own agent.
- **Same handoff for any agent:** because the brief is a plain file plus a `creatoros reel` submit command, any filesystem agent (Claude in chat, Antigravity, others) can take a job by being told "run reel job <id>". Phase 1 uses exactly this, so phase 1 works from chat before any button exists.

The brain is chosen per reel, with a default in settings. A failed or unavailable brain fails the job with a clear message. It never silently falls back to a different brain.

### 7.8 Dashboard and app window

- New screens: **Reel types** (create from reference or description, edit recipe, preview), **Create reel** (pick content item or "new idea", type, mode, brain, inputs → button), **Jobs** (progress, logs, cancel, retry), and review (existing review flow, now with a video player, "revise with instruction", and a **beat editor**: a list of the generated beats where the owner changes text, visual or timing, then re-renders).
- **App window:** the existing local dashboard opened as a standalone app window (a browser "app mode" window started from a desktop shortcut), so it sits over the browser like its own program. A browser-extension side panel is a possible later step, not part of this design.

### 7.9 Local models for this laptop

Hardware: Ryzen 7 4800H (8 cores), RTX 3050 Laptop 4 GB VRAM, 15 GB RAM, ~50 GB free disk. Only one GPU model should be loaded at a time (4 GB), so the job runner unloads one before loading the next. Licences must be re-checked at install time.

| Job | Recommended | Fits because | Licence (commercial use) | Fallback |
|---|---|---|---|---|
| Speech-to-text + word timing | **faster-whisper `large-v3-turbo`, int8** | ~2–3 GB VRAM in int8. Good Hindi/Hinglish | MIT | `small` (≈1 GB) if memory is tight |
| Devanagari → Roman captions | **indic-transliteration** (Python) | CPU, tiny | MIT | AI4Bharat IndicXlit |
| Local brain: scripts, plans, JSON | **Qwen3 4B** (Q4, via Ollama) | ~2.5–3 GB VRAM | Apache 2.0 | Phi-4-mini 3.8B (MIT) |
| Local vision: read reference frames | **Gemma 3 4B** (Q4, via Ollama) | ~3–3.5 GB. Text + images in one model | Gemma terms (commercial allowed with use policy) | Moondream 2 (Apache 2.0), weaker |
| Cut / scene detection | **FFmpeg scene filter** or PySceneDetect | CPU | LGPL/GPL build (FFmpeg as a tool), BSD | — |
| Beats / music timing | **librosa** | CPU | ISC | — |
| Graphics render | **HyperFrames** (headless Chrome) | CPU/GPU, no model | per HyperFrames | FFmpeg drawtext |

Avoid on this laptop: 7B+ models on GPU (they spill to RAM and get very slow), and any model whose licence is research-only or non-commercial (e.g. some Qwen-VL 3B releases).

## 8. Phases

1. **Engine (agent-driven):** reel type and recipe records (including layouts), reference analysis, footage mode with Roman-letter captions, CLI commands (`creatoros reel ...`). Usable from chat with any agent. Tests on short sample clips.
2. **Button:** job runner, brain switch (Local + Claude), dashboard screens, approval on the rendered file hash.
3. **Generated visuals:** storyboard and HyperFrames composition, brand styling and media library, used both for fully automatic reels and for the generated region of split-screen footage reels, plus the beat editor.
4. **App window** and Antigravity adapter (after research).
5. **Later, separately designed:** voice cloning / AI voiceover.

## 9. Calls made in this design (owner to check)

- Reference reels are video files the owner supplies. The system does not download from Instagram or elsewhere. Only the *style* is copied, never another creator's words, footage or audio.
- Media folders move into the workspace (`assets/reels/...`) for portability. The `Documents/Viral Reel Studio` folders are superseded.
- Default output is 1080×1920 MP4 at 30 fps.
- Music is only what the owner puts in `music/`.

## 10. Owner answers

1. **Captions:** Roman letters, including for Hindi/Hinglish speech.
2. **Automatic mode:** no pause. It completes the whole reel, and the owner reviews it in review.
3. **Split screen:** footage mode supports layouts where part of the frame is generated and directed by the owner, with beat-level editing.

## 11. Left to the builder

- Exact schema field names and CLI command names, following existing ClipCrop conventions.
- Which small local language, vision and speech-to-text models to use (must fit 4 GB VRAM and allow commercial use).
- Whether captions render via FFmpeg styling or a HyperFrames overlay (choose by visual result).
- Job runner mechanics (in-process worker vs subprocess) as long as jobs survive a dashboard refresh and fail cleanly on crash.
- Sample test media (generated locally, not downloaded).
