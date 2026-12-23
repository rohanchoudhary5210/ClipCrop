"""Transcribe each recording once: words are cached by file path, size and modified time."""

import hashlib
import json
import os

from core import paths
from core.raw.transcribe import Word, transcribe


def _cache_file(path: str) -> str:
    st = os.stat(path)
    key = f"{os.path.abspath(path)}|{st.st_size}|{st.st_mtime_ns}|umms"  # umms: heard with them written down
    return os.path.join(paths.DATA, "raw", hashlib.sha1(key.encode("utf-8")).hexdigest() + ".json")


def words_for(path: str, transcriber=transcribe) -> list[Word]:
    cache = _cache_file(path)
    if os.path.exists(cache):
        try:
            with open(cache, encoding="utf-8") as f:
                return [Word(*w) for w in json.load(f)]
        except (OSError, ValueError, TypeError):
            pass  # a broken cache file is simply rebuilt
    words = transcriber(path)
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    tmp = cache + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump([list(w) for w in words], f, ensure_ascii=False)
    os.replace(tmp, cache)
    return words
