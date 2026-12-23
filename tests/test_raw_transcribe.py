"""Raw footage transcription (copied from ClipCrop) and the per-recording cache. No model is downloaded here."""

import os
import sys
from types import SimpleNamespace

import pytest

from core.raw import transcribe as t
from core.raw.cache import words_for
from core.raw.transcribe import NoSpeech, SpeechEngineMissing, Word, load_audio, romanize, transcribe
from tests.media import make_clip


@pytest.mark.parametrize(("hindi", "roman"), [
    ("क्या हाल है", "kya haal hai"), ("नमस्ते", "namaste"), ("दोस्तों", "doston"), ("में", "mein"),
    ("मैं बहुत अच्छा हूँ", "main bahut achcha hoon"), ("ज़िंदगी", "zindagi"), ("नहीं", "nahi"), ("करना", "karna"),
])
def test_romanize(hindi, roman):
    assert romanize(hindi) == roman


def test_romanize_mixed_keeps_english():
    assert romanize("आज का reel super है") == "aaj ka reel super hai"


class _FakeModel:
    def __init__(self, name, device="auto", words=(" hello", " दोस्तों")):
        self.name, self.words = name, words

    def transcribe(self, audio, **kwargs):
        assert isinstance(audio, str) or audio.ndim == 1  # the fake decoder marker, or real samples
        ws = [SimpleNamespace(word=w, start=i * 0.5, end=i * 0.5 + 0.4) for i, w in enumerate(self.words)]
        return iter([SimpleNamespace(words=ws)]), SimpleNamespace(language="hi")


@pytest.fixture
def fake_audio(monkeypatch):
    monkeypatch.setattr(t, "load_audio", lambda path: "decoded")
    monkeypatch.setattr(t, "has_audio", lambda path: True)
    monkeypatch.setitem(t._DEVICE, "name", "auto")


def test_transcribe_returns_romanized_words(tmp_path, fake_audio):
    assert transcribe(str(tmp_path / "x.mkv"), model_factory=_FakeModel) == [Word("hello", 0.0, 0.4), Word("doston", 0.5, 0.9)]


def test_load_audio_decodes_16k_mono_floats(tmp_path):
    clip = make_clip(tmp_path / "Rohan's clip.mp4", seconds=1.0, tone_segments=[(0, 1)])
    audio = load_audio(str(clip))
    assert str(audio.dtype) == "float32" and audio.ndim == 1
    assert 15000 <= len(audio) <= 17000 and 0.05 < float(abs(audio).max()) <= 1.0


def test_missing_cuda_library_switches_to_cpu_for_good(tmp_path, fake_audio):
    loaded = []

    def factory(name, device):
        loaded.append((name, device))
        if device != "cpu":
            raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
        return _FakeModel(name)

    transcribe(str(tmp_path / "x.mkv"), model_factory=factory)
    transcribe(str(tmp_path / "x.mkv"), model_factory=factory)
    assert loaded == [("large-v3-turbo", "auto"), ("large-v3-turbo", "cpu"), ("large-v3-turbo", "cpu")]


def test_out_of_memory_falls_back_to_small(tmp_path, fake_audio):
    loaded = []

    def factory(name, device):
        loaded.append(name)
        if name != "small":
            raise RuntimeError("CUDA out of memory")
        return _FakeModel(name)

    assert len(transcribe(str(tmp_path / "x.mkv"), model_factory=factory)) == 2
    assert loaded == ["large-v3-turbo", "small"]


def test_silent_audio_raises_no_speech(tmp_path, monkeypatch):
    clip = make_clip(tmp_path / "silent.mp4", seconds=1.0, tone_segments=[])
    with pytest.raises(NoSpeech, match="Check that your mic was recorded"):
        transcribe(str(clip), model_factory=lambda name, device: _FakeModel(name, words=()))


def test_clip_without_audio_stream_raises_no_speech(tmp_path):
    clip = make_clip(tmp_path / "mute.mp4", seconds=1.0, tone_segments=None)

    def factory(name, device):
        raise AssertionError("no model may load for a clip without audio")

    with pytest.raises(NoSpeech):
        transcribe(str(clip), model_factory=factory)


def test_missing_engine_raises_speech_engine_missing(tmp_path, monkeypatch, fake_audio):
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    t._MODEL_CACHE.clear()
    with pytest.raises(SpeechEngineMissing, match="Downloads page"):
        transcribe(str(tmp_path / "x.mkv"))


def test_words_for_caches_by_file(tmp_path, monkeypatch):
    monkeypatch.setattr("core.paths.DATA", str(tmp_path / "data"))
    rec = tmp_path / "Rohan's take.mkv"
    rec.write_bytes(b"one")
    calls = []

    def fake(path):
        calls.append(path)
        return [Word("hi", 0.0, 0.3)]

    assert words_for(str(rec), transcriber=fake) == [Word("hi", 0.0, 0.3)]
    assert words_for(str(rec), transcriber=fake) == [Word("hi", 0.0, 0.3)]
    assert len(calls) == 1
    rec.write_bytes(b"two!")
    os.utime(rec, (1, 1))
    words_for(str(rec), transcriber=fake)
    assert len(calls) == 2


def test_the_engine_is_asked_to_write_umms_down(tmp_path, fake_audio):
    """Without the hint it leaves them out and hides their time in the next word, so nothing could cut them."""
    asked = {}

    class Model(_FakeModel):
        def transcribe(self, audio, **kwargs):
            asked.update(kwargs)
            return super().transcribe(audio, **kwargs)
    transcribe(str(tmp_path / "x.mkv"), model_factory=Model)
    assert "umm" in asked["hotwords"].lower()  # hotwords, not initial_prompt: that one is forgotten after 30 seconds


def test_words_heard_before_the_hint_are_heard_again(tmp_path, monkeypatch):
    import hashlib
    import json
    monkeypatch.setattr("core.paths.DATA", str(tmp_path / "data"))
    rec = tmp_path / "me.mkv"
    rec.write_bytes(b"one")
    st = os.stat(rec)
    old = tmp_path / "data" / "raw" / (hashlib.sha1(f"{rec}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest() + ".json")
    old.parent.mkdir(parents=True)
    old.write_text(json.dumps([["old", 0, 1]]))
    assert words_for(str(rec), transcriber=lambda path: [Word("new", 0.0, 0.3)]) == [Word("new", 0.0, 0.3)]
