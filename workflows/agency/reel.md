# Workflow · Reel editing from owner footage

1. Run `creatoros reel job show <job-id> --json` and read the brief file it names. The brief holds the script, the owner's instruction, the reel type's recipe, and every clip's transcript with timings (captions are already in Roman letters).
2. Start from the job's `baseline_plan.json`. Match the transcript to the script: keep the best take of each line, drop fillers, false starts and retakes, open with the hook inside `hook_seconds`, and stay within `target_seconds`. Use B-roll clips (no audio) only where they help. Never use a clip the job does not list.
3. Write the plan as JSON matching `schemas/edit_plan.schema.json` to `agent_plan.json` in the job folder (never edit `edit_plan.json`, the accepted copy; renders re-check it anyway). Set `zoom` above 1.0 on segments that need emphasis. Leave `captions` as `null` unless the owner asked for different caption text.
4. Run `creatoros reel job submit-plan <job-id> --plan <path>`. If it is rejected, fix the named segments and submit again.
5. Run `creatoros reel job render <job-id>`. Report the output path and say the reel is waiting in review. Never approve, schedule or publish it: that is the owner's decision.
