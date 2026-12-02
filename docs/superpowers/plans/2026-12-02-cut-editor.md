# Cut Editor and Timeline Export Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the owner fix a reel's cut by editing its transcript (keep or cut words, nudge cut points), render it without the AI brain, and export the cut as an FCP7 XML timeline.

**Architecture:** The editing algorithm is a pure TypeScript module (`cut.ts`) that edits the plan's segment list and is unit-tested with Node's built-in test runner. The server checks and saves a hand plan, keeps the last AI plan as `ai_plan.json`, and renders it on the existing single-worker runner under a new `step: "cut"` that never calls a brain. A pure Python module writes the FCP7 XML.

**Tech Stack:** Python 3.14, FastAPI, pytest; React 19 + TypeScript, Vite; Node 24 `node --test` with type stripping.

**Spec:** `docs/superpowers/specs/2026-12-02-cut-editor-design.md`

## Global Constraints

- A hand edit never calls the AI brain or re-plans (the anti-goal). This holds through Save, failure, Cancel, Retry and restart.
- A hand plan goes through `check_plan` before it is saved. If the check fails, nothing on disk or in the job changes.
- Save with no change writes back the identical segment list.
- Newly kept ranges pad by `PAD_SECONDS` (0.08, `creatoros/reels/jobs.py`) and split at gaps ≥ `GAP_BREAK_SECONDS` (0.4, `creatoros/reels/captions.py`). The TS module mirrors these values: `PAD = 0.08`, `GAP = 0.4`.
- The nudge step is 0.1 s, clamped so `0 ≤ in < out ≤ clip duration`.
- A hand plan sets `captions: null`.
- Revision note text (exact): `The owner edited the cut by hand. Keep their choice of what stays and where it cuts unless asked otherwise.`
- Interrupt note text (exact): `Interrupted when ClipCrop stopped. Press Save & render again.`
- Owner-only routes: each POST uses `auth.owner_mutation`, each GET uses `owner_read`, and every job lookup goes through `_visible` (another brand's job returns 404).
- The XML export leaves out music, the generated region, captions and effects.
- Commits never carry a Co-Authored-By line.
- `cut.ts` uses erasable TypeScript only (no enums, namespaces or parameter properties) and imports nothing, so Node can run it with type stripping.

## Review Focus

1. Hinglish transcripts often have no sentence punctuation. A long stretch of speech with no pause must still split into clickable sentences of at most 15 words (tested in Task 1).
2. The owner cuts every word. Save is refused with a message, and the old cut and reel stay (Task 3).
3. A draft autosaved for an older plan must never be restored over a newer AI or hand plan (tested in Task 1 via `draftFor`).
4. A workspace path with a space and an apostrophe must work for the clip stream and the XML `pathurl` (Tasks 3 and 4).
5. Pressing Save twice quickly: the second press gets a 409 and nothing is queued twice (Task 3).

---

### Task 1: Cut algorithm (TypeScript)

**Files:**
- Create: `dashboard/web/src/cut.ts`
- Create: `dashboard/web/tests/cut.test.ts`
- Modify: `dashboard/web/package.json` (add `"test": "node --test tests/"`)
- Modify: `.github/workflows/checks.yml` (dashboard job: add `- run: npm test` before `npm run build`)

**Interfaces:**
- Produces, in `cut.ts`:
  ```ts
  export type Word = {text: string; start: number; end: number};
  export type SourceClip = {index: number; path: string; name: string; duration: number; has_audio: boolean; words: Word[]};
  export type Segment = {clip: string; in: number; out: number; zoom?: number};
  export const PAD = 0.08, GAP = 0.4, NUDGE = 0.1, MAX_SENTENCE_WORDS = 15;
  export function keptMask(clip: SourceClip, segments: Segment[]): boolean[];       // word kept iff its midpoint lies in a segment of that clip
  export function sentences(clip: SourceClip): [number, number][];                  // inclusive word-index ranges
  export function cutWords(segments: Segment[], clip: SourceClip, from: number, to: number): Segment[];
  export function keepWords(segments: Segment[], clip: SourceClip, from: number, to: number): Segment[];
  export function nudge(segments: Segment[], index: number, edge: "in" | "out", delta: number, clips: SourceClip[]): Segment[];
  export function removeSegment(segments: Segment[], index: number): Segment[];
  export function totalSeconds(segments: Segment[]): number;
  export type Draft = {base: Segment[]; segments: Segment[]};
  export function draftFor(stored: unknown, current: Segment[]): Segment[] | null;   // stored draft's segments only if its base deep-equals current
  ```
  None of the functions mutate their inputs. Times are rounded to 3 decimals.

- [ ] **Step 1: Write the failing tests** in `tests/cut.test.ts` (import from `"../src/cut.ts"`, use `node:test` and `node:assert/strict`). Fixture: clip `a.mp4`, duration 10, has_audio true, words `w0`…`w7` at `[0.5,0.8] [0.9,1.2] [1.3,1.6] [2.5,2.8] [2.9,3.2] [4.0,4.3] [4.4,4.7] [4.8,5.1]`, where `w2` is `"kaam."`.
  - `keptMask_uses_midpoints`: with segments `[{clip:"a.mp4", in:0.42, out:1.68}]`, the mask is true for w0–w2 and false for the rest.
  - `sentences_split_on_punctuation_gap_and_cap`: gives `[[0,2],[3,4],[5,7]]` (a period after w2, gaps ≥ 0.4 before w3 and w5). A clip of 40 words spaced 0.1 s apart with no punctuation gives ranges of at most 15 words that cover every index.
  - `cut_middle_splits_segment`: one segment `{in:0.42, out:5.18, zoom:1.2}`, cut w3–w4 → `[{in:0.42,out:2.5,zoom:1.2},{in:3.2,out:5.18,zoom:1.2}]`.
  - `cut_all_words_of_piece_drops_it`: segments `[{in:0.42,out:1.68},{in:3.92,out:5.18}]`, cut w0–w2 → only the second segment is left.
  - `keep_pads_splits_at_gaps_and_merges`: start from `[{in:0.42,out:1.68,zoom:1.2}]`, keep w2–w6 → `[{in:0.42,out:1.68,zoom:1.2},{in:2.42,out:3.28,zoom:1},{in:3.92,out:4.78,zoom:1}]`. The w2 range joins the existing segment, and new pieces split at the 0.8 s gap.
  - `keep_inserts_in_clip_time_order`: keeping w0–w1 when only `{in:3.92,out:5.18}` exists puts the new piece first.
  - `nudge_clamps`: `nudge(segs, 0, "in", -0.1, [clip])` on `in: 0.05` gives `0`. `nudge` on `out` past the duration clamps to 10. A nudge that would make `in >= out` returns the segments unchanged.
  - `unchanged_roundtrip`: `keepWords` on words that are already kept returns a deep-equal copy of the input.
  - `draftFor_rejects_stale_base`: it returns the draft's segments when `base` equals the current segments. It returns null for a different base, for malformed input (`null`, `"x"`, `{base: 1}`), and for a draft with an empty segment list.
- [ ] **Step 2: Run** `npm.cmd --prefix dashboard/web test`. Expected: it FAILS because `cut.ts` doesn't exist.
- [ ] **Step 3: Implement `cut.ts`.** Algorithm notes the signatures don't settle:
  - `cutWords`: the removed time is `[words[from].start, words[to].end]`. Any segment of that clip that overlaps it is trimmed or split at those edges. A resulting piece of a speech clip that contains no word midpoint is dropped. B-roll segments (clips with no words) are never touched.
  - `keepWords`: build ranges `[w.start − PAD, w.end + PAD]` (clamped to `[0, duration]`) over `from..to`, starting a new range wherever consecutive words are `≥ GAP` apart. A range that overlaps or touches a segment of the same clip merges into it and keeps that segment's zoom. A new range gets zoom 1. It goes after the last same-clip segment whose `in` is less than its own, else before the first same-clip segment, else at the end.
  - `sentences`: break after a word ending in `.`, `?`, `!` or `।`, at a gap `≥ GAP`, or once a range reaches `MAX_SENTENCE_WORDS`.
- [ ] **Step 4: Run** `npm.cmd --prefix dashboard/web test` and `npm.cmd --prefix dashboard/web run check`. Expected: all tests pass, with no type errors.
- [ ] **Step 5: Commit:** `git commit -m "Add transcript cut algorithm for the reel editor"`

### Task 2: Hand plan save and no-brain render

**Files:**
- Create: `creatoros/reels/handedit.py`
- Modify: `creatoros/reels/jobs.py` (`submit_plan` deletes `<job_dir>/ai_plan.json`)
- Modify: `creatoros/reels/runner.py` (`run_job` dispatches `step == "cut"`; `recover()`; `retry_job` keeps `step == "cut"`)
- Modify: `schemas/reel_job.schema.json` (`step` enum `["effects", "cut", null]`; new `edit_error`: string or null)
- Test: `tests/test_reels_handedit.py`

**Interfaces:**
- Produces, in `creatoros/reels/handedit.py`:
  - `HAND_EDIT_NOTE: str` and `CUT_INTERRUPTED: str`, with the exact texts from Global Constraints.
  - `save_hand_plan(storage, job_id: str, segments: list[dict]) -> dict` → the job, now `status: "queued", step: "cut", edit_error: None, error: None`.
    - Raises `ReelError` unless the status is `done` or `failed` and transcripts and `plan_path` exist.
    - Raises `ValidationError` (from `check_plan`) on a bad plan.
    - Copies `edit_plan.json` to `ai_plan.json` only when `ai_plan.json` is missing, then writes `{"segments": segments, "captions": None}` to `edit_plan.json` atomically, then calls `add_revision(storage, job_id, HAND_EDIT_NOTE)`.
  - `ai_segments(storage, job) -> list[dict]`: the segments of `ai_plan.json` if it exists, else of `edit_plan.json`.
  - `render_cut(storage, job_id: str) -> dict`: calls `render_job`. On any `Exception`, a job that has an `output_path` becomes `{status: "done", step: None, error: None, edit_error: "The new cut was not rendered: <msg>"}`. Otherwise it becomes `{status: "failed", step: "cut", error: <msg>}`, so Retry renders again without planning.
- `run_job(..., cut_renderer: Callable = render_cut)`: when `step == "cut"`, it sets `status: "rendering"` and returns `cut_renderer(storage, job_id)`.
- `recover()`: a `step == "cut"` job goes to `done` with `edit_error = CUT_INTERRUPTED` and `step: None` when it has an `output_path`. Without one it becomes `failed` with the same message and keeps `step: "cut"`. Neither is listed with `stuck`.

- [ ] **Step 1: Write the failing tests** in `tests/test_reels_handedit.py`, using the `rendered`-style fixture from `tests/test_reels_runner.py` (`planned_job` plus `render_job`):
  - `test_save_queues_cut_and_keeps_ai_plan`: save the current segments with the first segment's `out` reduced by 0.5. The job is `queued`/`cut`; `ai_plan.json` equals the old plan; `edit_plan.json` has the new segments and `captions` null; `revisions[-1] == HAND_EDIT_NOTE`.
  - `test_second_save_keeps_first_ai_copy`: save twice, and `ai_plan.json` still holds the original AI plan.
  - `test_bad_plan_changes_nothing`: segments `[]` and an over-length plan each raise `ValidationError`. `edit_plan.json`, `revisions` and `status` are unchanged, and no `ai_plan.json` is created.
  - `test_cut_step_never_calls_planner`: run `run_job(storage, id, planner=boom, renderer=boom, cut_renderer=render_cut)` after a save, where `boom` raises. The job ends `done` with a new `output_path`.
  - `test_cut_render_failure_keeps_previous_reel`: patch `creatoros.reels.handedit.render_job` to raise `ReelError("disk full")`. The job is `done`, its `output_path` is unchanged, and `edit_error` contains "disk full".
  - `test_recover_cut_step`: a job with `step: "cut", status: "rendering"` and an output goes to `done` with `edit_error == CUT_INTERRUPTED`.
  - `test_submit_plan_clears_ai_copy`: after a hand save, `submit_plan` of a new agent plan deletes `ai_plan.json`, and `ai_segments` returns the new plan's segments.
  - `test_retry_keeps_cut_step`: a job that is `failed` with `step: "cut"` keeps `step: "cut"` through `retry_job`.
- [ ] **Step 2: Run** `.venv\Scripts\python.exe -m pytest -q -W ignore tests/test_reels_handedit.py`. Expected: it FAILS on the import.
- [ ] **Step 3: Implement** the Interfaces above. In `retry_job`, use `step: None if job.get("step") == "effects" else job.get("step")`.
- [ ] **Step 4: Run** `pytest tests/test_reels_handedit.py tests/test_reels_runner.py tests/test_reels_jobs.py`. Expected: PASS.
- [ ] **Step 5: Commit:** `git commit -m "Save hand-edited reel cuts and render them without the brain"`

### Task 3: Dashboard routes

**Files:**
- Modify: `creatoros/dashboard/reels.py`
- Test: `tests/test_dashboard_reels.py`

**Interfaces:**
- Consumes: Task 2's `save_hand_plan` and `ai_segments`, and the existing `runner.enqueue`.
- Produces:
  - `GET /api/owner/reels/job/{id}/source` returns `{"clips": [SourceClip...], "segments": [...], "ai_segments": [...], "limit": float}`. `limit` is the recipe's `target_seconds.max` plus `LENGTH_SLACK`. Words come from `read_transcripts`. It returns 404 when there is no plan or no transcripts.
  - `POST /api/owner/reels/job/{id}/cut` takes `{segments}` plus scope (at most 200 segments). It returns 202 with the job. It returns 409 unless the job is `done` or `failed`. A `ValidationError` passes through as 400 with its message. Then it calls `runner.enqueue(job_id)`.
  - `GET /api/owner/reels/job/{id}/clip/{index}` returns a `FileResponse` of `job["clips"][index]["path"]` through `safe_resolve`. An index out of range returns 404. The media type is guessed from the suffix.
  - Cancel: a queued `step == "cut"` job whose future cancels becomes `done`, `step: None`, `edit_error: "Cancelled by owner"` when it has an output, else `failed`.

- [ ] **Step 1: Write the failing tests** (reuse `_rendered`, `_owner`, `_post`, `Q`, `FakeRunner`):
  - `test_cut_routes_require_owner_csrf`: a POST to `cut` without CSRF gets 401 or 403. `source` without an owner session gets 403.
  - `test_source_lists_words_and_ai_segments`: returns clips with words, segments equal to the plan's, and a limit above 0.
  - `test_save_cut_queues_and_double_save_409`: the first save gets 202 with `step == "cut"` and `runner.enqueued == [job_id]`. A second save right after gets 409.
  - `test_save_cut_empty_400`: `segments: []` gets 400, and the job stays `done`.
  - `test_clip_stream_and_bad_index`: index 0 gets 200 with `content-type` starting `video/`; index 5 gets 404. Run it with the workspace built as `build_reel_workspace(tmp_path / "Reel's studio x")`.
  - `test_cancel_cut_returns_done`.
  - `test_other_brand_cut_404`.
- [ ] **Step 2: Run** `pytest tests/test_dashboard_reels.py -k "cut or source or clip_stream"`. Expected: FAIL.
- [ ] **Step 3: Implement** the routes. Add `edit_error` to `_job_row`'s passthrough (it already spreads the job). Keep `video_url` while `step` is `cut` or `effects`, so the previous reel stays visible during a render.
- [ ] **Step 4: Run** `pytest tests/test_dashboard_reels.py`. Expected: PASS.
- [ ] **Step 5: Commit:** `git commit -m "Add cut editor dashboard routes"`

### Task 4: FCP7 XML timeline export

**Files:**
- Create: `creatoros/reels/timeline.py`
- Modify: `creatoros/dashboard/reels.py` (`GET /api/owner/reels/job/{id}/timeline.xml`: `Response(media_type="application/xml")` with `Content-Disposition: attachment; filename="<job id>.xml"`, served with `owner_read` and `_visible`)
- Test: `tests/test_reels_timeline.py`, plus one route test in `tests/test_dashboard_reels.py`

**Interfaces:**
- `build_xmeml(root: Path, job: dict, plan: dict, recipe: dict, *, rate_of: Callable[[Path], float] = lambda p: probe(p).fps) -> str`
  - Uses `xml.etree.ElementTree` and returns a document that starts with `<?xml version="1.0" encoding="UTF-8"?>` and `<!DOCTYPE xmeml>`.
  - Root `xmeml version="5"` → `sequence` (name = job id), with `rate/timebase` = the recipe fps, `ntsc` FALSE, `format/samplecharacteristics` width and height from the recipe.
  - `media/video/track` (V1) and `media/audio/track` (A1) each hold one `clipitem` per segment. Each has `name`, `start` and `end` (sequence frames, cumulative), and `in` and `out` (source frames at the file's rate). Each has `rate` with `timebase = round(fps)` and `ntsc` TRUE when `abs(fps − round(fps)) > 0.01`. Each has `file id="file-<n>"` with `pathurl = (root / clip).resolve().as_uri()` and `name`; the full `file` element appears only on the first use of each file, and later uses refer to it by id.
  - Frames are `round(seconds × rate)`.
- [ ] **Step 1: Write the failing tests:**
  - `test_xmeml_frames_and_rates`: a 30 fps sequence, with segments `a.mp4 1.0–3.0` (`rate_of → 59.94`) and `b.mp4 0.5–1.5` (`rate_of → 30.0`). Clip items: the first has `in=60, out=180`, timebase 60, ntsc TRUE; the second has `in=15, out=45`, ntsc FALSE. Sequence `start/end` are `0/60` and `60/90`. V1 and A1 have 2 items each.
  - `test_xmeml_path_with_space_and_apostrophe`: `pathurl` equals `Path(root / clip).resolve().as_uri()` for a root named `Reel's studio x`, and `ElementTree.fromstring` parses the output.
  - `test_xmeml_reuses_file_ids`: two segments from the same clip share one `file` id, and only the first carries a `pathurl`.
  - `test_timeline_route_downloads` (dashboard test): 200, `application/xml`, `attachment` in the disposition, and 404 for another brand.
- [ ] **Step 2: Run** `pytest tests/test_reels_timeline.py`. Expected: FAIL.
- [ ] **Step 3: Implement** `timeline.py` and the route.
- [ ] **Step 4: Run** `pytest tests/test_reels_timeline.py tests/test_dashboard_reels.py`. Expected: PASS.
- [ ] **Step 5: Commit:** `git commit -m "Export reel cuts as FCP7 XML timelines"`

### Task 5: Cut editor panel

**Files:**
- Modify: `dashboard/web/src/api.ts` (`ReelJob` gains `edit_error?: string | null`, and `step` allows `"cut"`; add `ReelSource = {clips: SourceClip[]; segments: Segment[]; ai_segments: Segment[]; limit: number}`, re-exporting the types from `cut.ts`)
- Modify: `dashboard/web/src/reels.tsx` (new `CutEditor` component; `stepLabel` returns "Rendering your cut" for `step === "cut"` while in progress; the job row shows `edit_error`)
- Modify: `dashboard/web/src/styles.css`

**Interfaces:**
- Consumes: Task 1's functions and Task 3's and Task 4's routes.

- [ ] **Step 1: Build `CutEditor({job, post, query})`.** It renders inside a `<details className="disclosure cut">` titled "Edit cut", shown when the job is `done` or `failed` and has a `plan_path`. It loads `source` when opened. It has:
  - **The header:** the total (`totalSeconds`), shown as `m:ss / max m:ss`; ↶ and ↷ buttons (history of segment arrays, at most 100 entries, also on Ctrl+Z and Ctrl+Y while the panel has focus).
  - **The storyboard strip:** one tile per segment.
    - A muted `<video preload="metadata" src="/api/owner/reels/job/{id}/clip/{index}?{query}#t={in}">` as the thumbnail.
    - The length, and "B-roll" for clips without audio.
    - ▶ plays that piece in one shared player with `#t={in},{out}`.
    - `in` and `out` nudge buttons (−0.1 and +0.1). Their `aria-label`s name the piece number and the edge.
    - A remove button for B-roll tiles.
  - **The transcript:** for each clip with words, a heading with the clip name, then one row per `sentences()` range.
    - A checkbox per row: checked when every word is kept. Toggling it calls `keepWords` or `cutWords` on the whole range.
    - Words are `<span data-clip data-word>` with class `kept` or `cut` (cut words get `text-decoration: line-through` and are muted).
    - **Cut** and **Keep** buttons (plus the `Delete` and `Enter` keys) act on the words in the current `window.getSelection()` within one clip.
  - **Autosave:** on every change, store `{base: source.segments, segments}` under the localStorage key `clipcrop.cut.<job id>`. On load, use `draftFor(stored, source.segments)`. Every storage access is in try/catch.
  - **Buttons:**
    - **Save & render** posts to `cut` with `{segments}`, then clears the draft. It is disabled with the note "Longer than this reel type allows (max m:ss)." when over the limit, or "Keep at least one piece." when there are no segments.
    - **Reset to AI cut** sets the segments to `ai_segments` (an undoable change).
    - **Download timeline** is an `<a download>` to `timeline.xml?{query}`.
  - Server errors show in a `role="alert"` paragraph.
- [ ] **Step 2: Verify:** run `npm.cmd --prefix dashboard/web test`, `run check` and `run build`. Expected: all pass, and the build succeeds.
- [ ] **Step 3: Commit:** `git commit -m "Add the transcript cut editor to Reel studio"`

### Task 6: Docs, full suite, merge

**Files:**
- Modify: `docs/REELS.md` (an "Editing the cut" section: how to use the panel, what Save does, Reset, the timeline export and which editors open it, the VFR one-frame note), `docs/CHANGELOG.md`, `docs/ROADMAP.md`

- [ ] **Step 1: Write the docs.**
- [ ] **Step 2: Run** `.venv\Scripts\python.exe -m pytest -q -W ignore tests`, `.venv\Scripts\python.exe -m creatoros validate` and `npm.cmd --prefix dashboard/web test`. Expected: all pass, and validation reports PASSED.
- [ ] **Step 3: Commit, then merge to main and push:** `git commit -m "Document the reel cut editor"`, then `git checkout main`, `git merge --no-ff cut-editor` and `git push origin main`.
