# Reel Studio Phase 2 (Button) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** From the ClipCrop dashboard, the owner picks a script, a reel type, their clips and a brain (Local, Claude or Antigravity), presses **Create reel**, watches progress, and watches the finished reel in review. Revising or retrying is one more click.

**Architecture:** A brain layer (`creatoros/reels/brains.py`) turns a job's brief into an edit plan through Ollama (Local) or headless Claude Code (`claude -p` with a JSON schema and no tools), or hands the job to Antigravity's agent via its `antigravity-ide chat` launcher. A single-worker runner thread in the dashboard process runs each job: prepare (transcribe) → plan → validate (one retry with the errors) → render. Phase 1's `create_job` is split into a fast `open_job` (record in `queued`) and a slow `prepare_job`, so the API returns at once. New dashboard routes live in `creatoros/dashboard/reels.py`. A new **Reels** view in the React app holds the Create, Jobs and Reel types panels, and the review screen plays MP4 assets.

**Tech Stack:** Python 3.11+, FastAPI (existing dashboard), `concurrent.futures`, `urllib.request` (Ollama HTTP, no new dependency), Claude Code CLI, React 19 + Vite (existing), pytest + httpx (existing dashboard test harness).

**Spec:** `docs/superpowers/specs/2026-12-02-reel-studio-design.md` (§7.7 brain switch, §7.8 dashboard, §8 phase 2). Phase 1 plan for interfaces: `docs/superpowers/plans/2026-12-02-reel-studio-phase1.md`.

## Global Constraints

- Brains: `local`, `claude`, `antigravity`, plus `agent` for jobs created from the CLI (a chat agent runs them by hand). A failed or unavailable brain **fails the job with a clear message**. Never fall back silently to another brain.
- The Local brain makes no internet calls: only `http://127.0.0.1:11434`. ClipCrop never installs Ollama or pulls models. It reports what is missing.
- The Claude brain runs `claude -p` with `--tools ""` (no file or shell access), `--output-format json`, `--json-schema <edit_plan schema>`, and `--no-session-persistence`, with the prompt on **stdin**. No API keys are stored by ClipCrop.
- The Antigravity launcher prompt contains **no user-supplied text**: only the job ID (validated `^rjob-[A-Za-z0-9-]+$`) and fixed workspace paths. It is passed as one list argument.
- Every brain output goes through phase 1's `check_plan`. One retry with the rejection text, then the job fails with both errors.
- One worker thread: at most one transcription, model or render on the 4 GB GPU at a time. Jobs queue.
- After a restart, jobs left in `queued`, `transcribing` or `planning` become `failed` with "Interrupted when ClipCrop stopped. Press Retry." (`rendering` was already re-renderable in phase 1.)
- Dashboard mutations use the existing `auth.owner_mutation(request)`, CSRF and JSON-only rules. Video and folder endpoints are owner-session only. A scoped agent token may read the reels view for its own brand.
- Settings live in `config.json` under `"reels"` with defaults when absent: `{"default_brain": "claude", "local_model": "qwen3:4b", "claude_model": null, "ollama_url": "http://127.0.0.1:11434"}`. `ollama_url` must be loopback, or it is rejected.
- Workspace is not a git repo. End each task with `.venv\Scripts\python.exe -m creatoros session handover --objective "Reel Studio phase 2" --done "<task>" --next "<next>"`.
- Python tests: `.venv\Scripts\python.exe -m pytest <path> -q -W ignore`. Frontend check: `npm.cmd --prefix dashboard/web run build`.

## Review Focus

1. **Brain returns junk**: prose around the JSON, a Markdown fence, an empty reply, a non-zero exit, or a timeout. Each must fail the job with a readable error (or pass after the one retry), never crash the runner thread or leave the job `planning`. Test in Task 2 and Task 4.
2. **Ollama not installed or the model not pulled; Claude not logged in or not on PATH; Antigravity launcher missing**: `brain_status` says exactly which, the Create form shows it, and creating a job with that brain fails at once with the same message. Test in Task 2 and Task 3.
3. **Dashboard closed mid-job**: on the next start the job shows `failed` with the interrupted message, and Retry works. Test in Task 4.
4. **Owner double-clicks Create, or creates jobs while one is running**: each request makes one job, and jobs run one at a time in order. Test in Task 4 and Task 5.
5. **Large MP4 in review** (hundreds of MB): streamed with HTTP Range, never read into memory or base64. Test in Task 6.

