# Studio styles: how to make a reel look designed

For any agent (Claude Code, Antigravity, Codex). These are plain files: open them with your file reading tool by the
paths below, from the ClipCrop folder. They are not installed skills or commands. `tools\` is gitignored, so a search
tool may skip it: go to the paths directly. If a library's folder is missing, work without it and say so at the end.

## ClipCrop's rules win

The libraries were written for other jobs. Take their **look, motion, timing and code**, and ignore any step that says to:
ask the user questions or wait for a yes, install or update anything, make your own project, voice, music or MP4, use
ElevenLabs, Gemini or another paid key, post or publish, copy a demo's story, or work in 16:9. The scenes, voice and
timings already exist (AGENTS.md, section 'Studio'). Your work is only `compositions\sceneNN.html` and `assets\`.

## Do this for every reel

1. **Pick the look.** Read the script, then choose ONE look from table A that fits the topic. Skip looks used by the
   newest projects: see `studio\*\LOOK.md`. If Rohan named a style, use that one.
2. **Pick at most 3 techniques** from table B, for the moments that matter: the hook, the main point, the ending.
3. **Read only those files**, fully. Not whole libraries.
4. **Write `<project>\LOOK.md`** (under 25 lines): look and its file, 3-5 colours, one or two fonts, how things enter and
   leave, the techniques, and one line per scene: *what the viewer sees happen*. Every scene follows it, so the reel is
   one world. With helpers, each helper reads it first.
5. **Build**, with word times from `timings.json`. See "What makes it good".
6. **Look at it and fix it** (below). Two or three rounds; with FAST in the request, one fix and one last look.

## A. The look: choose one

| Topic | Look | Read |
|---|---|---|
| Tech, how something works | Blueprint, circuit board, tear-down, isometric | `tools\opuscar\styles\blueprint\STYLE.md`, or `circuit-board`, `teardown`, `iso-infographic`, `transit-map` |
| Facts, lists, bold statements | Swiss grid, Bauhaus, pop art, risograph | `swiss-motion`, `bauhaus-shapes`, `pop-art`, `risograph`, `text-flash-cuts` |
| Story, history, mystery | Vintage collage, newsreel, dark documentary, comic | `vintage-collage`, `newsreel`, `dark-documentary`, `comic-history`, `manga-panels` |
| Friendly explainer | Whiteboard, stick figures, sketchnote, paper pop-up | `whiteboard`, `stick-explainer`, `sketchnote`, `paper-popup`, `flat-space-explainer` |
| Games, retro, code | Pixel RPG, ASCII terminal, one-bit, HD-2D | `pixel-rpg`, `ascii-crt`, `one-bit-dither`, `hd-2d`, `microgame` |
| Future, AI, security | Hologram HUD, neon, lidar, x-ray | `hologram-hud`, `neon-tubes`, `lidar-survey`, `security-xray` |
| Numbers, money, news | Data film, spreadsheet, news package | `dataviz`, `data-physical`, `spreadsheet`, `news-package`, `caption-news` |
| India, craft, culture | Shadow puppets, woodcut, gilded, paper-cut | `shadow-puppet`, `woodcut`, `gilded-illumination`, `papercut-red` |
| Something else | All 99, by category | `tools\opuscar\styles\README.md` |

Each name is a folder: `tools\opuscar\styles\<name>\STYLE.md`. It says 1920x1080; keep its colours, type, materials and
motion, and lay it out again for 1080x1920. Fixed sizes for vertical versions of some looks (type size, grid, timing) are in
`tools\ghosteditor\recipes\<name>\SYSTEM.md`: `swiss-grid`, `hologram-hud`, `kinetic-doc`, `paper-collage`, `whiteboard`,
`step-deck`, `data-story`, `halftone-dossier`, `news-package`. Ignore their rules about a speaker's face: there is none here.

## B. Techniques: at most 3

| You need | Read |
|---|---|
| Words that hit with the voice, meaning acted out on the word | `tools\motionmaxxing\references\type.md` |
| Good easing and timing in numbers | `tools\motionmaxxing\references\motion.md` |
| One scene turning into the next | `tools\motionmaxxing\references\transitions.md` |
| A strong ending or call to action | `tools\motionmaxxing\references\close.md` |
| A bold change in the first 2 seconds | `tools\cinetic\skills\cinetic-studio\references\effects.md` |
| Something on a phone or app screen | `tools\motionmaxxing\references\ui-demo.md` |
| A chart or numbers that move | `tools\motionskills\skills\chart-animation\SKILL.md` |
| Icons and stats appearing in order | `tools\motionskills\skills\animated-infographic\SKILL.md` |
| Motion that feels stiff or cheap | `tools\motionskills\skills\animation-principles\SKILL.md` |
| One specific shot (124 recipes) | List `tools\shotcraft\references\shots\<group>\`, read one card. Groups: `opening`, `typography`, `transition`, `ui-entrance`, `data`, `effects`, `camera`, `rhythm`, `interaction`, `outro`. The cards are in Chinese and count frames at 30 fps; their code is for Remotion, so rebuild the motion in GSAP |
| Fire, coins, explosions, sparkles, weather in pixel art | `tools\pixelfx\docs\CATALOG.md`, then template `docs\studio\pixel-effect.html` |
| A real 3D object | Template `docs\studio\three-3d.html`, then `tools\threejsskills\skills\threejs-lighting\SKILL.md`, `threejs-materials` or `threejs-geometry` |

## What makes it good

- **Show it, don't caption it.** The voice says the line; the picture makes it happen. "The waiter brings food" is a tag
  travelling to the kitchen and a plate coming back, not the sentence on a card.
- **One big thing per frame**, 60-90% of the width. Phone viewers see it small: text at least 56 px, key words 120 px or more.
- **Hook: something already moving at 0 s**, a readable first frame, a surprise before 1.5 s.
- **On the word.** A thing appears when its word is spoken (`words[].at`), or up to 0.07 s before, never after.
- **Something new every 1-1.5 s**, and no dead stretch over 1 s. Then let the main point hold.
- **Scenes connect.** The last picture of a scene starts the next one: same object, colour or place.
- **Arrive fast, settle slowly; leave by speeding up.** No plain fades of everything, no bounce on everything.
- **Never:** dark blue gradient with glowing boxes, a card with a small icon and a title, page numbers, corner labels, emoji
  as art, the same entrance for every element.
- **Text that must be read stays inside x 120-888, y 288-1248, and below y 840 left of x 780.** That is what TikTok, Reels and
  Shorts all leave free of their buttons and captions. Pictures and colour fill the whole frame.

## Sound

`.venv\Scripts\python cli.py sounds` lists the music (with its mood) and sound effects on this PC. Rohan's own come first.

- **Music** goes in the script's `style` before `studio-prepare`: ClipCrop levels it, loops it, fades it out and finds its
  beats (`beats\*.json`). Put cuts and hits on a beat when one is within 0.1 s of the word; the word wins.
- **Sound effects**: 3 to 6 in a reel, only on things the viewer sees happen: a slam, a pop, a swipe between scenes, a riser
  into the main point. Not on every word. Never one louder than the voice.
- Copy the file into `assets\` and put this inside the scene's `data-composition-id` element. `data-start` is seconds from
  the start of the scene, on the exact frame of the hit; the id must be unique in the reel:

  `<audio id="scene02-boom" class="clip" src="assets/boom.wav" data-start="1.2" data-duration="0.9" data-volume="0.35" data-track-index="5"></audio>`

- Whooshes start 0.1-0.2 s before the cut; a riser ends on it.

## HyperFrames rules that break reels

- Every frame is computed from time alone: no `Math.random()`, `Date`, `setTimeout`, `requestAnimationFrame` loops or
  endless repeats. For randomness use a small seeded function.
- One paused GSAP timeline per scene, in `window.__timelines["sceneNN"]`. Canvas and 3D draw from a tween's `onUpdate`.
- Files go in the project's `assets\` and are written as `assets/name.png` in the scene. Nothing may point into `tools\`.
- Fonts: copy the file into `assets\` and load it with `@font-face` in the scene; don't count on an installed font. Ready
  ones: `tools\ghosteditor\templates\fonts`, `tools\opuscar\core\fonts`, `tools\motionmaxxing\runtime\fonts`, and JetBrains
  Mono in `tools\hyperframes\node_modules\hyperframes\dist\skills\hyperframes\assets\frame-presets\code-editorial\fonts`.
- Prefix every CSS rule with `[data-composition-id="sceneNN"]`. A `<span>` that moves needs `display: inline-block`.
- **Keep scenes light: this decides whether a reel takes 5 minutes or 25.** Only what moves is an element in the scene. A
  detailed drawing, a pattern or a texture that doesn't move is one file, `assets/name.svg` or `.png`, shown with one
  `<img>`. Under 400 elements per scene. No SVG filters or blur over the whole frame: bake them into the file.
- **Rohan drags things in the Studio, and it can only move HTML elements.** Put each `<svg>` in its own `<div>` with a class
  (position and animate the div, not the svg), and write headlines as HTML text, not SVG `<text>`.
- **He can only drag what the Studio can read.** Write every tween's target as one whole string,
  `tl.to('[data-composition-id="sceneNN"] .plate', …)`: no `S + ".plate"`, no helper that returns it. What moves (`x`, `y`)
  gets its own line and class, not a `forEach`: a loop is only for things nobody would drag, like sparks or crumbs. Put that
  class first (`class="ag0 ag"`): the Studio knows an element by its first class.
- Two tweens must not move the same property of one element at the same time.
- More: `tools\hyperframes\node_modules\hyperframes\dist\skills\hyperframes\references\motion.md` and `runtimes.md`.

## Look at it

From the ClipCrop folder (takes about 20 seconds, whole reel at once):

```
.venv\Scripts\python cli.py studio-look studio\<project>
```

It prints what HyperFrames' check found and the paths of picture sheets with four moments of every scene. Lines with ✗ must
be fixed; ⚠ is worth a thought. Don't write your own check or snapshot scripts and don't run several at once: that is slower.
Only for one exact moment: `hyperframes.cmd snapshot --at=2.4 --no-end --output=.hyperframes\one` in the project folder.

Open the sheets with your image tool and answer for each scene: What is happening? What is the one big thing? Is any text cut,
tiny, overlapping or hard to read? Would it stop a thumb? Does it look like `LOOK.md`? Fix the weakest scene first, look again.
