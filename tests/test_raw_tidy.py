"""Umms and long pauses are cut out of a recording; what he really said never is."""
import numpy as np
import pytest

from core import ff
from core.raw import tidy
from core.raw.match import Take
from core.raw.transcribe import SAMPLE_RATE, Word


def _tidy(part, words, sounds, start=None, end=None):
    words = [Word(*w) for w in words]
    start, end = words[0].start if start is None else start, words[-1].end if end is None else end
    return tidy.spans(start, end, Take(0, len(words) - 1, start, end, 1.0), part, words, sounds)


def _near(got, want):
    assert len(got) == len(want) and all(g == pytest.approx(w, abs=0.011) for g, w in zip(got, want)), got


def test_a_long_pause_gets_short_even_when_the_next_word_hides_it():
    # Whisper lets "ye" start right after "ne", though he says it 1.5 s later
    _near(_tidy("ne ye chuna", [("ne", 6.4, 6.9), ("ye", 6.9, 8.3), ("chuna", 8.3, 8.7)], [(6.4, 6.65), (8.15, 8.7)]),
          [(6.4, 6.8), (8.0, 8.7)])


def test_a_short_pause_stays():
    assert _tidy("ek do", [("ek", 0, 1), ("do", 1, 2)], [(0, .8), (1.2, 2)]) == [(0, 2)]


@pytest.mark.parametrize("said", ["umm", "Ummm,", "uh", "Hmm...", "aa", "aah", "mmm", "erm"])
def test_an_umm_goes_with_the_quiet_around_it(said):
    _near(_tidy("mein ray", [("mein", 3.4, 4.5), (said, 4.5, 5.2), ("re", 5.2, 5.9)], [(3.4, 4.5), (4.7, 5.3), (5.6, 5.9)]),
          [(3.4, 4.65), (5.45, 5.9)])


def test_an_umm_close_to_the_words_leaves_nothing_of_itself():
    _near(_tidy("mein ray", [("mein", 3.4, 4.5), ("umm", 4.5, 5.2), ("re", 5.2, 5.9)], [(3.4, 4.5), (4.55, 5.15), (5.2, 5.9)]),
          [(3.4, 4.55), (5.15, 5.9)])


def test_a_word_of_the_script_is_never_an_umm():
    said = [("it's", 0, .5), ("a", .5, 1), ("tool", 1, 1.5)]
    assert _tidy("It's a tool", said, [(0, .4), (.6, .8), (1.1, 1.5)]) == [(0, 1.5)]
    assert _tidy("Hmm, a tool", [("Hmm,", 0, .5), ("a", .5, 1), ("tool", 1, 1.5)], [(0, .4), (.6, .8), (1.1, 1.5)]) == [(0, 1.5)]


def test_an_umm_that_runs_into_a_word_is_left_alone():
    assert _tidy("naam ye", [("naam", 0, .9), ("a", .9, 1.1), ("ye", 1.1, 2)], [(0, 2)]) == [(0, 2)]


def test_a_sound_nobody_can_name_stays():
    """The speech engine can miss a word: a sound it has no word for may be one."""
    _near(_tidy("ek do", [("ek", 0, 1), ("do", 3, 4)], [(0, 1), (1.9, 2.2), (3, 4)]), [(0, 1.15), (1.75, 2.35), (2.85, 4)])


def test_quiet_before_and_after_a_line_goes_and_so_does_the_end_of_the_line_before():
    # the line's first word seems to start at 8.66, with the last bit of the line before; he says it at 9.5
    _near(_tidy("kyonki naam", [("kyonki", 8.66, 9.84), ("naam", 9.84, 11.6)], [(8.1, 8.75), (9.5, 10.9)], end=11.68), [(9.35, 11.05)])


def test_a_last_word_that_goes_on_after_its_time_is_not_cut_short():
    # his "2024.": heard until 28.67, but he says "four" until 29.05
    _near(_tidy("in 2024", [("in", 27.0, 27.3), ("2024.", 27.9, 28.67)], [(27.0, 27.4), (27.8, 29.05)], end=28.75), [(27.0, 29.2)])
    _near(_tidy("in 2024", [("in", 27.0, 27.3), ("2024.", 27.9, 28.67)], [(27.0, 27.4), (27.8, 40.0)], end=28.75), [(27.0, 29.35)])  # a fan


def test_a_longer_end_stops_before_the_next_line():
    words = [Word("ek", 0.0, 0.5), Word("do", 0.9, 1.4)]
    take = Take(0, 0, 0.0, 0.5, 1.0)
    _near(tidy.spans(0.0, 0.58, take, "ek", words, [(0.0, 1.4)]), [(0.0, 0.82)])


def test_only_quiet_heard_means_nothing_is_cut():
    assert _tidy("ek do", [("ek", 0, 1), ("do", 1, 2)], []) == [(0, 2)]


def _wave(monkeypatch, *pieces):
    """pieces: (seconds, loudness)"""
    rng = np.random.default_rng(1)
    wave = np.concatenate([rng.normal(0, a, int(s * SAMPLE_RATE)) for s, a in pieces])
    monkeypatch.setattr(tidy, "load_audio", lambda path: wave.astype(np.float32))
    return tidy.sounds("x")


@pytest.mark.parametrize("room", [0.00001, 0.001, 0.01])
def test_sounds_are_found_in_a_quiet_and_in_a_noisy_room(monkeypatch, room):
    _near(_wave(monkeypatch, (1, room), (1, .1), (.6, room), (.02, .1), (.6, room), (1.5, .1), (.05, room), (.5, .1), (1, room)),
          [(1, 2), (3.22, 5.27)])  # the click is no sound, and a dip inside a word is no pause


