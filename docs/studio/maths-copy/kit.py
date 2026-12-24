"""Maths copy: the one look of Rohan's coding channel. A reel's build script puts its scenes together with this.

What lies on the page and moves is a piece of cut paper; what stays is ink. Blue pen solves, red pen is the teacher, yellow is the answer.
Every scene comes out as plain HTML that Rohan can drag in the Studio.
"""
import json
import math
import os
import random
import re
import shutil
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
INK, RED, YELLOW, SKY, PAPER, PENCIL = "#1b3fa6", "#d9222a", "#ffd23f", "#8fcbf2", "#fdfdf8", "#8a8f98"
CELL = 44       # one square of the page; x lines are at 120 + 44 * n
SCROLL = 528    # how far the page moves between two scenes: whole squares, so the grid never jumps
FONT = os.path.join(HERE, "Kalam-Bold.ttf")


def _advances():
    """How wide each plain letter of the font is, for a letter size of 1 (straight from the file: no font library here)."""
    f = open(FONT, "rb").read()
    table = {f[i:i + 4]: struct.unpack(">I", f[i + 8:i + 12])[0] for i in range(12, 12 + 16 * struct.unpack(">H", f[4:6])[0], 16)}
    u16 = lambda at: struct.unpack(">H", f[at:at + 2])[0]
    em, long_ones, cmap = u16(table[b"head"] + 18), u16(table[b"hhea"] + 34), table[b"cmap"]
    subs = [cmap + struct.unpack(">I", f[cmap + 8 + 8 * i:cmap + 12 + 8 * i])[0] for i in range(u16(cmap + 2))]
    sub = next(x for x in subs if u16(x) == 4)
    n, out = u16(sub + 6) // 2, {}
    for i in range(n):
        end, first = u16(sub + 14 + 2 * i), u16(sub + 16 + 2 * n + 2 * i)
        delta, jump = u16(sub + 16 + 4 * n + 2 * i), sub + 16 + 6 * n + 2 * i
        for c in range(max(first, 32), min(end, 126) + 1):
            glyph = (c + delta) % 65536 if u16(jump) == 0 else u16(jump + u16(jump) + 2 * (c - first))
            out[chr(c)] = u16(table[b"hmtx"] + 4 * min(glyph, long_ones - 1)) / em
    return out


ADVANCE = _advances()


def width(text, size):
    return sum(ADVANCE.get(c, 0.6) for c in text) * size


def wobble(points, seed=1, amp=2.0, step=26):
    """The same line, drawn by a hand."""
    r = random.Random(seed)
    a, b, c = (r.uniform(0, 6.28) for _ in range(3))
    out, run = [], 0.0
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        length = math.hypot(x1 - x0, y1 - y0) or 1
        n = max(1, int(length / step))
        for i in range(n):
            k, d = i / n, run + length * i / n
            off = amp * (math.sin(d / 61 + a) + 0.6 * math.sin(d / 23 + b) + 0.25 * math.sin(d / 9 + c))
            out.append((x0 + (x1 - x0) * k - (y1 - y0) / length * off, y0 + (y1 - y0) * k + (x1 - x0) / length * off))
        run += length
    return out + [points[-1]]


def curve(points):
    p = [(round(x, 1), round(y, 1)) for x, y in points]
    d = f"M{p[0][0]} {p[0][1]}"
    for (x, y), (nx, ny) in zip(p[1:], p[2:]):
        d += f"Q{x} {y} {round((x + nx) / 2, 1)} {round((y + ny) / 2, 1)}"
    return d + f"L{p[-1][0]} {p[-1][1]}"


# shapes: lists of points
def line(x0, y0, x1, y1): return [(x0, y0), (x1, y1)]


def box(x, y, w, h, over=10): return [(x - over, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y - over)]


def ring(x, y, rx, ry, start=-2.4, turns=1.08, grow=0.0, n=56):
    return [(x + math.cos(start + 6.283 * turns * i / n) * rx * (1 + grow * i / n),
             y + math.sin(start + 6.283 * turns * i / n) * ry * (1 + grow * i / n)) for i in range(n + 1)]


def arc(x0, y0, x1, y1, bend, n=20):
    mx, my, l = (x0 + x1) / 2, (y0 + y1) / 2, math.hypot(x1 - x0, y1 - y0) or 1
    cx, cy = mx + (y1 - y0) / l * bend * 2, my - (x1 - x0) / l * bend * 2
    return [((1 - t) ** 2 * x0 + 2 * t * (1 - t) * cx + t * t * x1, (1 - t) ** 2 * y0 + 2 * t * (1 - t) * cy + t * t * y1)
            for t in (i / n for i in range(n + 1))]


