# ClipCrop — Data Schema Reference (v2.0.0)

Each entity record lives in its registered directory under `data/`. The filename must match its ID. Entity and handover data are validated using JSON Schema Draft 2020-12.

## Entity Types (18)

| Entity | Directory | Schema File | ID Prefix | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **Brand** | `data/brands/` | `brand.schema.json` | `brand` | Identity, voice, pillars, audience, avoid phrases |
| **Account** | `data/accounts/` | `account.schema.json` | `acc` | Platform handle linked to `brand_id` |
| **Project** | `data/projects/` | `project.schema.json` | `proj` | Campaign or series scoped to `brand_id` |
| **Idea** | `data/ideas/` | `idea.schema.json` | `idea` | Captured content angles before scripting |
| **Series** | `data/series/` | `series.schema.json` | `ser` | Recurring content series & cadence |
| **Content** | `data/content/` | `content.schema.json` | `cnt` | 11-stage deliverable lifecycle & revision-bound approval |
| **ContentRevision** | `data/revisions/` | `content_revision.schema.json` | `rev` | Preserved snapshots of previous content versions |
| **ApprovalEvent** | `data/approval_events/` | `approval_event.schema.json` | `apv` | Signed grants and their revocations |
| **CalendarEvent** | `data/calendar/` | `calendar_event.schema.json` | `cal` | Scheduled calendar slots linked to content |
| **ResearchFinding** | `data/research/` | `research.schema.json` | `res` | Brand-scoped research notes and sources |
| **Competitor** | `data/competitors/` | `competitor.schema.json` | `comp` | Competitor profiles, strengths, and gaps |
| **AnalyticsSnapshot** | `data/analytics/` | `analytics.schema.json` | `ana` | Captured platform engagement metrics |
| **PublicationReport** | `data/publication_reports/` | `publication_report.schema.json` | `pub` | External post reported by the owner |
| **Task** | `data/tasks/` | `task.schema.json` | `task` | Work items, dependencies, deliverables, activity history |
| **Memory** | `data/memories/` | `memory.schema.json` | `mem` | Global/brand/project memories with provenance & confidence |
| **Decision** | `data/decisions/` | `decision.schema.json` | `dec` | Architectural or editorial decisions |
| **AgentActivity** | `data/agent_activity/` | `agent_activity.schema.json` | `act` | Structured agent action records |
| **Session** | `data/sessions/` | `session.schema.json` | `sess` | Session history & handover summaries |

## Common Metadata Fields
New engine records include an ID, schema version `2.0.0`, revision, archival and deletion flags, and creation time. Mutable entities also carry an update time. Time fields declared as date-times use ISO-8601 timestamps with an explicit offset. The engine writes UTC. Existing records can carry older optional or additional fields.

Project-scoped records must reference a project belonging to the same brand. Content and accounts must agree on their platform. Global memories carry no scope IDs, brand memories carry only a brand ID, and project memories carry the brand and project IDs. Account memories carry brand and account IDs with an optional project from the same brand.

The latest `data/handover.json` and the scoped checkpoints in `data/handovers/` use `schemas/handover.schema.json`.

An open session has `ended_at: null`. There can be one open session per brand and project scope. Session startup exposes it as `current_session` alongside the last closed session. Closing a session sets `ended_at` and preserves the original `started_at`. A legacy end command run without a current session records both timestamps at completion.

Content uses `revision` for storage conflicts and `content_revision` for deliverable identity. An active approval must match the current deliverable revision and SHA-256 fingerprint and correspond to an unrevoked owner-signed grant. Existing drafts without `content_revision` start at 1. A legacy approval can be retained as historical metadata while the item returns to review.

Tasks created by `agency queue` carry a workflow ID and can carry an account ID. Each task owns its scoped handoff, expected deliverables and dependency IDs. When a dependency carries brand, project or account scope, those identifiers must agree with the dependent task. Existing general and development tasks can omit the agency fields.

Memory records keep `provenance` and can include `confirmation` with `evidence`, `confirmed_at` and an optional `source_ref`. A confirmed correction can link to another memory in the same scope and kind through `replaces_id`. These fields are optional for existing records.

Research can pair a source and claim in `evidence` and record the review outcome. Ideas can reference reviewed research IDs and one promoted draft. The draft references its idea. Calendar entries associate an approval grant after confirmation. Publication reports link to the original content, and sourced analytics snapshots link to a publication report. Existing research, calendar and analytics records can omit newly introduced provenance fields.
