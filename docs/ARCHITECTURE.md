# ClipCrop system architecture

## 1. Architectural Overview
ClipCrop uses a layered, file-first architecture. Chat, the unified CLI and the local dashboard share the same Python services and validated workspace files.

```text
+-------------------------------------------------------------------+
|  Chat assistants and terminal users    |   Local dashboard UI    |
+---------------------------------+---------------------------------+
                                  | Reads AGENTS.md, agents/, skills/, workflows/
                                  | Invokes CLI or same-origin dashboard API
                                  v
+-------------------------------------------------------------------+
|  Core Engine (creatoros/ package)                                 |
|  - cli.py        (Unified CLI, JSON & human output, doctor)       |
|  - dashboard/    (Local HTTPS entry point and owner routes)      |
|  - agency.py     (Scoped Markdown briefs and task handoffs)       |
|  - production.py (Structured evidence, drafts, schedule, metrics) |
|  - storage.py    (Atomic writes, FileLock, revisions, concurrency)|
|  - schemas.py    (Draft 2020-12 jsonschema + referential checks)  |
|  - lifecycle.py  (11-stage content flow, revisions, approval gate)|
|  - tasks.py      (Dependencies, cycle detection, deliverable gate)|
|  - memory.py     (Scoped memories, provenance, lexical retrieval) |
|  - sessions.py   (Startup, handover.json, session completion)     |
|  - backups.py    (Data/workspace ZIP, SHA-256 manifest, restore)  |
|  - migrations.py (v1 -> v2 migration with pre-migration backup)   |
|  - docs_sync.py  (Regenerate docs/TASKS.md from data/tasks/)      |
+---------------------------------+---------------------------------+
                                  | Reads / Writes validated JSON
                                  v
+-------------------------------------------------------------------+
|  Source of Truth (data/*.json)  <-- Validated by --> schemas/     |
|  Entity directories, scoped handovers, and public owner trust     |
|  (Demo records isolated in demo/data/)                            |
+-------------------------------------------------------------------+
```

## 2. Reliability & Governance Guarantees
1. **Schema and reference validation.** `doctor` checks dependencies and schema definitions. `validate` checks entity JSON, filenames, timestamps, workspace scope, handovers, and cross-record references.
2. **Atomic writes and shared locking.** Engine readers and writers share a per-workspace cross-process lock in `logs/.locks/`. Record files are written to a sibling temporary file and flushed before atomic replacement. Backups and cross-record validation use the same lock. Keep external editors and manual folder copies idle during engine mutations.
3. **Optimistic concurrency and recovery.** Every entity carries a schema version and storage revision. Stale expected revisions raise a conflict. Grouped writes prepare a checksummed journal with complete file images before applying changes. Startup blocks when recovery is needed. [Transaction protocol and limitations](TRANSACTIONS.md)
4. **Approval bound to reviewed deliverables.** The owner's enrolled Ed25519 key signs the deliverable revision and hash. Managed edits revoke the grant and return content to review. The public anchor and approval events are portable. The dashboard enforces an authenticated owner session and a single-use confirmation. [Authorization model](AUTHORIZATION.md)
5. **Portable ZIP restore.** Verification checks every ZIP member against the manifest before applying files. Restore preserves bytes, checks destination paths, and stages originals when overwriting. A data ZIP is for restoring local state. A workspace ZIP includes the code and schemas needed to set up a fresh copy.
6. **Scoped handover.** Session startup reads workspace-wide context, the active brand, and the active project. Each brand/project combination has a checkpoint under `data/handovers/`, with the most recent checkpoint mirrored in `data/handover.json`.
7. **Session persistence.** The session entity is the source of truth for start and end timestamps. A scope can have one open record. Completion commits the record, checkpoints, and task board together, then creates the optional backup. A matching retry after backup failure reuses the completed record.
8. **Task review.** The task completion gate checks dependencies and deliverables. When the task requires review, it also checks that the task entered the review stage before completion.

## 3. Chat-driven agency workflows

`agency list` exposes the supported workflows. `agency brief` resolves brand, project and account under the workspace lock, then loads the registered Markdown role, skills and workflow along with relevant task handoffs and existing scoped context. Briefs leave persistent records untouched. `agency queue` writes one task through the shared task service; the same dependencies and completion checks apply to agency and regular tasks. No workflow dispatches other agents or invokes a model API. [Content agency guide](AGENCY.md)

## 4. Personalized memory

Memory retains its original scope and provenance. Confirmed preferences and feedback can carry a short evidence excerpt and a source reference. An explicit correction writes the new note and archives its predecessor through the shared transaction service. Retrieval applies brand, project and account constraints before ranking. Agency briefs expose lexical and related-record matches so the assistant can see why each memory applies. [Memory guide](MEMORY.md)

## 5. Production records and approval

Reviewed research links to the selected idea. Draft promotion saves the content and idea link in a shared transaction. Calendar confirmation updates the content schedule and slot together after checking current owner approval. The calendar derives effective status from the linked content, schedule, grant and destination. Archiving an account preserves its references and prevents new drafts and scheduling for that destination. Publication reports preserve the owner's account and reference separately from the content state. Performance snapshots retain the source and measurement window. [Production commands](PRODUCTION.md)

## 6. Local dashboard

FastAPI serves the built React/Vite app and its API on a single explicit loopback HTTPS origin. The browser uses an opaque session cookie and a CSRF header. Authenticated requests resolve the selected scope against workspace records. Every owner write uses the existing domain or storage service and the review confirmation uses the same approval transaction as the CLI.

Browser sessions and approval challenges live in one server process. The frontend build, Node dependency directory and TLS files are excluded from workspace ZIPs. The source and lockfile support rebuilding at the destination. [Dashboard setup](../dashboard/README.md)
