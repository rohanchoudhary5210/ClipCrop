# Personalized memory in CreatorOS

## Save confirmed feedback

Ask the user before persisting an inferred preference. When the user explicitly asks to remember a rule or confirms a proposed memory, save a short summary and just enough evidence to explain the source. Avoid storing full transcripts, credentials, or irrelevant personal details. `memory add` is available for ordinary observations and sourced notes.

```text
creatoros memory remember --scope account --account <account-id> --kind feedback --summary "Keep launch captions to two lines" --evidence "<short user confirmation>" --source-ref "<optional reference>" --related-id <content-id>
creatoros memory context --account <account-id> --project <project-id> --goal "Draft a launch caption" --related-id <content-id> --json
creatoros agency brief drafting --account <account-id> --project <project-id> --goal "Draft a launch caption" --json
```

Confirmation records the user-provided evidence and capture time. It is provenance for a remembered preference. Editorial approval follows the separate [owner authorization flow](AUTHORIZATION.md).

## Choose the narrowest scope

| Scope | Where the memory appears |
| --- | --- |
| Global | Every scope. Use it for broadly applicable information the user wants to share across brands. |
| Brand | The selected brand and its projects and accounts. |
| Project | The matching brand and project. |
| Account | The matching brand and account. If a project is also recorded, both the account and project must match. |

Without explicit scope selectors, the CLI uses the active brand and project. Add both `--account` and `--project` to save or retrieve a project-specific account memory. An account selector by itself leaves project-scoped notes out. General session startup leaves account-specific memories out.

## Inspect or correct context

`memory context` and agency briefs show the selected memories, confirmation evidence when available, original provenance, and terms or record IDs that contributed to the match. A brief uses the supplied goal or the workflow name. Record links rank first, followed by matching summary and tag terms, scope specificity, confirmation, confidence, and recency. Stable IDs settle exact ties. A confirmed preference for the selected scope can supply a default after goal matches. With a goal, unrelated observations are omitted. Matching is lexical and local.

To correct a memory, save a new confirmed summary and evidence with `memory remember --replaces <memory-id>` in the same scope and kind. CreatorOS saves the replacement and archives the old note together. Repeating an identical active capture reuses its ID. Use `memory archive <memory-id>` to remove a note from retrieval while preserving history. Include the matching `--account` for an account-scoped note. Existing memories retain their original provenance and remain usable without migration.
