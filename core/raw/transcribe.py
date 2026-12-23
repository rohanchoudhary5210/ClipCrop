"""Speech to words with timings for raw footage, and Hinglish-style Roman letters.

Copied from ClipCrop (creatoros/reels/transcribe.py) and trimmed: no ClipCrop imports, plain exceptions.
"""

import re
import subprocess
from typing import Any, Callable, NamedTuple

from core import ff

DEFAULT_MODEL = "large-v3-turbo"
FALLBACK_MODEL = "small"
SAMPLE_RATE = 16000  # what Whisper models expect
ENGINE_MISSING = "Raw footage needs the speech engine. Install it on the Downloads page."
NO_SPEECH = "No speech found in the recording. Check that your mic was recorded."
_MODEL_CACHE: dict = {}
# "auto" uses the GPU when CTranslate2 finds one. A missing CUDA library moves this process to the CPU for good.
_DEVICE = {"name": "auto"}
_CUDA_MISSING = re.compile(r"(?i)cublas|cudnn")
_NO_WINDOW = 0x08000000


class NoSpeech(Exception):
    pass


class SpeechEngineMissing(Exception):
    pass


class Word(NamedTuple):
    text: str
    start: float
    end: float


# --- Roman letters -------------------------------------------------------------------------------

_DEVANAGARI_RUN = re.compile(r"[ऀ-ॿ]+")
_VIRAMA = "्"
_NUKTA = "़"
_NASALS = "ँंः"  # chandrabindu, anusvara, visarga
# Spellings Hinglish writers use that rules can't derive: loanwords and a few very common words.
_OVERRIDES = {
    "नहीं": "nahi", "नही": "nahi", "इसलिए": "isliye", "लिए": "liye", "गए": "gaye", "गई": "gayi",
    "वीडियो": "video", "चैनल": "channel", "सब्सक्राइब": "subscribe", "लाइक": "like", "शेयर": "share",
    "कमेंट": "comment", "फॉलो": "follow", "रील्स": "reels", "ऑनलाइन": "online", "फ़ोन": "phone", "फोन": "phone",
}
# Ordered ITRANS → Hinglish substitutions applied before vowel handling (longest first).
_ITRANS_SUBS = (
    (".h", ""), ("|", "."), ("R^I", "ree"), ("R^i", "ri"), (".Dh", "dh"), (".D", "d"),
    ("~N", "n"), ("~n", "n"), (".N", "n"), ("GY", "gy"), ("x", "ksh"), ("Sh", "sh"), ("Ch", "ch"),
    ("OM", "om"), (".a", ""), ("K", "kh"), ("G", "g"),
)


def _is_consonant(ch: str) -> bool:
    return "क" <= ch <= "ह" or "क़" <= ch <= "य़"


def _is_nasal(word: str, index: int) -> bool:
    return index < len(word) and word[index] in _NASALS


def _aksharas(word: str) -> list[dict[str, Any]]:
    """Split a Devanagari word into syllable units with their vowel state."""
    units, i = [], 0
    while i < len(word):
        ch = word[i]
        if _is_consonant(ch):
            end = i + 1 + (word[i + 1: i + 2] == _NUKTA)
            sign = word[end: end + 1]
            if sign == _VIRAMA:
                units.append({"end": end, "vowel": "dead", "nasal": False})
                i = end + 1
                continue
            vowel = "matra" if sign and ("ा" <= sign <= "ौ" or sign in "ॢॣ") else "schwa"
            i = end + (vowel == "matra")
            nasal = _is_nasal(word, i)
            units.append({"end": end, "vowel": vowel, "nasal": nasal})
            i += nasal
        elif "ऄ" <= ch <= "औ":
            nasal = _is_nasal(word, i + 1)
            units.append({"end": None, "vowel": "independent", "nasal": nasal})
            i += 1 + nasal
        else:
            i += 1
    return units


def _delete_schwas(word: str) -> str:
    """Hindi schwa deletion: final (हाल → हाल्) and medial in V·C(a)·CV, scanning right to left (करना → कर्ना)."""
    units = _aksharas(word)
    bears = lambda u: u["vowel"] in {"matra", "schwa", "independent"}  # noqa: E731
    if len(units) >= 2 and units[-1]["vowel"] == "schwa" and not units[-1]["nasal"]:
        units[-1]["vowel"] = "deleted"
    for i in range(len(units) - 2, 0, -1):
        unit, prev, nxt = units[i], units[i - 1], units[i + 1]
        if (unit["vowel"] == "schwa" and not unit["nasal"] and bears(prev) and not prev["nasal"]
                and nxt["end"] is not None and bears(nxt)):
            unit["vowel"] = "deleted"
    cuts = sorted((u["end"] for u in units if u["vowel"] == "deleted"), reverse=True)
    for end in cuts:
        word = word[:end] + _VIRAMA + word[end:]
    return word


