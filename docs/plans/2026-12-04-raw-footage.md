# Raw Footage Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a Raw footage mode to ReelMaker's Create page: Rohan's recording of a script becomes a finished reel, with each line found automatically.

**Architecture:**
- A new `core/raw/` package does three things:
  - transcribes the recording (code copied from ClipCrop, cached per file)
  - matches each script line to its takes
  - cuts the chosen takes into ReelMaker's existing `(voice.wav, seg_times, words)` plus `base.mp4` contract
- `render.make_reel()` branches on `style["mode"] == "raw"` and skips TTS and stock visuals. Everything after that (captions, music, loudness, encoding, `.txt`, `.srt`) is unchanged.

**Tech Stack:** Python 3.14 venv, Tkinter (sv-ttk), FFmpeg, faster-whisper (optional), indic-transliteration (optional), pytest.

**Spec:** `docs/specs/2026-12-04-raw-footage-design.md`

## Global Constraints

- **Faceless mode output and behaviour are unchanged.** `core/raw` is imported only when the mode is raw.
- **No import of ClipCrop.** Code is copied into `core/raw/` with ClipCrop's error types replaced by plain exceptions.
- **`faster-whisper` and `indic-transliteration` are optional:** listed in `requirements-raw.txt`, not `requirements.txt`. Raw mode without them shows: "Raw footage needs the speech engine. Install it on the Downloads page."
- **Takes:**
  - When a line has several takes, the last one is the default.
  - A take must cover at least 70% of the line's words, in order.
  - Edges are padded 0.08 s and never cross into a neighbouring word.
  - Nudges move an edge in 0.1 s steps.
- **Split layout:** the screen on top takes 60% of 1920 px (1152 px), and the face cam fills the bottom 768 px.
- **Unmatched lines are never dropped silently:** the frame shows ⚠, and the render log names the line.
- **No speech at all fails with:** "No speech found in the recording. Check that your mic was recorded."
- **Commits:** no Co-Authored-By lines. `secrets.yaml`, `data/` and `.venv/` are never committed (already in `.gitignore`). Never open or read `secrets.yaml`.

## Review Focus

1. **A silent or muted recording** (the OBS mic was off) should give the no-speech message before any render. Tests: Task 2, Task 5.
2. **Recording paths with spaces and apostrophes** (OBS names like `2026-12-04 21-30-11.mkv`) should render in every layout. Test: Task 5.
3. **A recording with no audio stream at all** should get the same no-speech message, not an FFmpeg crash. Test: Task 2.
4. **A face cam file shorter than the recording, or an offset that runs past its end,** should hold its last frame instead of failing the render. Test: Task 5.
5. **Variable-frame-rate OBS `.mkv`** should keep audio and video of a piece in sync, by cutting both with the same timestamps from one input. Test: Task 5.

---

### Task 1: Git baseline, working venv, test harness

**Files:**
- Create: `requirements-raw.txt`, `requirements-dev.txt`, `tests/__init__.py`, `tests/test_smoke.py`
- Modify: `ReelBot.bat` (the venv health check)

**Interfaces:**
- Produces: `.venv\Scripts\python.exe -m pytest` runs from the repo root.

- [ ] **Step 1:** `git init`, then commit today's tree as `Baseline before raw footage mode`. First check that `git status` doesn't list `secrets.yaml`, `data/` or `.venv/`.
- [ ] **Step 2:** Rebuild the venv. The current `.venv` points to `C:\Python313`, a path from another machine that no longer exists, so it can't run. Delete it, then run `py -3.14 -m venv .venv` and `.venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt -r requirements-raw.txt`.
  - `requirements-dev.txt` contains `pytest`.
  - `requirements-raw.txt` contains `faster-whisper>=1.1.0`, `indic-transliteration>=2.3.0` and `numpy`.