---

### Task 1: Job lifecycle split, new statuses, brain field, settings

**Files:**
- Modify: `schemas/reel_job.schema.json`: add `"queued"` and `"planning"` to the status enum; add `"brain": {"enum": ["local", "claude", "antigravity", "agent"]}` and `"revisions": {"type": "array", "items": {"type": "string"}}`.
- Modify: `creatoros/reels/jobs.py`
- Create: `creatoros/reels/settings.py`
- Test: `tests/test_reels_jobs.py` (extend), `tests/test_reels_settings.py`

**Interfaces:**
- `open_job(storage, scope, *, content_id, reel_type_id, clips, music_path=None, region_media_path=None, instruction="", brain="agent") -> dict` runs every validation `create_job` does today (brand, format, media, probe) and creates the record with status `queued` and `brain`. No transcription.
- `prepare_job(storage, job_id, *, transcriber=transcribe) -> dict` moves `queued` → `transcribing`, writes transcripts, baseline and brief exactly as phase 1 did, and ends in `waiting_for_agent`. Failure marks `failed` (same `BaseException` handling as phase 1).
- `create_job(...)` stays and equals `prepare_job(storage, open_job(...)["id"], transcriber=...)`, so the phase 1 CLI and tests are unchanged.
- `add_revision(storage, job_id, instruction: str) -> dict` appends to `revisions`, and the brief gains a "## Revision requests" section (rewrite `brief.md` from the stored transcripts).
- `settings.py`: `REEL_DEFAULTS: dict`, `reel_settings(storage) -> dict` (merges `config["reels"]` over the defaults; validates `default_brain` in the four brains and `ollama_url` host in `{127.0.0.1, localhost, ::1}`, else raises `ValidationError`).

- [ ] **Step 1: Write failing tests**: `test_open_job_is_queued_without_transcribing` (transcriber never called, status `queued`, `brain` stored); `test_prepare_job_reaches_waiting`; `test_create_job_unchanged` (phase 1 tests still pass unmodified); `test_add_revision_updates_brief`; `test_reel_settings_defaults`; `test_reel_settings_rejects_remote_ollama` (`"ollama_url": "http://example.com:11434"` raises).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the new tests plus all `tests/test_reels_*.py`. Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 2: Brain adapters

**Files:**
- Create: `creatoros/reels/brains.py`
- Test: `tests/test_reels_brains.py`

**Interfaces:**
- `BRAINS = ("local", "claude", "antigravity")`.
- `BrainUnavailable(ReelError)`.
- `brain_status(storage) -> dict[str, dict]` gives `{"available": bool, "detail": str}` per brain:
  - local: GET `{ollama_url}/api/tags` (2 s timeout). The detail is "Ollama is not running. Install it from ollama.com and start it.", "Run `ollama pull qwen3:4b`.", or "Ready: qwen3:4b".
  - claude: `shutil.which("claude")`. The detail is "Claude Code is not installed or not on PATH." or "Ready (uses your Claude subscription)." Login is not probed, because a probe would spend a request. A not-logged-in error surfaces at plan time.
  - antigravity: `find_antigravity()`. The detail is "Antigravity IDE launcher not found." or "Ready (opens Antigravity; the job waits for its agent)."
