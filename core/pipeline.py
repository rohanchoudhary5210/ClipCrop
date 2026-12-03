"""Batch helpers shared by the app and the command line."""
from . import config, library, render, uploader


def make_many(ids, log=print, stop=lambda: False):
    cfg, sec = config.load_config(), config.load_secrets()
    scripts = {s["id"]: s for s in library.load_scripts()}
    done = 0
    for sid in ids:
        if stop():
            log("Stopped.")
            break
        s = scripts.get(sid)
        if not s:
            continue
        try:
            render.make_reel(s, cfg, sec, log)
            done += 1
        except Exception as e:
            library.set_state(sid, status="failed", error=str(e)[:400])
            log(f"[{sid}] FAILED: {e}")
    log(f"Finished: {done}/{len(ids)} reels made.")


def new_ids():
    st = library.load_state()
    return [s["id"] for s in library.load_scripts() if library.get_status(st, s["id"]) in ("new", "failed")]


def made_ids():
    st = library.load_state()
    return [s["id"] for s in library.load_scripts() if library.get_status(st, s["id"]) == "made"]


def upload_many(ids, log=print):
    uploader.upload_pending(ids, config.load_config(), config.load_secrets(), log)
