"""A reel in which several people talk: each part can have its own voice, pitch and spelling for the voice."""
import pytest

from core import library, paths, presets, render, tts
from core.style import effective

CFG = {"tts_engine": "edge", "voice": "hi-IN-MadhurNeural", "voice_rate": "+10%"}


@pytest.fixture
def spoken(monkeypatch, tmp_path):
    """What the Edge voice was asked to say; every word takes half a second."""
    asked = []

    def edge(text, out, voice, rate, pitch="+0Hz"):
        asked.append((text, voice, rate, pitch))
        return [{"text": w.strip("!?.,"), "start": i / 2, "end": i / 2 + 0.4} for i, w in enumerate(text.split())]

    monkeypatch.setattr(tts, "_edge", edge)
    monkeypatch.setattr(tts.ff, "run", lambda *a, **k: None)
    monkeypatch.setattr(tts.ff, "duration", lambda p: 2.0)
    return lambda segments, **style: (tts.make_voice(segments, str(tmp_path), dict(CFG, **style), str(tmp_path)), asked)


def test_each_part_has_its_own_voice_and_pitch(spoken):
    _, asked = spoken(["Ruk!", "Kab tak?", "Haan."], voices=["hi-IN-SwaraNeural", ""], pitches=["", 15, -20])
    assert [a[1:] for a in asked] == [("hi-IN-SwaraNeural", "+10%", "+0Hz"), ("hi-IN-MadhurNeural", "+10%", "+15Hz"),
                                      ("hi-IN-MadhurNeural", "+10%", "-20Hz")]


def test_the_voice_reads_its_own_spelling_and_the_words_stay_as_written(spoken):
    (_, _, words), asked = spoken(["500 kat gaye!", "Kab tak?"], say=["500 कट गए!", ""])
    assert [a[0] for a in asked] == ["500 कट गए!", "Kab tak?"]
    assert [(w["text"], w["start"]) for w in words] == [("500", 0), ("kat", 0.5), ("gaye!", 1), ("Kab", 2), ("tak", 2.5)]


def test_words_the_voice_joined_or_split_keep_their_place():
    said = [{"text": "500 कट", "start": 0, "end": 1}, {"text": "ऑटो", "start": 1, "end": 1.5}, {"text": "रिवर्सल", "start": 1.5, "end": 2}]
    got = tts.as_written("500 kat auto-reversal.", "500 कट ऑटो-रिवर्सल।", said)
    assert got == [{"text": "500", "start": 0, "end": 0.5}, {"text": "kat", "start": 0.5, "end": 1},
                   {"text": "auto-reversal.", "start": 1, "end": 2}]


def test_another_number_of_words_is_refused(spoken):
    with pytest.raises(ValueError, match="as many words"):
        spoken(["Kab tak?"], say=["कब तक भाई?"])


def test_they_belong_to_the_parts_of_one_reel():
    style = {"voices": ["a"], "pitches": [5], "say": ["x"], "font": "Impact"}
    item, _ = library.clean_item({"hook": "h", "lines": ["l"], "style": style})
    assert item["style"] == style
    assert presets.__dict__["PER_PART"] and all(k in presets.PER_PART and k in render.PER_PART for k in ("voices", "pitches", "say"))


def _sound(path, *tones):
    """A real file: (seconds, loud) pieces one after another."""
    from core import ff
    ff.run([x for d, loud in tones for x in ("-f", "lavfi", "-t", str(d), "-i", "sine=f=300" if loud else "anullsrc=r=44100:cl=mono")]
           + ["-filter_complex", "".join(f"[{i}:a]aresample=44100[a{i}];" for i in range(len(tones))) + "".join(f"[a{i}]" for i in range(len(tones)))
              + f"concat=n={len(tones)}:v=0:a=1[o]", "-map", "[o]", path])


@pytest.mark.parametrize("style, length", [({}, 1.5 + tts.GAP), ({"voices": ["a", "b"]}, 1.5 + tts.GAP),
                                           ({"tight": False}, 2.5 + tts.GAP), ({"tts_engine": "silent"}, 1.2 + tts.GAP)])
def test_the_silence_the_voice_leaves_after_a_line_is_cut(monkeypatch, tmp_path, style, length):
    def edge(text, out, voice, rate, pitch="+0Hz"):
        _sound(out, (0.2, False), (0.5, True), (0.3, False), (0.5, True), (1.0, False))  # a pause inside the line stays
        return [{"text": text, "start": 0.2, "end": 1.4}]

    monkeypatch.setattr(tts, "_edge", edge)
    _, times, _ = tts.make_voice(["Haan", "Nahi"], str(tmp_path), dict(CFG, **style), str(tmp_path))
    assert [round(e - s, 1) for s, e in times] == [round(length, 1)] * 2


