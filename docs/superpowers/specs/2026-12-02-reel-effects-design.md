# Reel effects in Reel Studio: design

Status: approved in conversation on 2026-12-02 (owner picked "you choose the effects yourself").

## 1. Intent

ClipCrop reels come out clean but plain. The owner installed a library of 51 talking-head video effects (orbit, spotlight, glass widgets, headline wall, iMessage pop-ups, LED sign, slow push and more), and wants to add them to a finished reel from the dashboard. The owner picks every effect, its time and its text. ClipCrop does the work and never posts anything.

## 2. Goals

- From a finished reel job, the owner adds a list of effects (effect, start, end, text and options), checks still frames, then applies them.
- Effect times can be set by clicking a spoken word, so effects land on the right word.
- Captions always stay readable: effects are applied before captions are burned in.
- The result goes back through review. A new file clears any earlier approval, as every render does today.
- The effect list can be edited and applied again without stacking effects on top of earlier effects.

## 3. Non-goals

- The brain does not choose effects (option 1, deferred). Reel types do not carry fixed effects (option 3, deferred).
- No sound effects, no new caption styles, no new effects. The library is used as installed.
- No live video preview while editing; still frames only.

## 4. Anti-goals (a failure even if it works)

- The effects library's code, fonts or models end up in the public repository, or in any ZIP that ClipCrop exports or backs up for sharing.
- An effect covers the face or the captions in the final reel without the owner having seen a check frame that showed it.
- Applying effects destroys or overwrites the previous reel before the new one is complete.
- A failed effects render leaves the job stuck with no button.

## 5. Constraints

- **Licence:** the effects library is PolyForm Shield 1.0.0 (Vibha Ramprakash). Personal use and own edits are allowed. Building it into a product is not, so ClipCrop is public under MIT and must not contain it. ClipCrop only calls the copy installed at `<workspace>/effects/`, which `.gitignore` excludes (commit `cef8dca`). ClipCrop code may name the folder and run its CLI. It must not copy, vendor, bundle or re-describe its effect code. The public source export (`scripts/export_source.py`) and the `workspace` backup scope must exclude `effects/`.
- **Separate Python:** the library runs in its own environment, `effects/.venv` (Python 3.12, mediapipe, OpenCV, Pillow, numpy). ClipCrop's own environment is Python 3.14 and must not import it. Calls go through `run_tool` as a subprocess with an argument list, never a shell string.
- **Its CLI** (from `effects/SKILL.md`):
  - `fx.py --plan <plan.json> <in.mp4> <out.mp4> [--width 1080]` renders and keeps the input's audio.
  - `fx.py --plan <plan.json> <in.mp4> <out.png> --still 4.5,15.2` writes check frames.
  - `fx.py --list` lists names and one-line descriptions.
  - A plan is `{"effects": [{"fx", "start", "end", "text"?, ...options}]}`. Times are seconds in the input video. Effects run in list order, so camera effects (`locked-on`, `lean-in`, `spotlight`) go first when they overlap others.
- Hardware: RTX 3050 4 GB, 15 GB RAM, Ryzen 7 4800H. The effects run on the CPU. Effects renders share the runner's single worker with planning and rendering, so only one heavy job runs at a time.
- Existing rules hold: owner-only mutations with CSRF, brand isolation, schema-validated records, and the approval hash covering the exact file bytes.

## 6. Approaches considered

1. **The brain picks effects** inside the edit plan, limited by an allow-list on the reel type. This is the most automatic option, but the owner wanted control. Deferred.
2. **The owner picks effects in the dashboard after the reel is rendered.** **Chosen.** The owner sees the finished reel before deciding, so timings are real and the choice is theirs.
3. **Fixed effects per reel type.** This needs no thought per reel, but the effects ignore what is said. Deferred.

Pipeline order, my call: render without captions, then apply effects, then burn captions. Effects such as `split-headline`, `spotlight` and `reel-frame` repaint the whole frame, and would hide or distort captions burned in earlier. The cost is one extra encode and a longer render.

## 7. Design

### 7.1 Base render

- When effects are applied, ClipCrop needs the reel **without captions**: same segments, zoom, layout and music, but no subtitles.
- It renders this once per accepted plan into the job folder as `base.mp4`. It is reused while the plan is unchanged and rebuilt when `plan_path` or the plan file's hash changes.
- `build_ffmpeg_args` gains a no-captions mode. Everything else in the graph is identical, so the base and the normal render line up frame for frame.

### 7.2 Effects list on the job

- `reel_job` gains `effects`: an array of `{fx, start, end, text?, options: {key: string}}`. The owner's draft is saved on the job, so it survives restarts.
- It also gains `effects_applied`: the list that produced the current `output_path`, or `null`.
- Validation (shared by the API and the runner):
  - `fx` must be in the installed catalog (§7.5).
  - `0 ≤ start < end ≤` the reel duration.
  - Option keys must be among that effect's documented options.
  - Values are strings of 200 characters or fewer, with no control characters.
  - A list holds at most 20 effects.
  - `images` is never accepted from the owner (§7.6).
- A new edit plan (Revise or Retry) keeps the draft list, sets `effects_applied` to `null`, and renders without effects as today. The panel then says "The edit changed. Check the effect times, then apply again."

### 7.3 Applying effects (runner step)

The owner presses **Apply effects**. The route validates and saves the list, sets the job status to `queued` with the step `effects`, and enqueues it, following the synchronous-queue rule from the phase 2 review. The runner then:

