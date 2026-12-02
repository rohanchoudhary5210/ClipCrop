# Reel Effects Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the owner add effects from the locally installed effects library to a finished reel from the Reel studio page: choose them, check frames, then apply. Effects go under the captions, and the result returns to review.

**Architecture:** A new `creatoros/reels/effects.py` builds the effect catalog from the local `effects/` folder, validates the owner's list, and runs `effects/scripts/fx.py` with `effects/.venv`'s Python as a subprocess. `render.py` gains a caption-less base render and a captions burn pass. The pipeline is: base render, then effects, then captions, then `finish_job`. The single-worker `ReelRunner` runs the apply step and check-frame tasks. New owner routes and an Effects panel in `reels.tsx` complete it.

**Tech Stack:** Python 3.14 (ClipCrop), Python 3.12 (`effects/.venv`, used only as a subprocess), FFmpeg, FastAPI, React 19 + Vite, pytest.

**Spec:** `docs/superpowers/specs/2026-12-02-reel-effects-design.md`

## Global Constraints

- **Licence:** never copy, vendor, bundle or paraphrase effects code into ClipCrop. Only run `<workspace>/effects/scripts/fx.py` and read `effects/SKILL.md`. `/effects/` stays in `.gitignore`. The workspace backup scope and `scripts/export_source.py` must exclude the top-level `effects/` folder.
- Run the library through `run_tool([...], cwd=..., timeout=...)` with an argument list, never a shell string. Its Python is `effects/.venv/Scripts/python.exe` on Windows and `effects/.venv/bin/python` otherwise. Never import it into ClipCrop's interpreter.
- Write fx plan JSON with `ensure_ascii=True`. fx.py opens it with the platform default encoding.
- Allowed options per effect are the union of three sets: the table options column, the keys under "Named looks" for that effect (plus `look`), and `x` and `y` on every effect.
- An effects list holds at most 20 items. Option values are strings of 200 characters or fewer with no control characters. `images` is never accepted from the owner. Times must satisfy `0 ≤ start < end ≤ reel duration`.
- Effects that take `images` get the brand's `assets/reels/<brand>/library/`: `noise`, `orbit`, `profile-wall`, `check-pills`, `broll-split`, `phone-fan`, `carousel-spin`, `place-in-grid`, `fan-build`.
- Order is base render (no captions), then `fx.py`, then the captions burn pass (`-c:a copy`). Effects run in list order.
- An effects failure, cancel or restart never sets the job to `failed`. The job returns to `done`, keeps its previous `output_path`, clears `step`, and sets `effects_error`. The restart message is exactly "Interrupted when ClipCrop stopped. Press Apply effects again."
- A new edit plan (Revise or Retry) keeps `effects`, sets `effects_applied` to `null`, and renders without effects.
- When the reel type's `fps` is above 30, the panel shows "Effects render at 30 fps" before Apply.
- Commits are plain messages with **no Co-Authored-By line**.

## Review Focus

1. Effect text with non-ASCII characters (é, emoji, a stray Devanagari word) is written to the plan and reaches fx.py without an encoding error. Tested in Task 1.
2. An effect window outside the reel (start past the end, or end before start after editing) is refused with a message that names the row, before anything renders. Tested in Task 1.
3. fx.py exits non-zero (no face found, library version drift): the job is `done` with `effects_error`, the previous reel is still attached and on disk, and the temp files are gone. Tested in Task 2.
4. The owner applies effects and then Revises: the new reel is plain, `effects_applied` is `null`, and the draft list survives. Tested in Task 3.
5. A workspace path containing a space and an apostrophe works for base render, fx.py and the captions burn. Tested in Task 2.

---

### Task 1: Effects library adapter

**Files:**
- Create: `creatoros/reels/effects.py`
- Test: `tests/test_reels_effects.py`, plus a helper `tests/fake_effects.py` that builds a fake `effects/` folder.

