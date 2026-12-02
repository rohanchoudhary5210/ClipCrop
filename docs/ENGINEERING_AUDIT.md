# CreatorOS Phase 1 and Phase 2 engineering audit

**Date** · 30 November 2026  
**Scope** · Existing foundation, local storage engine, unified and legacy CLIs, governance, sessions, and portability.

## Phase 1 foundation

The workspace runs from local files and the canonical instructions delegate cleanly from the provider adapters. The dashboard remains a placeholder. The workspace had no active brand or project, entity records, previous sessions, or handover at the start of the audit. Three existing data ZIPs contained the earlier demo state. The audit read the local changelog, decisions, and activity log and verified all three archives. No prior assistant conversation was needed.

Both Windows setup scripts completed a fresh installation from restored workspace ZIPs in paths containing spaces. The installed `creatoros.exe` validated the restored workspace when launched from another directory. PowerShell and Batch now surface installer failures. The fresh Batch run also caught and verified the fix for a command-block parsing error in the original script.

## Phase 2 core engine

| Area | Finding and stabilization | Verification |
| --- | --- | --- |
| CLI and workspace selection | Nested parsers overwrote global arguments. A baseline test silently targeted the live workspace and loaded seven demo records. The fix preserves explicit root and JSON flags at every parser level and rejects a missing explicit root. Demo imports preflight collisions. | Parser-position tests and installed console commands from outside the workspace. The seven live demo copies matched the bundled files byte for byte, were moved aside, and the original blank context was restored. Test fixtures now exclude live entity data. |
| Schemas and references | Validation missed malformed record shapes, invalid timestamps, filename/ID mismatches, and several ownership mismatches. Mutations now validate the candidate and its references under the lock. | Draft 2020-12 definitions checked in doctor, live and demo validation, invalid schema and record fixtures, and rejected brand/project/account/platform mismatches. |
| Atomic storage, locking, and conflicts | Per-record locks could leave cross-record checks and commits interleaved. A common lock now covers cooperating workspace operations. The lock implementation also works with the declared filelock floor. | Replacement fault injection preserved original bytes. Parallel threads serialized updates. Two separate processes using the same expected revision produced one successful write and one conflict. |
| Content and approval | A direct status change could enter `approved`. A prompt could approve an edit made after the prompt opened. Rejected edits could create history entries. The content workflow now checks the reviewed revision at commit, updates approval consistently, and preserves history for accepted edits. | Direct approval transition blocked, simulated approval race rejected, non-interactive approval refused, edit and scheduling paths exercised, and snapshot write failure rolled back. |
| Tasks | Dependency checks and completion could use a stale record, and a combined edit and completion could drop the new deliverables. Validation now checks the candidate before it commits. Completion checks dependency status and requires real deliverables. | Cycles, missing deliverables, a failed combined update, and a successful combined CLI update all exercised. |
| Memory and sessions | A brand-level context could receive other projects' memories. Brand switches could leave the previous project active, and handovers could bleed across contexts. Startup now scopes tasks, content, memories, decisions, and session history. Separate checkpoints survive switching away and back. | Two brands, two projects, a cross-assistant handover, and session completion exercised using local files. |
| Migration | A malformed later record could leave earlier files partially migrated, and unexpected schema versions could be rewritten. Migration now validates all candidates first, rejects unsupported versions, and backs up the prior bytes before writing. | A mixed valid/unsupported fixture left the original files intact. A subsequent valid migration succeeded, verified its backup, and repeated as a no-op. Legacy content needs actual approval evidence to keep a gated status. |
| Backups and restore | Snapshot names could collide within a second. Verification could accept unlisted files, and restore rewrote JSON formatting. Archives now verify all members, and restore uses the verified archive and preserves bytes. | Same-second ZIPs received unique names. Existing archives verified, corrupt archives were rejected, preview left its target untouched, restored files matched the ZIP bytes, and a simulated write failure rolled back committed files. |
| Documentation | The PRD, agent instructions, and workflows still used Phase 1 statuses or overstated current guarantees. | Updated the setup, schema, workflow, architecture, and roadmap references to describe the implemented behavior and remaining work. |

## Verification

