"""Command line (for Windows Task Scheduler):
  python cli.py make [script-id ...]
                          -> make reels for all new scripts, or only for these
  python cli.py upload    -> upload/schedule all made reels
  python cli.py all       -> both
  python cli.py import week.json -> import scripts from a file
  python cli.py list      -> show scripts and status
  python cli.py raw-check recording.mkv <script-id | script.txt>
                          -> show where each script line was found in a recording
                             (script.txt: one part per line, the first line is the hook)
  python cli.py timings <script-id | inbox file.json> [out.json]
                          -> make only the voice and save when each part and word is spoken, so a coded
                             animation (Manim / HyperFrames / Remotion) can be made to the exact length
  python cli.py studio-prepare inbox\file.json
                          -> one Studio (HyperFrames) project per script, printed one folder per line
  python cli.py studio-render <studio folder>
                          -> render a Studio project into the output folder
  python cli.py studio-look <studio folder>   check a Studio reel and photograph every scene
  python cli.py sounds            the music and sound effects a Studio reel can use
  python cli.py hear <recording>  what is said in a recording, and how to write a Studio script from it
  Edit footage (docs/studio/FOOTAGE.md): <folder> is the one ClipCrop made for that video
  python cli.py footage-zoom <folder> <clip> <from> <to>   bigger pictures of a part of a clip
  python cli.py footage-hear <folder> <clip>               what is said in a clip, and when
  python cli.py footage-music <music file>                 its beats and loud parts
  python cli.py footage-make <folder>                      make the video of its edit.json
  python cli.py style-keep <folder>                        keep a studied style as a template
"""
import os
import sys

from core import library, pipeline

cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
if cmd in ("make", "all"):
    pipeline.make_many(sys.argv[2:] or pipeline.new_ids())
if cmd in ("upload", "all"):
    pipeline.upload_many(pipeline.made_ids())
if cmd == "import":
    items, errs = library.parse_pasted(open(sys.argv[2], encoding="utf-8").read())
    print(f"Added {library.import_items(items)} scripts.", "Skipped: " + "; ".join(errs) if errs else "")
if cmd == "list":
    st = library.load_state()
    for s in library.load_scripts():
        print(f"{s['id']}  {library.get_status(st, s['id']):9}  {s['hook'][:70]}")
if cmd == "raw-check":
    from core.raw.cache import words_for
    from core.raw.report import parts_of, report_lines
    from core.raw.transcribe import NoSpeech, SpeechEngineMissing

    recording, which = sys.argv[2], sys.argv[3]
    if which.lower().endswith(".txt"):
        rows = [r.strip() for r in open(which, encoding="utf-8").read().splitlines() if r.strip()]
        script = {"hook": rows[0], "lines": rows[1:], "cta": ""}
    else:
        script = next((s for s in library.load_scripts() if s["id"] == which), None)
        if script is None:
            sys.exit(f"No script with id {which}. Run: python cli.py list")
    try:
        words = words_for(recording)
    except (NoSpeech, SpeechEngineMissing) as e:
        sys.exit(str(e))
    print(f"{len(words)} words heard.\n")
    print("\n".join(report_lines(parts_of(script), words, has_cta=bool(script.get("cta")))))
if cmd == "timings":
    import json

    from core import config, render

    cfg, quiet = config.load_config(), lambda m: None
    if sys.argv[2].lower().endswith(".json"):  # an inbox file, before import: one list of parts per script
        items, errs = library.parse_pasted(open(sys.argv[2], encoding="utf-8").read())
        if errs:
            sys.exit("; ".join(errs))
        result = [render.line_timings(dict(it, id=f"timing{n}"), cfg, {}, log=quiet) for n, it in enumerate(items)]
    else:
        script = next((s for s in library.load_scripts() if s["id"] == sys.argv[2]), None)
        if script is None:
            sys.exit(f"No script with id {sys.argv[2]}. Run: python cli.py list")
        result = render.line_timings(script, cfg, {}, log=quiet)
    text = json.dumps(result, ensure_ascii=False, indent=1)
    if len(sys.argv) > 3:
        open(sys.argv[3], "w", encoding="utf-8").write(text)
        print("Saved", sys.argv[3])
    else:
        print(text)

if cmd == "studio-prepare":
    from core import config
    from core.studio import project
    items, errs = library.parse_pasted(open(sys.argv[2], encoding="utf-8").read())
    if errs or not items:
        sys.exit("Can't prepare: " + ("; ".join(errs) or "no scripts in the file"))
    cfg = config.load_config()
    for it in items:
        print(project.prepare(it, cfg, log=lambda m: print(m, file=sys.stderr)))

if cmd == "studio-look":
    from core.studio import project
    sys.stdout.reconfigure(encoding="utf-8")
    print(project.look(os.path.abspath(sys.argv[2])))

if cmd == "hear":
    from core.raw.transcribe import NoSpeech, SpeechEngineMissing
    from core.studio import recording
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(recording.ask_for("", os.path.abspath(sys.argv[2])).strip())
    except (NoSpeech, SpeechEngineMissing) as e:
        sys.exit(str(e))

if cmd == "sounds":
    from core.studio import sounds
    print(sounds.listing())

if cmd == "studio-render":
    from core.studio import project
    print(project.finish(sys.argv[2]))

if cmd.startswith("footage-") or cmd == "style-keep":
    from core import paths
    from core.footage import edit, jobs, media, plan, study
    from core.raw.transcribe import NoSpeech, SpeechEngineMissing
    sys.stdout.reconfigure(encoding="utf-8")
    arg = sys.argv[2:]
    try:
        if cmd == "footage-zoom":
            print(media.zoom(jobs.clip(arg[0], arg[1]), float(arg[2]), float(arg[3]), arg[0], f"zoom-{int(arg[1])}-"))
        if cmd == "footage-hear":
            from core.raw.cache import words_for
            print(jobs.said(words_for(jobs.clip(arg[0], arg[1]))))
        if cmd == "footage-music":
            print(jobs.music(paths.full(arg[0])))
        if cmd == "footage-make":
            got = edit.make(arg[0], log=lambda m: print(m, flush=True))
            print(f"Video: {got['video']} ({got['seconds']:.1f} s)")
            print("\n".join(["Worth a look:"] + got["notes"]) if got["notes"] else "Nothing is shown twice.")
            print("Now look at every shot in it:", ", ".join(got["pictures"]))
        if cmd == "style-keep":
            print("Kept as the template", study.keep(arg[0])["name"])
    except plan.Wrong as e:
        sys.exit(f"The plan can't work yet:\n{e}")
    except (RuntimeError, OSError, ValueError, IndexError, NoSpeech, SpeechEngineMissing) as e:
        sys.exit(f"{type(e).__name__}: {e}")
