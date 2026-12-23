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