- Windows test coverage spans Python 3.11 and 3.14, with 31 passing pytest cases on each. The Python 3.11 run exercised the declared dependency floors for `jsonschema`, `filelock`, and pytest. A deep folder exposed a temporary filename length limit, fixed by shortening the temporary and checkpoint names.
- The separate `unittest` suite covers the five compatibility scenarios for the original Phase 1 tools.
- Portability was exercised through a temporary folder copy and ZIP round trip. The restored workspace ran from its own folder and through a fresh project-local environment. All three existing data ZIPs restored byte for byte. The oldest was a Phase 1 snapshot, and all seven records passed validation after migration.

## Phase 3 readiness

The Windows core is ready for dashboard integration against the existing storage and domain APIs. The dashboard should establish its own human-authorization boundary before exposing an approval endpoint. The local CLI confirmation and the trusted Python callback serve different callers.

Linux and macOS execution remain unverified. Record replacement is atomic on the tested filesystem, and cooperating processes share a lock. Abrupt termination across multiple file replacements still requires backup-based recovery. The audit did not simulate power loss, network filesystems, or a production-sized dataset. At the time of the initial audit, task completion enforced dependencies and deliverable existence, and the session completion command set the recorded start time.

## Phase 2 follow-up

The session lifecycle and task review limits recorded in the audit were addressed in a follow-up. Startup now persists a scoped open session, and completion closes that same record with its original start time. A failed backup leaves the completed session available, and an identical retry finishes the follow-up work without duplicating history. Task completion enforces the review stage when requested and accepts a revision check. The CLI exposes the review criteria and handover fields.

Windows Python 3.11.18 and 3.14.10 each passed **36 tests**. The 3.11 run used the declared minimum dependency versions. The five legacy unittest cases also passed. Verification covered restoring and resuming an open session, retrying completion after an injected backup failure, reviewing a task with stale and current revisions, and round-tripping Unicode through ASCII-configured JSON output.

The Linux or macOS smoke run remains blocked on access to a suitable host. The task board records that dependency and the separate Phase 3 work to define the dashboard approval boundary.

## Authorization and crash-recovery follow-up

The owner authorization implementation verifies signed grants against the enrolled public key, deliverable revision, SHA-256 hash and revocation history. The owner CLI requires the encrypted private credential and terminal confirmation. Approval and revocation events are committed with their corresponding content changes. The [owner authorization contract](AUTHORIZATION.md) defines the future dashboard's authenticated sessions, server-side role checks, exact origin handling, CSRF protection and single-use confirmation.

The [transaction journal](TRANSACTIONS.md) durably prepares grouped file writes and rolls back interrupted transactions when each file matches its expected original or intended image. Conflicting or unreadable journals block normal workspace operations. The CLI supports listing, inspecting, and recovering transactions.

Windows Python 3.11.18 and 3.14.10 each passed **49 pytest cases**. Python 3.11 used the declared minimum dependencies. The five separate legacy unittest cases passed. Tests terminated subprocesses before preparation, after preparation, after the first file update, before and after commit, and during rollback. They also exercised revision conflicts, corrupt journals, concurrent transactions, and an interruption between an approval event and its content update. Approval tests rejected mismatched confirmation, non-interactive approval, a wrong passphrase, stale and fabricated grants, and asset bytes modified outside the engine. A clean Windows install from a restored workspace ZIP validated successfully, and all seven records from the Phase 1 archive migrated and validated.

The verified boundary assumes the owner controls the private key, terminal and running code. A fully privileged local process can tamper with those assumptions. Browser controls are specified for Phase 3. Recovery tests cover Windows process termination on the tested filesystem. POSIX execution, sudden power loss, network shares and unrestricted external editors are outside that evidence.

## Owner acceptance and revised roadmap

The owner accepted the Phase 1 and Phase 2 implementation and Windows evidence on 30 November 2026. References above to a Phase 3 dashboard reflect the roadmap at the time of the audit. The revised roadmap starts with the chat-first content agency in Phase 3 and places the dashboard in Phase 6. External publishing remains disabled.

## Phase 6 authorization follow-up

In isolated Windows workspaces, the dashboard tests rejected unauthorized or expired owner access, invalid CSRF, unexpected peers, hosts and origins, and agent requests outside their scope. They verified one-use review challenges, conflicts on changed content or assets, approval revocation and HTTPS certificate verification against the generated public CA. The [dashboard authorization model](AUTHORIZATION.md) documents the local trust limits. Linux, macOS and sudden power-loss durability remain unverified.
