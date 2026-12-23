"""The tutorial: walks through the real pages and leaves everything as it was."""
import yaml

from core import paths
from gui import tutorial


def _lay_out(window, size="1360x860"):
    """Widgets only get their real places in a mapped window: map it, but fully transparent."""
    window.attributes("-alpha", 0.0)
    window.geometry(size)
    window.deiconify()
    window.update()


def _walk(window):
    t = window.start_tutorial()
    seen = []
    for _ in tutorial.STEPS:
        window.update()
        seen.append((window._page, t.title.cget("text"), t.target))
        t.next()
    return t, seen


def test_every_step_opens_its_page_and_points_at_something_there(window):
    _lay_out(window)
    t, seen = _walk(window)
    assert [p for p, _, _ in seen] == [s.page for s in tutorial.STEPS]
    assert len({title for _, title, _ in seen}) == len(tutorial.STEPS)
    for page, title, target in seen:
        assert target is None or target.winfo_width() > 1, title
    assert sum(target is not None for _, _, target in seen) >= len(tutorial.STEPS) - 2  # only hello and goodbye point nowhere
    assert not t.card.winfo_exists()  # after the last step it is gone


def test_back_goes_one_step_back(window):
    t = window.start_tutorial()
    t.next()
    second = t.title.cget("text")
    t.next()
    t.back()
    assert t.title.cget("text") == second
    t.back()
    t.back()  # already at the first step
    assert t.i == 0


def test_it_leaves_his_page_mode_and_request_as_they_were(window):
    window.show("batch")
    page = window.pages["prompt"]
    page.request.set("5 reels about space")
    page.show_tab("copy")
    _walk(window)
    assert (window._page, page.mode.get(), page.request.get(), page.tab.get()) == ("batch", "ai", "5 reels about space", "copy")


def test_it_opens_by_itself_only_the_first_time(window):
    window._first_tutorial()
    assert window.tutorial is not None
    window.tutorial.close()
    with open(paths.CONFIG, encoding="utf-8") as f:
        assert yaml.safe_load(f)["tutorial_seen"] is True
    window._first_tutorial()
    assert window.tutorial is None


def test_starting_it_twice_shows_one_card(window):
    first = window.start_tutorial()
    second = window.start_tutorial()
    window._first_tutorial()  # its timer goes off when he already started it himself
    assert window.tutorial is second
    assert not first.card.winfo_exists() and second.card.winfo_exists()


def test_the_card_never_covers_what_it_points_at(window):
    _lay_out(window, "1180x740")  # the smallest window
    t = window.start_tutorial()
    for step in tutorial.STEPS:
        window.update()
        t.place()
        window.update()
        c, x = t.card, t.target
        assert 0 <= c.winfo_x() and c.winfo_x() + c.winfo_width() <= window.winfo_width(), step.title
        assert 0 <= c.winfo_y() and c.winfo_y() + c.winfo_height() <= window.winfo_height(), step.title
        if x is not None and not step.big:
            ax, ay = x.winfo_rootx() - window.winfo_rootx(), x.winfo_rooty() - window.winfo_rooty()
            apart = (c.winfo_x() >= ax + x.winfo_width() or c.winfo_x() + c.winfo_width() <= ax
                     or c.winfo_y() >= ay + x.winfo_height() or c.winfo_y() + c.winfo_height() <= ay)
            assert apart, step.title
        t.next()