**Interfaces:**
- Produces:
  - `EFFECTS_DIR = "effects"` and `IMAGE_EFFECTS: frozenset[str]` (the 9 names above).
  - `MAX_EFFECTS = 20`.
  - `effects_python(root: Path) -> Path | None`
  - `effects_status(root: Path) -> dict`: `{"available": False, "detail": str}` or `{"available": True, "items": [{"name", "description", "options": [str]}]}`. Cached on the mtimes of `SKILL.md` and `fx.py`.
  - `validate_effects(catalog: dict, effects: list[dict], duration: float) -> list[dict]`: returns normalised items `{fx, start, end, text?, options}`; raises `ValidationError` naming the row, for example "Effect 2 (orbit): ...".
  - `write_fx_plan(path: Path, effects: list[dict], library_dir: Path) -> None`
  - `run_fx(root: Path, plan_path: Path, src: Path, dst: Path, *, width: int, still: list[float] | None = None) -> list[Path]`: returns the PNGs for `still`, or `[dst]`. Raises `ReelError` with the last 500 characters of the output on a non-zero exit.

- [ ] **Step 1: Write the failing tests.** `fake_effects.make(root, *, venv=True)` writes three things:
  - `effects/SKILL.md`: a table with rows for `orbit` (options `images`, `count`), `spotlight` (`text`, `color`, `push`), `liquid-glass-graph` (`text`, `from`, `to`, `color`), plus a "Named looks" bullet naming `liquid-glass-graph` with `look=bento` and the keys `donut`, `kpi` and `bars`.
  - `effects/scripts/fx.py`: on `--list` it prints the three names in fx.py's own format. With `--plan` it copies the input to the output, or writes a 1-pixel PNG per `--still` value named `<dst stem>_<t:.2f>.png` when there are several. It exits 3 if the plan contains `"fx": "boom"`.
  - `effects/.venv/...python` pointing at `sys.executable`: a `.cmd` shim on Windows, a symlink elsewhere.

  Tests:
  - `test_status_missing_folder` / `test_status_missing_venv`: `available` is False, and the detail names the missing piece. The venv detail contains `py -3.12 -m venv`.
  - `test_catalog_options_union`: `liquid-glass-graph` options ⊇ {`text`,`from`,`to`,`color`,`look`,`donut`,`kpi`,`bars`,`x`,`y`}; `spotlight` ⊇ {`x`,`y`}.
  - `test_validate_rejects_window_outside_reel` (Review Focus 2): `start=9, end=12` with `duration=10.0` raises, and the message contains "Effect 1".
  - `test_validate_rejects_unknown_option_images_and_too_many`: an unknown option key raises, `images` raises, and 21 items raise.
  - `test_validate_rejects_control_characters_and_long_values`.
  - `test_write_plan_non_ascii` (Review Focus 1): the text "kya baat hai 🔥 café नमस्ते" is written ASCII-only. `json.loads` round-trips it. `orbit` gains `images` equal to the library path.
  - `test_run_fx_copies_and_stills` and `test_run_fx_nonzero_raises_reel_error`.

- [ ] **Step 2: Run them to see them fail.**
  Run: `.venv\Scripts\python.exe -m pytest -q tests/test_reels_effects.py`
  Expected: an ImportError on `creatoros.reels.effects`.

- [ ] **Step 3: Implement `effects.py`.**
  - Parse the markdown table rows whose first cell is a number. `fx` is the backticked cell, and options are the backticked words in the last cell, excluding "none".
  - Under the `**Named looks**` heading, parse each bullet. The effect is the first backticked word that is a catalog name, either directly or after `= ` in "`a` = `b` with `look=...`". The extra keys are every other backticked word in the bullet that is a plain identifier, so `look=…` values and the effect names themselves are excluded. `look` is always added.
  - Names and descriptions come from `fx.py --list` lines matching `^\s*\d+\.\s+(\S+)\s+(.*)$`.

- [ ] **Step 4: Run them to see them pass.**
  Run: `.venv\Scripts\python.exe -m pytest -q tests/test_reels_effects.py`
  Expected: all pass.