def head(points, size=34):
    """The arrow head at the end of a line."""
    (x0, y0), (x1, y1) = points[-3 if len(points) > 3 else 0], points[-1]
    a = math.atan2(y1 - y0, x1 - x0)
    return [(x1 - size * math.cos(a - 0.55), y1 - size * math.sin(a - 0.55)), (x1, y1),
            (x1 - size * math.cos(a + 0.55), y1 - size * math.sin(a + 0.55))]


def tick(x, y, s): return [(x, y + s * 0.55), (x + s * 0.3, y + s * 0.95), (x + s * 0.52, y + s * 0.6), (x + s * 1.1, y - s * 0.1)]


def paper_piece(name, w, h, color, folder, cells=0, seed=1):
    """A piece of coloured paper cut with scissors, with its shadow. cells: marks for so many squares."""
    edge = wobble([(8, 8), (w + 8, 8), (w + 8, h + 8), (8, h + 8), (8, 8)], seed, 1.3, 40)
    d = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in edge) + "Z"
    marks = "".join(f'<path d="M{8 + w * i / cells:.1f} 10V{h + 6}" stroke="{INK}" stroke-opacity=".22" stroke-width="3" stroke-dasharray="10 9"/>'
                    for i in range(1, cells))
    r = random.Random(seed)
    fibres = "".join(f'<path d="M{r.uniform(14, w):.0f} {r.uniform(14, h):.0f}l{r.uniform(-9, 9):.0f} {r.uniform(-7, 7):.0f}" stroke="#fff" stroke-opacity=".35" stroke-width="2"/>'
                     for _ in range(int(w * h / 2600)))
    _asset(folder, name, f'<svg xmlns="http://www.w3.org/2000/svg" width="{w + 28}" height="{h + 32}">'
           f'<path d="{d}" transform="translate(5 11)" fill="#16254d" fill-opacity=".10"/><path d="{d}" transform="translate(2 5)" fill="#16254d" fill-opacity=".22"/>'
           f'<path d="{d}" fill="{color}"/>{fibres}{marks}<path d="M10 {h + 5}H{w + 6}" stroke="#16254d" stroke-opacity=".14" stroke-width="4"/></svg>')


def _asset(folder, name, svg):
    with open(os.path.join(folder, "assets", name), "w", encoding="utf-8", newline="\n") as f:
        f.write(svg)


def _pen(color, cap):
    """A plain ball pen, tip up at (60, 0). It is turned in the scene, so that it lies the way a right hand holds it."""
    body = lambda w, a, b, fill: f'<path d="M{60 - w} {a}H{60 + w}V{b}H{60 - w}Z" fill="{fill}"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="1100"><defs>'
            f'<linearGradient id="w"><stop offset="0" stop-color="#b9bec8"/><stop offset=".22" stop-color="#fff"/><stop offset=".6" stop-color="#eef0f4"/><stop offset="1" stop-color="#9aa1ae"/></linearGradient>'
            f'<linearGradient id="c"><stop offset="0" stop-color="{cap}"/><stop offset=".25" stop-color="{color}"/><stop offset=".36" stop-color="#fff" stop-opacity=".75"/><stop offset=".46" stop-color="{color}"/><stop offset="1" stop-color="{cap}"/></linearGradient>'
            f'<linearGradient id="m"><stop offset="0" stop-color="#8b7440"/><stop offset=".35" stop-color="#fff3c4"/><stop offset="1" stop-color="#8d7335"/></linearGradient>'
            f'<linearGradient id="s"><stop offset="0" stop-color="#16254d" stop-opacity=".22"/><stop offset="1" stop-color="#16254d" stop-opacity="0"/></linearGradient></defs>'
            f'<path d="M62 4L98 150V1100H190V170Z" fill="url(#s)"/>'
            f'<path d="M60 0L66 22H54Z" fill="#6d6a60"/><path d="M54 20H66L78 78H42Z" fill="url(#m)"/><path d="M42 78H78L88 150H32Z" fill="url(#c)"/>'
            + body(28, 150, 760, "url(#w)") + body(28, 150, 164, cap) + body(31, 760, 1100, "url(#c)") + "</svg>")


