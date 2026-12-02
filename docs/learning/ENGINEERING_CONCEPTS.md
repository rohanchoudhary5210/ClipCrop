# Engineering concepts in ClipCrop

## Phase 1 and 2 · Portable data and shared storage

- **Concepts** · A repository layer, schema validation, atomic replacement, file locks and optimistic concurrency.
- **Problem and choice** · Multiple tools need to agree on valid local state and avoid silently losing concurrent edits. JSON files preserve inspectability and portability. A workspace lock protects cross-record checks, and expected revisions reject edits based on stale reads.
- **Code** · [StorageEngine.create, update and locked](../../creatoros/storage.py), [check_referential_integrity](../../creatoros/schemas.py).
- **Alternative and trade-off** · SQLite could provide stronger database transactions and indexed queries. It would change how users inspect and copy the source data. The file engine pays for consistency by serializing cooperating writers.
- **Interview questions** · How do a lock and an expected revision solve different problems? What can go wrong if reference validation happens before acquiring the lock?

## Phase 2 · Owner-signed review and crash recovery

- **Concepts** · Digital signatures, content hashes, write-ahead journaling, and idempotent recovery.
- **Problem and choice** · Approval must be bound to the exact deliverable. A terminated process must leave enough evidence to recover grouped writes. The workspace stores a public verification key and a journal of expected before and after images.
- **Code** · [content_hash and has_current_approval](../../creatoros/approval.py), [WorkspaceTransaction.commit and recover_transactions](../../creatoros/transactions.py).
- **Alternative and trade-off** · A key service and database could centralize these controls. The local design keeps offline operation and folder portability. Its trust assumptions include owner control of the private key and running code. Recovery rejects unknown file contents and still relies on backups when a journal is corrupt.
- **Interview questions** · Why is a content hash alone insufficient for approval? Why does rollback need to recognize both original and intended bytes?

## Phase 3 · Scoped workflow briefs and task handoffs

- **Concepts** · Separation of instructions from execution, scoped context, and dependencies as persisted IDs.
- **Problem and choice** · A new chat needs the relevant role, skills, and upstream outputs. A small workflow registry selects Markdown and resolves the brand, project and account. The existing task service records a single handoff with a real deliverable.
- **Code** · [build_brief and queue_work](../../creatoros/agency.py), [create_task and check_completion](../../creatoros/tasks.py), [drafting workflow](../../workflows/agency/drafting.md).
- **Alternative and trade-off** · An orchestrator could dispatch stages automatically. Explicit handoffs make scope, missing evidence and owner review visible in chat. The assistant or owner still chooses what to work on next and supplies or verifies evidence.
- **Interview questions** · Why keep brief construction read-only? How should task completion differ from authorization to schedule a post? Where would you enforce account-scoped task dependencies?

## Phase 4 · Scoped retrieval and evidence-bearing memory

- **Concepts** · Scope filtering before ranking, provenance, stable ordering, and transactional correction.
- **Problem and choice** · The next chat needs the right preferences without pulling in another account or stale advice. Filter by scope first, then rank record links and word matches. Store a short confirmation excerpt and archive a corrected note in the same transaction that saves its replacement.
- **Code** · [remember_user_feedback, search_memories and get_compact_context](../../creatoros/memory.py), [agency brief](../../creatoros/agency.py), [memory schema](../../schemas/memory.schema.json).
- **Alternative and trade-off** · Embeddings could find paraphrases with little word overlap. Local lexical matching is inspectable and keeps the package independent of a model API. It can miss synonyms and does not interpret evidence as fact.
- **Interview questions** · Why must scope filtering happen before ranking? What makes a result order reproducible? How does an atomic correction avoid losing the previous note if a write fails?

## Phase 5 · Provenance, derived state and transactional handoffs

- **Concepts** · Linked evidence, workflow state, and read-time projections.
- **Problem and choice** · A draft needs traceable sources, a schedule needs current owner approval, and a reported post needs its own history. Research, ideas, drafts, slots, reports and performance snapshots keep separate IDs. Idea promotion and calendar confirmation use transactions to keep linked changes consistent.
- **Code** · [record_research, draft_idea, list_calendar, confirm_calendar, record_publication and record_performance](../../creatoros/production.py), [lifecycle and approval checks](../../creatoros/lifecycle.py).
- **Alternative and trade-off** · Copying source text into each draft would simplify reads but duplicate evidence. Updating every calendar row after an edit would add write coupling. The calendar evaluates the grant and schedule when read, and recording a publication report leaves editorial history intact.
- **Interview questions** · Why can a confirmed calendar row become stale? What needs to roll back when an idea draft fails? How do you preserve the difference between an omitted metric and a reported zero?

## Phase 6 · Browser authentication and transaction-bound confirmation

