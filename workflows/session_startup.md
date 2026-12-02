# Workflow: Session Startup

**Trigger**: Run at the beginning of every AI assistant session in CreatorOS.

## Steps

1. **Load Canonical Instructions**:
   - Read `AGENTS.md` to confirm governance rules (human-approval-before-publish, brand isolation, local-first storage).
2. **Verify Environment & Run Startup**:
   ```bash
   .venv\Scripts\python.exe -m creatoros doctor
   .venv\Scripts\python.exe -m creatoros session start --json
   ```
   This opens or resumes the session for the active brand and project, and loads:
   - Active `brand_id` and `project_id` from `config.json`
   - Last persistent handover for the active brand and project, with a fallback to a matching legacy `data/handover.json`
   - Pending tasks (`data/tasks/`)
   - Compact, brand-isolated memories (`data/memories/`)
   - Recent decisions and available `agents/` & `skills/`
   If startup reports a pending or corrupt journal, inspect it before resuming. Follow the [transaction recovery procedure](../docs/TRANSACTIONS.md).
3. **Load Applicable Agent & Skill Instructions**:
   - Read the matching Markdown file(s) in `agents/` and `skills/` for the session's objective.
4. **Checkpoint Progress During Work**:
   - During long sessions, persist handover checkpoints immediately after key milestones:
     ```bash
     .venv\Scripts\python.exe -m creatoros session handover --objective "<goal>" --done "<completed work>" --decision "<decision>" --changed "<file or record>" --blocker "<open issue>" --next "<next steps>"
     ```
   Optional note flags can be repeated. Omitting a field preserves its last saved value for that scope.
