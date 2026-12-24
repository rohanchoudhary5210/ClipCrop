"""The beats of a piece of music, and how loud it is at each. After D. Ellis, "Beat Tracking by Dynamic Programming" (2007)."""
import json
import os

import numpy as np

from . import media

RATE, HOP = 22050, 512


def _onsets(y):
    """How much new sound starts at each moment."""
    n = 2048
    if len(y) < n * 8:
        return np.zeros(0)
    y = np.pad(y, n // 2)
    count = 1 + (len(y) - n) // HOP
    edges = np.unique(np.geomspace(2, n // 2, 28).astype(int))
    window, bands = np.hanning(n).astype(np.float32), np.empty((count, len(edges) - 1))
    for a in range(0, count, 512):  # in pieces: a long track would need a lot of memory
        idx = np.arange(a, min(a + 512, count))[:, None] * HOP + np.arange(n)
        power = np.abs(np.fft.rfft(y[idx] * window, axis=1)) ** 2
        bands[a:a + 512] = np.add.reduceat(power, edges[:-1], axis=1) / np.diff(edges)
    level = np.log1p(1000 * bands / (bands.max() + 1e-12))
    rise = np.maximum(np.diff(level, axis=0, prepend=level[:1]), 0).mean(1)
    around = np.convolve(np.pad(rise, 21, "edge"), np.ones(43) / 43, "valid")
    rise = np.maximum(rise - around, 0)
    return rise / (rise.std() + 1e-9)


def _period(on):
    """Frames from one beat to the next."""
    size = 2 ** int(np.ceil(np.log2(len(on) * 2)))
    same = np.fft.irfft(np.abs(np.fft.rfft(on - on.mean(), size)) ** 2)[:len(on)]
    lags = np.arange(int(60 / 200 * RATE / HOP), min(int(60 / 60 * RATE / HOP) + 1, len(on) // 4))
    if not len(lags) or same[0] <= 0:
        return 0
    liked = np.exp(-0.5 * (np.log2(60 * RATE / HOP / lags / 118) / 0.7) ** 2)  # people tap along at about 2 beats a second
    pick = lags[np.argmax(sum(same[lags * k] / k for k in (1, 2, 4) if lags[-1] * k < len(same)) * liked)]
    far = pick * 8 if pick * 8 + 8 < len(same) else pick  # measured over 8 beats it is eight times as exact
    span = np.arange(int(far - far / pick * 0.5), int(far + far / pick * 0.5) + 1)
    return span[np.argmax(same[span])] / (far / pick)


def _track(on, period):
    """The row of beats that hits the most and keeps the tempo."""
    back = np.arange(-int(period * 1.6), -int(period * 0.6))
    cost = -120 * np.log(-back / period) ** 2
    score, came = on.copy(), np.full(len(on), -1)
    for i in range(len(on)):
        before = i + back
        ok = before >= 0
        if ok.any():
            s = score[before[ok]] + cost[ok]
            k = int(np.argmax(s))
            if s[k] > 0:
                score[i] += s[k]
                came[i] = before[ok][k]
    i = int(len(on) - int(period) + np.argmax(score[-int(period):]))
    out = []
    while i >= 0:
        out.append(i)
        i = came[i]
    return np.array(out[::-1])


def find(path):
    """{"bpm", "times", "loud" (0-1 at each beat), "seconds", "start"}. start(length): where a video that long can begin.
    Kept by file. RuntimeError if there is no beat in it."""
    kept = media._cache(path, "beats2") + ".json"
    if not os.path.exists(kept):
        y = media.pcm(path, RATE)
        on = _onsets(y)
        period = _period(on) if len(on) and on.max() > 0 else 0
        if not period:
            raise RuntimeError(f"No beat was found in {os.path.basename(path)}")
        times = _track(on, period) * HOP / RATE
        ends = np.append(times[1:], times[-1] + period * HOP / RATE)
        loud = np.array([np.sqrt(np.mean(y[int(a * RATE):int(b * RATE)] ** 2) + 1e-12) for a, b in zip(times, ends) if int(b * RATE) > int(a * RATE)])
        times = times[:len(loud)]
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        with open(kept, "w", encoding="utf-8") as f:
            json.dump({"bpm": round(60 * (len(times) - 1) / float(times[-1] - times[0]), 1), "times": [round(float(t), 3) for t in times],
                       "loud": [round(float(v), 2) for v in np.minimum(loud / np.percentile(loud, 95), 1)], "seconds": round(len(y) / RATE, 2)}, f)
    with open(kept, encoding="utf-8") as f:
        got = json.load(f)

    def start(length):
        """The loudest part that is long enough."""
        times, loud = np.array(got["times"]), np.array(got["loud"])
        many = int(np.searchsorted(times, times[0] + length)) + 1
        if many >= len(times):
            return float(times[0])
        return float(times[int(np.argmax(np.convolve(loud, np.ones(many), "valid")))])
    got["start"] = start
    return got