- [ ] **Step 5: Commit.**
  `git add creatoros/reels/effects.py tests/test_reels_effects.py tests/fake_effects.py`
  `git commit -m "Add effects library adapter for Reel Studio"`

### Task 2: Base render, effects render, captions burn

**Files:**
- Modify: `schemas/reel_job.schema.json`
- Modify: `creatoros/reels/captions.py` (make `_retimed_words` public as `retimed_words`, keeping the old name as an alias)
- Modify: `creatoros/reels/render.py`
- Test: `tests/test_reels_effects_render.py`

**Interfaces:**
- Consumes: `validate_effects`, `write_fx_plan`, `run_fx` and `effects_status` from Task 1, plus the existing `build_ffmpeg_args(..., ass_path=None, ...)`, which already renders without captions.
- Produces:
  - Schema fields:
    - `effects`: an array of at most 20 items `{fx: string, start: number ≥0, end: number, text?: string, options: object of string}`, default `[]`.
    - `effects_applied`: the same item shape, or `null`.
    - `effects_error`: string or `null`.
    - `step`: enum `["effects"]` or `null`.
    - None of them is required, so existing records stay valid.
  - `reel_duration(plan: dict) -> float`
  - `ensure_base(storage, job) -> Path`: writes `jobs/<id>/base.mp4` plus `base.json` `{"plan_sha256"}`, and rebuilds when the plan file's hash differs.
  - `render_effects(storage, job_id, *, fx=run_fx) -> dict`: the full pipeline.
  - `finish_job(storage, job, output_rel, *, effects_applied=None)`. `render_job` passes `None`, which is what clears effects after a new plan.

- [ ] **Step 1: Write the failing tests.** They use the phase 1 reel fixtures (`tests/test_reels_jobs.py` helpers, FFmpeg required) and `fake_effects`.
  - `test_render_effects_attaches_new_file_and_records_applied`: a done job with `effects=[spotlight 0.2–1.0]` gives a new `output_path` attached to the content. `effects_applied` equals the list, `step` is `None`, and the content is in `review`.
  - `test_base_is_reused_until_plan_changes`: the second apply does not rewrite `base.mp4` (same mtime). After rewriting `agent_plan.json` with a different segment, it is rewritten.
  - `test_fx_failure_keeps_previous_reel` (Review Focus 3): with `effects=[{"fx":"boom",...}]` (catalog patched to allow it), the job is `done`, `effects_error` contains "exit", `output_path` is unchanged and still exists, and no `*.tmp.mp4` or `fx.mp4` is left.
  - `test_render_job_clears_effects_applied` (Review Focus 4, render half): after `render_job`, `effects_applied is None` and `effects` is kept.
  - `test_space_and_apostrophe_workspace` (Review Focus 5): copy the reel workspace into `tmp_path / "Reel's studio x"` and run `render_effects` there. It succeeds.

- [ ] **Step 2: Run them to see them fail.**
  Run: `.venv\Scripts\python.exe -m pytest -q tests/test_reels_effects_render.py`
  Expected: an ImportError on `render_effects`.

- [ ] **Step 3: Implement.** `render_effects` does the following:
  1. Re-validate `job["effects"]` against the catalog and `reel_duration`.
  2. Run `ensure_base`.
  3. Write `effects_plan.json`.
  4. Run `run_fx(..., width=recipe["width"])` into `jobs/<id>/fx.mp4`.
  5. Rebuild `captions.ass` exactly as `render_job` does, then burn it: `ffmpeg -i fx.mp4 -vf subtitles=filename=captions.ass -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p -c:a copy -movflags +faststart <temp>`, with `cwd=job_dir` and the same export naming as `render_job`.
  6. Run `os.replace`, then `finish_job(..., effects_applied=effects)`.

  An empty list goes to `render_job` instead. On any exception, delete `fx.mp4` and the temp file, then update the job to `{"status": "done", "step": None, "effects_error": message}`. Re-raise `BaseException` that is not an `Exception`, after the cleanup.

- [ ] **Step 4: Run them to see them pass,** together with `tests/test_reels_render.py`.
  Expected: all pass.