- [ ] **Step 3:** Write `tests/test_smoke.py::test_core_imports_without_raw_deps`. It imports `core.render`, `core.style` and `core.library`, and asserts `"faster_whisper" not in sys.modules`.
- [ ] **Step 4:** Run `.venv\Scripts\python -m pytest -q`. Expected: 1 passed.
- [ ] **Step 5:** Fix `ReelBot.bat`'s venv check. Line 71 skips setup whenever `.venv\Scripts\python.exe` exists, even when that python can't start. Change it to `.venv\Scripts\python -c "" >nul 2>nul && goto venv_ok`, so a broken venv is rebuilt.
- [ ] **Step 6:** Commit `Add test harness and rebuild broken venvs`.

### Task 2: Transcription copied from ClipCrop, with a per-file cache

**Files:**
- Create: `core/raw/__init__.py`, `core/raw/transcribe.py`, `core/raw/cache.py`, `tests/media.py`, `tests/test_raw_transcribe.py`

**Interfaces:**
- Produces:
  - `Word(text: str, start: float, end: float)` (a NamedTuple)
  - `class NoSpeech(Exception)`
  - `class SpeechEngineMissing(Exception)`
  - `transcribe(path: str) -> list[Word]`. It returns romanized words, and raises `NoSpeech` when there are none.
  - `words_for(path: str, transcriber=transcribe) -> list[Word]`. It caches in `data/raw/<sha1 of abspath|size|mtime>.json` and transcribes only on a cache miss.
  - `tests/media.py::make_clip(path, *, seconds, size=(1280, 720), tone_segments=None)`

- [ ] **Step 1:** Copy ClipCrop's transcription code and tests, then rename the `transcribe` result to a plain list.
  - From `creatoros/reels/transcribe.py`: `load_audio`, the device fallback (`_DEVICE`, `_attempt`), the model cache and romanization.
  - From `tests/test_reels_transcribe.py`: the romanize parametrized tests, `test_load_audio_decodes_16k_mono_floats`, `test_missing_cuda_library_switches_to_cpu_for_good` and the OOM fallback test.
  - From `tests/reels_media.py`: `make_clip`, copied into `tests/media.py`.
  - Rename: ClipCrop returns `(language, words)`; ReelMaker's `transcribe` returns only `list[Word]`, already romanized.
- [ ] **Step 2:** Add these tests:
  - `test_silent_audio_raises_no_speech`: a `make_clip` with `tone_segments=[]` and a fake model returning no words → `NoSpeech`.
  - `test_clip_without_audio_stream_raises_no_speech`: with `tone_segments=None`, no model is loaded.
  - `test_missing_engine_raises_speech_engine_missing`: monkeypatch the import to fail.
  - `test_words_for_caches_by_file`: a counting fake transcriber is called once for two calls, and again after the file's mtime changes.
- [ ] **Step 3:** Run `pytest tests/test_raw_transcribe.py -q`. Expected: the new tests fail (red), and the copied ones pass once the code is copied.
- [ ] **Step 4:** Implement it.
  - `NoSpeech` carries the Global Constraints message.
  - Missing audio streams are detected with `ffprobe -select_streams a`.
  - `paths.DATA` gives the cache folder.
- [ ] **Step 5:** Run `pytest -q`. Expected: all pass.
- [ ] **Step 6:** Commit `Add offline transcription for raw footage`.

### Task 3: Script-line matcher

**Files:**
- Create: `core/raw/match.py`, `tests/test_raw_match.py`

**Interfaces:**
- Consumes: `Word` (Task 2).
- Produces:
  - `Take(first: int, last: int, start: float, end: float, score: float)` (a NamedTuple; word indices are inclusive)
  - `normalize(text: str) -> list[str]`
  - `find_takes(line: str, words: list[Word], min_cover: float = 0.7) -> list[Take]`, in time order
  - `match_script(parts: list[str], words: list[Word]) -> list[list[Take]]`
  - `pick(takes: list[Take], choice: int | None) -> Take | None`: `None` means the last take, and an out-of-range choice also means the last.
  - `span(take: Take, words: list[Word], nudge_in: float = 0.0, nudge_out: float = 0.0, pad: float = 0.08) -> tuple[float, float]`

