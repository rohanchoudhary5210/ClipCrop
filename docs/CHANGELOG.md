# CreatorOS — Changelog

## Unreleased

- Added a reel **cut editor**: open **Edit cut** under a reel to cut or keep words in the transcript, nudge piece edges and drop B-roll on a storyboard strip, with undo and a browser autosave. **Save & render** renders your cut without the brain and keeps the previous reel if it fails. **Reset to AI cut** restores the brain's plan, and **Download timeline** exports FCP7 XML for Premiere, Resolve and Final Cut. See [Reel Studio](REELS.md#editing-the-cut).
- Reel renders now use the Nvidia GPU encoder when it works (`reels.encoder`, falling back to the CPU) at a chosen `reels.quality`. Speech is levelled to −15 LUFS, music fades out at the end, the highlighted caption word pops, and each export gets an upload-ready `.srt`. Ideas taken from ReelBot.
- Added reel **Effects**: after a reel renders, pick effects from the local effects library in the Jobs list, time them by clicking words, preview still frames with captions, and apply. Effects render under the captions. A failed or cancelled effects pass keeps the previous reel. The library stays out of git, public exports and workspace backups. See [Reel Studio](REELS.md#effects).
- Added Reel Studio phase 2: a **Reel studio** dashboard page with Create reel, Jobs and Reel types panels. A switchable brain plans each edit: Claude (headless, no tools, schema-checked), Local (Ollama on loopback) or an Antigravity handoff. Jobs run in the background one at a time, with progress, Revise, Retry and Cancel, and are recovered after a restart. Reels play in the job list and in Review, streamed with HTTP Range.
- Fixed workspace path checks that could falsely report a path escape on Windows while another thread held the workspace lock (long-path `\\?\` prefix from `resolve()`).
- Added Reel Studio phase 1 (`creatoros reel`). Reel types copy a reference reel's style into an editable recipe with full or split-screen layouts. Jobs transcribe your clips locally with Roman-letter (Hinglish) captions and brief any agent to write an edit plan. FFmpeg renders a 1080×1920 reel with cover-crop, zoom punch-ins, highlighted captions and ducked music. The reel is attached to the content item in review, and re-rendering clears an earlier approval. New optional `video` extra and doctor `video` report. See [Reel Studio](REELS.md).
- Added account archiving in the owner dashboard and CLI. Linked content and history stay intact, and confirmed calendar slots for archived destinations show as needing review.
- Added a Windows setup and workspace transfer guide to the project root and public source exports.
- Added Windows guided setup, first-brand onboarding, a content Kanban, week and month calendar views, saved-version comparison, authenticated asset previews, research capture and review, and sourced CSV import.
- Prepared the MIT-licensed public source export, local checkout initialization, contribution and security guides, and Windows/Linux CI configuration.
- Added a static landing site, privacy policy, and terms and license page.
- Renamed the dashboard and product display to ClipCrop. Refreshed the interface with a dark violet theme, compact navigation, a mobile menu, and a draft shortcut on the overview.
- Added the Windows `eo.cmd` enrollment launcher and the `EO` interactive confirmation phrase.

### Phase 7 release preparation

- Verified both Windows setup scripts from clean source ZIP restores in paths containing spaces. Verified v1 migration for content, tasks, and memory, a byte-identical pre-migration restore, and a no-op repeat run.
- Added the release and upgrade guide with Windows verification and remaining platform limits.
- Restricted the dashboard's static route to a complete build directory so a mistaken workspace-root configuration cannot serve workspace assets.

### Phase 6 local dashboard

- Added a loopback HTTPS dashboard for brand setup, drafts and review, agency tasks, calendar, memory, and manual publication and performance reports. Existing chat and CLI operations share the same local workspace.
- Added authenticated owner sessions, CSRF protection and single-use approval confirmation. Dashboard grants and revocations use the same signed, revision-bound transactions as the CLI.
- Verified all 67 tests on Windows Python 3.11 and 3.14. Chrome exercised onboarding through signed review, calendar confirmation and logout at desktop and mobile widths. A restored workspace ZIP rebuilt the frontend and served the same current approval through newly configured TLS.

### Phase 5 content production
- Added claim-level research and review, idea selection, and drafting against confirmed account constraints.
- Added tentative calendar slots and atomic confirmation using the signed approval gate.
- Added separate owner publication reports and sourced performance snapshots with explicit time windows.
- Verified 59 tests on each of Windows Python 3.11 and 3.14. Scoped production records and owner approval survived workspace ZIP restore in isolated tests.

### Phase 4 personalized memory
- Added scoped confirmation evidence for preferences and feedback and atomic correction of existing notes.
- Added explainable lexical and record-linked retrieval to agency briefs and `memory context`.
- Verified 55 tests on each of Windows Python 3.11 and 3.14, including scope isolation, correction recovery and restore. Fresh CLI processes reproduced the same ranked context after a workspace ZIP restore.

### Phase 3 agency workflows
- Added eight reusable workflow briefs and scoped task handoffs for the chat-first content agency.
- Added CLI flags for confirmed brand voice, approved example hooks, posting cadence and account constraints.
- Reordered the remaining roadmap and added engineering notes tied to the implementation.
- Verified 51 tests on each of Windows Python 3.11 and 3.14. An isolated chat-workflow fixture exercised onboarding through local scheduling, manual publication reporting and performance evidence. All eight briefs loaded from a restored workspace ZIP.

### Phase 1 and Phase 2 stabilization
- Added encrypted external owner credentials, Ed25519 grants tied to deliverable hashes and revisions, durable grant and revocation events, and the future dashboard authorization contract.
- Added prepared journals and conservative recovery for multi-file workspace writes, with transaction inspection and recovery commands.
- Persisted open sessions by brand and project, preserved their start times at completion, and made a retry reuse the saved session after a backup or handover failure.
- Added CLI handover flags for completed work, decisions, changed records, and blockers. JSON output now preserves Unicode on terminals configured with a limited encoding.
- Enforced the review stage for tasks that require it, surfaced completion criteria through the CLI, and added revision checks to task mutations.
- Corrected CLI workspace and JSON option handling, protected demo imports, and applied brand/project scope to context, content queries, and session handovers.
- Serialized storage checks and mutations across processes. Enforced record ownership, task dependency checks, and validation of entity and handover timestamps.
- Bound interactive approvals to the reviewed revision and prevented rejected updates from leaving revision snapshots.
- Preflighted migrations and verified portable backups before commit. Restore now preserves exact bytes and rolls back committed files on handled write errors.
- Verified the original and added regression tests on Windows. See the [engineering audit](ENGINEERING_AUDIT.md) for results and limits.

## [0.2.0] - 2026-11-30
### Added
- Project-local `.venv` setup (`scripts/setup.ps1`, `scripts/setup.bat`) and `pyproject.toml` dependencies (`jsonschema`, `filelock`, `pytest`).
- Reliable `creatoros/storage.py` engine: atomic writes (`tempfile` + `os.replace`), cross-platform `filelock`, UTC timestamps, schema versioning (`2.0.0`), revision numbers, optimistic concurrency checks, path traversal protection, soft deletion/archival, and JSONL activity logging.
- Unified CLI (`python -m creatoros ...`) with `--json` and `--root` support, `doctor`, `status`, `validate`, `migrate`, `workspace init`, `demo load`, and `docs sync`.
- Expanded data model to 16 entities (`idea`, `series`, `calendar_event`, `research`, `competitor`, `analytics`, `agent_activity`, `content_revision` added).
- 11-stage content lifecycle + revision snapshots + automatic approval invalidation on edits + interactive human-only approval gate (external publishing disabled in Phase 2).
- Task dependency cycle detection and deliverable-existence gate on completion.
- Brand-isolated memory CRUD, full-text search, and compact context retrieval.
- Persistent `data/handover.json` for cross-assistant session continuity and `.agent/rules/creatoros.md` thin Antigravity adapter.
- Portable ZIP backups (`data` and `workspace` scopes) with SHA-256 manifest, verification, restore preview, Zip Slip protection, and non-destructive restore.
- Isolated sample records into `demo/data/`.

## [0.1.0] - 2026-11-30
### Added
- Initialized CreatorOS Phase 1 foundation structure, `AGENTS.md`, schemas, tools, docs, and unit tests.
