# Work through the content agency in chat

Open this workspace in a filesystem-enabled chat assistant. Ask for one stage, state the intended outcome, and mention the brand, project and account when they matter. For example, “Use ClipCrop to onboard my woodworking brand. Show me what you plan to save before creating the profile.”

## Follow the handoffs

| Stage | What you give the assistant | What to keep |
| --- | --- | --- |
| Onboarding | Audience, pillars, voice, confirmed account handles and any project goal | User-confirmed brand, accounts and optional project |
| Research | A question and available evidence | Source notes with verified findings and open questions |
| Ideas | Research notes and the campaign goal | Selected ideas with an angle, pillar, and intended destination |
| Drafting | Selected idea, source material and one account | Local script or caption and its content ID |
| Review | Current draft, assets and supporting claims | Review packet and an owner decision tied to the deliverable revision |
| Calendar | Approved deliverable, destination and timezone | Proposed dates or the confirmed local schedule |
| Publication | The owner's report after posting externally | User-provided URL or post ID, account and time when known |
| Performance | Post reference, reporting period and metrics or an export | Sourced observations, gaps and the next hypothesis |

The assistant loads the stage's instructions with `agency brief <workflow> --json`, then drafts or reviews in the conversation. Add `--goal "<current objective>"` to select relevant scoped memories and see why they matched. The assistant can use the record commands when you ask it to save work. [Personalized memory](MEMORY.md) · [Production commands](PRODUCTION.md)

When a handoff needs to survive a new chat, give it a task, a deliverable and an upstream task ID when applicable. The brief shows pending tasks for that stage and the referenced deliverables from their dependencies. Close the task after producing the deliverable and completing any required task review.

```text
creatoros agency list
creatoros agency brief drafting --brand <brand-id> --project <project-id> --account <account-id> --json
creatoros agency queue drafting --account <account-id> --project <project-id> --title "Prepare the script and caption" --deliverable <content-id> --depends-on <ideas-task-id>
```

Use a workspace-relative file path outside `data/` for notes or user-provided evidence. Use the record ID for a brand, account, project, research finding, idea, draft, calendar slot, publication report or performance snapshot. The flags `--deliverable` and `--depends-on` can be repeated.

## Scope and approval

Onboarding starts with an empty scope unless you select an existing brand, project or account. Other stages use the active brand and project when called without scope flags. Explicit scope flags replace those defaults, so include `--project` with `--account` if the handoff is project-specific. When a stage needs an account and the brand has exactly one active account, the brief selects it. With multiple active accounts, select the intended one before queueing the task.

Drafting tasks require editorial review before completion. A completed review task can mean the review packet is ready. The owner's signed approval governs whether content can be scheduled. A manual publication report records what the owner says happened outside ClipCrop. External publishing remains disabled.

The Markdown roles and skills work with any assistant that can read the workspace. Their use requires no dedicated model API. [Owner authorization](AUTHORIZATION.md)
