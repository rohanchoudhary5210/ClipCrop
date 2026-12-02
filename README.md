# ClipCrop

**ClipCrop** is a local-first, portable AI-powered content workspace and personal content agency. It lives inside a single local folder and can be operated by any filesystem-enabled AI assistant using the `creatoros` CLI, schema-validated JSON records, and Markdown workflows. Existing commands, signed approvals, and workspace backups carry over from CreatorOS.

## Installation (Windows)

For the dashboard setup wizard and instructions for moving your workspace to another PC, see the [Windows setup guide](SETUP.md).

Run the Windows setup script to create a project-local `.venv` and install ClipCrop, including `jsonschema`, `filelock`, `cryptography`, and the test dependency:

```powershell
.\scripts\setup.ps1
```

Or using `cmd.exe`:

```bat
scripts\setup.bat
```

On Linux or macOS, create a fresh environment with Python 3.11 or newer:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m creatoros workspace init
.venv/bin/python -m creatoros doctor
```

After installation, normal operations work offline. A first installation needs access to the Python packages, which can also be supplied from a local package cache.

The Windows scripts initialize a fresh checkout from `config.example.json`. Your local configuration, workspace records, and backups stay outside Git tracking.

## Unified CLI Reference

Activate or invoke via `.venv\Scripts\python.exe -m creatoros <command>` (supports `--json` and `--root <path>` on all commands):

| Group | Commands |
| :--- | :--- |
| **System** | `status`, `doctor`, `validate`, `migrate` |
| **Context** | `context show`, `context switch --brand <id> [--project <id>]` |
| **Profiles** | `profile list`, `profile create`, `profile update` |
| **Accounts** | `account list`, `account create`, `account archive <account-id> --brand <brand-id>` |
| **Projects** | `project list`, `project create` |
| **Research and ideas** | `research list`, `research record`, `research review`, `idea list`, `idea create`, `idea select`, `idea draft` |
| **Content** | `content list`, `content create`, `content update`, `content search`, `content transition` |
| **Owner** | `approval enroll-owner --key <path>`, `content approve <id> --by <label> --key <path>`, `content revoke <id> --by <label> --key <path>` |
| **Agency** | `agency list`, `agency brief <workflow>`, `agency queue <workflow> --title <title> --deliverable <path-or-id>` |
| **Calendar** | `calendar list`, `calendar plan <content-id>`, `calendar confirm <calendar-id>`, `calendar cancel <calendar-id>` |
| **External observations** | `publication list`, `publication record <content-id>`, `analytics list`, `analytics record <report-id>` |
| **Tasks** | `task list`, `task create`, `task update`, `task complete` |
| **Memories** | `memory list`, `memory add`, `memory remember`, `memory search`, `memory context`, `memory archive` |
| **Sessions** | `session start`, `session handover`, `session end` |
| **Backups** | `backup create [--scope data\|workspace]`, `backup list`, `backup verify <archive>`, `backup restore <archive> --target <folder> [--preview] [--overwrite]` |
| **Recovery** | `transaction list`, `transaction inspect <id>`, `transaction recover [<id>]` |
| **Workspace** | `workspace init [--force]`, `demo load`, `docs sync` |

An explicit `--root` selects exactly that workspace. Content list and search use the active brand and project by default. Use `--brand`, `--project`, or `--account` to select an explicit scope. Content updates by ID use the active context when one is set. Scheduling requires a current owner-signed grant. Enroll the owner's encrypted private key outside the workspace and use the owner operations. External publishing is disabled. See [owner authorization](docs/AUTHORIZATION.md).

Load demo data in a separate workspace when trying the CLI. Repeating `demo load` with matching records is safe. It rejects collisions with edited or real records. Use `context switch --brand <id> [--project <id>]` to set the active context. Switching brands clears the old project.

Use `session start` to open or resume a session for the active brand and project. `session end` closes that same session. `session handover` can save completed work, decisions, changed records, blockers, and next actions between sessions.

Create a task with `--review-required` to require a move to `review` before completion. Use `--completion-criteria` to record what the reviewer should check. Task update and completion also accept `--expected-revision` for clients that need to reject stale changes.

## Work in natural-language chat

Ask a filesystem-enabled assistant to use ClipCrop and name what you want to do. Commands such as `agency brief onboarding` or `agency brief drafting --json` load the Markdown role and steps for the relevant scope. The assistant drafts in the current conversation and uses the CLI for saved records. A dedicated model API is unnecessary. [Content agency guide](docs/AGENCY.md)

## Use the local dashboard

The optional dashboard manages brands, drafts, approvals, calendar slots, tasks, memory and sourced performance records. It uses the same JSON workspace as chat and the CLI. Setup includes a frontend build, owner key enrollment and trusted loopback HTTPS. [Dashboard setup](dashboard/README.md)

## Back up and move a workspace

Copy the project folder while ClipCrop is idle, or use `creatoros backup create --scope workspace`. A workspace ZIP includes source, schemas, docs, data, and assets. A data ZIP includes `config.json` and `data/`. Use a workspace ZIP for a fresh destination and recreate `.venv` there.

```powershell
creatoros backup verify <archive>
creatoros backup restore <archive> --target <new-folder> --preview
creatoros backup restore <archive> --target <new-folder>
```

Restore preserves the archived bytes. Use a fresh destination for an exact copy. An explicit `--overwrite` applies archived files to an existing workspace and preserves extra files at the destination. Keep a separate copy before an in-place restore.

If startup reports an interrupted transaction, inspect it with `transaction list` and `transaction inspect <id>`. `transaction recover` rolls back prepared transactions whose targets still match recorded file images. See [transaction recovery](docs/TRANSACTIONS.md).

## Testing

```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Install `.[api,dev]` to include the dashboard tests. The dashboard suite uses temporary workspaces and a scoped loopback HTTPS server.

## Documentation

- [Product Requirements (PRD)](docs/PRD.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Data Schema Reference](docs/DATA_SCHEMA.md)
- [Roadmap](docs/ROADMAP.md)
- [Release setup, upgrade and verified platforms](docs/RELEASE.md)
- [Tasks](docs/TASKS.md)
- [Decisions (ADRs)](docs/DECISIONS.md)
- [Changelog](docs/CHANGELOG.md)
- [Independent Phase 1 and Phase 2 audit](docs/ENGINEERING_AUDIT.md)
- [Owner authorization](docs/AUTHORIZATION.md)
- [Transaction recovery](docs/TRANSACTIONS.md)
- [Content agency guide](docs/AGENCY.md)
- [Research, planning and performance commands](docs/PRODUCTION.md)
- [Personalized memory](docs/MEMORY.md)
- [Engineering concepts and interview questions](docs/learning/ENGINEERING_CONCEPTS.md)

## Open source

ClipCrop is available under the [MIT License](LICENSE). See [contribution instructions](CONTRIBUTING.md), [security reporting](SECURITY.md), and the [public release and landing-page guide](docs/PUBLISHING.md).