- `find_antigravity() -> str | None`: `shutil.which("antigravity-ide")`, then `%LOCALAPPDATA%\Programs\Antigravity IDE\_\bin\antigravity-ide.cmd`.
- `plan_prompt(storage, job, *, feedback: str = "") -> str`: the brief text, the baseline plan JSON, the edit-plan schema, and the instruction to reply with only one JSON object matching the schema. When `feedback` is set, it adds "Your previous plan was rejected: …" plus the previous plan.
- `extract_json(text: str) -> dict`: accepts raw JSON, a ```json fenced block, or the first balanced `{…}` in prose. Raises `ReelError("The brain did not return a JSON edit plan.")` otherwise.
- `plan_local(storage, job, prompt, *, http=urllib_post) -> dict`: POST `/api/chat` with `{"model": local_model, "messages": [{"role": "user", "content": prompt}], "format": <edit_plan schema>, "stream": false, "options": {"temperature": 0.2}}`, timeout 600 s, then `extract_json(reply["message"]["content"])`. An unreachable server or missing model raises `BrainUnavailable` with the status detail.
- `plan_claude(storage, job, prompt, *, run=subprocess_run) -> dict`: args `[claude, "-p", "--output-format", "json", "--json-schema", <schema as compact JSON>, "--tools", "", "--no-session-persistence"]` (+ `"--model", claude_model` when set), `input=prompt`, `cwd=job_dir`, timeout 900 s. Parse stdout as JSON. Use `structured_output` when it is a dict, otherwise `extract_json(result)`. If `is_error` is true or the exit code is non-zero, raise `ReelError` with the message (for example a login prompt).
- `handoff_antigravity(storage, job, *, popen=subprocess.Popen) -> None`: validates the job ID pattern, then `popen([launcher, "chat", "--mode", "agent", "--reuse-window", f"Run ClipCrop reel job {job_id}. Follow workflows/agency/reel.md and {job_dir}/brief.md."], cwd=storage.root)`. Returns at once.
- `make_plan(storage, job, brain, *, feedback: str = "") -> dict`: builds `plan_prompt(storage, job, feedback=feedback)` and dispatches to `plan_local` or `plan_claude`. Raises `ReelError` for `antigravity`/`agent` (those paths are handoffs).

- [ ] **Step 1: Write failing tests** with injected fakes (no network, no CLI calls): `test_extract_json_raw_fenced_prose_and_junk` (four cases, the last raises); `test_plan_prompt_includes_brief_baseline_schema_and_feedback`; `test_plan_claude_args_stdin_and_structured_output` (asserts `--tools` is followed by `""`, the prompt goes via `input`, not argv, and `cwd` is the job folder); `test_plan_claude_falls_back_to_result_text`; `test_plan_claude_error_reports_message` (`is_error: true, result: "Please run /login"` → `ReelError` containing "login"); `test_plan_claude_timeout_is_reel_error`; `test_plan_local_posts_schema_to_loopback`; `test_plan_local_unreachable_is_unavailable`; `test_brain_status_variants` (Ollama down, model missing, ready; claude missing; antigravity missing); `test_handoff_prompt_has_only_job_id_and_paths` (an instruction with `& del *` never appears in argv); `test_handoff_rejects_bad_job_id`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: One real Claude call** (small cost to the owner's subscription): create a job on a generated 5-second clip with a fake transcriber in a scratch workspace and run `make_plan(..., "claude")`. Confirm that a valid plan comes back and passes `check_plan`. Record the real output shape (which key holds the structured output) in the checkpoint. If the shape differs from the assumption, fix `plan_claude` and its test.
- [ ] **Step 6: Checkpoint.**

### Task 3: Runner (background pipeline)

**Files:**
- Create: `creatoros/reels/runner.py`
- Test: `tests/test_reels_runner.py`

**Interfaces:**
- `run_job(storage, job_id, *, transcriber=transcribe, planner=make_plan, handoff=handoff_antigravity, renderer=render_job) -> dict`: `prepare_job` if the status is `queued`, then by brain:
  - `agent`: stop at `waiting_for_agent`.
  - `antigravity`: `handoff`, then stop at `waiting_for_agent`. The agent submits and renders through the CLI.
  - `local` / `claude`: set `planning`. Then `plan = planner(...)`, write `agent_plan.json`, `submit_plan`. On `ValidationError` or `ReelError` from the plan, retry once with `feedback=str(err)`. A second failure marks the job `failed` with "The <brain> brain's plan was rejected twice: …". Otherwise `renderer(storage, job_id)`.
  - `BrainUnavailable` fails at once with no retry.
- `revise_job(storage, job_id, instruction, brain, **same) -> dict`: `add_revision`, set `brain`, then plan (with the current accepted plan as context) → submit → render. Requires status `done` or `failed` with transcripts present.
- `class ReelRunner`: `__init__(storage, **pipeline_overrides)` creates a `ThreadPoolExecutor(max_workers=1, thread_name_prefix="reel")`. Methods:
  - `enqueue(job_id) -> None` and `enqueue_revision(job_id, instruction, brain) -> None`. Any exception inside the worker is caught, the job is marked `failed` with the message, and it never propagates.
  - `analyze(brand_id, reference, name, overrides) -> str` returns a task ID. Tasks live in memory as `{id, kind, status: running|done|failed, result_id, error}`.
  - `tasks() -> list[dict]`.
  - `recover() -> list[str]` marks `queued`/`transcribing`/`planning` jobs as `failed` with "Interrupted when ClipCrop stopped. Press Retry." and returns their IDs.
  - `shutdown()`.
- `retry_job(storage, job_id, brain) -> dict`: allowed from `failed`. Sets `brain` and status `queued` (or back to `waiting_for_agent` → planning when transcripts exist). The caller then enqueues it.

- [ ] **Step 1: Write failing tests** (fakes for transcriber, planner and renderer; real storage): `test_run_job_claude_happy_path_renders`; `test_run_job_retries_once_with_feedback` (planner returns a bad plan, then a good one; the second call receives feedback containing "segment 0"); `test_run_job_fails_after_second_rejection`; `test_run_job_unavailable_brain_fails_without_retry`; `test_run_job_antigravity_hands_off_and_waits`; `test_run_job_agent_stops_waiting`; `test_planner_exception_never_escapes_runner` (planner raises `RuntimeError`; the job is `failed`; the runner still processes the next job); `test_jobs_run_one_at_a_time_in_order` (a planner that records start/end with a sleep; no overlap; FIFO); `test_recover_marks_interrupted_jobs_failed`; `test_retry_after_recover_completes`; `test_revise_job_passes_instruction_and_previous_plan`; `test_analyze_task_creates_reel_type`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 4: Dashboard reel API

**Files:**
- Create: `creatoros/dashboard/reels.py`
- Modify: `creatoros/dashboard/app.py`: build one `ReelRunner` in `create_app` (accept an optional `reel_runner` argument for tests), call `recover()` in `lifespan` startup and `shutdown()` on exit, and `app.include_router(make_reel_router(storage, auth, runner))`.
- Test: `tests/test_dashboard_reels.py` (reuse the `dashboard` fixture pattern and `_login`/`_post` helpers from `tests/test_dashboard.py`, importing them as `test_dashboard` does with `test_production`).

**Interfaces (all under `/api`):**
- `GET reels?brand_id=&project_id=&account_id=` (owner, or a scoped agent read) returns:
  - `types`: the brand's reel types.
  - `jobs`: newest first, each with `video_url` when `done`.
  - `scripts`: content in scope with format `short_video_script` and status not in published/analyzed/archived/cancelled.
  - `media`: `{raw, style, music, library}` → sorted workspace-relative file lists from `reel_folders`, filtered to video/audio/image suffixes.
  - `brains` (`brain_status`), `default_brain`, `tasks`.
- `POST owner/reels/type` `{scope…, name, reference?: str, overrides?: object}`: with `reference` it returns `{"task_id"}` (runner.analyze); otherwise it returns the created reel type.
- `POST owner/reels/type/{id}` `{scope…, revision, overrides}` → `update_reel_type(expected_revision=revision)`.
- `POST owner/reels/job` `{scope…, content_id, reel_type_id, clips: [str] (1–30), music?, region_media?, instruction (≤2000), brain, request_id (uuid)}`:
  - Unavailable brain → 409 with the status detail.
  - Otherwise `open_job` plus `runner.enqueue` → returns the job.
  - A repeated `request_id` within 10 minutes returns the same job (double-click safety; kept in memory).
- `POST owner/reels/job/{id}/revise` `{scope…, instruction, brain}`.
- `POST owner/reels/job/{id}/retry` `{scope…, brain}`.
- `POST owner/reels/job/{id}/cancel` is allowed only for `queued` (removed from the queue) and `waiting_for_agent`. The job becomes `failed` with "Cancelled by owner". Running jobs → 409 "This job is running; wait for it to finish."
- `POST owner/reels/folder` `{scope…, kind: raw|style|music|library|export}` → `os.startfile(folder)` on Windows. Returns 501 elsewhere.
- `GET owner/reels/job/{id}/video` → `FileResponse(media_type="video/mp4")` of `output_path`. The job must be in the owner's scope.

- [ ] **Step 1: Write failing tests** (a fake runner whose `enqueue` records calls): `test_reels_view_lists_types_jobs_scripts_media_brains`; `test_reels_view_hides_other_brand`; `test_create_job_requires_owner_and_csrf`; `test_create_job_unavailable_brain_409`; `test_create_job_enqueues_and_returns_queued`; `test_create_job_same_request_id_returns_same_job` (Review Focus 4); `test_type_from_reference_returns_task`; `test_type_update_revision_conflict_409`; `test_cancel_running_job_409_and_cancel_waiting_ok`; `test_video_streams_with_range` (a 3 MB generated MP4 with header `Range: bytes=0-99` → 206, 100 bytes; Review Focus 5); `test_video_other_brand_404`; `test_startup_recovers_interrupted_jobs` (seed a `planning` job, create the app, run lifespan → `failed`).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Pydantic inputs follow the existing `ScopeInput`/`Input` classes. Map `BrainUnavailable` → 409 and `ReelError` → 422 in the router.
- [ ] **Step 4: Run** the new tests plus `tests/test_dashboard.py`. Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 5: Reels view in the dashboard

**Files:**
- Modify: `dashboard/web/src/api.ts` (types `ReelType`, `ReelJob`, `BrainStatus`, `ReelsData`)
- Create: `dashboard/web/src/reels.tsx` exporting `ReelStudio`
- Modify: `dashboard/web/src/views.tsx` (`ViewName` += `"reels"`, `titles.reels = "Reel studio"`, `View` switch), `dashboard/web/src/main.tsx` (nav: add `"reels"` after `"content"`; description "Turn scripts and your footage into edited reels."), and `components.tsx` (an `Icon` case for `reels`) if icons are keyed by view.
- Modify: `dashboard/web/src/styles.css` (reel panels and the video player only; reuse existing tokens and classes).

**Behaviour:**
- **Create reel panel:**
  - A script select (from `scripts`) and a reel type select.
  - Clips: a checklist of `media.raw`, kept in click order with numbered badges.
  - Music select (with "None"), and a region media select, shown only when the chosen type's layout is `split`.
  - Instruction textarea.
  - Brain radio group (Local / Claude / Antigravity), each with its status detail. Unavailable brains are disabled with the detail shown, and the default is `default_brain`.
  - **Create reel** button: disabled while submitting, and it sends a fresh `request_id`.
  - Under each media list, an "Open folder" button for raw/style/music/library.
- **Jobs panel:**
  - Rows with the script title, reel type, brain, a status chip in plain words: Queued / Transcribing / Planning / Waiting for Antigravity (or "Waiting for your agent") / Rendering / Done / Failed.
  - The error text when failed. A `<video controls>` when done.
  - A Revise textarea plus brain select, and Retry and Cancel where allowed.
  - Polls `GET reels` every 3 s while any job is active or any task is running, and stops otherwise.
- **Reel types panel:**
  - A list, plus "New from reference" (style file select + name → task progress) and "New blank".
  - An edit form for: layout (full / split top / split bottom + ratio slider 0.2–0.8), caption size, colour, highlight colour (+ none), position, max words, uppercase, zoom punch-in, music volume, duck under speech. It saves overrides with the type's `revision`.
- Accessibility: every control has a label, status chips use text (not only colour), and the polling region is `aria-live="polite"`.

- [ ] **Step 1: Run** `npm.cmd --prefix dashboard/web run check` before the change. Expected: PASS (baseline).
- [ ] **Step 2: Implement.**
- [ ] **Step 3: Run** `npm.cmd --prefix dashboard/web run build`. Expected: PASS with no type errors.
- [ ] **Step 4: Browser check** with the built-in browser against a dashboard started on a **scratch copy** of the workspace (a fake runner is not possible here, so use the `agent` brain only, or a Claude call if the owner agreed in Task 2). Check: the Reels nav item, an empty state, creating a blank reel type, the create form validation, a job row appearing and polling, the video playing for a job rendered via the CLI, and a 375 px mobile width with no horizontal scroll. Owner unlock in the browser needs the owner passphrase: **ask the owner to unlock**, and never type it.
- [ ] **Step 5: Checkpoint.**

### Task 6: Play reels in review

**Files:**
- Modify: `creatoros/dashboard/review.py` (`VIDEO_TYPES = {".mp4": "video/mp4"}`, `video_asset(storage, item, index) -> Path`)
- Modify: `creatoros/dashboard/routes.py`: add `GET owner/content/{content_id}/video/{index}?revision=` (owner session; `current_item` check; `FileResponse`). `preview_asset` returns `{"video": url, "sha256"}` for MP4 instead of raising, with the hash computed by streaming the file in 1 MB chunks.
- Modify: `dashboard/web/src/review.tsx` (`AssetPreviews` renders `<video controls preload="metadata">` for `video`).
- Test: `tests/test_dashboard_reels.py` (extend)

- [ ] **Step 1: Write failing tests**: `test_preview_mp4_returns_video_url_and_hash` (the hash equals the sha256 of the file); `test_content_video_range_request` (206); `test_content_video_stale_revision_409`; `test_approval_challenge_lists_mp4_hash` (the existing prepare endpoint includes the MP4 in `assets` with the same hash).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the new tests, `tests/test_dashboard.py` and the frontend build. Expected: PASS.
- [ ] **Step 5: Checkpoint.**

### Task 7: Docs, full suite, acceptance

**Files:**
- Modify: `docs/REELS.md` (a "Dashboard" section: the Create flow, brains and their setup, statuses, revise/retry/cancel, and the `config.json` `reels` settings), `dashboard/README.md` (one paragraph and a link), `docs/CHANGELOG.md`, and `docs/ROADMAP.md` (tick phase 2).

- [ ] **Step 1: Write** the docs. The brain setup reads:
  - **Local:** install Ollama and run `ollama pull qwen3:4b`.
  - **Claude:** Claude Code installed and logged in.
  - **Antigravity:** Antigravity IDE installed. The job waits while its agent works, and you can watch it in the Antigravity window.
- [ ] **Step 2: Run** the full Python suite and the frontend build. Expected: all PASS. Then `creatoros validate`. Expected: PASS.
- [ ] **Step 3: Owner acceptance** (needs the owner): unlock the dashboard, create a reel with the Claude brain from the owner's own clip, watch it play in review, revise once ("shorter hook"), and see approval cleared on the new render. Antigravity: create one job and confirm the window opens with the prompt and that the job finishes when the agent submits and renders. This also covers the deferred real-Whisper check from phase 1 (needs the owner's OK for the ~1.6 GB model download).
- [ ] **Step 4: Checkpoint**, then run the session completion workflow.

---

## Calls made in this plan (owner to check)

- The default brain is **Claude**, because it gives the best plans and you already have it. Change it in `config.json` → `reels.default_brain`.
- Antigravity jobs finish through Antigravity's own agent (it submits and renders through the CLI). ClipCrop doesn't poll it. The job row updates when the agent finishes.
- Cancel works only for jobs that haven't started a step. A running transcription, plan or render finishes first.
- Media still goes into the folders through File Explorer. The dashboard lists the files and has "Open folder" buttons. In-browser upload is not part of phase 2.
- Reel-type analysis progress is kept in memory. If you restart, re-run it.

## Deferred (not in this plan)

- Generated visuals (HyperFrames), fully automatic reels, beat editor: phase 3.
- App window: phase 4. Voice: separate design.
- Phase 1 deferred minors (music without audio, concurrent renders of one content revision, and the others) stay deferred. The single-worker runner removes the concurrent-render case for dashboard use.
