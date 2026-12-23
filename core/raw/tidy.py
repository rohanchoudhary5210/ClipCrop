"""Cut umms and long pauses out of a take. The speech engine says which sound was an umm, but it hides pauses inside
the next word, so the places to cut come from the loudness of the recording itself."""

from core.raw.match import PAD, Take, is_umm, normalize
from core.raw.transcribe import SAMPLE_RATE, Word, load_audio

PAUSE = 0.5  # a longer quiet stretch is a pause to cut
AIR = 0.15  # quiet that stays on each side of a cut
DIP = 0.08  # a shorter quiet moment is inside a word (before a "t" or a "k")
CLICK = 0.05  # a shorter sound is nobody speaking
LEAK = 0.2  # so much of the line before or after can get into a take
LATE = 0.6  # a last word may go on this much longer than the speech engine says
CLEAR = 15  # dB the voice must stand out from the room; otherwise nothing is cut
STEP = 0.01


def sounds(path: str) -> list[tuple[float, float]]:
    """Start and end of everything louder than the room; [] when the voice doesn't stand out from it."""
    import numpy as np

    wave, size = load_audio(path), int(SAMPLE_RATE * STEP)
    n = len(wave) // size
    if not n:
        return []
    db = 20 * np.log10(np.sqrt((wave[:n * size].reshape(n, size).astype(float) ** 2).mean(axis=1)) + 1e-4)
    room, voice = np.percentile(db, (5, 95))
    if voice - room < CLEAR:
        return []
    out: list[list[float]] = []
    for i in np.flatnonzero(db > room + 0.35 * (voice - room)):
        s = float(i) * STEP
        if out and s - out[-1][1] < DIP:
            out[-1][1] = s + STEP
        else:
            out.append([s, s + STEP])
    return [(round(s, 2), round(e, 2)) for s, e in out if e - s >= CLICK]


def spans(start: float, end: float, take: Take, part: str, words: list[Word],
          sounds: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The stretches of start..end to keep. A sound goes only when it is an umm that isn't in the script and stands
    alone, or the last bit of the line next to this one."""
    mine, script = words[take.first:take.last + 1], set(normalize(part))

    def shared(w: Word, s: float, e: float) -> float:
        return min(e, w.end) - max(s, w.start)

    def umm(w: Word) -> bool:
        return is_umm(w) and not script & set(normalize(w.text))

    limit = min([end + LATE] + [w.start - PAD for w in words[take.last + 1:take.last + 2]])
    for s, e in sounds:  # don't cut him off in the middle of a sound
        if s <= end < e:
            end = max(end, min(e + AIR, limit))

    keep, gone = [], []
    for s, e in sounds:
        a, b = max(s, start), min(e, end)
        if b <= a:
            continue
        w = max(mine, key=lambda w: shared(w, a, b))
        most = shared(w, a, b)
        leaked = (s < start or e > end) and b - a < LEAK and any(shared(w, *o) > most > 0 for o in sounds if o != (s, e))
        (gone if leaked or umm(w) and most >= (b - a) / 2 else keep).append((a, b))
    if not keep:
        return [(start, end)]
    first, last = keep[0][0], keep[-1][1]
    begin = max([start, first - AIR] + [b for _, b in gone if b <= first])
    stop = min([end, last + AIR] + [a for a, _ in gone if a >= last])
    out = []
    for (_, b), (c, _) in zip(keep, keep[1:]):
        umms = [g for g in gone if b <= g[0] < c]
        if c - b <= PAUSE and not umms:
            continue
        left, right = min(b + AIR, umms[0][0] if umms else c), max(c - AIR, umms[-1][1] if umms else b)
        if left < right:
            out.append((begin, left))
            begin = right
    return [(round(s, 3), round(e, 3)) for s, e in [*out, (begin, stop)]]
