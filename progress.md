# ClipCrop Studio: progress

Branch: `studio` · Plan: [docs/plans/2026-12-22-studio.md](docs/plans/2026-12-22-studio.md) · Design: [docs/specs/2026-12-22-studio-design.md](docs/specs/2026-12-22-studio-design.md)

Har task ke baad ye file update hoti hai.

## Ho gaya

| # | Kaam | Commit | Kaise check kiya |
|---|------|--------|------------------|
| 0 | Purana kaam commit: Downloads (Manim, HyperFrames, Remotion, styles), `cli.py timings`, Make with AI card | 4093e9b | 24 tests pass |
| 1 | `line_timings` voice bhi rakh sakta hai; `studio\` folder (gitignored) | 4093e9b | test pass |
| 2 | `cli.py studio-prepare inbox\file.json`: script → voice → timings → HyperFrames project (har part ka ek scene) | 4ba49fa | 5 tests; asli project bana (2 scenes, 4.6 s voice, status `studio`) |
| 3 | `cli.py studio-render <folder>`: HyperFrames render → `output\` mein MP4 + .txt + .srt, status `made` | 710218d | 3 tests; asli render 1080x1920, awaaz ke saath |
| 4 | Agent runner: Studio prompt, har event aage bhejna, `--continue` / `-c` se resume | c8b97e9 | 11 tests pass |
| 5 | Session: AI chalao, phir har project render; ek fail ho to baaki chalte rahein | 63e1ac8 | 6 tests pass |
| 6 | Studio window: local server (sirf 127.0.0.1, key ke saath), page (tabs, scene strip, arrows, agents, log, Finish), HyperFrames Studio iframe mein (proxy se) | aea2f76 | 7 tests; Browser pane mein page aur HyperFrames Studio khule |

## Baaki hai

| # | Kaam | Stage |
|---|------|-------|
| 7 | **Aadha hua:** card par Studio reel + Live dekho, AGENTS.md "Studio" section aur Help page likh diye (commit ho gaye). **Baaki:** Claude ke saath asli end-to-end run, Edge window mein HyperFrames preview check, phir pura test suite | 1 |
| 8 | Asli rangin arrows (`.activity.jsonl` + AI ke file edits se); Antigravity helpers check | 2 |
| 9 | Pause / Resume; tumhara edit dikhte hi AI apne aap ruke | 2 |
| 10 | Scene lambi karna (+0.5 s / −0.5 s), voice ke saath sync | 2 |
| 11 | Library panel (photos, music, sounds) | 3 |
| 12 | "AI se bolo" (Studio selection ke saath), queue, music beats | 3 |
| — | Aakhir mein poore branch ka review aur fixes | — |

## Kal yahan se shuru

1. Task 7 ka end-to-end run: Prompt page → Make reels with AI → "Studio reel" + "Live dekho" tick → "1 Hinglish reel, 15 seconds, what is an API".
2. Check: window khule, scenes bharein, run ke baad `output\` mein MP4 + .txt + .srt aaye, library mein `made`.
3. Phir Task 8 se aage.

## Dhyan dene wali baatein

- HyperFrames apna Studio sirf apne hi origin ke frame mein chalne deta hai. Isliye ClipCrop ka server use proxy karta hai: hamare routes `/cc/...` par hain, baaki sab HyperFrames ko jaata hai.
- Claude ke Browser pane mein HyperFrames ka video preview block hota hai (`ERR_BLOCKED_BY_CLIENT`). Asli Edge window mein Task 7 mein check hoga.
- HyperFrames ka **Share** button kabhi mat dabana (video online chala jaata hai). Telemetry band hai (`HYPERFRAMES_NO_TELEMETRY=1`).
- Test files abhi pade hain: `studio\2026-12-22-773dbd1282\` aur `output\20261222_773dbd1282.*`. Kaam khatam hone par hata dunga.
