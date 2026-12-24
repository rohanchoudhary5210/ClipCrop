# Edit footage: Rohan's own clips, edited by the AI after a template

**Why:** he comes home with raw clips (a trip, a day out) and wants a finished video in a style he likes, without cutting it
himself. ClipCrop could only put clips under spoken lines: always upright, their own sound thrown away.

**What he does:** on a new page, *Edit footage*, he picks a template and a music track, adds his clips and presses *Edit my
video*. *Study a style* takes a video he likes; the AI takes it apart and it stays in the list as a template.

**Approaches**
- *ClipCrop measures and renders, the AI only decides (chosen).* The AI gets small pictures and a table and writes one file,
  `edit.json`: which clip, from where, how long, in which order. Works the same with Claude Code and Antigravity, and a
  change later is a change in that file.
- *The AI writes FFmpeg or HTML itself.* Different every time, slow, breaks on odd files.
- *Take a ready program from GitHub (TripShots and others).* New, untested on Windows, brings its own setup and AI.

**Only added, nothing changed:** the other pages, the Studio and its editor stay as they are. New code is in `core\footage\`,
`gui\page_footage.py` and `docs\studio\FOOTAGE.md` (for the AI).

**How it works**
1. `media.py` reads every clip once: length, shape, frame rate, HDR, sound, and for every second how sharp, bright and shaky it
   is. It also makes sheets of small numbered pictures. Kept by file, so the same clip is never read twice.
2. `beats.py` finds the beats of the music (numpy, nothing to install) and how loud each part is.
3. The AI reads `docs\studio\FOOTAGE.md`, the template, the table and the sheets, and writes `edit.json`. Lengths are given
   in beats: ClipCrop puts the cuts on them.
4. `edit.py` checks the plan and says in words what can't work (clip too short, slower than was filmed). Then every shot is made
   on its own: steady, colour, framing, slow zoom, speed. Shots that didn't change are not made again. At the end text, look,
   music and the clips' own sound (the music goes down under it) are put together into `output\`.
5. The AI looks at a sheet of the finished video and corrects it once or twice.
6. A template is guidance in words, plus a look and a text style. Ready ones are in `templates.py`; his are in
   `data\templates\`, each with a picture of the video it came from.
7. *Study a style:* `study.py` finds the cuts, the length of every shot, how many cuts are on a beat, movement and
   colour. The AI looks at the pictures and writes the template. It takes the style, never the clips.

**Private:** the videos stay on this PC. Only the small pictures and the table go to the AI he picked. Where a clip was filmed
(GPS) is not read.

**Not included:** maps, sound effects, split screens, captions of what is said, downloading a reference from a link, a timeline to cut
by hand. The MCP server doesn't have it either.
