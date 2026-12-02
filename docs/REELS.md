# Reel Studio

Reel Studio turns a ClipCrop short-video script and your own clips into an edited 1080×1920 reel. The reel follows the style of a **reel type**, can use a split-screen layout, and has captions in Roman letters. The finished MP4 is attached to the content item, which then waits in review for your approval. Nothing is ever published.

Use it from the dashboard's **Reel studio** page (phase 2) or from chat with any filesystem agent (phase 1). See the [Reel Studio design](superpowers/specs/2026-12-02-reel-studio-design.md).

## Dashboard

Open **Reel studio** in the dashboard sidebar.

1. **Create reel:**
   - Choose a short video script and a reel type.
   - Tick your clips in the order they should play. They're numbered.
   - Optionally choose music, an image or video for the generated half of a split layout, and an instruction.
   - Choose who plans the edit, then press **Create reel**.
2. **Jobs** shows each step: Queued → Transcribing → Planning the edit → Rendering → Done. The finished reel plays in the row and waits in **Review** for your approval.
   - **Revise** ("shorter hook, bigger captions") re-plans and re-renders the same footage.
   - **Retry** re-runs a failed job, with a different brain if you like.
   - **Cancel** stops a job that hasn't started a step yet.
3. **Reel types:** create one from a reference reel in your `style/` folder, or blank. **Edit style** changes the layout, split height, captions, zoom and music without touching JSON.

Jobs run one at a time, so only one model or render uses the graphics card. If the dashboard closes mid-job, the job shows "Interrupted when ClipCrop stopped. Press Retry."

### Who plans the edit (brains)

