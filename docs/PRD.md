# ClipCrop — Product Requirements Document (PRD)

## 1. Vision & Problem Statement
Solo creators, founders, and small teams managing multiple social media brands often scatter ideas across notes apps, AI chat histories, spreadsheets, and SaaS schedulers. Context is lost between AI sessions, brand voices bleed together, and proprietary tools lock data in the cloud.

**ClipCrop** solves this by turning a single portable local folder into a complete AI-operated content agency. Any filesystem-enabled AI assistant (Google Antigravity, Claude Code, Codex, etc.) can step in, load the active brand/project context, execute workflows, persist memories and decisions, and prepare content—without vendor lock-in.

## 2. Target Users
- **Solo Creators & Indie Founders** managing 1–5 personal or product brands.
- **Technical Marketers & Content Engineers** who prefer local-first, inspectable JSON/Markdown files over opaque SaaS tools.

## 3. Core Functional Requirements
1. **Provider-Agnostic AI Operation**: Canonical `AGENTS.md` and the local `creatoros` CLI usable by any filesystem-enabled AI assistant or human.
2. **Multi-Brand, Multi-Account, Multi-Project Isolation**:
   - A **Brand** defines voice, pillars, audience, and taboo phrases.
   - An **Account** binds a Brand to a specific platform handle (X, LinkedIn, Instagram, YouTube Shorts, TikTok, Newsletter) with platform-specific limits.
   - A **Project** groups campaigns, series, or launches under a Brand.
3. **Content Lifecycle & Approval Gate**:
   - The local workflow covers `idea`, `research`, `scripting`, `review`, `approved`, `recording`, `editing`, `ready`, and `scheduled`, with branches for revisions, rejection, cancellation, and archival. `published` and `analyzed` represent later stages.
   - **Mandatory Human Approval**: Scheduling requires owner-signed approval matching the deliverable revision and hash. External publishing remains disabled. See [owner authorization](AUTHORIZATION.md).
4. **Persistent Memory & Decisions**:
   - Feedback, brand learnings, and architectural/editorial decisions persist as JSON in `data/memories/` and `data/decisions/` and surface automatically at session startup.
5. **Session Lifecycle**:
   - Startup loads active context, pending tasks, recent changes, and relevant agent instructions.
   - Completion validates data, logs activity, saves session summary/next actions, and creates a backup snapshot.
6. **Chat-first agency and content workflows**:
   - Reusable Markdown roles and skills guide a filesystem-enabled assistant from brand onboarding to manual publication reports and sourced performance review. Shared task records carry handoffs across sessions.
7. **Local dashboard** (Phase 6)
   - FastAPI and React/TypeScript/Vite use the same workspace services as the CLI. The browser runs on loopback HTTPS and requires authenticated owner confirmation for approval.

## 4. Non-Functional Requirements
- **Zero mandatory cloud/DB/LLM API**: Works offline on a local filesystem.
- **Python 3.11+**: The core uses `jsonschema` for validation, `filelock` for locking, and `cryptography` for owner signatures. Tests and dashboard dependencies are optional extras. See the roadmap for verified platforms.
- **Schema-validated**: Every JSON entity conforms to a JSON Schema in `schemas/`.
- **Human-readable & Git-compatible**: Pretty-printed JSON (`indent=2`) and Markdown docs.
