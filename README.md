# ClipCrop

**ClipCrop is your own content agency that runs on your laptop.** It plans, writes and edits short-form content for your brand, keeps every record in a local folder, and never posts anything without your signed approval.

![ClipCrop dashboard](site/assets/clipcrop-dashboard.png)

## What it does

- **Brands and accounts:** keep each brand's voice, approved hooks, posting cadence and platform rules in one place.
- **Ideas → research → drafts:** capture ideas, back claims with sources, and draft scripts and captions in your brand voice.
- **Reel Studio:** turn your own camera clips into an edited 1080×1920 reel. It transcribes your speech locally, writes captions in Roman letters (Hinglish, like "kya haal hai"), cuts silences, punches in, ducks music, and can copy the style of a reference reel, including split-screen layouts.
- **Choose who plans the edit:** Claude (headless, no tools), a local model through Ollama (offline), or Antigravity on this folder.
- **Review and approval:** every draft and reel waits in review. Your approval is signed with your owner key and covers the exact file bytes, so any later edit needs approval again.
- **Calendar, tasks, memory, performance:** plan slots, track work, remember feedback, and record results you report.
- **Works with any AI assistant:** Claude Code, Antigravity or any agent that can read files uses the same `creatoros` CLI and Markdown workflows.

Everything stays in this folder as schema-checked JSON. There are no accounts, no cloud and no automatic posting.

## Quick start (Windows)

You need Python 3.11+, Node.js (for the dashboard) and, for reels, [FFmpeg](https://ffmpeg.org) on PATH.

1. **Install:**

   ```powershell
   .\scripts\setup.ps1
   .\.venv\Scripts\python.exe -m pip install -e ".[api,video]"
   ```

2. **Set up your owner key and start the dashboard.** The wizard asks you to type `EO`, choose a passphrase for your owner key (kept outside the workspace), and trust the local HTTPS certificate:

   ```powershell
   .\scripts\setup-owner.ps1
   ```

3. **Open the dashboard** at https://127.0.0.1:8420 and unlock it with your passphrase. The next time, start it with:

   ```powershell
   .\.venv\Scripts\python.exe -m creatoros.dashboard serve --owner-key "$env:USERPROFILE\creatoros-owner.pem"
   ```

See the [Windows setup guide](SETUP.md) for details and for moving a workspace to another PC.

## How to use it

### In the dashboard

1. **Create your brand** on the Overview page, then add an account (for example Instagram, short video).
2. **Write a draft:** add a short video script with a hook and body, or start from an idea and its research.
3. **Make a reel:** open **Reel studio**.
   - Put your clips in the brand's **Raw** folder (the page has a button that opens it).
   - Create a **reel type**: blank, or copied from a reference reel in the **Style** folder.
   - Choose the script, reel type, clips in order, optional music, and a brain, then press **Create reel**.
   - Watch the steps (Transcribing → Planning the edit → Rendering → Done). Press **Revise** with a note like "shorter hook, bigger captions" to re-edit the same footage.
4. **Review and approve** in Review. The reel plays there. Approve it with your passphrase.
5. **Schedule and record:** put approved items on the calendar, post them yourself, then record the publication and its performance.

### From chat with an AI assistant

Open this folder in Claude Code, Antigravity or another filesystem agent and ask in plain language, for example "draft three hooks for my brand" or "make a reel from take1.mp4". The agent loads the matching workflow with `creatoros agency brief <workflow>` and saves records through the CLI. No separate model API is needed. See the [content agency guide](docs/AGENCY.md) and [Reel Studio](docs/REELS.md).

### On Linux or macOS

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m creatoros workspace init
.venv/bin/python -m creatoros doctor
```

After installation, normal operations work offline. The first reel transcription downloads the speech model (about 1.6 GB). Your `config.json`, `data/`, `assets/` and backups are never tracked by Git.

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

- [Reel Studio](docs/REELS.md)
- [Dashboard setup](dashboard/README.md)
- [Product Requirements (PRD)](docs/PRD.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Data Schema Reference](docs/DATA_SCHEMA.md)
- [Roadmap](docs/ROADMAP.md)
- [Release setup, upgrade and verified platforms](docs/RELEASE.md)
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