- [ ] **Step 5: Commit.**
  `git commit -m "Render reels with effects under the captions"`

### Task 3: Runner: apply, check frames, recover, cancel

**Files:**
- Modify: `creatoros/reels/runner.py`
- Test: `tests/test_reels_runner.py` (append)

**Interfaces:**
- Consumes: `render_effects` (Task 2), `run_fx`/`write_fx_plan` (Task 1).
- Produces:
  - `queue_effects(storage, job_id, effects: list[dict]) -> dict`: requires status `done`, validates, saves `effects`, sets `status="queued"`, `step="effects"` and `effects_error=None`. Otherwise it raises `ReelError` "Only a finished reel can get effects."
  - `ReelRunner.apply_effects(job_id) -> None`: submits work that sets `status="rendering"`, then calls `render_effects`.
  - `ReelRunner.check_effects(job_id, effects) -> str` (task ID): runs `ensure_base`, then `run_fx(still=[middle of each effect])`. It then burns the captions onto each PNG with FFmpeg (`-loop 1 -framerate <fps> -t <t+0.1> -i still.png -vf subtitles=filename=captions.ass,select='gte(t\,<t>)' -frames:v 1`). The task's `result` is the list of PNG file names in `jobs/<id>/checks/`; the previous set is deleted first.
  - In `run_job`, a job whose `step == "effects"` is routed to the effects work, never to planning.
  - In `recover()`, jobs with `step == "effects"` are checked first, for any brain. They become `done` with `step=None` and `effects_error=EFFECTS_INTERRUPTED`.

- [ ] **Step 1: Write the failing tests.**
  - `test_queue_effects_requires_done_and_sets_step`.
  - `test_apply_effects_runs_and_finishes` with the fake fx.
  - `test_recover_effects_step_returns_done_for_any_brain`: an antigravity job with `status=rendering, step=effects` becomes `done` with the exact interrupted message, `output_path` unchanged.
  - `test_revise_after_effects_renders_plain` (Review Focus 4, runner half): apply, then `request_revision` plus `run_job`. The job is `done`, `effects_applied is None`, `effects` is kept, and the attached file is the new plain render.
  - `test_check_effects_task_lists_pngs`.

- [ ] **Step 2: Run them to see them fail.** Expected: ImportError or AttributeError.

- [ ] **Step 3: Implement.** Then run the full runner file.
  Expected: all pass.

- [ ] **Step 4: Commit.**
  `git commit -m "Run reel effects in the background runner"`

### Task 4: Dashboard routes

**Files:**
- Modify: `creatoros/dashboard/reels.py`
- Test: `tests/test_dashboard_reels.py` (append; extend `FakeRunner` with `apply_effects` and `check_effects`)

**Interfaces:**
- Consumes: `effects_status`, `queue_effects`, `retimed_words`, `ReelRunner.apply_effects` and `check_effects`.
- Produces routes, all owner-only and brand-scoped through `_visible`:
  - `GET /api/reels` adds `"effects": effects_status(storage.root)`.
  - `GET /api/owner/reels/job/{id}/words` returns `{"words": [{"text","start","end"}], "duration": float}`. It uses the plan's custom captions when present, otherwise `retimed_words`.
  - `POST /api/owner/reels/job/{id}/effects` takes `{effects}` plus scope. It validates and saves the draft only, and returns the job.
  - `POST /api/owner/reels/job/{id}/effects/apply`: `queue_effects`, then `runner.apply_effects`, then 202 with the job. It returns 409 when effects are unavailable or the job is not done.
  - `POST /api/owner/reels/job/{id}/effects/check`: 202 `{task_id}`.
  - `GET /api/owner/reels/job/{id}/check/{name}`: a `FileResponse` PNG. `name` must match `^[A-Za-z0-9_.-]+\.png$` and resolve inside `jobs/<id>/checks/`.
  - Cancel: a queued job with `step == "effects"` whose future is cancelled goes to `done` with `step=None` and `effects_error="Cancelled by owner"`. It never goes to `failed`.

