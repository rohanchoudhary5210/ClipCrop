"""Facebook Page Reels upload via the Graph API (publish now or schedule)."""
import datetime
import os
import re

import requests

from . import library


def _tz(offset):
    sign = -1 if offset.startswith("-") else 1
    h, m = offset.lstrip("+-").split(":")
    return datetime.timezone(sign * datetime.timedelta(hours=int(h), minutes=int(m)))


def check_times(times, offset):
    """ValueError when these posting times or this timezone could not be used."""
    if not times or not all(re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", t) for t in times):
        raise ValueError("post times must look like 13:00, 19:30")
    if not re.fullmatch(r"[+-]?(0?\d|1[0-4]):[0-5]\d", offset):
        raise ValueError("the timezone must look like +05:30")


def next_slots(n, cfg, taken):
    """Next n free posting times (from post_times), at least 20 minutes from now."""
    up = cfg["upload"]
    tz = _tz(up.get("timezone_offset", "+05:30"))
    now = datetime.datetime.now(tz) + datetime.timedelta(minutes=20)
    times = sorted(up.get("post_times") or ["19:30"])
    slots, day = [], now.date()
    while len(slots) < n:
        for t in times:
            hh, mm = map(int, t.split(":"))
            dt = datetime.datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz)
            if dt > now and int(dt.timestamp()) not in taken:
                slots.append(dt)
                if len(slots) == n:
                    break
        day += datetime.timedelta(days=1)
    return slots


def test_connection(secrets, cfg):
    v = cfg["upload"].get("graph_version", "v21.0")
    r = requests.get(f"https://graph.facebook.com/{v}/{secrets['fb_page_id']}",
                     params={"fields": "name"}, timeout=30,  # the token in the address would show in error messages
                     headers={"Authorization": f"Bearer {secrets['fb_page_token'].strip()}"})
    if r.status_code != 200:
        raise RuntimeError(r.json().get("error", {}).get("message", r.text))
    return r.json().get("name")


def upload_reel(path, caption, secrets, cfg, when=None, log=print):
    v = cfg["upload"].get("graph_version", "v21.0")
    page, token = secrets["fb_page_id"].strip(), secrets["fb_page_token"].strip()
    if not page or not token:
        raise RuntimeError("Set fb_page_id and fb_page_token in Settings first.")
    base = f"https://graph.facebook.com/{v}/{page}/video_reels"

    # 1. start
    r = requests.post(base, data={"upload_phase": "start", "access_token": token}, timeout=60)
    if r.status_code != 200:
        raise RuntimeError("start failed: " + r.text)
    vid = r.json()["video_id"]
    upload_url = r.json().get("upload_url") or f"https://rupload.facebook.com/video-upload/{v}/{vid}"

    # 2. upload bytes
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        r = requests.post(upload_url, data=f, timeout=600, headers={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)})
    if r.status_code != 200:
        raise RuntimeError("upload failed: " + r.text)

    # 3. finish (publish or schedule)
    data = {"upload_phase": "finish", "video_id": vid, "description": caption, "access_token": token}
    if when:
        data.update(video_state="SCHEDULED", scheduled_publish_time=str(int(when.timestamp())))
    else:
        data["video_state"] = "PUBLISHED"
    r = requests.post(base, data=data, timeout=60)
    if r.status_code != 200 or not r.json().get("success", True):
        raise RuntimeError("finish failed: " + r.text)
    return vid


def ready(ids, state):
    """Those of ids that can go to Facebook: made, not uploaded yet, and the video is still there."""
    return [i for i in ids if state.get(i, {}).get("status") == "made" and os.path.exists(state[i].get("video", ""))]


def upload_pending(ids, cfg, secrets, log=print):
    """Upload/schedule every 'made' reel in ids."""
    mode = cfg["upload"].get("mode", "schedule")
    if mode == "manual":
        log("Upload mode is 'manual': reels are in the output folder - schedule them in Meta Business Suite.")
        return
    state = library.load_state()
    todo = ready(ids, state)
    if not todo:
        log("Nothing to upload (make reels first).")
        return
    taken = {s.get("scheduled_ts") for s in state.values() if s.get("scheduled_ts")}
    slots = next_slots(len(todo), cfg, taken) if mode == "schedule" else [None] * len(todo)
    for sid, when in zip(todo, slots):
        video = state[sid]["video"]
        txt = video[:-4] + ".txt"
        caption = open(txt, encoding="utf-8").read().strip() if os.path.exists(txt) else ""
        label = when.strftime("%a %d %b %H:%M") if when else "now"
        log(f"[{sid}] uploading ({label})...")
        try:
            fb_id = upload_reel(video, caption, secrets, cfg, when, log)
            library.set_state(sid, status="uploaded", fb_video_id=fb_id,
                              scheduled_ts=int(when.timestamp()) if when else None,
                              scheduled_for=label, error="")
            log(f"[{sid}] uploaded, FB video id {fb_id}")
        except Exception as e:
            library.set_state(sid, error=str(e)[:400])
            log(f"[{sid}] upload FAILED: {e}")