| Brain | Setup | How it works |
|---|---|---|
| **Claude** (default) | Claude Code installed and logged in | Runs in the background on your subscription with **no tools**. It can only return an edit plan, which ClipCrop checks. |
| **Local** | Install [Ollama](https://ollama.com), then `ollama pull qwen3:4b` | Runs on this computer with no internet. Plans are simpler than Claude's. |
| **Antigravity** | Antigravity IDE installed | Opens Antigravity on this workspace with a fixed prompt naming the job. Its agent follows `workflows/agency/reel.md`, submits the plan and renders. The job shows "Waiting for Antigravity" until then. |

A brain that isn't ready is greyed out, with the reason. If a plan is rejected, the brain gets one retry with the reasons, and then the job fails with both messages. ClipCrop never switches to a different brain on its own.

### Settings

Optional, in `config.json`:

```json
"reels": {"default_brain": "claude", "local_model": "qwen3:4b", "claude_model": null, "ollama_url": "http://127.0.0.1:11434",
          "encoder": "auto", "quality": "high"}
```

`ollama_url` must point at this computer.

- `encoder`: `auto` uses the Nvidia GPU encoder (NVENC) when it works and falls back to the CPU (`libx264`). You can also set `libx264` or `h264_nvenc` directly. NVENC needs a recent Nvidia driver; FFmpeg 8+ wants driver 610 or newer.
- `quality`: `standard` (fast, smaller file), `high` or `best` (slow, largest file).

## Setup

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[video]"
.\.venv\Scripts\python.exe -m creatoros doctor
```

`doctor` reports a `video` section. FFmpeg and ffprobe must be on PATH. The first transcription downloads the speech model (`large-v3-turbo`, about 1.6 GB) into the Hugging Face cache. If the GPU runs out of memory, ClipCrop falls back to the `small` model.

## Folders

Each brand gets `assets/reels/<brand_id>/`:

| Folder | What goes in it |
|---|---|
| `raw/` | Your camera clips. ClipCrop never modifies, moves or deletes them. |
| `style/` | Reference reels you want to copy the style of, plus the frames ClipCrop extracts from them |
| `music/` | Music beds you own or are licensed to use |
| `library/` | Images and clips for the generated region of split layouts |
| `export/` | Rendered reels. Each render gets a new file, and earlier renders are kept. |
| `jobs/` | One folder per job: transcripts, brief, plans, captions |

Media must be inside the workspace and inside the same brand's folders.

## Reel types

A reel type is a brand's reusable style, stored as a **recipe**:

- `width`, `height`, `fps`: default 1080×1920 at 30.
- `target_seconds` `{min, max}`, `hook_seconds`, `avg_shot_seconds`.
- `layout`: `{"kind": "full"}`, or `{"kind": "split", "generated_region": "top"|"bottom", "generated_ratio": 0.2–0.8}`.
- `captions`: `enabled`, `font`, `size`, `color`, `outline_color`, `outline`, `position` (`auto`|`top`|`center`|`bottom`), `max_words`, `highlight_color` (the current word, or `null`), `uppercase`. `auto` sits on the seam in split layouts and at 70% height otherwise.
- `zoom`: `punch_in` (1.0–1.6) applied to every `every_n_segments`-th segment.
- `music`: `volume`, `duck_under_speech`.

```powershell
creatoros reel analyze assets/reels/<brand>/style/ref.mp4          # measure only
creatoros reel type create --name "Talking tip" --from-reference assets/reels/<brand>/style/ref.mp4
creatoros reel type create --name "Split explainer" --recipe-file assets/split.json
creatoros reel type update <rtype-id> --recipe-file assets/bigger-captions.json
creatoros reel type list
```

A recipe file holds only the fields you want to change, for example `{"captions": {"size": 80}}`.

## Jobs

```text
transcribing → waiting_for_agent → planned → rendering → done
                                                       ↘ failed (error kept, content untouched)
```

```powershell
creatoros reel job create --content <cnt-id> --type <rtype-id> --clip assets/reels/<brand>/raw/take1.mp4 --clip assets/reels/<brand>/raw/broll.mp4 [--music ...] [--region-media ...] [--instruction "..."]
creatoros reel job show <rjob-id>                 # includes brief_path
creatoros reel job submit-plan <rjob-id> --plan <path>
creatoros reel job render <rjob-id>               # --baseline renders without an agent edit
creatoros reel job list --status waiting_for_agent
```

The content item must be a `short_video_script` of the same brand. The job transcribes every clip locally, converts the words to Roman letters, finds silences, and writes:

- `brief.md`: the script, your instruction, the recipe, and transcripts with timings.
- `baseline_plan.json`: all speech in order, with silences cut and clips without audio skipped.

An agent then follows [the reel workflow](../workflows/agency/reel.md). It edits the plan to pick the best takes, submits it, and renders. Plans are checked against `schemas/edit_plan.schema.json` and against the job's real clips and durations. A rejected plan names the segment at fault.

## Editing the cut

When the brain picks the wrong take or cuts in the wrong place, fix it yourself. Open **Edit cut** under a finished or failed reel in the Jobs list.

- **Transcript.** Your speech is listed sentence by sentence. Struck-through words are cut. Untick a sentence to cut it, or tick it to bring it back. To cut or keep only part of a sentence, select those words with the mouse and press **Cut** (or Delete) or **Keep** (or Enter). Kept words get a small pad so no syllable is clipped, and a long pause splits them into separate pieces.
- **Storyboard.** Each piece of the reel is a tile in play order. ▶ plays that piece, and the − and + buttons move its start or end by 0.1 s. B-roll pieces (clips without sound) can be removed here.
- **Undo.** ↶ and ↷, or Ctrl+Z and Ctrl+Y. Your changes are saved in the browser as you go, so a reload keeps them until the reel changes.
- **Save & render** checks the cut like any plan and renders it straight away, without asking the brain. The previous reel stays playable until the new one is ready, and if the render fails, it stays. A later **Revise** builds on your hand edit.
- **Reset to AI cut** brings back the brain's last plan (you can undo it).
- **Download timeline** saves an FCP7 XML file that Premiere Pro, DaVinci Resolve and Final Cut Pro (through its XML import) open, so you can finish the edit there. It holds the pieces on one video and one audio track; music, the split region, captions and effects are left out. Phone footage with a variable frame rate can land up to one frame off.

## Captions

Speech is transcribed locally, and Hindi is **transliterated, never translated**, into Hinglish as people type it: "क्या हाल है" becomes "kya haal hai". If a word comes out spelled differently from how you'd type it, add it as a case in `tests/test_reels_transcribe.py`.

The highlighted word is drawn slightly larger, and each caption line pops in. Every exported reel also gets a `.srt` subtitle file with the same name, ready to upload to YouTube or Facebook. It is a sidecar file, not part of what you approve.

Speech is levelled to −15 LUFS so every reel plays at the same loudness, and background music fades out over the last 1.5 seconds.

## Effects

After a reel renders, open **Effects** under it in the Jobs list to add effects from your local effects library: a spotlight that keeps you lit, a colour grade, cards and graphs above your head, and the rest of its catalog.

**Setup (once).** Put the effects library in an `effects/` folder at the workspace root, then install its Python 3.12 environment from the workspace root:

```powershell
py -3.12 -m venv effects\.venv; effects\.venv\Scripts\python.exe -m pip install -r effects\requirements.txt
```

Until that's done, the panel is greyed out and says what's missing.

**Using the panel.**

1. Press **+ Add effect** and pick one. Hover the effect to see what it does.
2. Set its start and end in seconds, or click a word in the word strip to time the selected row from that word.
3. Fill in any text or options the effect takes. An empty option uses the library's default.
4. **Preview frames** renders one still from the middle of each effect, with your captions drawn on, so you can check that nothing covers your face. This doesn't change the reel.
5. **Apply effects** renders the reel again with the effects under the captions. The new file replaces the reel in review, and it clears an earlier approval.

If an effect fails, or you cancel it, the previous reel stays, and the panel shows why. Effects render at 30 fps. A Revise renders without effects; your list is kept, so check the times and apply again.

**Licence.** The effects library has its own licence (PolyForm Shield). ClipCrop only calls its `scripts/fx.py`; the library is never committed, exported with the public source, or copied into workspace backups.

## Approval

The render is attached to the content item's `asset_paths` and the item moves to `review`. Owner approval covers the exact bytes of attached files, so **re-rendering after approval clears the approval** and the item returns to review.

## Not yet

- Generated visuals for the split region (HyperFrames), fully automatic reels, the beat editor and cut-on-beat: phase 3. Until then, the generated region shows the image or video you pass with `--region-media`, or a dark fill.
- App window: phase 4. Voice cloning: separate design.
- Effects on the split region's generated media, and effects suggested by the brain: later.
