# CreatorOS — Architectural Decisions Log (ADRs)

## DEC-001: JSON Files (One File Per Entity) as Source of Truth
- **Status**: Accepted — One file per entity in `data/<type>/<id>.json`, validated against `schemas/`.

## DEC-002: Canonical AGENTS.md with Thin Provider References
- **Status**: Accepted — `AGENTS.md` is canonical; `CLAUDE.md`, `GEMINI.md`, and `.agent/rules/creatoros.md` only reference it.

## DEC-003: Project-Local Virtual Environment with Strict Schema & Locking Dependencies
- **Status**: Accepted (Updated in Phase 2) — Replaced silent partial validation with `jsonschema` (`Draft202012Validator`), `filelock`, and `pytest` installed in a project-local `.venv` via `pyproject.toml`. Missing dependencies report a degraded environment loudly.

## DEC-004: Revision-Bound Interactive Human Approval Gate
- **Status**: Accepted (Updated in Phase 2) — Approval is bound to `approved_revision`, requires interactive human confirmation (`APPROVE <id>`), and is automatically invalidated on meaningful edits. External publishing remains disabled in Phase 2.

## DEC-005: Local-Only Storage Without Mandatory Git Initialization
- **Status**: Accepted — Workspace remains Git-compatible without requiring `git init`.

## DEC-006: Isolated Demo Workspace (`demo/data/`)
- **Status**: Accepted — Sample records live in `demo/data/` with `is_demo: true`, keeping `data/` clean for real user records.

## DEC-007: One Lock for Cooperating Workspace Operations
- **Status**: Accepted — Storage checks, writes, migrations, and backups share a per-workspace lock so a second operation cannot invalidate references between validation and commit. Revision checks reject stale updates independently of lock ordering. Verified backups provide recovery across multi-file operations after abrupt termination.

## DEC-008: Checkpoints Scoped to Brand and Project
- **Status**: Accepted — Session startup reads only the matching checkpoint. The original `data/handover.json` remains the latest checkpoint mirror for compatible tools, and per-scope files preserve continuity across context switches.

## DEC-009: Store Open and Closed Sessions in the Existing Entity

- **Accepted.** A session opens with `ended_at` set to null. Repeated starts resume the same record for that brand and project, including after ZIP restore. Closing updates the same record. An identical retry before a new session opens reuses the last completed record.

## DEC-010: Enforce the Review Stage for Tasks That Require It

- **Accepted.** The storage engine checks the task's previous status when completing it. A task with `review_required` must first enter `review`, and completion still checks dependencies and deliverables. The separate content approval workflow governs authorization to schedule content.

## DEC-011: Verify Owner Approval with a Portable Public Key

- **Accepted.** Keep the encrypted private key outside the workspace and verify signed grants under the enrolled public key. Bind approval to a deliverable revision and SHA-256 fingerprint. Store events with their content changes and require local owner authentication and explicit confirmation in the dashboard.

## DEC-012: Roll Back Uncommitted Workspace Transactions

- **Accepted.** One workspace lock protects durable journal preparation, file application, and receipt updates. Recover prepared transactions only when target bytes match recorded before or after images. Leave conflicts and corrupt journals in place for review.

## DEC-013 · Compose Markdown briefs and use explicit task handoffs

- **Accepted.** The agency registry selects a role, skills and steps. Briefs assemble scoped context for the current chat. A handoff is an ordinary task with an expected deliverable and optional upstream dependencies. Owner review keeps its existing approval boundary. This model works with filesystem-enabled assistants across providers.

## DEC-014 · Rank scoped memories locally and preserve confirmation evidence

- **Accepted.** Filter memories by brand, project and account before ranking them by related records and lexical relevance. Store short confirmation evidence when the user asks to save a preference or feedback. Keep corrections atomic by using the existing transaction service.

## DEC-015 · Keep evidence, approval, scheduling and publication distinct

- **Accepted.** Keep research claims linked to their sources and drafts linked to selected ideas. Confirm plans through the existing signed approval gate and derive the calendar status from the current grant. Record the owner's external publication report and sourced counts as separate observations.

## DEC-016 · Serve the dashboard and owner API from one loopback HTTPS origin

- **Accepted.** Serve the compiled UI and JSON API together. Unlock the enrolled owner key into an expiring in-memory session. Require a one-use confirmation bound to the exact review snapshot before signing. The CLI and dashboard share approval writes, validation, and recovery. Hosting and persistence require only the local workspace. TLS trust is set up by the owner.

## DEC-017 · Prepare a clean Windows-tested source package

- **Accepted.** Package source, schemas, workflows, optional demo records, and the frontend lockfile. Start with an empty live workspace. Verify the ZIP before setup and test upgrades on a separate copy with the original retained for rollback. Document the platforms tested and leave release version 0.2.0 unchanged during preparation.

## DEC-018 · Rename the product while preserving workspace compatibility

- **Accepted.** Use ClipCrop for the product name and dashboard. Retain the `creatoros` command and module names, schema version, approval verification data, cookie identifiers, owner key location, and local listener. Existing certificates remain usable. New certificates use the ClipCrop display name.

## DEC-019 · Separate public source from private workspace state

- **Accepted.** License project source under MIT. Export selected source, demo fixtures, and the static site. Generate the live configuration from a public template for a fresh checkout, and keep local state outside Git. Use the private workspace ZIP for backup and migration. Use the static site as the public entry point while the dashboard continues to bind to loopback.

## DEC-020 · Reuse local workflow state for planning and review

- **Accepted.** Derive Kanban groups and calendar cells from the existing lifecycle and calendar records. Compare stored copy and file paths. Preview only attachments in the selected owner scope, and validate challenge previews against the captured asset hashes. Import one CSV into the existing sourced analytics snapshot, and reuse an exact duplicate on retry.

## DEC-021 · Archive destination accounts and retain their history

- **Accepted.** Use the existing account archive state so linked records keep their destination IDs. Require an owner session and the current account revision in the dashboard. Hide archived accounts from selectors and prevent new drafts and schedules for them. Keep their confirmed calendar records and show them as needing review.
