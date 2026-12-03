"""Command line (for Windows Task Scheduler):
  python cli.py make      -> make reels for all new scripts
  python cli.py upload    -> upload/schedule all made reels
  python cli.py all       -> both
  python cli.py import week.json -> import scripts from a file
  python cli.py list      -> show scripts and status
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
