# ClipCrop Studio: design

Date: 2026-12-22. Status: draft for Rohan's approval.

## Intent

Rohan wants making a coded reel to be "type a request, get a reel", like the "Reels Factory studio" in a promo he
saw: several AI agents build the reel together, each shown as a coloured arrow on the scene it is working on, next
to a live preview, a timeline, the code and an agent log. He wants to:

- **watch it being built, but only when he wants to** (otherwise it runs in the background like "Make with AI"), so
  he can trust what the AI is doing without having to sit and watch;
- **edit the reel himself** (Level 2, see below), and tell the AI to change a scene.

## Goals

1. One request ("3 Hinglish reels about MCP") → finished reels in `output\`, made by Claude Code or Antigravity.
2. Optional live view: a Studio window with preview, timeline, code, agent log and one coloured arrow per agent.
3. Level 2 editing by hand: change a text's words, size, colour, position; drag a scene's length on the timeline;
   swap a photo, music or sound from the library; plus an "AI se bolo" box ("scene 3: bigger text, new photo").
4. Reel output stays ClipCrop's: `output\<id>.mp4` with `.txt` caption and `.srt`, listed in the library.

## Non-goals

- A Level 3 editor (dragging on the preview canvas, keyframe curves, layers by hand beyond what HyperFrames Studio
  already offers). If HyperFrames Studio offers it, fine; we build none of it.
- Manim or Remotion as Studio engines. Their output can enter a Studio reel only as a video clip in a scene.
- Anything online: no cloud, no sharing, no posting.
- More than 4 agents.

## Anti-goals (a failure even if it works)

- **Fake arrows.** An arrow must come from a real agent's real action, never an animation for show.
- The AI silently overwriting Rohan's own edits.
- Anything uploaded or posted, or `secrets.yaml` read.
- Studio becoming required: "Make with AI" without the window must keep working.

## Constraints

- Windows 11, no GPU encoder in use (status shows CPU), Node 26, Python 3.14 in `.venv`.
- Tools already installed through Downloads: HyperFrames 0.10.59 (`tools\hyperframes`), librosa, Remotion.
- Agents: Claude Code (`claude -p`, stream-json, `--permission-mode auto`) and Antigravity CLI (`agy -p`,
  `--mode auto`, stream-json), both run by `core/ai_agent.py`. Their plan usage is limited: keep agents few.
- ClipCrop is a Tkinter app: it cannot show a web page inside itself.
- HyperFrames sends usage telemetry unless `HYPERFRAMES_NO_TELEMETRY=1` is set: always set it.
- Never commit unless Rohan asks; never commit `studio\`, `tools\`, `output\`, `inbox\`, `data\`.

## Approaches considered

- **A. HyperFrames Studio inside our own page, plus our agent layer** (picked by Rohan). HyperFrames' own Studio
  (`hyperframes preview`) already has preview, timeline, a Design panel for editing a clicked element, layers,
  assets, code and export; it can be framed in another page (no X-Frame-Options, checked), and AI agents can read
  what Rohan selected (`preview --selection --json`, `--context`). We add the library, agent panel, arrows, request
  and "AI se bolo" box around it. Least new code, smooth preview. Cost: arrows sit on our scene strip, not on top of
  the HyperFrames preview.
- **B. Fully our own studio** with `hyperframes play` as the player. Arrows can sit on the preview, but about twice
  the work, and HyperFrames Studio's editing must be rebuilt.
- **C. A Tkinter page** extending Antigravity's "Coded reel" page. No new tech, but Tkinter can't play video, so the
  preview is still frames and the "watch it being built" feel, the point of this, is lost.

## The design

### How Rohan meets it

On the **Write scripts** page, the "Make reels with AI" card gets one more switch, **Studio reel** (HyperFrames
scenes instead of ClipCrop backgrounds), and next to it **Live dekho**.

- Studio reel off: today's "Make with AI", unchanged.
- Studio reel on, Live dekho off: runs in the background; the card's log shows progress; when done, a
  **Studio mein kholo** button appears.
- Studio reel on, Live dekho on: the Studio window opens at once and fills in live.
- The window can be opened or closed at any time; closing it never stops the agents.

### The Studio window

A small local web server (Python standard library, bound to 127.0.0.1 only, random free port) serves our page,
opened as an app window with Edge (`msedge --app=<url>`; Chrome if Edge is missing). No new Python dependency.

```
┌ Library ───┬──────── HyperFrames Studio (iframe) ────────┬ Agents ─────────────┐
│ Photos     │  preview · timeline · Design panel · layers  │ 🟢 script  scene 2  │
│ Music      │                                              │ 🟣 motion  scene 5  │
│ Sounds     ├─ Scene strip: [01][02 🟢][03][04][05 🟣] ─────┤ 🟠 sound   beat 12  │
│ (drag in)  │                                              │ ⚪ review  waiting  │
├────────────┴──────────────────────────────────────────────┴─────────────────────┤
│ AI se bolo: [scene 3 ka text bada karo        ] [Bhejo]  [⏸ Pause AI] [✔ Finish] │
└──────────────────────────────────────────────────────────────────────────────────┘
```

- **Iframe:** the keyed Studio URL from `hyperframes preview --background --no-open --json --status`.
- **Scene strip:** one box per scene, widths by duration, read from the project's `index.html`
  (`data-start`, `data-duration`, as `core/coded_reel.py` `scenes()` already does). Arrows sit on it.
- **Agents panel:** one card per agent: colour, role, current scene, last few lines from the stream.
- **Library:** the project's `assets\`, ClipCrop's `music\` and clips folder, and a `sounds\` folder. Clicking an
  item copies it into the project's `assets\`, where HyperFrames Studio's Assets tab shows it for dragging in.
- **AI se bolo:** sends Rohan's sentence plus his current Studio selection (`preview --selection --json`) to the
  agent as a new turn (see "Talking to a running agent").
- **Finish:** renders the reel to `output\` (see Output).

The HyperFrames "Share" button and its agent/upgrade pop-ups stay as HyperFrames made them; Studio never presses
them, and Help says not to use Share (it puts the video online).

### The project

One HyperFrames project per reel: `studio\<yyyy-mm-dd>-<slug>\` (new top-level folder, gitignored), portrait
1080x1920, created with `hyperframes init <name> --non-interactive --skip-skills --resolution=portrait`.

**One agent run drives everything** (call: it keeps `--continue` simple and AGENTS.md the single source of steps):

1. The script helper writes the scripts into `inbox\<file>.json`.
2. The agent runs a new command, `cli.py studio-prepare inbox\<file>.json`, which for each script: imports it into
   the library with status **studio** (so `cli.py make` and Task Scheduler skip it), makes the voice
   (`render.line_timings`), creates the project, copies `voice.wav` and `timings.json` in, and makes one empty
   scene per script part timed from `timings.json`. It prints the project folders.
3. The helpers animate the scenes. When the run ends, ClipCrop renders every project it prepared (see Output).

The window opens (Live dekho on) as soon as the first project folder exists; before that it shows the agent log only.

**Several reels per request:** one run makes them one after another. The window has one tab per reel; arrows and
the scene strip follow the tab shown, and every activity line names its project.

Music beats: `hyperframes beats` writes `beats\<audio>.json`; agents cut on beats.

### Agents and arrows

One `claude -p` / `agy -p` run per request. AGENTS.md gets a "Studio" section that tells the main agent to split
the work across up to 4 helpers with fixed roles and colours: **script** 🟢, **motion** 🟣, **sound** 🟠,
**review** ⚪ (Claude: subagents; Antigravity: `invoke_subagent`).

Where an arrow goes comes from two real signals:

1. **Activity file (primary).** Each helper appends one line per action to `<project>\.activity.jsonl`:
   `{"project": "2026-12-22-mcp", "agent": "motion", "scene": 5, "doing": "text slides in"}`. The server watches this file.
2. **File it touched (fallback).** From the stream: a write or edit to `compositions\scene05.html` → that helper on
   scene 5. Which helper made the call comes from the stream (Claude: `parent_tool_use_id` of the subagent call;
   Antigravity: the subagent step).

No signal → no arrow (the card says "working"). Never invent a position.

**Antigravity:** if `agy -p` can't run helpers headless, or its stream doesn't say which helper acted, Antigravity
Studio runs use one agent with one (real) arrow. Checked at the start of stage 2; Claude must support helpers.

### Rohan's edits and the AI

- Rohan edits in HyperFrames Studio (Design panel, timeline) at any time; HyperFrames saves to the project files.
- **Hand edits pause the AI by themselves.** The server watches the project files; a change that no agent
  write/edit call in the stream explains (within 3 s) counts as Rohan's, and the run is paused at once, so the AI
  can't overwrite it. Resume then tells the agent which files he changed.
- **Pause AI** stops the run (`ai_agent.stop`). The arrows freeze, greyed.
- **Resume** (same button) continues the same conversation (`claude -p --continue`, `agy -c`) with: "Rohan changed
  these files while you were paused: <list from file times>. Re-read them, keep his changes, and continue."
- The window says "Tumne edit kiya, AI ruka hai. Resume dabao jab ho jaaye." while paused this way.
- AGENTS.md rule: always re-read a scene file right before changing it.

### Talking to a running agent

"AI se bolo" while the AI runs: the request waits in a queue shown under the box and is sent as the next turn
(`--continue`) when the run ends. While paused or finished: sent at once as a new `--continue` turn.

### Output

**Scene length:** Rohan can lengthen a scene, never shorten it below its spoken line. Lengthening adds a silent
pause after that line: ClipCrop sets the part's `pauses` entry, remakes the voice, and shifts every later scene by
the same amount, so voice and scenes stay in sync. (HyperFrames' own timeline drag of a scene is not used for this:
the scene strip has a "+0.5 s / −0.5 s" control per scene instead.)

**When the run ends**, ClipCrop renders each prepared project automatically, so reels arrive without the window.
**Finish** in the window re-renders after Rohan's edits.

Rendering: `hyperframes render` the project to `output\<yyyymmdd>_<id>.mp4` with voice, music and sounds mixed in
by HyperFrames; ClipCrop writes `.txt` (caption) and `.srt` (`captions.build_srt` from `timings.json`) and marks the
script made in the library (status studio → made). ClipCrop does not burn its own captions on Studio reels: captions are part of the scene
design.

### Privacy and safety

- Server on 127.0.0.1 only; random port; the page only works with a per-run key in its URL.
- `HYPERFRAMES_NO_TELEMETRY=1` on every HyperFrames command.
- Agents keep the existing rules (no `secrets.yaml`, no uploads).

## Stages (each usable alone)

1. **Studio window**: server, page with iframe, scene strip, agent log, Finish → output. Single agent.
2. **Agents and arrows**: roles, activity file, stream fallback, coloured arrows, Pause/Resume.
3. **Library and AI se bolo**: library panel, selection-aware requests, queue, beats.

## Left to the builder

- Port selection, the event format between server and page (SSE suggested), colours and exact styling.
- Exact file layout inside each project beyond the rules above.
- Whether to reuse Antigravity's uncommitted `core/coded_reel.py` (`scenes`, `render`, `check`): reuse is fine, but
  ask Rohan before changing those files, since they are Antigravity's work.
