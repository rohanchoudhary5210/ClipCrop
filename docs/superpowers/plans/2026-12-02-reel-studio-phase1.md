# Reel Studio Phase 1 (Engine) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Any filesystem agent can turn a ClipCrop short-video script plus the owner's raw clips into an edited 1080×1920 MP4 in a chosen reel type's style (including split-screen layouts and Roman-letter captions), attached to the content item and waiting in review.

**Architecture:** A new `creatoros/reels/` package adds two schema-validated entities (`reel_type`, `reel_job`), FFmpeg-based media probing, local transcription with Roman-letter captions, reference analysis, a job "brief → agent writes edit plan → submit → render → attach" handoff, and an FFmpeg renderer. The thinking (choosing takes, ordering, zoom cues) is done by whichever agent runs the job from chat, so no brain adapter is needed yet (phase 2). A deterministic baseline plan (speech only, silences removed) lets the renderer run and be tested without any agent.

**Tech Stack:** Python 3.11+ (venv runs 3.14), FFmpeg/ffprobe 9 on PATH (gyan full build, includes libass), faster-whisper (`large-v3-turbo`, int8), indic-transliteration, pytest.

**Spec:** `docs/superpowers/specs/2026-12-02-reel-studio-design.md`

## Global Constraints

- Default output: 1080×1920 MP4 (H.264 + AAC), 30 fps.
- Captions are always Roman letters. Hindi speech is transcribed then **transliterated, never translated**.
- Original clips are read-only. The system never modifies, moves or deletes them.
- Media folders live in the workspace: `assets/reels/<brand_id>/{raw,style,music,library,export,jobs}/`.
- Music comes only from the brand's `music/` folder or a path the owner supplies inside the workspace.
- Brand isolation: a job may only use a reel type, content item and media of the same brand.
- Every record goes through `StorageEngine.create/update` (schema validation, activity log). Content changes go through `creatoros.lifecycle.update_content` / `transition_content` so history and approval rules apply.
- The rendered MP4 is attached via `asset_paths`. The existing approval hash covers asset bytes, so a re-render invalidates approval. Do not add a parallel mechanism.
- New Python deps go in a new optional group `video` in `pyproject.toml`. Core ClipCrop must import and pass tests without them. Video tests skip when FFmpeg or the deps are missing.
- Local GPU budget is 4 GB: load at most one model at a time, default `compute_type="int8"`, device `"auto"`.
- This workspace is **not a git repo**. Each task's final step is a handover checkpoint: `.venv\Scripts\python.exe -m creatoros session handover --objective "Reel Studio phase 1" --done "<task>" --next "<next task>"`.
- Run tests with `.venv\Scripts\python.exe -m pytest <path> -v`.

## Review Focus

