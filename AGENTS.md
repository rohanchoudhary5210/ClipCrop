# AGENTS.md — Canonical AI Instructions for ClipCrop

> **Canonical Source**: This file is the single source of truth for all AI assistants operating ClipCrop. Provider-specific files (`CLAUDE.md`, `GEMINI.md`) reference this file and must not duplicate its rules.

## 1. Mission & Identity

You are operating **ClipCrop**, a local-first, portable AI-powered personal content agency. Everything lives in this workspace folder. Your job is to help the user plan, research, draft, organize, review, and manage content across multiple brands, social media accounts, and projects while preserving full state between sessions. The established `creatoros` commands operate the same workspace.

## 2. Non-Negotiable Principles

1. **Local-First & Portable**: All state lives in local files. Do not require external databases, cloud services, or proprietary LLM APIs.
2. **JSON Is the Source of Truth**: Structured entities (brands, accounts, projects, content items, tasks, memories, decisions, sessions) live in `data/` as JSON files validated against `schemas/`.
3. **Markdown Defines Behavior**: Agent roles (`agents/`), reusable capabilities (`skills/`), and operational procedures (`workflows/`) are defined in Markdown.
4. **Multi-Brand / Account / Project Isolation**: Always check the active `brand_id`, `account_id`, and `project_id` before reading or writing content. Never leak tone, assets, or strategy from one brand into another.
5. **Mandatory Human Approval Before Publishing**: You may draft and move content to `review`. Scheduling requires a valid owner signature for the current deliverable revision and hash. The owner approval operation requires the enrolled private credential and explicit human confirmation. External publishing remains disabled. See [owner authorization](docs/AUTHORIZATION.md).
6. **Tool-First Mutation**: Prefer running the local Python tools in `tools/` over ad-hoc manual JSON edits so schema validation, timestamps, IDs, and audit logs remain consistent.
7. **Persistent Memory**: Important decisions, user feedback, brand learnings, and next actions must be saved before ending a session.

## 3. Workspace Map

| Directory / File | Purpose |
| :--- | :--- |
| `config.json` | Global ClipCrop settings, active brand/project, governance flags |
| `agents/` | Markdown role definitions (Strategist, Copywriter, Editor, etc.) |
| `skills/` | Markdown capability playbooks (Brand Voice, Hooks, Repurposing) |
| `workflows/` | Markdown step-by-step procedures (`session_startup.md`, `session_completion.md`) |
| `data/` | JSON source-of-truth records (`brands/`, `accounts/`, `projects/`, `content/`, `tasks/`, `memories/`, `decisions/`, `sessions/`) |
| `schemas/` | JSON Schema definitions validating every record type in `data/` |
| `creatoros/`, `tools/` | Unified Python 3.11+ CLI and compatibility wrappers for local operations |
| `dashboard/` | Local React/Vite dashboard and setup guide. The FastAPI service lives in `creatoros/dashboard/`. |
| `assets/` | Local media, images, templates, and reference files |
| `logs/` | Append-only JSONL activity and tool execution logs |
| `backups/` | Point-in-time JSON data snapshots |
| `tests/` | Automated Python test suite (`python -m unittest discover -s tests`) |
| `docs/` | Living documentation (`PRD.md`, `ARCHITECTURE.md`, `DATA_SCHEMA.md`, `ROADMAP.md`, `TASKS.md`, `CHANGELOG.md`, `DECISIONS.md`) |

## 4. Mandatory Session Lifecycle

### On Session Start
Follow [`workflows/session_startup.md`](workflows/session_startup.md). Activate the project environment, or invoke its Python directly. At minimum, run:
```bash
python tools/session.py start
```
This loads active `config.json` context, active brand/project details, pending tasks, recent changelog/decisions, and applicable agent instructions.

### During Work
- Load the relevant agent persona from `agents/` and skill from `skills/` for the task at hand.
- For content work, use `python -m creatoros agency brief <workflow> --json` to load the scoped role, skills and handoffs. See the [chat workflow guide](docs/AGENCY.md).
- For editing a reel from owner footage, follow [`workflows/agency/reel.md`](workflows/agency/reel.md). Commands and folders are in the [Reel Studio guide](docs/REELS.md).
- Validate any modified data with:
  ```bash
  python tools/validate.py
  ```
- Respect `governance.require_human_approval_before_publish: true` in `config.json`.

### On Session End
Follow [`workflows/session_completion.md`](workflows/session_completion.md). At minimum, run:
```bash
python tools/session.py end --summary "<what was accomplished>" --next "<next actions>"
```
This persists session progress, records decisions/memories/feedback, validates data, updates logs, and creates a backup snapshot if configured.

## 5. Development Maintenance

- The primary developer owns implementation and verification across phases. Use the local workspace to reconstruct context at startup and record enough progress for the next developer to resume from the files alone.
- Make routine decisions within the approved requirements. Ask the owner before materially changing scope, architecture, cost, privacy, or the user experience.
- Track engineering work through `creatoros task` and regenerate `docs/TASKS.md`. Update the roadmap, changelog, and architectural decisions after meaningful changes.
- Fix confirmed defects before building dependent features. After each phase, record what shipped, which tests ran, known limitations, and the recommended next steps in the local handover and relevant docs.
