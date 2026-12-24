# Pixel game: the one format of Rohan's coding channel

Rohan chose it on 23 Dec 2026 and wants one and the same format in every video of this channel (his plan:
`inbox\content-plan-2027-01.md`). So this wins over `STYLES.md` ("skip looks used by the newest projects") and over the +20% speed limit
in `AGENTS.md`. `..\maths-copy` is the look he did not choose.

A coding question, or how an app works, is a level of an old console game.

| | |
|---|---|
| Length | at most 35 seconds: about 105 words in 9 parts. Check with `cli.py timings` |
| Voice | `"tts_engine": "piper", "voice": "tools/piper/hi_IN-pratham-medium.onnx", "voice_rate": "+42%"` (1.2 times his usual speed), with `say`. Its licence does not allow reels that earn money: change it before the channel earns |
| Captions | on (`CLIPCROP_CAPTIONS=1` before `studio-prepare`); `captions()` gives them this look |
| Music | `tools\ghosteditor\library\music\keeping-fit.mp3` (chiptune). The game sounds are made by `art.py` |
| First scene | `LEVEL <number>` and the topic, the hero uses the common mistake, the Interviewer sees it: **GAME OVER** (or the topic's own stop, as big: **WAIT 30**) |
| Middle | the question as a thing of the game, the slow way (TIME runs out, the hero grows old), the idea, the idea step by step |
| Before the end | **NEW SKILL**: the hero holds up what the viewer has learned |
| Last scene | **LEVEL <number> CLEAR!**, three stars, a menu: Save, the next level, Follow. Always `the_end()` of `kit.py`; the voice says "Save karo, aur agle sawaal ke liye follow karo!" |

What must change from reel to reel: the things and enemies that explain the idea, the example and one opinion or tip. YouTube does not
pay for videos that feel like one template filled in again and again.

- One pixel of the art is 8 px on the screen. Places and sizes are multiples of 8. No turning, no fades, no blur.
- Red sky = the slow way or danger, blue sky = solving, night = the new skill. Gold = the answer.
- The hero's green bag with `#` is the hash map. Other topics get their own thing: plates for a stack, a tortoise and a hare for a
  linked list, a cooldown timer for the OTP wait.
- Captions stand in the talk box (y 1016-1264). Things to read stay at x 120-888, y 288-984.
- Everything is drawn here. Never use names, figures, sounds or tunes of real games.

`art.py` draws the pictures and makes the sounds, `kit.py` writes the scenes, `two_sum.py` (a coding question) and `otp_wait.py` (how an
app works; `apps()` draws its phone, server, bots and messages) are whole reels. Copy the nearer one, change the scenes:

```
.venv\Scripts\python docs\studio\pixel-game\<reel>.py studio\<project>
.venv\Scripts\python cli.py studio-look studio\<project>
```

The script writes all scenes again: never run it after Rohan has changed something in the Studio.

The offline voice gives no word times, `timings.json` only guesses them (0.1 to 0.3 s off). Listen with `core.raw.transcribe` (language
"hi", word timestamps) and put things on the times you hear. No game sound on top of an important word: the voice must stay clear.

Fonts: Press Start 2P and Jersey 10, both SIL Open Font License (`*-OFL.txt`).