1. **Clip with no audio track** (silent B-roll): probe, silence detection and transcription must treat it as visual-only (no words, no crash), and the baseline plan must skip it rather than fail. Test in Task 3 and Task 6.
2. **Source not 9:16** (16:9 landscape, 4:3, already vertical): footage is scaled to cover its region and center-cropped, never stretched or letterboxed. Test in Task 8.
3. **Paths with spaces and non-ASCII** (e.g. `Raw Footage/मेरा क्लिप.mp4`): FFmpeg arguments and the `subtitles=` filter path (Windows drive colon) must be escaped. Test in Task 8.
4. **Bad edit plan from an agent** (unknown clip, `out` beyond clip duration, `in >= out`, other brand's media): `submit_plan` rejects it with a message naming the segment, and the job stays `waiting_for_agent`. Test in Task 6.
5. **Render interrupted or failing**: no half-written MP4 in `export/`, content item unchanged, job `failed` with the FFmpeg error tail. Test in Task 8.

---

### Task 1: Video dependency group and doctor checks

**Files:**
- Modify: `pyproject.toml` (add `video` extra)
- Create: `creatoros/reels/__init__.py`
- Create: `creatoros/reels/tools.py`
- Modify: `creatoros/cli.py` (`_doctor` at line ~51: add video report)
- Test: `tests/test_reels_tools.py`

**Interfaces:**
- Produces: `find_tool(name: str) -> str | None` (absolute path to `ffmpeg`/`ffprobe` or None); `require_tool(name: str) -> str` (raises `DegradedEnvironmentError` with an install hint); `video_status() -> dict[str, bool]` with keys `ffmpeg`, `ffprobe`, `faster_whisper`, `indic_transliteration`; `run_tool(args: list[str], *, timeout: float = 600) -> subprocess.CompletedProcess[str]` (list args, never `shell=True`; raises `ReelError` with the last 20 stderr lines on non-zero exit).
- `ReelError(CreatorOSError)` defined in `creatoros/reels/__init__.py`.

- [ ] **Step 1: Write failing tests**: `test_find_tool_missing_returns_none` (patch `shutil.which` → None), `test_require_tool_missing_raises_degraded`, `test_run_tool_failure_raises_reel_error_with_stderr_tail` (run `ffprobe` on a nonexistent file, skip if no ffprobe), `test_doctor_reports_video_keys` (`main(["--root", ..., "--json", "doctor"])` output contains `"video"` with the four keys).
- [ ] **Step 2: Run** `pytest tests/test_reels_tools.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement.** Add to `pyproject.toml`: `video = ["faster-whisper>=1.1.0", "indic-transliteration>=2.3.0"]`. `video_status` uses `importlib.util.find_spec`. `_doctor` adds `"video": video_status()` but does **not** change `healthy` (video is optional).
- [ ] **Step 4: Run** the tests. Expected: PASS. Run the full suite. Expected: all 77 existing tests still pass.
- [ ] **Step 5: Install** `.venv\Scripts\python.exe -m pip install -e ".[video]"`, then run `doctor --json` and confirm all four video keys are `true`.
- [ ] **Step 6: Checkpoint.**

### Task 2: Reel entities, recipe and layout

**Files:**
- Create: `schemas/reel_type.schema.json`, `schemas/reel_job.schema.json`, `schemas/edit_plan.schema.json`
- Modify: `creatoros/schemas.py` (`ENTITY_SPECS`; `check_referential_integrity` for the new references)
- Create: `creatoros/reels/recipe.py`
- Test: `tests/test_reels_recipe.py`

**Interfaces:**
- `ENTITY_SPECS["reel_type"] = EntitySpec("reel_type", "reel_types", "reel_type.schema.json", "rtype")`, `ENTITY_SPECS["reel_job"] = EntitySpec("reel_job", "reel_jobs", "reel_job.schema.json", "rjob")`.
- `reel_type` required fields: `id, schema_version, revision, brand_id, name, recipe, created_at, updated_at`. Optional: `description`, `reference_paths: list[str]`, `measured: object` (raw analysis output), `archived`, `deleted`.
- `recipe` object: `width` (int, default 1080), `height` (1920), `fps` (30), `target_seconds: {min, max}` (15, 60), `hook_seconds` (3.0), `avg_shot_seconds` (2.5), `layout`, `captions`, `zoom`, `music`.
  - `layout`: `{"kind": "full"}` or `{"kind": "split", "generated_region": "top"|"bottom", "generated_ratio": 0.5}` (ratio 0.2–0.8).
  - `captions`: `{"enabled": true, "font": "Arial", "size": 64, "color": "#FFFFFF", "outline_color": "#000000", "outline": 4, "position": "auto"|"top"|"center"|"bottom", "max_words": 3, "highlight_color": "#FFD400"|null, "uppercase": false}`. `"auto"` means centred on the seam in split layouts, at 70% height in full layout.
  - `zoom`: `{"punch_in": 1.15, "every_n_segments": 2}` (`punch_in` 1.0 disables).
  - `music`: `{"volume": 0.18, "duck_under_speech": true}`.
- `reel_job` required fields: `id, schema_version, revision, brand_id, content_id, reel_type_id, status, clips, created_at, updated_at`. `status` enum: `transcribing, waiting_for_agent, planned, rendering, done, failed`. Optional: `music_path`, `region_media_path` (fills the generated region in phase 1), `instruction`, `plan_path`, `output_path`, `error`, `content_revision_rendered`.
- `clips`: array of `{ "path": str, "duration": number, "has_audio": bool, "width": int, "height": int }`.
- `edit_plan.schema.json`: `{ "segments": [ { "clip": str, "in": number, "out": number, "zoom": number (1.0–1.6, default 1.0) } ], "captions": [ { "text": str, "start": number, "end": number } ] | null }`. `captions: null` means "generate from transcript words of the chosen segments".
- Referential integrity: `reel_type.brand_id` → brand; `reel_job.brand_id` → brand; `reel_job.content_id` → content with same `brand_id`; `reel_job.reel_type_id` → reel_type with same `brand_id`.
- `recipe.py` produces: `DEFAULT_RECIPE: dict`, `merge_recipe(base: dict, overrides: dict) -> dict` (deep merge, then validated against the recipe sub-schema), `Rect = NamedTuple(x, y, w, h)`, `regions(recipe: dict) -> dict[str, Rect]` returning key `"footage"` and, for split layouts, `"generated"`. Pixel heights are rounded to even numbers, and the two regions tile the frame exactly.

- [ ] **Step 1: Write failing tests**: `test_reel_type_round_trip` (create via `storage.create("reel_type", ...)` with `DEFAULT_RECIPE`, read back equal); `test_reel_type_other_brand_job_rejected` (job whose `reel_type_id` belongs to `brand-other` raises `ValidationError`); `test_merge_recipe_deep`; `test_merge_recipe_rejects_ratio_out_of_range` (`generated_ratio=0.9` raises); `test_regions_split_top` (1080×1920, top, 0.5 → generated `Rect(0,0,1080,960)`, footage `Rect(0,960,1080,960)`); `test_regions_split_odd_ratio_even_heights` (ratio 0.37 → both heights even and summing to 1920); `test_regions_full`. Reuse the `production_workspace` fixture pattern from `tests/test_production.py`, extracted to `tests/conftest.py` if not already shared.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** the schemas, specs, integrity checks and `recipe.py`.
- [ ] **Step 4: Run** the new tests plus the full suite, then `creatoros validate`. Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 3: Media folders, probing, silences, cuts

**Files:**
- Create: `creatoros/reels/media.py`
- Create: `tests/reels_media.py` (test helper that generates sample clips with FFmpeg `lavfi`. Nothing is downloaded.)
- Test: `tests/test_reels_media.py`

**Interfaces:**
- `reel_folders(storage: StorageEngine, brand_id: str) -> dict[str, Path]` with keys `raw, style, music, library, export, jobs`. Creates them under `assets/reels/<brand_id>/` and uses `safe_resolve`.
- `MediaInfo = NamedTuple(duration: float, width: int, height: int, fps: float, has_audio: bool)`; `probe(path: Path) -> MediaInfo` (ffprobe JSON). Raises `ReelError` for files with no video stream.
- `detect_silences(path: Path, *, noise_db: float = -35.0, min_silence: float = 0.35) -> list[tuple[float, float]]` (FFmpeg `silencedetect`). Returns `[(0.0, duration)]` when `has_audio` is false.
- `detect_cuts(path: Path, *, threshold: float = 0.3) -> list[float]` (FFmpeg `select='gt(scene,T)'` + `showinfo`, parse `pts_time`).
- `extract_frames(path: Path, times: list[float], out_dir: Path) -> list[Path]` (one JPEG per time, max 12, named `frame_<ms>.jpg`).
- Test helper: `make_clip(path, *, seconds, size=(1280,720), tone_segments=[(start,end)] | None, color="blue", cuts_at=[]) -> Path`. Tone where speech should be, silence elsewhere. A colour change at each `cuts_at` time. No audio stream if `tone_segments is None`.

- [ ] **Step 1: Write failing tests** (module-level `pytest.mark.skipif(find_tool("ffmpeg") is None)`): `test_probe_landscape`; `test_probe_no_audio_has_audio_false`; `test_detect_silences_finds_gap` (tone 0–2 s, silence 2–3 s, tone 3–5 s → one silence ≈ (2.0, 3.0) ±0.15); `test_detect_silences_no_audio_whole_clip`; `test_detect_cuts` (colour changes at 2 s and 4 s → two cuts ±0.1); `test_extract_frames_count`; `test_reel_folders_created_and_brand_scoped`; `test_probe_unicode_path` (`Raw Footage/मेरा क्लिप.mp4`).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** using `run_tool`. Always pass paths as list arguments.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 4: Transcription and Roman-letter captions

**Files:**
- Create: `creatoros/reels/transcribe.py`
- Test: `tests/test_reels_transcribe.py`

**Interfaces:**
- `Word = NamedTuple(text: str, start: float, end: float)`.
- `transcribe(path: Path, *, model_name: str = "large-v3-turbo", compute_type: str = "int8", language: str | None = None, model_factory: Callable | None = None) -> tuple[str, list[Word]]` returns `(detected_language, words)` using faster-whisper with `word_timestamps=True` and `vad_filter=True`. `model_factory` exists for tests. The default lazily imports `faster_whisper.WhisperModel(model_name, device="auto", compute_type=compute_type)`. On a CUDA out-of-memory or model-load failure, it retries once with model `"small"` and records the fallback. Returns `("", [])` for clips with `has_audio=False` without loading a model.
- `romanize(text: str) -> str`: converts every Devanagari run to Hinglish-style Roman letters and leaves Latin text unchanged. Algorithm, per Devanagari word:
  1. `indic_transliteration.sanscript.transliterate(word, DEVANAGARI, ITRANS)`.
  2. **Schwa deletion:** if the Devanagari word ends in a bare consonant (no matra, no virama) and has 2+ aksharas, drop the final inherent `a`.
  3. Long vowels: `A` → `aa` inside a word, but `a` when it is the word's last letter (`kyA`→`kya`, `kA`→`ka`, `hAl`→`haal`, `Aj`→`aaj`). `I`→`i`, `U`→`u`, `ai`/`au` kept.
  4. Nasals `M`/`.n`/`~N` → `n`. Lowercase everything.
- `romanize_words(words: list[Word]) -> list[Word]`.

- [ ] **Step 1: Write failing tests**: `test_romanize_basic` (`"क्या हाल है"` → `"kya haal hai"`, `"नमस्ते"` → `"namaste"`, `"दोस्तों"` → `"doston"`); `test_romanize_mixed_keeps_english` (`"आज का reel super है"` → `"aaj ka reel super hai"`); `test_romanize_latin_unchanged`; `test_transcribe_uses_factory_and_returns_words` (fake model yields two segments with words); `test_transcribe_no_audio_skips_model` (factory never called); `test_transcribe_oom_falls_back_to_small` (factory raises `RuntimeError("CUDA out of memory")` for the first name).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** If a rule above disagrees with a test case, the test case wins. Add more real words from the owner's first transcripts as test cases.
- [ ] **Step 4: Run.** Expected: PASS. Then run one real transcription manually on a 5-second recording and note the GPU memory used (`nvidia-smi`) in the checkpoint.
- [ ] **Step 5: Checkpoint.**

### Task 5: Reference analysis → reel type

**Files:**
- Create: `creatoros/reels/analyze.py`
- Test: `tests/test_reels_analyze.py`

**Interfaces:**
- Consumes: `probe`, `detect_cuts`, `detect_silences`, `extract_frames`, `transcribe`, `DEFAULT_RECIPE`, `merge_recipe`.
- `analyze_reference(storage: StorageEngine, brand_id: str, video_path: Path, *, transcriber: Callable = transcribe) -> dict` returns `{"measured": {...}, "suggested_recipe": {...}, "frames": [relative paths]}`. `measured` holds `duration, width, height, cut_times, avg_shot_seconds, hook_seconds` (time of the first cut or first silence after 1 s, capped at 6), `words_per_second, speech_ratio`. `suggested_recipe` = `merge_recipe(DEFAULT_RECIPE, {...measured-derived fields})`: `avg_shot_seconds`, `hook_seconds`, `target_seconds` = duration ±25%, and `captions.max_words` = 2 if words_per_second > 3 else 3. Frames go to `assets/reels/<brand>/style/<stem>_frames/` at the first frame plus each cut, max 12.
- `create_reel_type(storage: StorageEngine, brand_id: str, *, name: str, recipe: dict, reference_paths: list[str] | None = None, measured: dict | None = None, description: str = "") -> dict`.
- `update_reel_type(storage: StorageEngine, reel_type_id: str, *, recipe_overrides: dict, expected_revision: int | None = None) -> dict` uses `merge_recipe`.
- The reference video must be inside the workspace. A path outside raises `ValidationError` telling the owner to copy it into `assets/reels/<brand>/style/`.

- [ ] **Step 1: Write failing tests**: `test_analyze_measures_cuts_and_hook` (generated clip, cuts at 2 s and 4 s, 6 s long → `avg_shot_seconds≈2.0`, `hook_seconds≈2.0`); `test_analyze_outside_workspace_rejected`; `test_create_and_update_reel_type` (override `layout` to split top 0.5, then `regions()` gives two regions); `test_frames_written_under_brand_style`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Use a fake transcriber in tests.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 6: Reel jobs, agent brief, baseline plan, plan submission

**Files:**
- Create: `creatoros/reels/jobs.py`
- Create: `workflows/agency/reel.md` (agent playbook)
- Test: `tests/test_reels_jobs.py`

**Interfaces:**
- Consumes: entities from Task 2, media from Task 3, `transcribe`/`romanize_words` from Task 4.
- `create_job(storage, scope: ProductionScope, *, content_id: str, reel_type_id: str, clips: list[str], music_path: str | None = None, region_media_path: str | None = None, instruction: str = "", transcriber: Callable = transcribe) -> dict`. Validates the brand and that the content `format == "short_video_script"`. Probes each clip and refuses non-video files. Writes `jobs/<job_id>/transcripts.json` (per clip: language, romanized words, silences), `jobs/<job_id>/baseline_plan.json`, and `jobs/<job_id>/brief.md`. Ends in status `waiting_for_agent`. Paths are stored workspace-relative.
- `baseline_plan(job: dict, transcripts: dict) -> dict`: for each clip **with audio**, in the given order, one segment per speech region (complement of silences), padded 0.08 s each side, clamped to `[0, duration]`, and dropping regions under 0.3 s. Audio-less clips are skipped. `zoom` is `recipe.zoom.punch_in` on every `every_n_segments`-th segment, else 1.0. `captions: null`.
- `brief.md` contains: the content's hook, body, caption and CTA; the recipe as JSON; per-clip transcript lines with timings; the owner's instruction; the paths of `baseline_plan.json` and `schemas/edit_plan.schema.json`; and the exact next commands: `creatoros reel job submit-plan <job_id> --plan <path>` then `creatoros reel job render <job_id>`. It also tells the agent: match the script, choose the best take of repeated lines, remove fillers and retakes, keep the hook within `hook_seconds`, and keep the total within `target_seconds`.
- `submit_plan(storage, job_id: str, plan_path: str) -> dict`: schema-validates. Every `segment.clip` must be one of the job's clips, `0 <= in < out <= clip duration + 0.05`, and the total duration must be at most `target_seconds.max + 5`. Errors name the segment index. On success it copies the plan to `jobs/<id>/edit_plan.json` and sets `plan_path` and status `planned`. On failure the status is unchanged.
- `workflows/agency/reel.md`: how an agent runs a job from chat: `reel job show`, read the brief, write a plan (start from the baseline), submit, render, report the output path. Register it wherever `creatoros agency list` reads workflows.

- [ ] **Step 1: Write failing tests**: `test_create_job_writes_brief_and_baseline` (fake transcriber; brief contains the submit command and the hook text); `test_create_job_other_brand_content_rejected`; `test_create_job_non_script_content_rejected`; `test_baseline_skips_audioless_clip_and_trims_silence` (Review Focus 1); `test_submit_plan_rejects_unknown_clip`, `test_submit_plan_rejects_out_beyond_duration`, `test_submit_plan_rejects_in_ge_out`, each asserting that the message contains `segment 0` and that the status stays `waiting_for_agent` (Review Focus 4); `test_submit_plan_accepts_baseline`; `test_agency_list_includes_reel`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 7: Caption track builder (ASS)

**Files:**
- Create: `creatoros/reels/captions.py`
- Test: `tests/test_reels_captions.py`

**Interfaces:**
- `CaptionLine = NamedTuple(text: str, start: float, end: float, words: list[Word])`.
- `captions_from_plan(plan: dict, transcripts: dict) -> list[CaptionLine]`: if `plan["captions"]` is set, use it (words empty). Otherwise take the romanized words inside each segment, re-time them onto the output timeline (segment offsets), and group them into lines of at most `max_words`, breaking early at a gap of 0.4 s or more.
- `build_ass(lines: list[CaptionLine], recipe: dict) -> str`: an ASS document with `PlayResX/PlayResY` = recipe size, one style from `recipe.captions` (colours converted to ASS `&HBBGGRR&`), and the vertical position from `position` and `regions(recipe)`. When `highlight_color` is set and words are known, each word gets a `\k` karaoke tag. `uppercase` uppercases the text.

- [ ] **Step 1: Write failing tests**: `test_retime_onto_output_timeline` (segment clip A 2.0–4.0 then clip B 1.0–2.0; a word at A 3.0 → 1.0 and a word at B 1.5 → 2.5); `test_group_max_words_and_gap_break`; `test_build_ass_colors_and_resolution` (contains `PlayResX: 1080`, `&H00FFFFFF&`); `test_auto_position_split_sits_on_seam` (split top 0.5 → `\pos(540,960)`); `test_explicit_captions_override`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 8: Renderer

**Files:**
- Create: `creatoros/reels/render.py`
- Test: `tests/test_reels_render.py`

**Interfaces:**
- Consumes: `regions`, `probe`, `captions_from_plan`, `build_ass`, `run_tool`, `reel_folders`.
- `build_ffmpeg_args(job: dict, plan: dict, recipe: dict, ass_path: Path | None, out_path: Path) -> list[str]` is pure, so it can be unit-tested. Per segment: `trim`/`atrim` + `setpts`/`asetpts`; scale to **cover** the footage region (`force_original_aspect_ratio=increase`) then `crop` centred (Review Focus 2); zoom > 1.0 via scale-up + centre crop; `concat`. Split layout: the generated region is filled from `region_media_path` (image → `loop`, video → `trim`/loop to length, both cover + crop), or from a solid colour `#111111` when absent, then `vstack` in the order given by `generated_region`. Captions: `subtitles=` with the path escaped for FFmpeg's filter syntax (`\` → `/`, `:` → `\:`, `'` escaped) (Review Focus 3). Music: `aloop` to length at `recipe.music.volume`, ducked with `sidechaincompress` keyed by the speech track when `duck_under_speech`, then `amix`. Output: `-r fps -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p -c:a aac -b:a 160k -movflags +faststart`.
- `render_job(storage, job_id: str) -> dict`: requires status `planned` (or `done`/`failed` for a re-render). Sets `rendering`. Writes `captions.ass` in the job folder, renders to `export/<content_id>-r<content_revision+1>.tmp.mp4`, then renames atomically to `.mp4`. On failure: deletes the temp file, sets status `failed` and `error` (the FFmpeg stderr tail), leaves the content untouched, and raises `ReelError` (Review Focus 5). On success it calls `finish_job` (Task 9).

- [ ] **Step 1: Write failing tests**: `test_args_cover_crop_not_stretch` (args contain `force_original_aspect_ratio=increase` and `crop=1080:1920`); `test_args_split_vstack_order` (top generated → generated stream first in `vstack`); `test_args_escape_windows_subtitle_path` (`C:\Users\A B\जॉब\captions.ass` → `subtitles='C\:/Users/A B/जॉब/captions.ass'`); `test_render_landscape_clip_to_vertical` (end-to-end with a generated 1280×720 clip and the baseline plan → output probes 1080×1920, 30 fps, duration = plan total ±0.2); `test_render_split_with_image_region`; `test_render_failure_leaves_no_file_and_content_unchanged` (patch `run_tool` to raise; export has no `.mp4`/`.tmp.mp4`; content revision unchanged; job `failed`); `test_originals_unchanged` (sha256 of the clips before and after a render are equal).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS. Open one rendered sample and look at it: captions readable, split seam correct.
- [ ] **Step 5: Checkpoint.**

### Task 9: Attach to content, move to review, approval interplay

**Files:**
- Modify: `creatoros/reels/render.py` (add `finish_job`)
- Test: `tests/test_reels_finish.py`

**Interfaces:**
- `finish_job(storage, job: dict, output_rel: str) -> dict`: in one `storage.transaction("reel_render")`, replaces any earlier reel output in `content.asset_paths` (a path under `assets/reels/<brand>/export/` starting with `<content_id>-r`) with `output_rel` via `update_content(..., changed_by="reel_studio", note="Rendered reel")`. If the content status is before `review`, it calls `transition_content(storage, content_id, "review", ...)` (check the allowed transition chain in `lifecycle.py` and step through intermediate statuses only if the lifecycle requires it). Sets the job to `done` with `output_path` and `content_revision_rendered`. Old export files are kept on disk (history), not deleted.

- [ ] **Step 1: Write failing tests**: `test_finish_attaches_and_moves_to_review`; `test_rerender_replaces_asset_not_appends`; `test_rerender_after_approval_revokes_approval` (approve with the `_approve` helper pattern from `tests/test_production.py`, re-render, assert `approval.approved is False` and status `review`); `test_old_export_file_kept`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 10: `creatoros reel` CLI, docs, end-to-end

**Files:**
- Modify: `creatoros/cli.py` (`build_parser`: new `reel` group; `main`: dispatch)
- Create: `docs/REELS.md`
- Modify: `AGENTS.md` (one line in §4 "During Work" pointing to `workflows/agency/reel.md` and `docs/REELS.md`), `docs/CHANGELOG.md`, `docs/ROADMAP.md`
- Test: `tests/test_reels_cli.py`

**Interfaces (commands, all support `--json` and `--root`):**
- `reel analyze <video> [--brand B]` → `analyze_reference` output.
- `reel type create --name N [--from-reference <video>] [--recipe-file <json>] [--brand B] [--description D]`
- `reel type list [--brand B]`, `reel type show <id>`, `reel type update <id> --recipe-file <json>` (the file holds overrides).
- `reel job create --content <cnt-id> --type <rtype-id> --clip <path> [--clip ...] [--music <path>] [--region-media <path>] [--instruction TEXT]`
- `reel job show <id>` (record + brief path), `reel job list [--brand B] [--status S]`
- `reel job submit-plan <id> --plan <path>`
- `reel job render <id> [--baseline]` (`--baseline` submits the baseline plan first, for a no-agent quick render)

- [ ] **Step 1: Write failing tests**: `test_cli_type_create_from_reference_and_list`; `test_cli_job_create_submit_render_end_to_end` (generated clips with speech tone and silence plus one audio-less B-roll clip; split recipe with an image region; `job render --baseline`; output exists, is 1080×1920, content in `review`, asset attached); `test_cli_errors_are_json_with_nonzero_exit` (bad plan → exit code ≠ 0, JSON error message names the segment).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** the parser and dispatch following the existing group pattern (`args.group == "reel"`), using `resolve_production_scope` for brand defaults. Write `docs/REELS.md`: folders, the reel type/recipe fields, the job lifecycle, the commands, Roman captions, and what phase 2 adds.
- [ ] **Step 4: Run** the new tests, the **full suite**, and `creatoros validate`. Expected: all PASS.
- [ ] **Step 5: Manual acceptance with the owner's media:** the owner records about 30 s talking to camera with a retake, drops it in `assets/reels/<brand>/raw/`, and picks one reference reel in `style/`. Then run `reel type create --from-reference`, `reel job create`, have the agent in chat follow the brief and submit a plan, render, and the owner watches it in review.
- [ ] **Step 6: Checkpoint**, then run the session completion workflow.

---

## Deferred to later phases (not in this plan)

- Brain adapters (Local/Ollama, Claude headless, Antigravity handoff launcher), job runner and dashboard screens: **phase 2**.
- HyperFrames-generated content for the split region, fully automatic reels, beat editor, cut-on-beat music sync, brand styling: **phase 3**.
- App window: **phase 4**. Voice: separate design.