def test_no_cuts_where_speech_cannot_be_told_from_the_noise(monkeypatch):
    assert _wave(monkeypatch, (2, .03), (2, .05), (2, .03)) == []
    assert _wave(monkeypatch, (3, .1)) == [] == _wave(monkeypatch, (3, 0)) == _wave(monkeypatch, (0, 0))


# ---- in a reel ----
WORDS = [Word("ek", 0.5, 1.0), Word("umm", 1.0, 1.9), Word("do", 1.9, 4.6), Word("teen", 4.6, 5.0), Word("bas", 5.5, 6.0)]


@pytest.fixture
def raw(monkeypatch, tmp_path):
    from core.raw import render as rr
    from tests.media import make_clip
    monkeypatch.setattr(rr, "words_for", lambda path: WORDS)
    rec = make_clip(tmp_path / "me.mkv", seconds=7, tone_segments=[(.5, 1), (1.3, 1.8), (4.2, 5), (5.5, 6)])
    (tmp_path / "work").mkdir()

    def make(layout, **cfg):
        said = []
        script = {"hook": "Ek do teen", "lines": ["Bas"], "cta": ""}
        got = rr.make_raw(script, {"recording": str(rec), "layout": layout, "quality": "standard", "encoder": "libx264", **cfg},
                          str(tmp_path / "work"), said.append)
        return (*got, " ".join(said))
    return make


def test_the_reel_gets_shorter_and_everything_stays_together(raw):
    voice, times, words, base, kept, said = raw("me")
    # [.42 .. 1.15] and [4.05 .. 5.08] of the first line, [5.42 .. 6.08] of the second
    assert ff.duration(voice) == pytest.approx(.73 + 1.03 + .66, abs=.08)
    assert abs(ff.duration(voice) - ff.duration(base)) < .005 and kept == [0, 1] and len(times) == 2
    assert times[1][0] == times[0][1] == pytest.approx(1.76, abs=.06)
    at = {w["text"]: w for w in words}
    assert list(at) == ["Ek", "do", "teen", "Bas"]
    assert at["do"]["start"] == pytest.approx(.73, abs=.05) and at["teen"]["start"] == pytest.approx(.73 + .55, abs=.05)
    assert at["Bas"]["start"] == pytest.approx(times[1][0] + .08, abs=.03) and at["Bas"]["seg"] == 1
    assert "3.0 s" in said or "2.9 s" in said


@pytest.mark.parametrize("layout, cfg", [("screen", {}), ("me", {"raw_tidy": False}), ("voice", {"raw_tidy": False})])
def test_a_screen_recording_or_his_wish_keeps_the_pauses(raw, layout, cfg):
    voice, *_ = raw(layout, **cfg)
    assert ff.duration(voice) == pytest.approx(4.66 + .66, abs=.08)


def test_a_word_hidden_in_a_cut_pause_still_gets_its_caption(raw, monkeypatch):
    from core.raw import render as rr
    heard = [Word("ek", 0.5, 1.0), Word("do", 1.4, 2.4), Word("teen", 2.4, 5.0), Word("bas", 5.5, 6.0)]  # he says "do" at 4.2
    monkeypatch.setattr(rr, "words_for", lambda path: heard)
    _, _, words, *_ = raw("voice")
    assert [w["text"] for w in words] == ["Ek", "do", "teen", "Bas"]
    assert all(a["start"] < a["end"] <= b["start"] + 1e-6 for a, b in zip(words, words[1:]))


def test_an_edge_he_set_himself_stays(raw):
    voice, *_ = raw("voice", raw_takes=[{"take": None, "in": -.3, "out": 0}, {}])
    assert ff.duration(voice) == pytest.approx(.73 + .3 + 1.03 + .66, abs=.08)


def test_lips_do_not_drift_over_many_cuts(monkeypatch, tmp_path):
    from core.raw import render as rr
    from tests.media import make_clip
    tones = [(round(k * 1.017, 3), round(k * 1.017 + .4, 3)) for k in range(12)]  # never on a whole frame
    monkeypatch.setattr(rr, "words_for", lambda path: [Word(f"w{k}", s, e) for k, (s, e) in enumerate(tones)])
    rec = make_clip(tmp_path / "me.mkv", seconds=13, tone_segments=tones)
    (tmp_path / "work").mkdir()
    script = {"hook": " ".join(f"w{k}" for k in range(12)), "lines": [], "cta": ""}
    voice, _, _, base, _ = rr.make_raw(script, {"recording": str(rec), "layout": "me", "quality": "standard", "encoder": "libx264"},
                                       str(tmp_path / "work"), print)
    assert abs(ff.duration(voice) - ff.duration(base)) < .005 and ff.duration(voice) == pytest.approx(12 * .4 + 11 * .3, abs=.35)


def test_a_misheard_first_or_last_word_is_not_lost_behind_an_umm():
    from core.raw.match import find_takes
    said = ["NCP", "umm,", "servers", "ghar", "par", "kaise", "banate", "uh", "hein"]
    words = [Word(w, 1 + n * .3, 1.3 + n * .3) for n, w in enumerate(said)]
    (take,) = find_takes("MCP servers ghar par kaise banate hain", words)
    assert (take.first, take.last) == (0, len(said) - 1)
