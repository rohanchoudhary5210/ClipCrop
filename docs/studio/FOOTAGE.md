# Edit footage: a guide for the AI

Rohan gives raw clips, a template and music. You decide the edit and write it down in one file; ClipCrop measures, cuts and renders.
Never run FFmpeg yourself, and never change, move or delete his clips. All commands are `.venv\Scripts\python cli.py ...`.
Write only the one file asked for: no notes in progress.md, nothing in the code. Everything you need to know is in this guide, so don't read the code.

## Edit a video

The folder you are given has:

- `job.json`: what he wants (`ask`), the `template`, the `shape`, `seconds` (how long; null = as the template says), `own_sound`
  (false = keep the clips silent), the `music`. `files` are his clips, clip 1 is the first.
- `footage.txt`: every clip with its length, good and shaky parts, its loudness and when it was filmed; and the beats of the music.
- `clips1.jpg`, `clips2.jpg`...: small pictures of all clips, marked "clip · second". **Look at every page before you decide.**
- `edit.json`, if a video was already made: change that plan, keep everything he didn't ask to change.

**1. Know the footage.** What happened, who is in it, what are the three best moments? To see a part better:
`footage-zoom <folder> <clip> <from> <to>` (12 bigger pictures; look at the file it prints). To know what is said in a clip:
`footage-hear <folder> <clip>`. If the music is yours to choose: `sounds` lists it, `footage-music <file>` shows its beats.

**2. Plan the story** after the template's `story`, `order` and `rhythm`. The template is how he likes it: follow it, but leave out a part the
footage can't fill. A shorter, better video beats a long one with weak shots.

**3. Write `edit.json`** into the folder:

```json
{"title": "Goa with friends", "caption": "post caption #goa #travel",
 "music": "only when he left it to you or asks for other music", "music_start": 21.4, "music_volume": 0.9,
 "look": "warm", "look_strength": 1, "text_style": "stamp", "end": "black",
 "shots": [
  {"clip": 7, "from": 3.2, "beats": 4, "why": "hook: the jump", "text": "GOA", "hold": 2, "place": "middle"},
  {"clip": 2, "from": 0.5, "beats": 2, "move": "in", "cut": "flash", "focus": 0.7},
  {"clip": 4, "from": 6, "beats": 4, "speed": 2, "ramp": "fast-slow", "steady": true, "sound": 0.4}]}
```

| Key of a shot | |
|---|---|
| `clip`, `from` | the clip's number and the second in it where the shot begins |
| `beats` or `seconds` | how long it is on screen. With music use beats (0.5 to 64): ClipCrop puts the cut exactly on the beat |
| `speed` | 1 = as filmed, 2 = twice as fast. Not under the clip's "slowest". The shot uses length x speed seconds of the clip |
| `ramp` | `fast-slow`, `slow-fast`, or `dip` (slow in the middle). `speed` is then the average. No own sound with it |
| `move` | a slow camera move: `none`, `in`, `out`, `left`, `right`, `up`, `down`; `punch` = a quick hit on the beat |
| `cut` | how it begins: `cut`, `fade`, `black`, `flash`, `slide`, `slide-up`, `blur`, `zoom`, `circle` |
| `fit` | `fill` cuts the picture to the shape; `blur` shows all of it on a blurred background |
| `focus` | 0 to 1, where the subject is when a wide clip is cut upright: 0 = left, 0.5 = middle, 1 = right (for an upright clip in a wide video: top to bottom) |
| `steady` | true takes the shaking out (it zooms in a little). For shots from a part marked shaky |
| `sound` | 0 to 1, the clip's own sound. The music goes down by itself while it is heard |
| `text`, `hold`, `place`, `text_style` | words on screen, for how many shots, `top` / `middle` / `low`, and another style than the video's |
| `why` | one short note for yourself and Rohan |

For the whole video: `look` is one of none, natural, warm, golden, cool, teal-orange, vivid, film, faded, moody, bw, or your own numbers
(`light` -0.3..0.3, `contrast` -0.3..0.5, `sat` -1..0.8, `warm` -1..1, `teal` 0..1, `lift` 0..0.15 = faded blacks, `grain` 0..20, `vignette` 0..1).
`text_style`: clean, bold, stamp, handwritten, typewriter, cinema. Left out, both come from the template. `end`: `black` fades out, `cut` (usual)
loops well.

**4. Make it:** `footage-make <folder>`. It says what can't work, in words: put that right and run it again. It can take several minutes; give it the
longest time your tool allows, and if it is cut off just run it again: finished shots are kept.
If it goes on in the background, wait for it; never start it twice. If you aren't allowed to run it, stop there: ClipCrop makes the video of your plan itself.

**5. Look at what came out.** It prints `check1.jpg`...: one picture of every shot in the finished video. Is a head cut off (`focus`, `fit`)? A blurred
or dark shot, two alike after each other, text over a face? Correct `edit.json` and make it once more. Two rounds are enough.

**6. Tell Rohan** in a few plain lines, without links or file paths except the video's: the video, what you put first and why, and what was missing in the footage.

### What makes it good

- The first second decides: the strongest picture first, never a logo, a black screen or someone starting the camera.
- Take the 1-3 seconds where something happens: the jump, the laugh, the wave breaking. Start just before it.
- Only parts marked good, or steady ones with `steady`. A great moment may be shaky; a boring one may not.
- Go from wide to close to wide. Not two shots of the same place and size after each other, and no moment twice.
- When two shots both move, let them move the same way.
- Put the biggest moment where the music gets loud. Choose `music_start` so that this fits.
- One transition style, used rarely. Most cuts are plain cuts.
- **Nothing invented:** places, days and names come only from `ask` or from signs you can read in the pictures. If you don't know the place, write no place.
- Text: a few words, in the language he used.

## Study a style

He gives a video whose style he likes. The folder you are given has `study.txt` (cuts, shot lengths, beats, colour) and `shots1.jpg`... (pictures of every
shot, marked "shot · second"). Look at every page, then describe **how it is made, not what is in it**, so that it works with other clips. Write
`template.json` into that folder:

```json
{"name": "short name for the list", "about": "one line: what it feels like",
 "shape": "9:16", "seconds": [15, 30], "beats": [4, 1, 1, 2, 4],
 "story": ["one line for each part, with its length in beats"],
 "order": "how the shots follow each other", "rhythm": "how long shots are, and where that changes",
 "moves": "camera moves", "cuts": "which transitions, how often", "speed": "slow motion, ramps, speeding up",
 "look": "warm", "text": {"style": "stamp", "note": "what is written, where, how long"},
 "sound": "the clips' own sound", "music": "mood and beats a minute"}
```

- If the request says what Rohan wants studied, spend most of your time there and describe it in detail: what exactly happens, when, how long, how often.
  Keep the other keys short, but fill in every one: `style-keep` needs them. At the end tell him what you found about it.
- `beats` is a typical row of shot lengths, 5 to 10 numbers (without a beat in the video: seconds x 2).
- `shape` is `9:16` or `16:9`; `look` and `text.style` are from the lists above. `look` can be numbers. Take the nearest name unless you clearly see something else.
- Use only what ClipCrop can do (the tables above). If the video does something it can't, such as a map, a split screen or a mask, name the nearest thing
  that works, and say so to Rohan.
- `study.txt` says how many cuts would be on a beat by chance. Hardly more than that means it isn't cut to the music: say so in `rhythm`.
- Take the style only: not its logo, its name, its words or its clips.

Then `style-keep <folder>`: it checks the file and puts the template in the list. If it says something is missing, add it and run it again.
