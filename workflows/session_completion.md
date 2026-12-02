# Workflow: Session Completion

**Trigger**: Run before concluding any AI assistant session in CreatorOS where work, decisions, drafts, or feedback occurred.

## Steps

1. **Validate All Structured Data**:
   ```bash
   .venv\Scripts\python.exe -m creatoros validate
   ```
2. **Persist Memories & Decisions**:
   - Use `memory add` for scoped observations with provenance. Use `memory remember` for preferences or feedback the user explicitly confirmed. [Memory capture guide](../docs/MEMORY.md)
3. **Run Session Completion**:
   ```bash
   .venv\Scripts\python.exe -m creatoros session end --summary "<what was done>" --next "<comma-separated next actions>" --feedback "<optional feedback>"
   ```
   This validates the workspace, closes the open session record in `data/sessions/`, updates the scoped checkpoint and its `data/handover.json` mirror, regenerates `docs/TASKS.md`, and creates a verified data backup when auto-backup is enabled. A follow-up failure reports the saved session ID. Repeating the same completion before opening a new session reuses the saved record and reapplies the follow-up steps.