- [ ] **Step 1: Write the failing tests.**
  - `test_effects_routes_require_owner_csrf`.
  - `test_apply_effects_queues_and_returns_202`.
  - `test_apply_effects_unavailable_409`.
  - `test_words_route_returns_output_timeline`.
  - `test_check_image_rejects_traversal` (`../x.png` and `..%2fx.png` give 404 or 422).
  - `test_cancel_effects_returns_done_not_failed`.
  - `test_other_brand_job_effects_404`.

- [ ] **Step 2: Run them to see them fail.**

- [ ] **Step 3: Implement, then run them to see them pass.**

- [ ] **Step 4: Commit.**
  `git commit -m "Add reel effects dashboard routes"`

### Task 5: Effects panel

**Files:**
- Modify: `dashboard/web/src/api.ts` (`EffectItem`, `EffectCatalog`, and `ReelJob` gains `effects`, `effects_applied`, `effects_error` and `step`)
- Modify: `dashboard/web/src/reels.tsx` (a new `EffectsPanel` under done jobs; `stepLabel` shows "Adding effects" when `step === "effects"`; polling treats `step === "effects"` as in progress)
- Modify: `dashboard/web/src/styles.css`

**Interfaces:**
- Consumes the Task 4 routes.

- [ ] **Step 1: Build the panel.** It has:
  - Rows with an effect `<select>` (title is the description), start and end number inputs (step 0.1), a `text` input, and one small input per remaining option. Each row has buttons to move it up, move it down and remove it, with `aria-label`s that name the row number and effect.
  - **+ Add effect**.
  - A word strip from the `words` route. Clicking a word sets the focused row's start to `word.start`, and its end to `min(start + 2.5, duration)`.
  - Buttons:
    - **Save** posts to `effects`.
    - **Preview frames** posts to `effects/check`, polls the task, and shows the PNGs with alt text "Check frame at N s".
    - **Apply effects** posts to `effects/apply`.
  - The panel shows `effects_error` and the notes: "Effects render at 30 fps" when `recipe.fps > 30`, and "The edit changed. Check the effect times, then apply again." when `effects.length > 0 && effects_applied === null && (job.revisions?.length ?? 0) > 0`.
  - When `effects.available` is false, the panel is greyed out with `detail`.

- [ ] **Step 2: Verify.**
  Run: `npm.cmd --prefix dashboard/web run check` and `npm.cmd --prefix dashboard/web run build`
  Expected: no type errors, and the build succeeds.

- [ ] **Step 3: Commit.**
  `git commit -m "Add Effects panel to Reel studio"`

### Task 6: Exclusions, docs, real smoke test

**Files:**
- Modify: `creatoros/backups.py` (skip a top-level `effects` folder in the workspace scope only)
- Modify: `tests/test_public_source.py` (assert that `export_source` never includes `effects/` even when it exists), `tests/test_phase2.py` or the backup tests (assert that a workspace backup skips `effects/` but keeps `assets/reels/.../effects`-named subfolders)
- Modify: `docs/REELS.md` (an "Effects" section: setup command, how to use the panel, the licence note), `docs/CHANGELOG.md`, `docs/ROADMAP.md`
- Test: `tests/test_reels_effects_real.py`, skipped unless `effects/.venv` exists. It runs the real `moody` effect (`grade=bw`) through `render_effects` on a generated clip and asserts that the output exists and lasts as long as the base.

- [ ] **Step 1: Write the failing exclusion tests and run them.** Expected: the backup test FAILS (backups currently include `effects/`).
- [ ] **Step 2: Implement the backup exclusion, then run the tests.** Expected: they pass.
- [ ] **Step 3: Write the docs.** Then run the full suite: `.venv\Scripts\python.exe -m pytest -q -W ignore tests`, and `.venv\Scripts\python.exe -m creatoros validate`.
  Expected: all pass, and validation reports PASSED.
- [ ] **Step 4: Commit and push.**
  `git commit -m "Exclude effects from backups and document reel effects"`
  `git push origin main`
