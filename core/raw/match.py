"""Find each script line in the transcript. A take is a stretch of words covering most of the line, in order.

Whisper's Roman spelling of Hinglish rarely matches the script letter for letter ("nahin" vs "nahi"), so words
are normalized and compared fuzzily.
"""

import difflib
import re
from typing import NamedTuple

from core.raw.transcribe import Word, romanize

PAD = 0.08  # seconds of air kept around a take, so no syllable is clipped
REACH = 1.0  # when the line's first or last word wasn't heard, the cut may reach this far into the silence
SAME = 0.8  # two words count as the same when their spelling is this similar
_UMM = re.compile(r"u+[hm]+|h+m+|m{2,}|a+h*|e+[hr]+m*")


class Take(NamedTuple):
    first: int  # index of the first word in the transcript (inclusive)
    last: int  # index of the last word (inclusive)
    start: float
    end: float
    score: float  # share of the line's words found, in order


def _key(token: str) -> str:
    token = token.replace("aa", "a").replace("ee", "i").replace("oo", "u").replace("w", "v")
    return re.sub(r"(?<=[iea])n$", "", token)  # nahin -> nahi, but "n" alone stays


def normalize(text: str) -> list[str]:
    text = romanize(text)  # a Devanagari script line is compared with Whisper's romanized words
    text = re.sub(r"(?<=[a-z0-9])-(?=[a-z0-9])", "", text.lower())  # USB-C -> usbc, as Whisper writes it
    return [_key(t) for t in re.findall(r"[a-z0-9]+", text)]


def is_umm(word: Word) -> bool:
    return bool(_UMM.fullmatch(re.sub(r"\W", "", word.text.lower())))


def _word_key(word: Word) -> str:
    return "".join(normalize(word.text))


def _same(a: str, b: str) -> bool:
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= SAME


def _lcs(line: list[str], window: list[str]) -> list[tuple[int, int]]:
    """(line index, window position) pairs of the longest in-order match of the line's words."""
    n, m = len(line), len(window)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            dp[i][j] = dp[i + 1][j + 1] + 1 if _same(line[i], window[j]) else max(dp[i + 1][j], dp[i][j + 1])
    i = j = 0
    hits = []
    while i < n and j < m:
        if _same(line[i], window[j]) and dp[i][j] == dp[i + 1][j + 1] + 1:
            hits.append((i, j))
            i, j = i + 1, j + 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    return hits


def find_takes(line: str, words: list[Word], min_cover: float = 0.7) -> list[Take]:
    want = normalize(line)
    if not want:
        return []
    keys = [_word_key(w) for w in words]
    size = int(len(want) * 1.5) + 2
    found = {}
    for i in range(len(words)):
        hits = _lcs(want, keys[i:i + size])
        score = len(hits) / len(want)
        if hits and score >= min_cover:
            first, last = i + hits[0][1], i + hits[-1][1]
            # how many of the line's own first / last words weren't matched: they may be misheard words or
            # unheard sound right next to the take
            head, tail = hits[0][0], len(want) - 1 - hits[-1][0]
            first, last, head, tail = _widen(words, first, last, head, tail)
            if found.get((first, last), (0,))[0] < score:
                found[(first, last)] = (score, head, tail)
    takes = []
    # best first, then the tighter stretch; a take never overlaps one already chosen
    for (first, last), (score, head, tail) in sorted(found.items(),
                                                      key=lambda kv: (-kv[1][0], kv[0][1] - kv[0][0], -kv[0][0])):
        if all(last < t.first or first > t.last for t in takes):
            takes.append(Take(first, last, *_edges(words, first, last, head, tail), score))
    return sorted(takes, key=lambda t: t.first)


def _widen(words: list[Word], first: int, last: int, head: int, tail: int) -> tuple[int, int, int, int]:
    """Take in up to `head` / `tail` misheard words lying within REACH of the take ("NCP" for "MCP"). An umm in between
    is none of them."""
    start, end = words[first].start, words[last].end
    while head and first > 0 and words[first - 1].start >= start - REACH:
        first -= 1
        head -= not is_umm(words[first])
    while tail and last + 1 < len(words) and words[last + 1].end <= end + REACH:
        last += 1
        tail -= not is_umm(words[last])
    return first, last, head, tail


def _edges(words: list[Word], first: int, last: int, head: int, tail: int) -> tuple[float, float]:
    """Start and end of a take; a line word that wasn't heard at all may sit in the silence beside it."""
    start, end = words[first].start, words[last].end
    if head:
        start = max(words[first - 1].end if first > 0 else 0.0, start - REACH)
    if tail:
        end = min(words[last + 1].start if last + 1 < len(words) else end + REACH, end + REACH)
    return round(start, 3), round(end, 3)


def match_script(parts: list[str], words: list[Word]) -> list[list[Take]]:
    """Takes per part. A short line also "fits" inside a longer line said nearby ("ye kya hai" inside
    "ye kaam kya karta hai"); a take that overlaps another part's take matching more words is that part's speech."""
    found = [find_takes(part, words) for part in parts]
    hits = [[round(t.score * len(normalize(p))) for t in ts] for p, ts in zip(parts, found)]
    return [[t for k, t in enumerate(ts)
             if not any(j != i and u.first <= t.last and t.first <= u.last and hits[j][m] > hits[i][k]
                        for j, us in enumerate(found) for m, u in enumerate(us))]
            for i, ts in enumerate(found)]


def pick(takes: list[Take], choice: int | None) -> Take | None:
    if not takes:
        return None
    if choice is None or not 0 <= choice < len(takes):
        return takes[-1]  # the last take is usually the one you meant
    return takes[choice]


def span(take: Take, words: list[Word], nudge_in: float = 0.0, nudge_out: float = 0.0,
         pad: float = PAD) -> tuple[float, float]:
    """The take's cut points: padded and nudged, but never into the neighbouring words."""
    lo = words[take.first - 1].end if take.first > 0 else 0.0
    hi = words[take.last + 1].start if take.last + 1 < len(words) else words[take.last].end + pad
    start = max(take.start - pad + nudge_in, lo, 0.0)
    end = min(take.end + pad + nudge_out, hi)
    if end <= start:  # nudged past each other: fall back to the bare words
        return take.start, take.end
    return round(start, 3), round(end, 3)


def caption_words(line: str, take: Take, words: list[Word]) -> list[Word]:
    """The script's own words, timed by what Whisper heard. A script word Whisper misheard takes the time of the
    misheard word in the same place; words not heard at all share the gap around them evenly."""
    toks = line.split()
    heard = words[take.first:take.last + 1]
    pairs = _lcs(["".join(normalize(t)) for t in toks], [_word_key(w) for w in heard])
    times: list[tuple[float, float] | None] = [None] * len(toks)
    for i, j in pairs:
        times[i] = (heard[j].start, heard[j].end)
    for (i0, j0), (i1, j1) in zip([(-1, -1), *pairs], [*pairs, (len(toks), len(heard))]):
        gap = range(i0 + 1, i1)
        if not gap:
            continue
        if len(gap) == j1 - j0 - 1:  # as many unmatched heard words: they are these script words, misheard
            for i, j in zip(gap, range(j0 + 1, j1)):
                times[i] = (heard[j].start, heard[j].end)
            continue
        lo = heard[j0].end if j0 >= 0 else take.start
        hi = heard[j1].start if j1 < len(heard) else take.end
        step = (hi - lo) / len(gap)
        for k, i in enumerate(gap):
            times[i] = (round(lo + step * k, 3), round(lo + step * (k + 1), 3))
    return [Word(t, *span) for t, span in zip(toks, times)]
