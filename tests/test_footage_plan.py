"""Edit footage: what the AI's plan becomes, without making a video."""
import pytest

from core.footage import plan, templates

CLIPS = [{"n": 1, "file": "a.mp4", "seconds": 10.0, "w": 1920, "h": 1080, "fps": 30.0, "sound": True, "photo": False, "light": 0.4},
         {"n": 2, "file": "b.mp4", "seconds": 6.0, "w": 1080, "h": 1920, "fps": 120.0, "sound": False, "photo": False, "light": 0.4},
         {"n": 3, "file": "c.jpg", "seconds": 0.0, "w": 4000, "h": 3000, "fps": 0.0, "sound": False, "photo": True, "light": 0.4}]
BEATS = [0.1 + 0.5 * i for i in range(200)]  # 120 a minute


def _shots(*shots, music=True, **more):
    return plan.shots({"shots": list(shots), "music_start": 10.0, **more}, CLIPS, BEATS if music else None)


def test_cuts_land_on_the_beats_of_the_music():
    got = _shots({"clip": 1, "from": 1, "beats": 4}, {"clip": 2, "from": 0, "beats": 2}, {"clip": 1, "from": 5, "beats": 1.5})
    assert [s["frames"] for s in got["shots"]] == [60, 30, 22]
    assert got["music_start"] == pytest.approx(10.1)  # the beat nearest to what was asked


def test_a_length_in_seconds_and_then_back_on_the_beat():
    got = _shots({"clip": 1, "from": 0, "seconds": 1.3}, {"clip": 2, "from": 0, "beats": 2})
    assert got["shots"][0]["frames"] == 39
    assert sum(s["frames"] for s in got["shots"]) % 15 in (0, 7, 8)  # on a beat or halfway between two


def test_frames_never_drift_away_from_the_beats():
    beats = [i * 0.4637 for i in range(300)]
    got = plan.shots({"shots": [{"clip": 1, "from": 0, "beats": 1}] * 60, "music_start": 0}, CLIPS, beats)
    assert sum(s["frames"] for s in got["shots"]) == round(60 * 0.4637 * plan.FPS)


def test_what_cannot_work_is_said_in_words():
    with pytest.raises(plan.Wrong) as e:
        _shots({"clip": 9, "from": 0, "beats": 2}, {"clip": 1, "from": 9.5, "beats": 4}, {"clip": 1, "from": 0, "beats": 4, "speed": 0.4},
               {"clip": 1, "from": 0}, {"clip": 1, "from": 0, "beats": 1, "cut": "explode"}, {"clip": 1, "from": "x", "beats": 1})
    said = str(e.value)
    for words in ("shot 1: there is no clip 9", "shot 2: clip 1 is 10.0 s long", "shot 3: clip 1 was filmed at 30", "shot 4: give",
                  "shot 5: cut", "shot 6: from"):
        assert words in said


def test_a_clip_filmed_fast_can_be_slowed_down():
    assert _shots({"clip": 2, "from": 0, "beats": 4, "speed": 0.25})["shots"][0]["need"] == pytest.approx(0.5)


def test_beats_need_music_and_the_music_must_be_long_enough():
    with pytest.raises(plan.Wrong, match="no music"):
        _shots({"clip": 1, "from": 0, "beats": 2}, music=False)
    with pytest.raises(plan.Wrong, match="music ends"):
        plan.shots({"shots": [{"clip": 1, "from": 0, "beats": 8}], "music_start": 98}, CLIPS, BEATS)
    assert _shots({"clip": 1, "from": 0, "seconds": 2}, music=False)["shots"][0]["frames"] == 60


def test_a_ramp_needs_as_much_of_the_clip_as_it_shows():
    shot = _shots({"clip": 1, "from": 0, "beats": 4, "speed": 2, "ramp": "fast-slow"})["shots"][0]
    fast = plan.source_time(shot, 1.0)  # after half the shot, more than half the clip's part has gone by
    assert fast / shot["need"] > 0.6
    assert plan.source_time(shot, shot["frames"] / plan.FPS) == pytest.approx(shot["need"], abs=0.02)


def test_a_photo_can_be_any_length():
    assert _shots({"clip": 3, "beats": 8})["shots"][0]["frames"] == 120


def test_the_same_moment_twice_is_mentioned():
    got = _shots({"clip": 1, "from": 1, "beats": 4}, {"clip": 1, "from": 2, "beats": 4})
    assert "shot 2" in got["notes"][0] and "shot 1" in got["notes"][0]


def test_an_empty_or_broken_plan_is_refused():
    for bad in ({}, {"shots": []}, {"shots": "x"}, [], {"shots": [5]}):
        with pytest.raises(plan.Wrong):
            plan.shots(bad, CLIPS, BEATS)


def test_text_stays_as_many_shots_as_asked():
    got = _shots({"clip": 1, "from": 0, "beats": 2, "text": "GOA", "hold": 2}, {"clip": 2, "from": 0, "beats": 2},
                 {"clip": 1, "from": 4, "beats": 2, "text": "Day 1"})
    assert [(t["text"], t["start"], t["end"]) for t in got["texts"]] == [("GOA", 0, 60), ("Day 1", 60, 90)]


# ---- templates ----
def test_the_ready_templates_are_complete():
    ready = templates.ready()
    assert len(ready) >= 6 and len({t["id"] for t in ready}) == len(ready)
    for t in ready:
        assert templates.check(t) == t


def test_a_studied_style_is_kept_and_can_be_deleted(tmp_path, monkeypatch):
    from core import paths
    monkeypatch.setattr(paths, "DATA", str(tmp_path))
    mine = dict(templates.ready()[0], name="Dreamy: Bali / 2026", id="../../evil")
    saved = templates.save(mine)
    assert saved["id"] == "dreamy-bali-2026" and saved["mine"]
    assert templates.get("dreamy-bali-2026")["name"] == "Dreamy: Bali / 2026"
    assert templates.save(mine)["id"] == "dreamy-bali-2026-2"  # never over an older one
    (tmp_path / "templates" / "broken.json").write_text("{", encoding="utf-8")
    assert len(templates.every()) == len(templates.ready()) + 2
    assert templates.save(dict(saved, name="Calm", look="film"), saved["id"])["id"] == saved["id"]  # changed, not a third one
    assert templates.get(saved["id"])["name"] == "Calm" and len(templates.mine()) == 2
    thrown = []
    monkeypatch.setattr(templates.winopen, "recycle", lambda p: thrown.append(p))
    templates.delete("dreamy-bali-2026")
    assert thrown[0].endswith("dreamy-bali-2026.json")
    with pytest.raises(KeyError):
        templates.delete(templates.ready()[0]["id"])


def test_a_half_template_says_what_is_missing():
    with pytest.raises(ValueError, match="story"):
        templates.check({k: v for k, v in templates.ready()[0].items() if k != "story"})
    with pytest.raises(ValueError, match="look"):
        templates.check(dict(templates.ready()[0], look="sparkly"))
