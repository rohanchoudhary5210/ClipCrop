# From research to performance in ClipCrop

Use these commands from a filesystem-enabled assistant or from the CLI. The assistant can work from your source material, draft in chat and save the resulting artifact locally. For example, ask “Use ClipCrop to turn this source into a short script for my confirmed account. Show the claims and the caption before saving the draft.”

## Research and idea selection

Record each source alongside the claim it supports. A source can be an HTTP or HTTPS URL or an existing workspace-relative file. The person or assistant reviewing the source records the outcome. ClipCrop checks the reference format and the presence of local files.

```text
creatoros research record --topic "<question>" --summary "<finding>" --evidence "<source>" "<supported claim>"
creatoros research review <research-id> --outcome reviewed --note "<what you checked>"
creatoros idea create --brand <brand-id> --project <project-id> --title "<idea>" --angle "<angle>" --platforms instagram
creatoros idea select <idea-id> --note "<why the user selected it>" --research <research-id>
```

Repeat `--evidence` for multiple claims and `--research` for multiple reviewed findings. For an open question, use `research review --outcome needs_evidence`. The selection note can identify an idea as a hypothesis. When upgrading an older research note, supply claim-level `--evidence` while recording the review.

## Draft and review

Use the `drafting` agency brief for the chosen account. Write the script or post and caption in chat. Save the copy with `idea draft`. Its single resulting draft stays linked to the selected idea and its sources. Supply `--body` or `--body-file`, and optionally `--caption` or `--caption-file`. File inputs are workspace-relative UTF-8.

```text
creatoros idea draft <idea-id> --project <project-id> --account <account-id> --format short_video_script --body-file assets/script.txt --caption-file assets/caption.txt
creatoros content transition <content-id> review
```

Idea-backed drafts use the destination account's recorded character and hashtag limits. For a video script, the check covers caption and CTA. For other formats, it checks hook, body and CTA together and checks caption and CTA separately. Character counts use Unicode code points. The CLI's limits reflect the constraints saved on the account. Owner approval follows the [owner authorization flow](AUTHORIZATION.md).

## Plan the calendar

Create tentative slots for a content item. Confirm a slot after the owner has approved the current deliverable revision. Confirmation sets the local schedule and cancels a previously confirmed slot for the same item. Use `calendar cancel` with a note to withdraw a slot.

```text
creatoros calendar plan <content-id> --at 2027-01-05T12:30:00+05:30
creatoros calendar confirm <calendar-id>
creatoros calendar list --since 2027-01-05T00:00:00+05:30 --until 2027-01-06T00:00:00+05:30
```

The list reports effective status. A previously confirmed slot shows `needs_review` when its grant or schedule no longer matches the linked content. The calendar lists explicit slots created through `calendar plan`. Earlier content-only schedules remain visible on their content records.

## Record manual publication and performance

Wait for the owner to report an external post. Record their short report and the URL or post ID. Include the actual publication time or deliverable revision only when supplied. The report preserves the content's existing status and approval. External publishing remains disabled.

```text
creatoros publication record <content-id> --url <post-url> --owner-report "<owner's report>"
creatoros analytics record <publication-report-id> --source assets/export.csv --window-start 2027-01-05T07:00:00Z --window-end 2027-01-06T07:00:00Z --captured-at 2027-01-06T08:00:00Z --metric impressions=17 --metric likes=0
```

Supply counts from the cited source. Supported metrics are impressions, likes, comments, shares, saves and clicks. A supplied zero stays zero. Omitted metrics stay unknown. The CLI stores the observation with its source and measurement window.

## Scope and handoffs

Commands default to the active brand and project. Explicit selectors replace the defaults. Include `--project` with `--account` for project-specific work. Lists in the active project include brand-wide records for that brand. Add `--json` for predictable machine output. Research, calendar, publication and analytics IDs can be used as deliverables in [agency tasks](AGENCY.md).