def test_the_voice_service_is_asked_again_when_it_hangs_up(monkeypatch, tmp_path):
    import edge_tts
    from edge_tts.exceptions import ConnectionClosedBeforeAudio
    tries = []

    class Voice:
        def __init__(self, *a, **k):
            tries.append(1)

        async def stream(self):
            if len(tries) < 3:
                raise ConnectionClosedBeforeAudio("busy")
            yield {"type": "audio", "data": b"mp3"}

    monkeypatch.setattr(edge_tts, "Communicate", Voice)
    monkeypatch.setattr(tts.time, "sleep", lambda s: None)
    tts._edge("Haan", str(tmp_path / "a.mp3"), "v", "+0%")
    assert (tmp_path / "a.mp3").read_bytes() == b"mp3"
    tries.clear()
    monkeypatch.setattr(Voice, "stream", lambda self: (_ for _ in ()).throw(ConnectionClosedBeforeAudio("busy")))
    with pytest.raises(ConnectionClosedBeforeAudio):
        tts._edge("Haan", str(tmp_path / "a.mp3"), "v", "+0%")
    assert len(tries) == 3  # then he is told


def test_the_new_reel_page_keeps_the_voices(window):
    page = window.pages["create"]
    style = {"voices": ["a", "b", ""], "pitches": [5, 0, -5], "say": ["एक", "दो", "तीन"]}
    page.fill({"hook": "Ek", "lines": ["Do", "Teen"], "cta": "", "style": style})
    assert {k: page.build_item()["style"].get(k) for k in style} == style
    page.parts[1]["text"] = "Naya"
    assert page.build_item()["style"]["say"] == ["एक", "", "तीन"]


# ---- the voice Rohan picks for the AI's reels ----
WRITTEN = '[{"hook": "Ruk!", "lines": ["Kab tak?"], "style": {"tts_engine": "edge", "voice": "hi-IN-MadhurNeural", "say": ["रुक!", "कब तक?"]}}]'


def test_the_voice_he_picked_is_used_whatever_the_ai_wrote(monkeypatch):
    monkeypatch.setenv(library.VOICE_ENV, "en-US-BrianMultilingualNeural")
    items, _ = library.parse_pasted(WRITTEN)
    assert items[0]["style"] == {"tts_engine": "edge", "voice": "en-US-BrianMultilingualNeural", "say": ["रुक!", "कब तक?"]}
    assert library.parse_pasted('{"hook": "h", "lines": ["l"]}')[0][0]["style"]["voice"] == "en-US-BrianMultilingualNeural"
    monkeypatch.delenv(library.VOICE_ENV)
    assert library.parse_pasted(WRITTEN)[0][0]["style"]["voice"] == "hi-IN-MadhurNeural"


@pytest.mark.parametrize("voice, used", [("en-US-BrianMultilingualNeural", "en-US-BrianMultilingualNeural"),
                                         ("en-US-GuyNeural", "hi-IN-MadhurNeural")])
def test_a_voice_that_speaks_hindi_too_keeps_a_devanagari_reel(voice, used):
    reel = {"hook": "नमस्ते दोस्तों", "lines": ["कैसे हो"], "style": {"tts_engine": "edge", "voice": voice}}
    assert effective(reel, CFG)["voice"] == used  # Guy has no Hindi: the service sends no sound at all


@pytest.fixture
def piper(monkeypatch, tmp_path):
    """The offline voices on this PC. Returns the settings of somebody who uses them."""
    monkeypatch.setattr(paths, "PIPER_DIR", str(tmp_path))
    for f in ("piper.exe", "en_US-ryan-medium.onnx", "hi_IN-priyamvada-medium.onnx"):
        (tmp_path / f).write_bytes(b"x")
    return dict(CFG, tts_engine="piper", piper_exe="gone/piper.exe", piper_model="gone/en_US-ryan-medium.onnx",
                piper_model_hi="gone/hi_IN-pratham-medium.onnx", voice="en-US-GuyNeural")


def test_an_offline_voice_he_picked_is_used_too(monkeypatch, piper):
    his = "tools/piper/hi_IN-priyamvada-medium.onnx"
    monkeypatch.setenv(library.VOICE_ENV, his)
    item = library.parse_pasted(WRITTEN)[0][0]
    assert (item["style"]["tts_engine"], item["style"]["voice"]) == ("piper", his)
    for reel in (item, dict(item, hook="नमस्ते दोस्तों")):  # Pratham, the usual Hindi voice, isn't on this PC
        got = effective(reel, piper)
        assert (got["tts_engine"], got["piper_model"]) == ("piper", his)


def test_a_line_spelled_in_devanagari_never_goes_to_a_voice_without_hindi(piper):
    hinglish = {"hook": "Ruk!", "lines": ["Kab tak?"], "style": {"say": ["रुक!", "कब तक?"]}}
    got = effective(hinglish, piper)  # Ryan would read it, and there is no Pratham: the online Hindi voice
    assert (got["tts_engine"], got["voice"]) == ("edge", "hi-IN-MadhurNeural")
    assert "font" not in got  # the screen shows Roman letters
