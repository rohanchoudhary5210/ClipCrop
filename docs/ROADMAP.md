# ClipCrop development roadmap

## Phase 1 · Foundation — accepted

- Canonical workspace instructions, provider adapters, local data layout, schemas, CLI and install scripts.

## Phase 2 · Core engine — accepted

- Validated JSON storage, workspace locking, revision checks and a transaction journal.
- Scoped tasks, content state, sessions, memory, recovery, backups and owner-signed approvals.
- The owner accepted Windows verification. Linux and macOS compatibility and sudden power-loss durability remain unverified. See the [engineering audit](ENGINEERING_AUDIT.md).

## Phase 3 · Chat-first content agency

- [x] Reusable role and skill Markdown for onboarding, research, ideation, drafting, review, calendar, manual publication reports and performance.
- [x] Scoped read-only briefs and persisted task handoffs through the existing task service.
- [x] CLI support for confirmed brand voice and account constraints, plus an isolated workflow regression from onboarding through local scheduling and manual handoff.

## Phase 4 · Personalized memory and context

- [x] Capture and correct user-confirmed preferences and feedback with scope and provenance.
- [x] Retrieve relevant memories for the current goal and preserve brand, project and account boundaries.
- [x] Make the evidence and reason for each retrieved memory visible in the brief.

## Phase 5 · Content creation and planning

- [x] Add evidence-backed research capture and review, idea selection, and scripts and captions tailored to the confirmed account.
- [x] Provide a content calendar for planned and owner-approved items.
- [x] Record owner-reported publication separately from scheduling. Support sourced performance snapshots and review.
- [x] Exercise the local CLI handoffs with fixture evidence from research through performance.

## Phase 6 · Functional local dashboard

- [x] Implement and test the [dashboard authorization contract](AUTHORIZATION.md) before exposing approval routes.
- [x] Use the existing data service for brands, agency tasks, the review queue, calendar, memories and performance.
- [x] Keep browser actions local and preserve the CLI and workspace formats. [Dashboard setup](../dashboard/README.md)

## Phase 7 · Stable release preparation

- [x] Verify upgrade, restore and end-to-end flows in clean workspaces.
- [x] Document Windows release coverage and track Linux and macOS verification separately.
- [x] Complete release documentation and smoke checks. [Release guide](RELEASE.md)

External publishing stays disabled through the first stable release. The workflow records the owner's report of posting outside ClipCrop and uses sourced data for subsequent performance review.

## Post-candidate dashboard refinement

- [x] Refresh the local dashboard as ClipCrop with a dark violet theme, responsive navigation, and an overview draft shortcut. Preserve workspace and CLI compatibility.

## Public source preparation

- [x] Add MIT licensing and distinct public source exports. Initialize fresh checkouts from a safe template.
- [x] Add contribution and security guidance, CI configuration, and a static landing site with privacy and terms pages.
- [ ] Publish the reviewed source and website after the repository, hosting, and security contact are selected.

## Workspace workflow improvements

- [x] Guide Windows owner setup and first-brand onboarding.
- [x] Add an editorial Kanban and week/month calendar views.
- [x] Compare saved drafts and preview attached files inside owner review.
- [x] Capture and review research in the dashboard and import sourced performance CSVs.
- [x] Archive unused destination accounts while keeping linked drafts and reporting history.

## Reel Studio ([design](superpowers/specs/2026-12-02-reel-studio-design.md))

- [x] Phase 1 · Engine: reel types from reference reels, split layouts, local transcription with Roman-letter captions, agent-briefed edit plans, FFmpeg render attached to content in review. See [Reel Studio](REELS.md).
- [x] Phase 2 · Button: brain switch (Local, Claude, Antigravity handoff), background jobs, dashboard Reel types / Create reel / Jobs screens.
- [x] Effects: owner-picked effects from the local effects library, applied under the captions after a render ([design](superpowers/specs/2026-12-02-reel-effects-design.md)).
- [x] Cut editor: transcript and storyboard editing of the cut, rendered without the brain, plus FCP7 XML export ([design](superpowers/specs/2026-12-02-cut-editor-design.md)).
- [ ] Phase 3 · Generated visuals: HyperFrames storyboard for fully automatic reels and the generated region of split reels, beat editor, brand styling.
- [ ] Phase 4 · App window.
- [ ] Later · Voice cloning (separate design).