1. builds or reuses `base.mp4`;
2. writes `effects_plan.json` in the job folder;
3. runs `fx.py --plan effects_plan.json base.mp4 fx.mp4` with `effects/.venv`'s Python, with a timeout of 30 minutes;
4. burns `captions.ass` onto `fx.mp4`, copying the audio, into the usual temp export name;
5. on success, replaces the temp file into place and calls `finish_job`. That attaches the new file, moves the content to review (clearing approval) and sets `effects_applied`.

On any failure:
- the previous `output_path` and attachment stay as they were;
- temp files are deleted;
- the job returns to `done` with `effects_error` set to a readable message.

A failure never leaves the job in `rendering`.

**Restart during effects:**
- The job records `step: "effects"` while this step is queued or running. The field is cleared when the step ends.
- On startup, `recover()` finds any job with `step == "effects"`, whatever its brain. It returns the job to `done`, keeps the previous reel, clears `step`, and sets `effects_error` to "Interrupted when ClipCrop stopped. Press Apply effects again."
- The job never goes to `failed` for an effects problem, so Retry never re-plans the reel because of one. (The "I3 fix" refers to the phase 2 review: `recover()` fails interrupted renders of Claude and Local jobs.)

Applying an **empty** list restores the plain reel. It renders normally, without the effects pass.

### 7.4 Check frames

- **Preview frames** (and **Check** on one row) runs `fx.py --still` on `base.mp4` at the middle of each chosen effect. Each PNG has the captions overlaid, using the same ASS file, so the owner sees what the final frame looks like.
- PNGs go to `jobs/<id>/checks/` and are served by an owner-only route with brand scoping.
- This runs on the runner's queue as a short task with a task ID, like reel-type analysis. The panel polls it.

### 7.5 Effect catalog

`GET /api/reels` adds `effects`, which is one of:
- `{"available": false, "detail": "..."}`;
- `{"available": true, "items": [{name, description, options: [..]}]}`.

How it is built:
- Names and descriptions come from `fx.py --list`.
- Options come from the options column of the table in `effects/SKILL.md`. The catalog is parsed at runtime from the local files and cached until those files change.
- `available` is false with an exact reason when `effects/` is missing, `effects/.venv` is missing (with the setup command), or FFmpeg is missing.
- An effect's allowed options are the union of three sets:
  - the keys in its table row's options column;
  - the keys named for it under "Named looks" in `SKILL.md`: `look`, plus that look's extra keys, such as `donut`, `kpi` and `bars` for `bento`, `issue`, `right`, `accent`, `lines_y` and `right_y` for `editorial`, and `pos`, `overlap` and `zoom` for `apple-toggles`;
  - `x` and `y` on every effect, because the Rules section uses them to move anything off the face.
- `look` is free text; fx.py checks the value it accepts. The parser reads the table and the bullet lines under "Named looks", and nothing else.
- fx.py outputs at most 30 fps. When the reel type's `fps` is above 30, the panel says "Effects render at 30 fps" before Apply. The final reel is then 30 fps, with no frame doubling.

### 7.6 Images

- Effects that take `images` (`noise`, `orbit`, `profile-wall`, `check-pills`, `broll-split`, `phone-fan`, `carousel-spin`, `place-in-grid`, `fan-build`) automatically get the brand's `assets/reels/<brand>/library/` folder.
- If that folder has no images or clips, the panel says so before Apply.

### 7.7 Dashboard

An **Effects** panel opens under a done job:
- Rows: an effect dropdown (with descriptions), start, end, text, and that effect's other options as small text fields. Rows can be added, removed and moved up or down (order matters).
- A **word strip**: the reel's spoken words, from the caption lines already computed for the accepted plan, so no new transcription is needed. Clicking a word sets the focused row's start to that word's time, and its end to the start plus 2.5 s, capped at the reel's end.
- Buttons: **Preview frames** and **Apply effects**. The panel shows progress ("Adding effects") and `effects_error`.
- The panel is greyed out with the catalog's reason when effects are unavailable.

### 7.8 Where the code goes

- `creatoros/reels/effects.py`: catalog, validation, plan writing, and running `fx.py`. It contains no effect code.
- Changes elsewhere:
  - `render.py`: no-captions mode, the base render, the burn-captions pass.
  - `runner.py`: the effects step and check task.
  - `dashboard/reels.py`: list, apply, check and check-image routes.
  - `reels.tsx`: the panel.
  - `reel_job.schema.json`: the new fields.
- Tests:
  - Unit tests use a fake `fx.py`: a small script in the test temp folder that copies its input.
  - One test, skipped when `effects/.venv` is absent, runs the real `moody` effect end to end on a generated clip.

## 8. Calls made in this design (owner to check)

- Effects are chosen after the reel is rendered, not when the job is created.
- Effects go under the captions (pipeline order in §6).
- A revision keeps your effect list but does not re-apply it until you press Apply again.
- At most 20 effects per reel. Images come from the brand's `library/` folder.
- A failed effects render keeps your previous reel and shows the error on the panel. If ClipCrop stops while effects are being added, the job also goes back to done with an "apply again" message. It is never marked failed, so the edit is never re-planned.
- Option fields come from the effect table, the named looks, and `x`/`y` for moving an effect off your face.
- For reel types above 30 fps, effects bring the reel down to 30 fps, and the panel says so before Apply.

## 9. Left to the builder

- The exact table parsing in `SKILL.md`, and the cache key for the catalog.
- The panel's layout and styling, following the existing Reel studio styles.
- How check PNGs are named and cleaned up (keep the latest set per job).
