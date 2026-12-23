"""Settings: what he changes is kept, nonsense is refused, and the checks tell the truth."""
import os
import time

import pytest
import yaml

from core import paths, render, style, tts, uploader
from gui.common import values_from

PIPER = {"tts_engine": "piper", "piper_exe": "none/piper.exe", "piper_model": "none/x.onnx", "voice": "en-IN-NeerjaNeural",
         "voice_hi": "hi-IN-SwaraNeural"}


def _saved():
    with open(paths.CONFIG, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _wait(window, done, seconds=8):
    end = time.time() + seconds
    while not done():
        assert time.time() < end, "took too long"
        window.update()
        time.sleep(.01)


def _checks(window):
    page = window.pages["settings"]
    page.check()
    _wait(window, lambda: len(page.checks.winfo_children()) > 1)
    rows = [[w.cget("text") for w in r.winfo_children()] + [r.winfo_children()[0].cget("fg")]
            for r in page.checks.winfo_children()]
    return {name: (detail, colour) for _, name, detail, colour in rows}


# ---- the voice ----
def test_a_missing_offline_voice_falls_back_to_the_online_one_and_says_so():
    log = []
    c = style.effective({"hook": "Hi", "lines": ["there"]}, PIPER, log.append)
    assert (c["tts_engine"], c["voice"]) == ("edge", "en-IN-NeerjaNeural")
    assert "isn't installed" in log[0]


def test_a_missing_offline_voice_speaks_hindi_with_the_hindi_voice():
    c = style.effective({"hook": "नमस्ते दोस्तों"}, PIPER)
    assert (c["tts_engine"], c["voice"]) == ("edge", "hi-IN-SwaraNeural")


def test_an_installed_offline_voice_is_used(tmp_path):
    for f in ("piper.exe", "x.onnx"):
        (tmp_path / f).write_bytes(b"x")
    cfg = dict(PIPER, piper_exe=str(tmp_path / "piper.exe"), piper_model=str(tmp_path / "x.onnx"))
    assert style.effective({"hook": "Hi"}, cfg)["tts_engine"] == "piper"


def test_the_new_reel_form_names_the_voice_that_will_really_speak():
    assert values_from(PIPER)["voice"] == "Neerja · English (India) · female · online"
    assert values_from(dict(PIPER, voice="tools/piper/gone.onnx"))["voice"].endswith("· online")


def test_the_window_says_when_the_chosen_offline_voice_is_missing(window):
    page = window.pages["settings"]
    page.engine.set("piper")
    page.save()
    assert window.sys_rows["voice"][1].cget("text") == "online for now"  # Edge speaks until Piper is there
    assert "isn't installed" in page.engine_note.cget("text")
    page.engine.set("edge")
    page.save()
    assert window.sys_rows["voice"][1].cget("text") == "online"
    assert page.engine_note.cget("text") == ""


@pytest.mark.parametrize("engine,hindi,want", [("sapi", False, "sapi"), ("sapi", True, "edge"), ("piper", False, "edge")])
def test_the_voice_test_uses_the_voice_a_reel_would_use(window, monkeypatch, engine, hindi, want):
    used = []
    monkeypatch.setattr(tts, "test_voice", lambda cfg, *a: used.append(cfg["tts_engine"]) or "x.wav")
    page = window.pages["settings"]
    page.engine.set(engine)
    page.test_voice(hindi)
    _wait(window, lambda: used)
    assert used == [want]


def test_voices_are_listed_by_name_and_saved_by_id(window):
    from gui.page_settings import EN_VOICES, HI_VOICES, PIPER_VOICES
    for names in (EN_VOICES, HI_VOICES, PIPER_VOICES):
        assert len(set(names.values())) == len(names)  # two voices with one name could not be told apart
    page = window.pages["settings"]
    voice = page.vars["piper_model"]
    page.pm.set("Amy · English (US) · female")
    assert voice.get() == "tools/piper/en_US-amy-medium.onnx"
    page.pm.set("Amy · Engl")  # half a name is not a voice
    assert voice.get() == "tools/piper/en_US-amy-medium.onnx"
    page.pm.set("D:/voices/mine.onnx")
    assert voice.get() == "D:/voices/mine.onnx"
    voice.set("tools/piper/en_US-joe-medium.onnx")  # Downloads → Use as default
    assert page.pm.get() == "Joe · English (US) · male"


# ---- saving ----
@pytest.mark.parametrize("key,bad,good,kept", [
    ("caption_size", ["abc", "", "0", "-5", "9999"], "70", 70),
    ("caption_color", ["zzz", "FFF", ""], "#00ff00", "00FF00"),
    ("upload.post_times", ["25:99", "abc", "9", "", "13:00, 7"], "9:15, 21:00", ["9:15", "21:00"]),
    ("upload.timezone_offset", ["0530", "abc", "", "+99:00"], "+01:00", "+01:00")])
def test_a_value_that_would_break_a_reel_is_refused(window, key, bad, good, kept):
    page = window.pages["settings"]
    read = lambda: (_saved()["upload"] if key.startswith("upload.") else _saved())[key.split(".")[-1]]
    page.vars[key].set(good)
    page.save()
    assert read() == kept
    for b in bad:
        page.vars[key].set(b)
        page.save()
        assert read() == kept, b
        assert page.saved.cget("text").startswith("Not saved"), b
    page.vars[key].set(good)
    page.save()
    assert page.saved.cget("text") == "Saved"


def test_a_change_made_just_before_closing_is_kept(window):
    window.pages["settings"].vars["page_name"].set("@last")
    window._on_close()
    assert _saved()["page_name"] == "@last"


# ---- folders ----
def test_a_music_folder_on_a_missing_drive_means_no_music(monkeypatch):
    monkeypatch.setattr(paths, "MUSIC", "Q:/gone")
    assert render._pick_music({}, print) is None


def test_the_setup_check_finishes_and_names_a_missing_folder(window):
    from gui.widgets import C
    window.set_folder("music", "Q:/gone/music")
    detail, colour = _checks(window)["Folders"]
    assert "gone" in detail and colour == C["red"]
    window.set_folder("music", "")
    assert _checks(window)["Folders"][1] == C["green"]


def test_the_setup_check_covers_the_chosen_voice_and_the_studio(window):
    from gui.widgets import C
    window.pages["settings"].engine.set("piper")
    checks = _checks(window)
    assert checks["Piper offline voice"][1] == C["red"]  # chosen, so not "optional"
    assert {"Studio reels", "My face and voice", "AI agent"} <= set(checks)
    window.pages["settings"].engine.set("edge")
    assert _checks(window)["Piper offline voice"][1] == C["amber"]


def test_clearing_temporary_files_counts_only_what_it_deletes(window):
    page = window.pages["settings"]
    os.makedirs(paths.WORK, exist_ok=True)
    os.makedirs(os.path.join(paths.APPDATA, "other"))
    for p, n in ((paths.WORK, 2_000_000), (os.path.join(paths.APPDATA, "other"), 5_000_000)):
        with open(os.path.join(p, "f.bin"), "wb") as f:
            f.write(b"x" * n)
    window.busy = True  # a reel is being made out of these files
    page.clear_temp()
    assert os.path.exists(os.path.join(paths.WORK, "f.bin"))
    window.busy = False
    page.clear_temp()
    assert not os.path.exists(os.path.join(paths.WORK, "f.bin"))
    assert page.temp_lbl.cget("text") == "Freed 2 MB"


# ---- Facebook ----
def test_the_facebook_test_asks_for_the_keys_before_going_online(window, monkeypatch):
    monkeypatch.setattr(uploader, "test_connection", lambda *a: pytest.fail("went online"))
    page = window.pages["settings"]
    page.test_fb()
    assert "API keys" in page.fb_out.cget("text")


@pytest.fixture
def other_fonts_folder(tmp_path):
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "My Own Font.ttf").write_bytes(b"x")
    (tmp_path / "config.yaml").write_text(yaml.safe_dump({"folders": {"fonts": str(tmp_path / "elsewhere")}}))


def test_fonts_from_the_chosen_folder_are_there_after_a_restart(other_fonts_folder, window):
    assert "My Own Font" in window.fonts


def test_missing_folders_are_just_empty(monkeypatch):
    from core import fonts
    from core.studio import server
    for name in ("FONTS", "MUSIC", "MY_CLIPS"):
        monkeypatch.setattr(paths, name, "Q:/gone")
    assert fonts.load_all() == []
    assert server.library()["music"] == []