- **Concepts** · Same-origin HTTPS, server-side sessions, CSRF, scope checks, and one-use challenges.
- **Problem and choice** · A browser client should manage a local workspace without making approval available to local network callers or agent credentials. The server unlocks an enrolled key in memory, checks the cookie and CSRF header, and binds explicit consent to a full review snapshot. The browser and CLI write through the same lifecycle.
- **Code** · [create_app](../../creatoros/dashboard/app.py), [DashboardAuth](../../creatoros/dashboard/auth.py), [dashboard routes](../../creatoros/dashboard/routes.py), [commit_owner_approval and commit_owner_revocation](../../creatoros/lifecycle.py).
- **Alternative and trade-off** · A reverse proxy and central identity provider could handle TLS and authentication, with extra services and configuration. A single loopback origin keeps the server local. It requires local certificate trust, and sessions end when the process stops. A privileged local user can still modify the workspace or process.
- **Interview questions** · Why is a loopback peer insufficient for authentication? Why check both origin and a CSRF secret? What does the server need to verify if an asset changes while the review dialog is open?

## Phase 7 · Release smoke checks and reversible upgrades

- **Concepts** · Clean-room installation, an upgrade fixture, backup manifests, byte-for-byte restore, and idempotent migration.
- **Problem and choice** · A checkout with dependencies installed can hide setup errors. Restore clean source into a new directory, run both Windows setup paths, and verify a representative v1 upgrade on a copy. Exercise backup restoration independently and repeat the migration to verify that the next run has no work.
- **Code** · [PowerShell setup](../../scripts/setup.ps1), [Command Prompt setup](../../scripts/setup.bat), [migrate_workspace](../../creatoros/migrations.py), [verify_backup and restore_backup](../../creatoros/backups.py), [release checks](../RELEASE.md).
- **Alternative and trade-off** · An installer could ship a Python runtime and a compiled UI. A source ZIP keeps the workspace inspectable and portable, with a separate dependency installation and frontend build. Synthetic fixtures cover defined migrations. Users can validate their own archived histories in a copy.
- **Interview questions** · What can a clean install catch that unit tests in an existing checkout might miss? What evidence distinguishes a successful migration from a reversible one? How would you verify that a restore preserved owner approval?

## Dashboard refinement · Design tokens and stable interfaces

- **Concepts** · CSS design tokens, responsive navigation, URL state, and backward-compatible rebranding.
- **Problem and choice** · Refresh the visual design and label while preserving existing credentials and workspace workflows. Shared colors and spacing style the dashboard, forms, and approval dialog. A link exposes the existing draft form through URL state.
- **Code** · [Theme and breakpoints](../../dashboard/web/src/styles.css), [dashboard shell](../../dashboard/web/src/main.tsx), [draft view](../../dashboard/web/src/views.tsx), [compatibility decision](../DECISIONS.md#dec-018--rename-the-product-while-preserving-workspace-compatibility).
- **Alternative and trade-off** · A component framework could supply common controls with added runtime dependencies. Native controls and CSS keep the offline build small. The package name stays stable, so CLI commands still use `creatoros`.
- **Interview question** · Which identifiers would you keep stable when renaming an app that already has encrypted credentials and signed approvals?

## Public source · Packaging boundaries and clean checkouts

- **Concepts** · Build allowlists, provider-independent bootstrap, and least-privilege CI.
- **Problem and choice** · A folder that contains both code and personal work needs a clear publication boundary. A source export selects explicit source paths and a public configuration template. The normal workspace backup preserves private records. Clean checkouts initialize through the CLI.
- **Code** · [export_source](../../scripts/export_source.py), [find_workspace_root](../../creatoros/storage.py), [workspace initialization](../../creatoros/cli.py), [CI workflow](../../.github/workflows/checks.yml).
- **Alternative and trade-off** · A separate runtime directory outside the clone could narrow accidental exposure further, but would change existing workspace paths. The allowlist and ignore rules preserve portable folders while requiring review of what contributors put in source files.
- **Interview question** · Why would you use an explicit source allowlist in addition to `.gitignore`?

## Workspace workflows · Read models, trust boundaries, and retry safety

- **Concepts** · UI projections, local calendar dates, passphrase-based setup, scoped file reads, and idempotent imports.
- **Problem and choice** · Planning needs several views of the same data. Review must show the exact current asset without exposing arbitrary local files. CSV import parses all metrics before writing one validated snapshot. Exact retries reuse the saved record.
- **Code** · [Setup wizard](../../scripts/setup-owner.ps1), [Kanban and calendar](../../dashboard/web/src/planning.tsx), [owner review reads](../../creatoros/dashboard/review.py), [CSV parser](../../creatoros/dashboard/imports.py), [performance snapshot service](../../creatoros/production.py).
- **Alternative and trade-off** · A separate board database would need synchronization with the lifecycle. Projecting existing records keeps one source of truth. Browser asset previews use a limited set of file types, and unsupported assets are opened locally.
- **Interview questions** · Why should a preview and an approval both check hashes? How should a calendar group a UTC timestamp for someone in another time zone? What makes a CSV retry safe?
