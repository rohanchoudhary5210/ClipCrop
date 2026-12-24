# Maths copy: the one format of Rohan's coding channel

Rohan wants one and the same format in every video of this channel (his plan: `inbox\content-plan-2027-01.md`). So this wins over
`STYLES.md` ("skip looks used by the newest projects") and over the +20% speed limit in `AGENTS.md`.

A question is solved on a page of a squared maths copy. The blue pen solves, the red pen is the teacher.

## The same in every reel

| | |
|---|---|
| Length | at most 35 seconds: about 105 words in 9 parts. Check with `cli.py timings` |
| Voice | `"tts_engine": "piper", "voice": "tools/piper/hi_IN-pratham-medium.onnx", "voice_rate": "+42%"` (1.2 times his usual speed), with `say` |
| Music | `tools\ghosteditor\library\music\lo-fi-02.mp3` |
| Captions | on (`CLIPCROP_CAPTIONS=1` before `studio-prepare`); `captions()` gives them this look |
| First scene | `Q.<number>  <topic>` underlined, the usual mistake already moving at 0 s, then the red pen rings it: **0/10** |
| Middle | the question, why the usual way is bad (one big red number), the idea, the idea working step by step, the result |
| Before the end | the rule to remember, in a double box |
| Last scene | "Save karo, aur agle sawaal ke liye follow karo!": red tick, **10/10**, `Q.<next>  ? ? ?`, Follow |

What must change from reel to reel: the drawing that explains the idea, the example and one opinion or tip. YouTube does not pay for
videos that feel like one template filled in again and again.

## The look

- What moves is a piece of cut paper (`paper_piece`, `piece`). What stays is ink (`ink`, `text`). Real things of the topic (a phone,
  plates, a tortoise) are drawn in ink or cut from paper too. No photos, icons, gradients or glow.
- Blue = solving. Red = the teacher: a mistake, a question, the marks. Yellow = the answer, nothing else.
- Kalam Bold for everything. Key words 120 px or more, nothing to read under 56 px.
- Things to read stay inside x 120-888, y 288-1010. Captions own y 1040-1248. Below that only the faint rough work.
- The page scrolls when a new thought starts. Two scenes about one drawing share a page: no scroll, the same `sheet`.
- 4 to 7 sounds: a pen, a tap of paper, one ding when it works.

## Making one

`kit.py` draws everything and writes the scene files; `two_sum.py` is a whole reel made with it. Copy it, change the scenes, then:

```
.venv\Scripts\python docs\studio\maths-copy\<reel>.py studio\<project>
.venv\Scripts\python cli.py studio-look studio\<project>
```

- The script writes all scenes again. Never run it after Rohan has changed something in the Studio.
- The offline voice gives no word times, `timings.json` only guesses them (0.1 to 0.3 s off). Listen with
  `core.raw.transcribe` (language "hi", word timestamps) and put things on the times you hear.
- One pen does one thing at a time. Send it `away()` when it would cover what the viewer has to read.

Kalam is by the Indian Type Foundry, SIL Open Font License (`Kalam-OFL.txt`). The Pratham voice's licence does not allow reels that
earn money: change the voice before the channel earns.