def _long_vowel(text: str, letter: str, inside: str, final: str) -> str:
    return re.sub(letter + r"(?=[A-Za-z])", inside, text).replace(letter, final)


def _romanize_word(word: str) -> str:
    from indic_transliteration import sanscript

    if word in _OVERRIDES:
        return _OVERRIDES[word]
    text = sanscript.transliterate(_delete_schwas(word), sanscript.DEVANAGARI, sanscript.ITRANS)
    for old, new in _ITRANS_SUBS:
        text = text.replace(old, new)
    text = re.sub(r"eM$", "ein", text)  # में → mein
    text = text.replace("M", "n")
    text = _long_vowel(text, "A", "aa", "a")
    text = _long_vowel(text, "I", "ee", "i")
    text = _long_vowel(text, "U", "oo", "u")
    return text.lower()


def romanize(text: str) -> str:
    """Write Devanagari in Roman letters the way Hinglish is typed; leave everything else unchanged."""
    if not _DEVANAGARI_RUN.search(text):
        return text
    try:
        import indic_transliteration  # noqa: F401
    except ImportError as exc:
        raise SpeechEngineMissing(ENGINE_MISSING) from exc
    return _DEVANAGARI_RUN.sub(lambda match: _romanize_word(match.group(0)), text)


def romanize_words(words: list[Word]) -> list[Word]:
    return [Word(romanize(word.text), word.start, word.end) for word in words]


# --- Transcription ---------------------------------------------------------------------------------

def _default_factory(compute_type: str) -> Callable[[str, str], Any]:
    def load(name: str, device: str) -> Any:
        key = (name, device, compute_type)
        if key not in _MODEL_CACHE:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise SpeechEngineMissing(ENGINE_MISSING) from exc
            _MODEL_CACHE.clear()  # 4 GB GPU: keep one model resident
            _MODEL_CACHE[key] = WhisperModel(name, device=device, compute_type=compute_type)
        return _MODEL_CACHE[key]
    return load


def has_audio(path: str, kind: str = "a") -> bool:
    """Whether the file has an audio stream (kind "a") or a picture (kind "v")."""
    probe = ff.find("ffprobe")
    if not probe:
        raise RuntimeError("ffprobe not found (comes with FFmpeg).")
    r = subprocess.run([probe, "-v", "error", "-select_streams", kind, "-show_entries", "stream=index", "-of",
                        "csv=p=0", path], capture_output=True, text=True, creationflags=_NO_WINDOW)
    return bool(r.stdout.strip())


def load_audio(path: str) -> Any:
    """Decode to 16 kHz mono float32 with FFmpeg. faster-whisper's own PyAV decoder breaks when PyAV changes its API."""
    import numpy as np

    args = [ff.ffmpeg_path(), "-nostdin", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
            "-f", "s16le", "-"]
    r = subprocess.run(args, capture_output=True, timeout=600, creationflags=_NO_WINDOW)
    if r.returncode != 0:
        tail = " ".join(r.stderr.decode("utf-8", "replace").strip().splitlines()[-5:])
        raise RuntimeError(f"Could not read the audio of the recording: {tail}")
    return np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768.0


# Without this the engine leaves umms out and hides their time in the next word, so they could not be cut.
_WRITE_UMMS = "Umm, uh, hmm, उम्म, अं."


def _run(model: Any, audio: Any) -> list[Word]:
    segments, _ = model.transcribe(audio, word_timestamps=True, vad_filter=True, hotwords=_WRITE_UMMS)
    return [Word(w.word.strip(), round(float(w.start), 3), round(float(w.end), 3))
            for segment in segments for w in (segment.words or []) if w.word.strip()]


def _attempt(factory: Callable[[str, str], Any], name: str, audio: Any) -> list[Word]:
    try:
        return _run(factory(name, _DEVICE["name"]), audio)
    except RuntimeError as exc:
        if _DEVICE["name"] == "cpu" or not _CUDA_MISSING.search(str(exc)):
            raise
    _DEVICE["name"] = "cpu"  # the GPU is there but its CUDA libraries are not installed
    return _run(factory(name, "cpu"), audio)


def transcribe(path: str, *, model_factory: Callable[[str, str], Any] | None = None,
               compute_type: str = "int8") -> list[Word]:
    """Words with timings in Roman letters. Raises NoSpeech when the recording has no sound or no words."""
    if not has_audio(path):
        raise NoSpeech(NO_SPEECH)
    factory = model_factory or _default_factory(compute_type)
    audio = load_audio(path)
    try:
        words = _attempt(factory, DEFAULT_MODEL, audio)
    except (RuntimeError, MemoryError, OSError):
        words = _attempt(factory, FALLBACK_MODEL, audio)  # usually out of GPU memory
    if not words:
        raise NoSpeech(NO_SPEECH)
    return romanize_words(words)