def start(folder, rough):
    """The page, the pens, the font and faint rough work for the empty lower part. rough: short sums."""
    os.makedirs(os.path.join(folder, "assets"), exist_ok=True)
    shutil.copy(FONT, os.path.join(folder, "assets", "Kalam-Bold.ttf"))
    ups = "".join(f'<path d="M{x} 0V{CELL}" stroke="#bcd7ea" stroke-width="2"/>' for x in range(120 % CELL, 1080, CELL))
    _asset(folder, "page.svg", f'<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="{CELL}"><rect width="1080" height="{CELL}" fill="{PAPER}"/>'
           f'{ups}<path d="M0 1H1080" stroke="#bcd7ea" stroke-width="2"/><path d="M92 0V{CELL}M101 0V{CELL}" stroke="#e8727b" stroke-width="3"/></svg>')
    _asset(folder, "pen-blue.svg", _pen("#2450c8", "#12296f"))
    _asset(folder, "pen-red.svg", _pen("#e0323a", "#8d1017"))
    r = random.Random(7)
    with open(os.path.join(folder, "assets", "rough.json"), "w", encoding="utf-8") as f:
        json.dump([[s, 130 + (i % 2) * 400 + r.randint(0, 60), 1330 + (i // 2) * 118 + r.randint(-14, 14), r.randint(-5, 4)] for i, s in enumerate(rough)], f)


def captions(folder):
    """The channel's captions: ink on paper, the spoken word in red. ClipCrop keeps this look when a line changes."""
    p = os.path.join(folder, "compositions", "captions.html")
    if not os.path.exists(p):
        return
    s = open(p, encoding="utf-8", newline="").read()
    s = re.sub(r'(<style>\s*?\n)(?!.*Kalam)', r'\1      @font-face { font-family: "Kalam"; src: url("assets/Kalam-Bold.ttf") format("truetype"); font-weight: 700; }\n', s, count=1) if "Kalam" not in s else s
    s = re.sub(r'font-family: "[^"]*", sans-serif; font-weight: 900; font-size: \d+px', 'font-family: "Kalam", sans-serif; font-weight: 700; font-size: 86px', s)
    s = re.sub(r"line-height: 1\.12; text-transform: \w+; color: #\w+; -webkit-text-stroke: \d+px #\w+", f"line-height: 1.12; text-transform: none; color: #16254d; -webkit-text-stroke: 22px {PAPER}", s)
    s = re.sub(r'const COLOR = "#\w+", HIGHLIGHT = "#\w+"', f'const COLOR = "#16254d", HIGHLIGHT = "{RED}"', s)
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(s)


class Scene:
    def __init__(self, folder, n, scroll_in=True, scroll_out=True, sheet=None):
        """sheet: the same number for scenes that stay on one part of the page (no scroll between them)."""
        parts = json.load(open(os.path.join(folder, "timings.json"), encoding="utf-8"))
        self.folder, self.n, self.id, self.seconds = folder, n, f"scene{n:02d}", parts[n - 1]["duration"]
        self.html, self.css, self.js, self.after = [], [], [], []
        self.size, self.points, self.free = {}, {}, {}
        if scroll_in:
            self.do("page", "fromTo", {"y": SCROLL}, {"y": 0, "duration": 0.3, "ease": "power3.out"}, 0)
        if scroll_out:
            self.do("page", "to", {"y": -SCROLL, "duration": 0.2, "ease": "power2.in"}, round(self.seconds - 0.2, 3))
        rough, sheet = json.load(open(os.path.join(folder, "assets", "rough.json"), encoding="utf-8")), sheet or n
        for i, (s, x, y, turn) in enumerate(rough):
            if (i + sheet) % 3 == 0:
                continue  # not the same sums on every sheet
            s = rough[(i + 3 * sheet) % len(rough)][0]
            self.html.append(f'<div class="rough{i} rough" data-layout-ignore>{s}</div>')
            self.css.append((f"rough{i}", f"left: {x}px; top: {y}px; transform: rotate({turn}deg);"))

    # --- time
    def do(self, cls, how, *args):
        """One GSAP line for one thing, written out in full: the Studio can only move what it can read."""
        at = args[-1]
        parts = [json.dumps(a) for a in args[:-1]]
        self.js.append(f"""tl.{how}('[data-composition-id="{self.id}"] .{cls}', {", ".join(parts)}, {at:g});""")

    def show(self, cls, at):
        self.css.append((cls, "visibility: hidden;"))
        self.do(cls, "set", {"visibility": "visible"}, at)

    def pop(self, cls, at, lift=70, turn=0):
        """A piece of paper is laid on the page."""
        self.show(cls, at)
        self.do(cls, "fromTo", {"y": -lift, "scale": 1.25, "rotation": turn + 7}, {"y": 0, "scale": 1, "rotation": turn, "duration": 0.22, "ease": "power3.out"}, at)

    # --- things
    def put(self, cls, x, y, w, h, html="", css=""):
        self.html.append(f'<div class="{cls}">{html}</div>')
        self.css.append((cls.split()[0], f"left: {x:g}px; top: {y:g}px; width: {w:g}px; height: {h:g}px; {css}"))

    def text(self, cls, words, x, y, size, color=INK, css="", gap=0):
        """The middle of the letters is at y + 0.47 * size. gap: extra space between them."""
        w = width(words, size) + gap * len(words)
        css += f" letter-spacing: {gap}px;" if gap else ""
        self.size[cls] = (x, y, w, size)
        self.put(f"{cls} hand", x, y, math.ceil(w) + 14, round(size * 1.25), words, f"font-size: {size}px; color: {color}; {css}")
        return x + w

    def piece(self, cls, asset, x, y, w, h, number="", size=110, color=INK):
        """A piece of paper from paper_piece, with a number on it."""
        self.put(f"{cls} piece", x - 8, y - 8, w + 28, h + 32,
                 f'<img src="assets/{asset}" alt=""><b style="width:{w + 16}px;height:{h + 16}px;font-size:{size}px;color:{color}">{number}</b>')

    def ink(self, cls, lines, color=INK, thick=9, seed=None, amp=2.0, css=""):
        """Lines drawn by a pen: one list of points for each stroke."""
        lines = [wobble(p, (seed or self.n * 31) + i + len(self.html), amp) for i, p in enumerate(lines)]
        xs, ys = [x for p in lines for x, _ in p], [y for p in lines for _, y in p]
        x, y, pad = min(xs), min(ys), thick + 4
        w, h = max(xs) - x + pad * 2, max(ys) - y + pad * 2
        paths = "".join(f'<path class="{cls}-{i}" pathLength="1" d="{curve([(a - x + pad, b - y + pad) for a, b in p])}"/>' for i, p in enumerate(lines))
        self.put(f"{cls} ink", x - pad, y - pad, w, h, f'<svg width="{w:.0f}" height="{h:.0f}" stroke="{color}" stroke-width="{thick}">{paths}</svg>', css)
        self.points[cls] = lines

    def mark(self, cls, x, y, w, h):
        """A yellow marker stroke, under the ink: put it before the text."""
        self.put(f"{cls} mark", x, y, w, h)

    def swipe(self, cls, at, seconds=0.22):
        self.css.append((cls, "transform: scaleX(0);"))
        self.do(cls, "fromTo", {"scaleX": 0}, {"scaleX": 1, "duration": seconds, "ease": "power2.out"}, at)

    # --- pens
    def _pen_to(self, pen, x, y, at, hop=0.16):
        free = self.free.get(pen)
        if free is None:
            self.css.append((f"pen-{pen}", "visibility: hidden;"))
            self.do(f"pen-{pen}", "set", {"visibility": "visible", "x": x + 240, "y": y + 420}, max(0, at - hop - 0.02))
            free = max(0, at - hop)
        start = max(free, at - hop)
        if at - start > 0.02:
            self.do(f"pen-{pen}", "to", {"x": x - 60, "y": y, "duration": round(at - start, 3), "ease": "power2.out"}, round(start, 3))
        else:
            self.do(f"pen-{pen}", "set", {"x": x - 60, "y": y}, at)

    def write(self, cls, at, seconds, pen="blue"):
        """The pen writes a text."""
        x, y, w, size = self.size[cls]
        self.show(cls, at)
        self.do(cls, "fromTo", {"clipPath": "inset(-20% 100% -20% -5%)"}, {"clipPath": "inset(-20% -5% -20% -5%)", "duration": seconds, "ease": "none"}, at)
        if pen:
            self._pen_to(pen, x, y + size * 0.8, at)
            n = max(3, round(w / size * 1.6))
            ys = [round(y + size * (0.35 if i % 2 else 0.95), 1) for i in range(n)] + [round(y + size * 0.85, 1)]
            self.do(f"pen-{pen}", "to", {"x": round(x + w - 60, 1), "duration": seconds, "ease": "none"}, at)
            self.do(f"pen-{pen}", "to", {"keyframes": {"y": ys, "easeEach": "sine.inOut"}, "duration": seconds, "ease": "none"}, at)
            self.free[pen] = at + seconds

    def draw(self, cls, at, seconds, pen=None):
        """The pen draws the lines of an ink, one after the other."""
        lines = self.points[cls]
        lengths = [sum(math.dist(a, b) for a, b in zip(p, p[1:])) for p in lines]
        t = at
        for i, (p, length) in enumerate(zip(lines, lengths)):
            d = round(seconds * length / sum(lengths), 3)
            self.css.append((f"{cls}-{i}", "stroke-dasharray: 1 2; stroke-dashoffset: 1.02;"))
            self.show(f"{cls}-{i}", round(t, 3))
            self.do(f"{cls}-{i}", "fromTo", {"strokeDashoffset": 1.02}, {"strokeDashoffset": 0, "duration": d, "ease": "none"}, round(t, 3))
            if pen:
                self._pen_to(pen, *p[0], round(t, 3), 0.16 if i == 0 else 0)
                some = [p[round(k * (len(p) - 1) / 10)] for k in range(11)]
                self.do(f"pen-{pen}", "to", {"keyframes": {"x": [round(x - 60, 1) for x, _ in some], "y": [round(y, 1) for _, y in some], "easeEach": "none"}, "duration": d, "ease": "none"}, round(t, 3))
            t += d
        if pen:
            self.free[pen] = round(t, 3)

    def away(self, pen, at, x=1180, y=1500):
        at = max(at, self.free.get(pen, 0))
        self.do(f"pen-{pen}", "to", {"x": x, "y": y, "duration": 0.3, "ease": "power2.in"}, round(at, 3))
        self.free[pen] = at + 0.3

    def sound(self, asset, at, seconds, volume):
        name = os.path.basename(asset)
        shutil.copy(asset, os.path.join(self.folder, "assets", name))
        self.after.append(f'<audio id="{self.id}-{name.split(".")[0]}" class="clip" src="assets/{name}" data-start="{at:g}" data-duration="{seconds:g}" data-volume="{volume:g}" data-track-index="{5 + len(self.after)}"></audio>')

    # --- file
    def save(self):
        me = f'[data-composition-id="{self.id}"]'
        rules = {}
        for cls, css in self.css:
            rules[cls] = f"{rules.get(cls, '')} {css}".strip()
        own = "\n".join(f"      {me} .{cls} {{ {css} }}" for cls, css in rules.items())
        pens = "\n".join(f'    <div class="pen-{p} pen"><img src="assets/pen-{p}.svg" alt=""></div>' for p in self.free)
        nl = "\n"
        out = f"""<template id="{self.id}-template">
  <div data-composition-id="{self.id}" data-width="1080" data-height="1920" data-duration="{self.seconds:g}">
    <div class="page">
      <div class="paper"></div>
      {(nl + "      ").join(self.html)}
    </div>
{pens}
    <div class="light"></div>
    {(nl + "    ").join(self.after)}
    <style>
      @font-face {{ font-family: "Kalam"; src: url("assets/Kalam-Bold.ttf") format("truetype"); font-weight: 700; }}
      {me} {{ position: absolute; inset: 0; overflow: hidden; background: {PAPER}; font-family: "Kalam", cursive; font-weight: 700; }}
      {me} .page {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }}
      {me} .page > div, {me} .pen {{ position: absolute; }}
      {me} .page .paper {{ left: 0; top: -{SCROLL * 2}px; width: 1080px; height: {1920 + SCROLL * 4}px; background: url("assets/page.svg") repeat-y; }}
      {me} .light {{ position: absolute; inset: 0; pointer-events: none; background: radial-gradient(120% 80% at 25% 18%, rgba(255,255,255,0) 45%, rgba(22,37,77,.08) 100%); }}
      {me} .hand {{ white-space: pre; line-height: 1.25; }}
      {me} .rough {{ font-size: 62px; color: {PENCIL}; opacity: .34; white-space: pre; }}
      {me} .ink svg {{ display: block; overflow: visible; fill: none; stroke-linecap: round; stroke-linejoin: round; }}
      {me} .mark {{ background: {YELLOW}; border-radius: 10px 26px 14px 30px; transform-origin: 0 50%; opacity: .85; }}
      {me} .piece img {{ position: absolute; left: 0; top: 0; width: 100%; height: 100%; }}
      {me} .piece b {{ position: absolute; left: 0; top: 4px; display: flex; align-items: center; justify-content: center; line-height: 1; }}
      {me} .pen {{ left: 0; top: 0; width: 200px; height: 1100px; transform: rotate(-36deg); transform-origin: 60px 0; }}
{own}
    </style>
    <script>
      (function () {{
        const tl = gsap.timeline({{ paused: true }});
        {(nl + "        ").join(self.js)}
        window.__timelines = window.__timelines || {{}};
        window.__timelines["{self.id}"] = tl;
      }})();
    </script>
  </div>
</template>
"""
        with open(os.path.join(self.folder, "compositions", self.id + ".html"), "w", encoding="utf-8", newline="\n") as f:
            f.write(out)
