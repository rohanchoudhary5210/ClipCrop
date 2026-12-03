"""Command line (for Windows Task Scheduler):
  python cli.py make      -> make reels for all new scripts
  python cli.py upload    -> upload/schedule all made reels
  python cli.py all       -> both
  python cli.py import week.json -> import scripts from a file
  python cli.py list      -> show scripts and status
  python cli.py raw-check recording.mkv <script-id | script.txt>
                          -> show where each script line was found in a recording
                             (script.txt: one part per line, the first line is the hook)
"""
import sys

from core import library, pipeline

cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
if cmd in ("make", "all"):
    pipeline.make_many(pipeline.new_ids())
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