- [ ] **Step 1:** Write the tests:

```python
W = lambda *ts: [Word(t, i * 0.5, i * 0.5 + 0.4) for i, t in enumerate(ts)]

def test_repeated_line_gives_two_takes_last_is_default():
    words = W("mcp", "ek", "standard", "plug", "hai", "umm", "mcp", "ek", "standard", "plug", "hai")
    takes = find_takes("MCP ek standard plug hai.", words)
    assert [(t.first, t.last) for t in takes] == [(0, 4), (6, 10)]
    assert pick(takes, None) == takes[1] and pick(takes, 7) == takes[1]

def test_missing_line_has_no_takes():
    assert find_takes("Security ke liye OAuth login", W("mcp", "ek", "plug")) == []

def test_spelling_variants_match():
    words = W("ye", "nahin", "karta", "sirf", "read")
    assert find_takes("Ye nahi karta sirf read", words)[0].score >= 0.99

def test_partial_take_below_threshold_is_ignored():
    assert find_takes("one two three four five six seven eight nine ten", W("one", "two", "three")) == []

def test_span_pads_but_never_crosses_neighbours():
    words = [Word("a", 0.0, 0.4), Word("b", 0.45, 0.9), Word("c", 0.95, 1.3)]
    take = Take(1, 1, 0.45, 0.9, 1.0)
    assert span(take, words) == (0.4, 0.95)
    assert span(take, words, nudge_in=-0.1, nudge_out=0.1) == (0.4, 0.95)
    assert span(Take(0, 0, 0.0, 0.4, 1.0), words) == (0.0, 0.45)
```

  - `test_normalize`:
    - `normalize("Nahin, MCP!") == ["nahi", "mcp"]`
    - `normalize("aaj") == normalize("aj")`
    - `normalize("theek") == normalize("thik")`
