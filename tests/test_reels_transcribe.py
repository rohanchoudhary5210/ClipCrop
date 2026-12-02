"""Roman-letter captions and transcription wiring (no model download in tests)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from creatoros.reels.transcribe import Word, romanize, romanize_words, transcribe


@pytest.mark.parametrize(("hindi", "roman"), [
    ("क्या हाल है", "kya haal hai"),
    ("नमस्ते", "namaste"),
    ("दोस्तों", "doston"),
    ("आज का", "aaj ka"),
    ("में", "mein"),
    ("मैं बहुत अच्छा हूँ", "main bahut achcha hoon"),
    ("रील", "reel"),
    ("ज़िंदगी", "zindagi"),
    ("प्यार", "pyaar"),
    ("क्योंकि", "kyonki"),
    ("कैसे हो", "kaise ho"),
])
def test_romanize_basic(hindi, roman):
    assert romanize(hindi) == roman


def test_romanize_mixed_keeps_english():
    assert romanize("आज का reel super है") == "aaj ka reel super hai"


def test_romanize_latin_unchanged():
    assert romanize("Hello, World 123!") == "Hello, World 123!"


def test_romanize_keeps_punctuation_around_hindi():
    assert romanize("हाँ, सही है!") == "haan, sahi hai!"


def test_romanize_words_keeps_timing():
    assert romanize_words([Word("है", 1.0, 1.2)]) == [Word("hai", 1.0, 1.2)]


class _FakeModel:
    def __init__(self, name):
        self.name = name

    def transcribe(self, path, **kwargs):
        assert kwargs["word_timestamps"] is True and kwargs["vad_filter"] is True
        words = [SimpleNamespace(word=" hello", start=0.0, end=0.4), SimpleNamespace(word=" दोस्तों", start=0.5, end=1.0)]
        return iter([SimpleNamespace(words=words[:1]), SimpleNamespace(words=words[1:])]), SimpleNamespace(language="hi")


def _clip(tmp_path, has_audio=True):
    from creatoros.reels.media import MediaInfo

    path = tmp_path / "clip.mp4"
    path.write_bytes(b"x")
    return path, MediaInfo(2.0, 1080, 1920, 30.0, has_audio)


def test_transcribe_uses_factory_and_returns_words(tmp_path):
    path, info = _clip(tmp_path)
    language, words = transcribe(path, info=info, model_factory=_FakeModel)
    assert language == "hi"
    assert words == [Word("hello", 0.0, 0.4), Word("दोस्तों", 0.5, 1.0)]


def test_transcribe_no_audio_skips_model(tmp_path):
    path, info = _clip(tmp_path, has_audio=False)

    def factory(name):
        raise AssertionError("model must not load for a silent clip")

    assert transcribe(path, info=info, model_factory=factory) == ("", [])


def test_transcribe_oom_falls_back_to_small(tmp_path):
    path, info = _clip(tmp_path)
    loaded = []

    def factory(name):
        loaded.append(name)
        if name != "small":
            raise RuntimeError("CUDA out of memory")
        return _FakeModel(name)

    language, words = transcribe(path, info=info, model_factory=factory)
    assert loaded == ["large-v3-turbo", "small"] and len(words) == 2


@pytest.mark.parametrize(("hindi", "roman"), [
    ("करना", "karna"), ("करते", "karte"), ("सबसे", "sabse"), ("उसका", "uska"), ("समझना", "samajhna"),
    ("बदलना", "badalna"), ("मतलब", "matlab"), ("अपना", "apna"), ("कमल", "kamal"), ("चलो", "chalo"),
    ("ख़ुश", "khush"), ("ग़लत", "galat"), ("इसलिए", "isliye"), ("नहीं", "nahi"),
    ("वीडियो", "video"), ("चैनल", "channel"), ("सब्सक्राइब", "subscribe"),
])
def test_romanize_schwa_nukta_and_common_words(hindi, roman):
    assert romanize(hindi) == roman
