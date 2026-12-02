"""Local speech-to-text with word timings, and Hinglish-style Roman-letter captions."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable, NamedTuple

from creatoros.errors import DegradedEnvironmentError
from creatoros.reels import ReelError
from creatoros.reels.media import MediaInfo, probe

DEFAULT_MODEL = "large-v3-turbo"
FALLBACK_MODEL = "small"
_MODEL_CACHE: dict[tuple[str, str], Any] = {}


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
        raise DegradedEnvironmentError("Install the video extras: pip install -e \".[video]\"") from exc
    return _DEVANAGARI_RUN.sub(lambda match: _romanize_word(match.group(0)), text)


def romanize_words(words: list[Word]) -> list[Word]:
    return [Word(romanize(word.text), word.start, word.end) for word in words]


# --- Transcription ---------------------------------------------------------------------------------

def _default_factory(compute_type: str) -> Callable[[str], Any]:
    def load(name: str) -> Any:
        key = (name, compute_type)
        if key not in _MODEL_CACHE:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise DegradedEnvironmentError("Install the video extras: pip install -e \".[video]\"") from exc
            _MODEL_CACHE.clear()  # 4 GB GPU: keep one model resident
            _MODEL_CACHE[key] = WhisperModel(name, device="auto", compute_type=compute_type)
        return _MODEL_CACHE[key]
    return load


def _run(model: Any, path: Path, language: str | None) -> tuple[str, list[Word]]:
    segments, info = model.transcribe(str(path), language=language, word_timestamps=True, vad_filter=True)
    words = [
        Word(w.word.strip(), round(float(w.start), 3), round(float(w.end), 3))
        for segment in segments for w in (segment.words or []) if w.word.strip()
    ]
    return info.language or "", words


def transcribe(
    path: Path, *, info: MediaInfo | None = None, model_name: str = DEFAULT_MODEL, compute_type: str = "int8",
    language: str | None = None, model_factory: Callable[[str], Any] | None = None,
) -> tuple[str, list[Word]]:
    """Return (detected language, words with timings). Silent clips return ("", []) without loading a model."""
    info = info or probe(path)
    if not info.has_audio:
        return "", []
    factory = model_factory or _default_factory(compute_type)
    try:
        return _run(factory(model_name), path, language)
    except (RuntimeError, MemoryError, OSError) as exc:
        if model_name == FALLBACK_MODEL:
            raise ReelError(f"Transcription failed for '{path.name}': {exc}") from exc
    try:
        return _run(factory(FALLBACK_MODEL), path, language)
    except (RuntimeError, MemoryError, OSError) as exc:
        raise ReelError(f"Transcription failed for '{path.name}' even with the '{FALLBACK_MODEL}' model: {exc}") from exc
