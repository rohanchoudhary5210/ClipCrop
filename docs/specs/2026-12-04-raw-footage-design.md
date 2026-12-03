# Raw footage mode: design

## Why
Rohan wants one simple app that removes editing work. ReelMaker already makes faceless reels (script, voice, stock clips, captions, music). Raw footage mode adds the other half: Rohan records himself reading a script, gives ReelMaker the recording, and gets a finished reel without editing it by hand. ClipCrop's heavy parts (owner keys, signed approvals, web dashboard, agency stages, AI brains) stay out.

## Goals
- On the Create page, a **Faceless | Raw footage** switch. Faceless works exactly as today.
- Raw footage: pick a script and a recording, press **Make reel**, get the reel in `output\` with its `.txt` and `.srt`, like faceless reels.
- Each script line is found in the recording automatically. When a line was said more than once, the **last** take is used.
- On the storyboard, each line's frame shows its take. The selected line can switch to another take, play it, and move its start or end by 0.1 s.
- Three layouts:
  - **Split:** the screen on top (about 60%), and a separate webcam file on the bottom (about 40%).
  - **Screen + face:** the recording as is (screen with a small webcam box), scaled to the width, on a blurred background.
  - **Me:** a talking-head recording that fills the frame (cropped to 9:16).
  - **My voice (added 2026-12-04):** an audio-only recording (phone or PC mic). Your voice replaces the AI voice, and each line gets a stock clip or one of your clips, as in faceless mode.
- Works offline. With no CUDA libraries, transcription falls back to the CPU (the fix already made in ClipCrop).

## Non-goals
- AI picking takes, and free talk without a script.
- Folder watching or batch raw reels (later, if wanted).
- ClipCrop's effects, XML export, brains, jobs, owner keys and dashboard.

## Anti-goals (a failure even if it runs)
- Making a raw reel needs more steps than one faceless reel.
- Silently dropping or cutting a line. A line that isn't found is marked ⚠ on its frame and left out, and the app says so before rendering.
- Breaking faceless mode or the share and release zips for people who don't use raw mode.

## Approaches considered
- **A (chosen): copy the needed ClipCrop parts into ReelMaker** as `core/raw/`. ReelMaker stays standalone, and the zips keep working.
- B: ReelMaker imports ClipCrop as a library. This drags in ClipCrop's whole install and breaks the zips.
- C: ReelMaker runs ClipCrop's commands in the background. This needs a ClipCrop workspace, brand and reel type: the overhead being removed.

## How it fits ReelMaker
- `render.make_reel()` today does: `tts.make_voice()` → `(voice.wav, seg_times, words)`, then `visuals.pick()` plus `_segment_clip()` per part, then the shared tail (captions, music, loudness, encode, `.txt`, `.srt`).
- Raw mode replaces only the first two steps:
  - **Audio:** cut each line's chosen take from the recording's audio and join them into `voice.wav`. `seg_times` and `words` are built from the transcript words inside each take.
  - **Video:** cut the same ranges from the recording, framed by the chosen layout, then joined into `base.mp4`.
  - Everything after that is unchanged.
- The script format stays `hook` + `lines` + `cta`.
- The raw settings are stored in the script's existing `style` dict:
  - `mode: "raw"`
  - `recording`: the recording's path
  - `facecam`: the webcam file's path
  - `facecam_offset`: seconds
  - `layout`
  - `takes`: per line, the chosen take and the edge nudges
- So drafts, Duplicate and Open saved work without new storage.

## Copied from ClipCrop (into `core/raw/`)
- `transcribe.py`: faster-whisper word timings, FFmpeg audio decoding, CPU fallback, Hinglish romanization. Its ClipCrop error types become plain exceptions.
- Silence detection, from `media.py`.
- Nothing else.

## New code
- **Matcher:** script lines → takes. Words are normalized (lowercase, no punctuation, Hinglish spelling variants), and a fuzzy alignment finds every span that covers at least about 70% of a line's words in order. Each span becomes a take, and the last one is the default.
  - Edges are padded about 0.08 s, and never cross into a neighbour's words.
  - The transcript is cached next to the recording's job data, so switching takes or nudging doesn't transcribe again.
- **Layout filters:** one FFmpeg filter per layout. For Split, both files are assumed to start together; a **Face cam offset** nudge covers drift.
- **Create page:** the mode switch, a Recording card (file, optional face cam, layout, offset), and per line in the part editor: takes, Play, start and end nudges. In raw mode, the voice and background controls are hidden.

## Setup
- `faster-whisper` and `indic-transliteration` become optional. Raw mode checks for them and points to the Downloads page, which gets a **Raw footage (speech model, ~1.6 GB)** item.
- Faceless-only users install nothing new.

## Order of work
1. Make ReelMaker a git repo, with today's state as the first commit.
2. Matcher plus transcription, tested first on a real 30–45 s recording of a script with at least one repeated line. **Stop and review the matches with Rohan before any screen work.**
3. The raw render path and the three layouts.
4. Create page controls.
5. Downloads item and docs.

## Left to the builder
- The exact fuzzy-match threshold and the spelling-variant list, tuned on the real recording.
- The Split crop of the webcam file: centre crop, and the face is assumed centred.
- Tests: the matcher with fixtures, a layout filter smoke test on generated clips (as ClipCrop's tests do), and faceless output unchanged.