- [ ] **Step 2:** Run `pytest tests/test_raw_match.py -q`. Expected: FAIL (the module doesn't exist).
- [ ] **Step 3:** Implement it.
  - **`normalize`:** lowercase, strip non-letters and non-digits, then collapse `aa→a`, `ee→i`, `oo→u`, `w→v`, and drop a final `n` after `i`, `e` or `a` (so nahin→nahi). The exact list is left to tuning in Task 4.
  - **Token equality:** equal after normalizing, or `difflib.SequenceMatcher(None, a, b).ratio() >= 0.8`.
  - **`find_takes`:**
    - Slide a window of up to `len(line_tokens) * 1.5 + 2` words over the transcript.
    - Score each window: the longest common subsequence (LCS) under token equality, divided by `len(line_tokens)`.
    - Keep windows scoring at least `min_cover`, trimmed to their first and last matched word.
    - Drop overlaps, keeping the higher score.
    - Return them in time order.
  - **`span`:**
    - Start = `max(take.start - pad + nudge_in, previous word's end)`. End = `min(take.end + pad + nudge_out, next word's start)`.
    - Clamp at 0, and at the last word's end plus `pad` when there's no next word.
- [ ] **Step 4:** Run `pytest -q`. Expected: all pass.
- [ ] **Step 5:** Commit `Match script lines to takes`.

### Task 4: GATE: check the matcher on a real recording

**Files:**
- Modify: `cli.py` (add a `raw-check` command)

**Interfaces:**
- Consumes: `words_for`, `match_script`, `pick`, `span`.
- Produces: `python cli.py raw-check <recording> <script-id>`. For each part it prints: the part's name and text, each take as `[start–end] score` with the transcript words inside it (the default marked `*`), or `⚠ not found`.

- [ ] **Step 1:** Add the command. It uses `library.load_scripts()` to find the script and builds the parts list in the same order as `make_reel`: hook, lines, cta.
- [ ] **Step 2:** Rohan records the MCP script (30–45 s, with sound) and says at least one line twice. Run `raw-check` on it.
- [ ] **Step 3:** Tune the `normalize` rules and `min_cover` until every spoken line is found and repeats pick the last take. Add each spelling fix as a `test_normalize` case.
- [ ] **Step 4: STOP.** Show Rohan the `raw-check` output. Continue only after he agrees the matches are right.
- [ ] **Step 5:** Commit `Add raw-check and tune matching on a real recording`.

### Task 5: Raw render path and the three layouts

**Files:**
- Create: `core/raw/layouts.py`, `core/raw/render.py`, `tests/test_raw_render.py`
- Modify:
  - `core/render.py`: branch in `make_reel`, and add `"raw_takes"` to `PER_PART`
  - `core/style.py`: add `"mode", "recording", "facecam", "facecam_offset", "layout", "raw_takes"` to `STYLE_KEYS`

**Interfaces:**
- Consumes: `words_for`, `match_script`, `pick`, `span`, `NoSpeech`.
- Produces:
  - `LAYOUTS = ("voice", "split", "screen", "me")`. "voice" (My voice) cuts only audio; the visuals come from faceless mode's `visuals.pick` for the kept parts.
  - `video_filter(layout: str, has_facecam: bool) -> str`: an FFmpeg `filter_complex` that outputs `[v]` at 1080×1920. Input 0 is the recording, and input 1 is the face cam for split.
  - `make_raw(script: dict, cfg: dict, work: str, log) -> tuple[str, list[tuple[float, float]], list[dict], str | None, list[int]]`: returns `(voice_wav, seg_times, words, base_mp4, kept)`. `base_mp4` is None for "voice". `kept` lists the part indices that were found, so per-part settings and backgrounds stay with their part. Words use ReelMaker's shape: `{"text", "start", "end", "seg"}`.
  - The style shape: `raw_takes[i] = {"take": int | None, "in": float, "out": float}`. A missing entry means `{"take": None, "in": 0, "out": 0}`.

- [ ] **Step 1:** Write these tests, using `tests/media.make_clip` and a fake `words_for` via monkeypatch:
  - `test_make_raw_cuts_chosen_takes_in_order`: a 6 s clip, fake words for two parts, and part 0 said twice. Assert:
    - `seg_times` are contiguous from 0
    - `base.mp4` probes as 1080×1920, and its duration equals `voice.wav`'s within 0.1 s
    - the words' `seg` values are `[0…, 1…]`
    - part 0 uses the second take
  - `test_unmatched_part_is_skipped_and_logged`: the log contains `⚠` and the part's text.
  - `test_no_part_found_raises`: a `RuntimeError` saying no script line was found.
  - `test_each_layout_renders`: parametrize over `LAYOUTS`. The recording path is `tmp_path / "Rohan's take 1.mkv"`. Split gets a face cam clip 2 s shorter than the recording, with `facecam_offset=1.0`.
  - `test_faceless_path_untouched`: a script without `mode` calls `tts.make_voice` (monkeypatched sentinel) and never imports `core.raw`.
- [ ] **Step 2:** Run `pytest tests/test_raw_render.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement it.
  - **Cutting:** each piece is cut from one FFmpeg call with both audio and video, using the same `-ss` and `-t` (Review Focus 5):
    - audio to a 44.1 kHz mono wav
    - video through `video_filter` with `ff.video_codec_args(enc, final=False, q=q)`
  - **Joining:** pieces are concatenated into `voice.wav` and `base.mp4`, as `make_voice` and `make_reel` already do.
  - **Word times:** shift each piece's words to the reel's timeline.
  - **Caption spelling (Rohan, 2026-12-04):** the words handed to captions use the script's spelling. Script words matched to a transcript word take that word's times. Unmatched script words share the time between their matched neighbours evenly. Transcript words inside the take that match no script word are dropped from captions.
  - Test `test_captions_use_script_spelling`: the transcript reads `NCP ek standard plug` for the script line `MCP ek standard plug`, and the caption words are `MCP ek standard plug` at the transcript's times.
  - **Layout filters:**
    - **split:** the recording scaled to cover 1080×1152 and centre-cropped on top. The face cam is scaled to cover 1080×768, centre-cropped, placed below, and started at `facecam_offset`, with `tpad=stop_mode=clone:stop=-1` so it holds its last frame (Review Focus 4).
    - **screen:** blurred cover background plus the recording fitted to the width (the same idea as `_segment_clip`'s blur branch).
    - **me:** scale to cover, then centre-crop to 1080×1920.
  - **`make_reel` branch:** when `cfg.get("mode") == "raw"`, call `make_raw` instead of `tts.make_voice` plus `visuals.pick` and the segment loop. `total = ff.duration(voice)`, and the rest is unchanged.
- [ ] **Step 4:** Run `pytest -q`. Expected: all pass.
- [ ] **Step 5:** Commit `Render raw footage reels in three layouts`.

### Task 6: Create page controls

**Files:**
- Modify: `gui/page_create.py`
- Create: `core/raw/status.py`, `tests/test_raw_status.py`

**Interfaces:**
- Consumes: `words_for`, `match_script`, `pick`, `span`, `LAYOUTS`, `SpeechEngineMissing`, `NoSpeech`.
- Produces: `frame_status(takes: list[Take], choice: int | None) -> str`. It returns `"⚠ not found"`, `"take found"`, or `"take N of M"`.

- [ ] **Step 1:** Write `test_frame_status`:
  - `[]` → `"⚠ not found"`
  - one take → `"take found"`
  - two takes and `None` → `"take 2 of 2"`
  - two takes and `0` → `"take 1 of 2"`
- [ ] **Step 2:** Run it (FAIL), implement it, run it again (PASS).
- [ ] **Step 3:** Add the UI to `page_create.py`, following its existing widgets (`Seg`, `Card`, `Btn`, `label`):
  - **Header:** a `Seg` with Faceless | Raw footage. It writes `style["mode"]` (`None` for faceless).
  - **Raw mode, Look column:** a Recording card with the file, optional face cam, layout (Split / Screen + face / Me), and the face cam offset (−/+ 0.1 s, shown only for split). Voice and background controls are hidden.
  - **After a recording is picked:** transcribe in a background thread (as `make` already runs renders off the UI thread), with a "Reading your recording…" label. Then each storyboard frame shows `frame_status`. A `NoSpeech` or `SpeechEngineMissing` message shows on the card.
  - **Part editor, raw mode:** the matched words, the takes as radio buttons, ▶ Play (via the existing preview path, `make_preview`), and Start/End −/+ in 0.1 s steps, saved to `style["raw_takes"][i]`.
  - **Make reel:** while any part shows ⚠, it asks "N lines weren't found and will be left out. Make the reel anyway?"
- [ ] **Step 4:** Check it by hand: run `.venv\Scripts\python app.py`.
  - Make one faceless reel. It's unchanged.
  - Make the MCP raw reel in each layout. Switch a take, nudge an edge, Make.
  - Check that `output\` gets the `.mp4`, `.txt` and `.srt`.
- [ ] **Step 5:** Commit `Add raw footage mode to the Create page`.

### Task 7: Downloads item and docs

**Files:**
- Modify: `core/downloads.py`, `gui/page_downloads.py`, `README.md`, `docs/CAPABILITIES.md`

- [ ] **Step 1:** Add a download item `{"id": "raw", "name": "Raw footage (speech engine + model)", "size": "≈ 1.7 GB", "group": "Raw footage"}`.
  - **Installing:** runs `sys.executable -m pip install -r requirements-raw.txt`, then loads `WhisperModel("large-v3-turbo")` once so the model downloads.
  - **When installed:** `faster_whisper` is importable.
  - **In the frozen exe:** the item says "Needs the ReelBot.bat version" and is disabled.
- [ ] **Step 2:** Add the docs:
  - **README:** a short "Raw footage" section covering: record yourself reading the script (OBS: mic on; for split, also record the webcam as its own file), pick the layout, check the frames, Make.
  - **CAPABILITIES:** move "uses your own voice recording" out of the "does NOT do" list.
- [ ] **Step 3:** Run `pytest -q` (all pass). Then commit `Document raw footage mode and add its download`.
