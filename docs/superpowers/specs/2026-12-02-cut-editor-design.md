# Cut editor and timeline export: design

Date: 2026-12-02. Status: draft for owner approval. Builder check done; its five questions are settled below as marked "my call".

## Why

The owner records each reel as **one continuous take**. The AI brain picks the parts to keep, and when it is wrong it is wrong in two ways: it keeps the wrong part of the take (a fumbled sentence instead of the clean restart), and it puts cuts in the wrong place (mid-word, or leaving an "umm"). Today the only fix is typing a Revise instruction and hoping the next plan is better. The owner wants to fix the cut directly and then call ClipCrop finished for now.

Prior art the owner pointed at:
- **ReelMaker** (the owner's own app): a storyboard strip of 9:16 frames above a part editor, a quick preview of one part, autosave and undo.
- **FilmCraft** (open-source editor by ArtCraft): its "Lined Script" idea (edit against the transcript) and timeline interchange (FCP7 XML, OpenTimelineIO). The owner decided **not** to drive FilmCraft over MCP for now; only the basic ideas are borrowed.

## Goals

1. **Edit the cut by editing the transcript.** The whole recording is shown as text. Kept words are normal; cut words are struck through. The owner keeps or cuts whole sentences with one click and single words or ranges by selecting them. Cut points snap to word timings.
2. **Fine-tune each cut point** with −0.1 s / +0.1 s nudges, so a breath can stay or an "umm" can go.
3. **See the result as a storyboard strip**: one 9:16 frame per resulting piece, with its length, a ▶ that plays just that piece from the source clip, and the live total length.
4. **Save & render** turns the kept words into a normal edit plan. The plan goes through the same checks as an AI plan and renders without calling the brain. Captions and effects follow as they do today.
5. **Never lose work**: the editor autosaves a draft in the browser and has undo and redo.
6. **Timeline export**: a "Download timeline" button gives an FCP7 XML file of the current cut, which FilmCraft, Premiere and DaVinci Resolve can open, for edits too big for ClipCrop.

## Non-goals

- No FilmCraft MCP control, no FilmCraft install.
- No waveform or video scrubbing (the owner chose word-based cutting).
- No reordering of pieces, no per-piece zoom editing, no take matcher (one continuous take makes them rarely needed).
- No multi-track editing, transitions or colour.
- No importing a timeline back from FilmCraft or Premiere.

## Anti-goals

- A hand edit must never silently call the AI brain or re-plan.
- A hand edit must never produce a plan the render rejects later: it is checked before it is saved.
- The editor must not lose an unsaved edit on a refresh or a dashboard restart.

## Constraints

- It lives in the existing Reel studio Jobs list (React + FastAPI dashboard), owner-only, using the existing owner session and CSRF checks.
- The edit plan format stays as `schemas/edit_plan.schema.json` defines it (segments of clip, in, out, zoom; optional captions).
- Plans keep the reel type's length limit (`target_seconds.max` + slack); the editor shows the limit and refuses Save when over it, with the same message the check gives.
- Works with jobs that have several clips: their transcripts are shown one after another in the job's clip order.

## Approaches considered

1. **Transcript-first editor (chosen).** Edit the cut as text with word-snapped cuts, nudges, and a storyboard strip of the result. Uses the word timings ClipCrop already stores. Fixes both of the owner's problems directly.
2. **Segment cards with a take dropdown.** One card per AI segment with "other takes" found by text matching. Dropped: with one continuous take there are no separate takes to match, so it adds machinery without fixing the problem.
3. **Waveform and video scrubbing (CapCut-style).** More precise for non-speech moments, but much more to build in the browser and slower for everyday "cut after this word" fixes. Dropped by the owner in favour of words.
4. **Drive FilmCraft over MCP.** Possible, but FilmCraft is alpha with the least testing on Windows. The owner chose to borrow only the basic ideas; the FCP7 XML export keeps the door open.

## How it works

### Starting point
The editor opens on the job's current accepted plan (`edit_plan.json`). Every transcript word whose midpoint falls inside a segment is "kept"; every other word is "cut". This is the same rule `retimed_words` already uses.

### From kept words to segments (my calls, from the builder check)
- **The editor edits the plan's segments, not a fresh word list.** Its state is the current segment list. Cutting words trims or splits the segment they sit in; keeping cut words adds or extends a segment at those words. So **Save with no change writes back the identical plan**: the AI's padding, removed silences and segment order all survive.
- A newly kept range runs from its first word's start minus the baseline's padding (`PAD_SECONDS`) to its last word's end plus the padding. If it contains a pause of 0.4 s or more (the caption line-break gap), it splits there, as the baseline does with silences.
- A newly kept range joins its neighbour when they meet in the same clip. It is placed in clip-time order among the segments; segments the owner didn't touch keep the AI's order.
- **Nudges** move a piece's start or end by 0.1 s, clamped so in ≥ 0, out ≤ clip duration, and in < out.
- **B-roll segments** (clips without audio, so no words) stay as they are. They show in the strip, marked "B-roll", with a remove button, and are not in the text.
- **Zoom:** a changed or new piece keeps the zoom of the segment it came from, else 1.0. This keeps the AI's punch-ins without a zoom editor.
- **Captions:** a hand-edited plan sets `captions` to `null`, so captions are rebuilt from the kept words. Custom caption times from an AI plan would no longer line up.

### Screen
```
Edit cut ▾                                            0:18 / max 0:35   ↶ ↷
[▣ 0:03 ▶] [▣ 0:05 ▶] [▣ 0:04 ▶] [▣ 0:06 ▶]
───────────────────────────────────────────────────────────────────────────
clip_01.mp4
✓ Paisa bachana hai toh ye teen kaam karo.                      ◀−0.1 +0.1▶
✗ ~~Toh basically umm~~
✗ ~~pehla kaam hai ki aap apna~~
✓ Pehla kaam: har mahine ka budget banao.
[Save & render]  [Reset to AI cut]  [Download timeline]
```
- **Reset to AI cut** loads the last AI-made plan into the editor: `ai_plan.json` if a hand edit replaced it, else the current plan. It doesn't save anything; the owner still presses Save & render. (My call.)
- An **Edit cut** disclosure appears on a job row when the job is `done` or `failed` and has transcripts and an accepted plan.
- Sentences are split on the transcript's sentence punctuation, else on pauses of 0.4 s or more (the caption line-break gap).
- Clicking a sentence's ✓/✗ toggles the whole sentence. Selecting words with the mouse and pressing **Cut** or **Keep** (or `Delete` / `Enter`) changes just those words.
- Nudge buttons sit at each piece's start and end.
- **Storyboard strip:** one small 9:16 frame per piece, showing the source frame at the piece's start, its length, and a ▶ that plays only that piece in a small player. Playback comes from the source clip through a new owner-only clip stream with HTTP Range (media fragments `#t=in,out`), so nothing is rendered to preview.
- **Undo / redo:** an in-memory history of edits (buttons plus Ctrl+Z / Ctrl+Y).
- **Autosave:** the draft (kept words plus nudges) is saved to the browser's localStorage per job and plan, and restored when the editor reopens on the same plan. A newer plan (AI revise, or a save) discards the old draft. Wrapped in try/catch; the editor works without it.

### Save & render
1. The browser sends the kept ranges as a candidate plan.
2. The server checks it with the existing plan check (clips, times, length limit). Errors come back as a message naming the problem, and nothing changes.
3. On success it does three things (my calls):
   - It adds a revision entry worded for the brain: "The owner edited the cut by hand. Keep their choice of what stays and where it cuts unless asked otherwise." The entry goes into the existing `revisions` list, so a later **AI Revise builds on the hand edit** (the brain is shown the current plan, not the baseline), and the Effects panel's "edit changed" note works.
   - Before overwriting it, it copies the last AI-made plan to `ai_plan.json` (only if no copy exists yet for the current AI plan), then writes the hand plan as the job's accepted plan.
   - It queues a **plain render** on the background runner, with no planning step and no brain call. This works for every brain (local, Claude, Antigravity, chat agent). After a restart, `recover()` treats an interrupted hand render like an interrupted effects render: the job goes back to `done` with the previous reel and an "interrupted, press Save & render again" note, whatever its brain.
4. The render works like any render: the reel replaces the attached one, it clears approval, `effects_applied` becomes null and the effects draft is kept (the Effects panel already shows "The edit changed… apply again").

### Timeline export
- `GET` an FCP7 XML (`xmeml` version 5) file of the job's accepted plan: one sequence at the recipe's size and fps, V1 and A1 with one clip item per segment, file references to the raw clips by absolute `file://` path.
- **Frame rates (my call):** each source file carries its own rate from `probe`. 29.97, 59.94 and 23.976 are written as timebase 30, 60 or 24 with `ntsc` set to TRUE. Source in and out are counted in that file's frames; timeline positions are counted in sequence frames. Variable-frame-rate phone footage uses its average rate, so cuts can be off by a frame there, and the docs say so.
- Music, the split layout's generated region, captions and effects are **not** in the file (my call; the receiving editor gets the cut, the owner restyles there).
- Downloadable for any job with an accepted plan.

## Left to the builder

- Exact route names and request shapes, following the existing `owner/reels/job/{id}/...` pattern.
- How the runner is told "render only, don't plan" (for example a status or step value), as long as the brain is never called and recover() handles a restart mid-render.
- Thumbnail technique for the strip (a paused `<video>` at the piece's start is fine).
- Sentence-splitting details and keyboard shortcuts beyond those named.
- Test strategy, with tests for: kept-words → segments (gaps, clip changes, nudge clamping, zoom carry-over), the save route (refusal of an over-length or empty plan, CSRF, other brand), the no-brain render path, the clip stream's path checks, and the XML (frame counts, file paths with spaces and apostrophes).
