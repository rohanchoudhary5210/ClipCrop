"""Keep a reel's animations readable for the Studio, so Rohan can drag what they move.

The AI likes `const S = '[data-composition-id="scene01"] '` and `tl.to(S + ".plate", …)`. HyperFrames reads a target only
when it is written out, and one move it can't place stops every drag in that scene. And it knows an element by its first
class: `class="ag ag0"` moved by `.ag0` is refused too."""
import glob
import os
import re
from collections import Counter

from . import project

_NAME = r"[A-Za-z_$][\w$]*"
_STR = r"""('[^'\\\n]*'|"[^"\\\n]*")"""
_CALL = re.compile(rf"\.(?:to|from|fromTo|set)\(\s*({_STR}|\[\s*{_STR}(?:\s*,\s*{_STR})*\s*,?\s*\])\s*,([^;]{{0,600}})")
_MOVES = re.compile(r"\b(?:x|y|xPercent|yPercent|left|top|translateX|translateY)\s*:")
_ALONE = r"(?<=[(,\[])(\s*)%s(?=\s*[,)\]])"  # the whole argument or list item, not a part of a longer sum


def _join(a, b):
    """Two quoted strings as one, or None if it would need escapes."""
    text = a[1:-1] + b[1:-1]
    q = next((q for q in "'\"" if q not in text), None)
    return q and q + text + q


def _only(js, name, made, then):
    """True if every other mention of the name is followed by `then`: so it is never changed, passed on or hidden."""
    return all(made.start() <= m.start() < made.end() or re.match(then, js[m.end():])
               for m in re.finditer(rf"(?<![\w$.]){re.escape(name)}(?![\w$])", js))


def in_full(js):
    """The same script with `S + ".x"` and `q(".x")` written as the whole selector. Anything unsure stays as it is."""
    kinds = ((rf"\bconst\s+({_NAME})\s*=\s*{_STR}(?=\s*[;,\n])", r"\s*\+", r"%s\s*\+\s*" + _STR),
             (rf"\bconst\s+({_NAME})\s*=\s*\(?\s*({_NAME})\s*\)?\s*=>\s*{_STR}\s*\+\s*\2\s*;", r"\(", r"%s\(\s*" + _STR + r"\s*\)"))
    for made_by, then, used in kinds:
        for made in list(re.finditer(made_by, js)):
            name, start = made[1], made[made.lastindex]
            if _only(js, name, made, then):
                js = re.sub(_ALONE % (used % re.escape(name)),
                            lambda m: m[1] + (_join(start, m[2]) or m[0][len(m[1]):]), js)
    return js


def _moved(js):
    """The classes that a tween moves, by the class itself (`.ag0`, not `.ag0 .dot`'s `.ag0`)."""
    return {part.split()[-1][1:] for m in _CALL.finditer(js) if _MOVES.search(m[m.lastindex])
            for text in re.findall(_STR, m[1]) for part in text[1:-1].split(",") if re.search(r"(^|\s)\.[\w-]+\s*$", part)}


def readable(html):
    """A scene with its targets written out, and the class that moves an element as its first (the rarest, if more do)."""
    parts = re.split(r"(<script>.*?</script>)", html, flags=re.S)
    parts[1::2] = [in_full(js) for js in parts[1::2]]
    moved, attr = _moved("".join(parts[1::2])), re.compile(r"""(<[a-zA-Z][^<>]*?\sclass=)(["'])([^"'<>]*)\2""")
    used = Counter(c for part in parts[::2] for m in attr.finditer(part) for c in m[3].split())

    def first(m):
        names = m[3].split()
        name = min((n for n in names if n in moved), key=used.get, default=None)
        if name in (None, names[0] if names else None):
            return m[0]
        return m[1] + m[2] + " ".join([name] + [n for n in names if n != name]) + m[2]

    parts[::2] = [attr.sub(first, part) for part in parts[::2]]
    return "".join(parts)


def fix(folder):
    """Make all the scenes of this reel readable."""
    with project.changing:
        for path in glob.glob(os.path.join(glob.escape(folder), "compositions", "*.html")):
            try:
                with open(path, encoding="utf-8", newline="") as f:
                    old = f.read()
                new = readable(old)
                if new != old:
                    tmp = os.path.join(folder, ".scene.tmp")
                    with open(tmp, "w", encoding="utf-8", newline="") as f:
                        f.write(new)
                    os.replace(tmp, path)
            except (OSError, UnicodeDecodeError):
                pass  # open somewhere, or not text: the reel still plays, only its drags may be refused
