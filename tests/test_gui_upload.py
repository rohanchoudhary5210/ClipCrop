"""Upload or schedule: nothing goes to Facebook before he has said yes to exactly those reels."""
import json

import pytest

from core import paths, uploader
from gui import page_batch


@pytest.fixture
def batch(window, monkeypatch, tmp_path):
    """Two finished reels, one whose video is gone, one not made yet."""
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    ids = ("one", "two", "gone", "new")
    with open(paths.LIBRARY, "w", encoding="utf-8") as f:
        json.dump([{"id": i, "hook": f"Hook {i}", "lines": ["a"], "cta": "", "keywords": [], "caption": ""} for i in ids], f)
    with open(paths.STATE, "w", encoding="utf-8") as f:
        json.dump({"one": {"status": "made", "video": str(video)}, "two": {"status": "made", "video": str(video)},
                   "gone": {"status": "made", "video": str(tmp_path / "gone.mp4")}}, f)
    page = window.pages["batch"]
    page.refresh()
    page.asked, page.started = [], []
    page.answer = False
    monkeypatch.setattr(page_batch.messagebox, "askyesno",
                        lambda title, text, **k: page.asked.append((text, k.get("default"))) or page.answer)
    monkeypatch.setattr(window, "run_job", lambda text, fn, ids, *a, **k: page.started.append(list(ids)))
    monkeypatch.setattr(uploader, "upload_reel", lambda *a, **k: pytest.fail("posted"))
    return page


def _mode(window, mode):
    window.pages["settings"].vars["upload.mode"].set(mode)  # saved half a second later, or when it is needed


def test_no_means_nothing_is_posted(window, batch):
    _mode(window, "publish_now")
    batch.upload()
    assert batch.started == []
    assert batch.asked[0][1] == "no"  # pressing Enter by accident is a no


def test_yes_posts_exactly_the_reels_it_named(window, batch):
    _mode(window, "publish_now")
    batch.answer = True
    batch.upload()
    text = batch.asked[0][0]
    assert "2 reels" in text and "now" in text and "Hook one" in text and "Hook two" in text
    assert "Hook gone" not in text and "didn't select" in text
    assert batch.started == [["one", "two"]]


def test_a_selected_reel_is_asked_about_alone(window, batch):
    _mode(window, "schedule")
    batch.tree.selection_set(("two",))
    batch.answer = True
    batch.upload()
    text = batch.asked[0][0]
    assert "1 reel " in text and "13:00, 19:30" in text and "Hook one" not in text and "didn't select" not in text
    assert batch.started == [["two"]]


def test_manual_mode_posts_nothing_so_it_does_not_ask(window, batch):
    _mode(window, "manual")
    batch.upload()
    assert batch.asked == [] and len(batch.started) == 1  # the job only explains what manual means


def test_with_nothing_to_post_it_does_not_ask(window, batch):
    _mode(window, "publish_now")
    batch.tree.selection_set(("new",))
    batch.upload()
    assert batch.asked == []
