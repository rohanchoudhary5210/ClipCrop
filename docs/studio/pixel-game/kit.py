"""Pixel game: a coding question is a level of an old console game. A reel's build script puts its scenes together with this.

One pixel of the art is 8 px of the screen (PX), so every place and size is a multiple of 8.
Every scene comes out as plain HTML that Rohan can drag in the Studio.
"""
import json
import math
import os
import re
import shutil
import struct

import art
from art import CYAN, GOLD, INK, LIME, NAVY, ORANGE, PX, RED, SILVER, SKY, WHITE  # noqa: F401 (for the reels)

HERE = os.path.dirname(os.path.abspath(__file__))
GROUND = 984            # the hero's feet; under it the talk box (captions) and the earth
TILE = 1024             # the world repeats after this many px: that is how far it scrolls between two scenes
STEP = 0.2              # seconds a scene takes to leave
LETTERS = 1400 / 75     # Jersey 10: this many of its pixels make the letter size


def _advances(font):
    """How wide each plain letter is, for a letter size of 1 (straight from the file: no font library here)."""
    f = open(os.path.join(HERE, font), "rb").read()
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


ADVANCE = _advances("Jersey10-Regular.ttf")


def width(text, size, big=True):
    """big: Press Start 2P, where every letter is a square; its spaces are made narrower."""
    return (len(text) - 0.4 * text.count(" ")) * size if big else sum(ADVANCE.get(c, 0.6) for c in text) * size


def small(pixels):
    """The letter size of Jersey 10 that makes its pixels this many px big."""
    return round(pixels * LETTERS, 2)


def start(folder):
    art.everything(folder)
    for f in ("PressStart2P-Regular.ttf", "Jersey10-Regular.ttf"):
        shutil.copy(os.path.join(HERE, f), os.path.join(folder, "assets", f))


def captions(folder):
    """The captions stand in the talk box: white, the spoken word in gold. ClipCrop keeps this look when a line changes."""
    p = os.path.join(folder, "compositions", "captions.html")
    if not os.path.exists(p):
        return
    s = open(p, encoding="utf-8", newline="").read()
    if "Jersey" not in s:
        s = s.replace("<style>", '<style>\n      @font-face { font-family: "Jersey 10"; src: url("assets/Jersey10-Regular.ttf") format("truetype"); }', 1)
    s = re.sub(r'font-family: "[^"]*", sans-serif; font-weight: \d+; font-size: \d+px', 'font-family: "Jersey 10", sans-serif; font-weight: 400; font-size: 112px', s)
    s = re.sub(r"line-height: [\d.]+; text-transform: \w+; color: #\w+; -webkit-text-stroke: \d+px #\w+",
               f"height: 224px; display: flex; flex-wrap: wrap; justify-content: center; align-content: center; line-height: .86; text-transform: none; color: {WHITE}; -webkit-text-stroke: 0px {INK}", s)
    s = re.sub(r'const COLOR = "#\w+", HIGHLIGHT = "#\w+"', f'const COLOR = "{WHITE}", HIGHLIGHT = "{GOLD}"', s)
    s = re.sub(r"margin: 0 [\d.]+em", "margin: 0 0.13em", s)
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(s)


class Scene:
    def __init__(self, folder, n, mood="day", come="scroll", leave="scroll", place=0):
        """mood: day, danger or night. come, leave: "scroll" (the hero runs on), "wipe" (another world) or "" (the next scene stands
        in the same place). place: how many times the world has scrolled before this scene."""
        parts = json.load(open(os.path.join(folder, "timings.json"), encoding="utf-8"))
        self.folder, self.id, self.seconds = folder, f"scene{n:02d}", parts[n - 1]["duration"]
        self.mood, self.place, self.used = mood, place, {}
        self.html, self.ui, self.css, self.js, self.after, self.hidden = [], [], [], [], [], set()
        self.layers = [("hills", 256), ("clouds", 128), ("ground", TILE), ("stage", TILE)]
        end = self.end = round(self.seconds - STEP, 3)
        if come == "scroll":
            self.scroll(0, 0.36, 1, 0, "power2.out")
        if leave == "scroll":
            self.scroll(end, STEP, 0, -1, "power1.in")
        if come == "wipe":
            self.do("wipe", "fromTo", {"scaleY": 1}, {"scaleY": 0, "duration": STEP, "ease": "steps(6)"}, 0)
            self.css.append(("wipe", "transform-origin: 50% 100%;"))
        elif leave == "wipe":
            self.do("wipe", "set", {"scaleY": 0}, 0)
        else:
            self.css.append(("wipe", "visibility: hidden;"))
        if leave == "wipe":
            self.do("wipe", "set", {"transformOrigin": "50% 0%"}, end - 0.02)
            self.do("wipe", "to", {"scaleY": 1, "duration": STEP, "ease": "steps(6)"}, end)

    # --- time
    def do(self, cls, how, *args):
        """One GSAP line for one thing, written out in full: the Studio can only move what it can read."""
        at = round(max(0, args[-1]), 3)
        args = [dict(a) for a in args[:-1]]
        if how == "fromTo" and at > 0:
            args[-1]["immediateRender"] = False
        self.js.append(f"""tl.{how}('[data-composition-id="{self.id}"] .{cls}', {", ".join(json.dumps(a) for a in args)}, {at:g});""")

    def scroll(self, at, seconds, a, b, ease="none", stage=True):
        for layer, far in self.layers:
            if stage or layer != "stage":
                self.do(layer, "fromTo", {"x": a * far}, {"x": b * far, "duration": seconds, "ease": ease}, at)

    def show(self, cls, at):
        if cls not in self.hidden:
            self.hidden.add(cls)
            self.css.append((cls, "visibility: hidden;"))
        self.do(cls, "set", {"visibility": "visible"}, at)

    def hide(self, cls, at):
        self.do(cls, "set", {"visibility": "hidden"}, at)

    def pop(self, cls, at, big=1.6):
        """Jumps out at the viewer in three frames."""
        self.show(cls, at)
        self.do(cls, "fromTo", {"scale": big}, {"scale": 1, "duration": 0.16, "ease": "steps(4)"}, at)

    def fall(self, cls, at, lift=320, seconds=0.3):
        """Falls in from above and bounces once."""
        self.show(cls, at)
        self.do(cls, "fromTo", {"y": -lift}, {"y": 0, "duration": seconds, "ease": "bounce.out"}, at)

    def hop(self, cls, at, high=96, seconds=0.34):
        self.do(cls, "to", {"y": -high, "duration": seconds / 2, "ease": "power2.out", "yoyo": True, "repeat": 1}, at)

    def blink(self, cls, at, times=3, every=0.12):
        for i in range(times):
            self.hide(cls, at + i * every)
            self.do(cls, "set", {"visibility": "visible"}, at + (i + 0.5) * every)

    def shake(self, at, strong=16):
        self.do("world", "to", {"keyframes": {"x": [strong, -strong, strong / 2, -strong / 2, 0], "easeEach": "none"}, "duration": 0.24, "ease": "none"}, at)

    # --- things. Those of the stage scroll with the world, those of the ui stay on the screen
    def put(self, cls, x, y, w, h, html="", css="", ui=False):
        (self.ui if ui else self.html).append(f'<div class="{cls}">{html}</div>')
        self.css.append((cls.split()[0], f"left: {x:g}px; top: {y:g}px; width: {w:g}px; height: {h:g}px; {css}"))

    def pic(self, cls, name, x, y, w, h, ui=False, css=""):
        """w, h: the size of the picture in pixels of the art."""
        self.put(f"{cls} px", x, y, w * PX, h * PX, f'<img src="assets/{name}" alt="">', css, ui)

    def text(self, cls, words, x, y, size, color=WHITE, big=True, ui=False, edge=INK, css=""):
        """Letters with an edge of ink, as in a game. big: Press Start 2P; otherwise Jersey 10. Returns where the text ends."""
        w, p = width(words, size, big), round(size / (8 if size < 110 else 14) if big else size / LETTERS)
        edges = ", ".join(f"{a * p}px {b * p}px 0 {edge}" for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1), (0, 2), (1, 2), (-1, 2))) if edge else "none"
        self.put(f"{cls} {'big' if big else 'small'}", x, y, math.ceil(w) + p, round(size * (1 if big else 0.8)), words, f"font-size: {size}px; color: {color}; text-shadow: {edges}; {css}", ui)
        return x + w

    def mid(self, cls, words, y, size, color=WHITE, big=True, ui=False, center=504, **more):
        """A text in the middle of the part of the screen that no app covers."""
        return self.text(cls, words, round((center - width(words, size, big) / 2) / 4) * 4, y, size, color, big, ui, **more)

    def block(self, cls, n, x, y, picture="block.png", size=18, color=WHITE, ui=False):
        """A block with a number; size in pixels of the art."""
        side = size * PX
        letters = 96 if len(str(n)) == 1 else 64
        letters = letters * size // 18 // 8 * 8
        edge = f"text-shadow: 0 {letters // 8}px 0 {INK};" if color == WHITE else ""
        self.put(f"{cls} px", x, y, side, side, f'<img src="assets/{picture}" alt=""><b style="font-size:{letters}px;color:{color};{edge}">{n}</b>', "", ui)

    def reel(self, cls, lines, x, y, size, color, times, big=False, w=768, right=False):
        """A counter: shows one line after the other, at the given times."""
        high = round(size * (1.25 if big else 0.8))
        self.put(f"{cls} reel {'big' if big else 'small'}", x, y, w, high, f'<div class="{cls}-in">' + "".join(f"<i>{t}</i>" for t in lines) + "</div>",
                 f"font-size: {size}px; color: {color}; line-height: {high}px;" + (" text-align: right;" if right else ""))
        for i, at in enumerate(times):
            self.do(f"{cls}-in", "set", {"y": -high * i}, at)

    def strip(self, cls, name, size, x, y, frames=12):
        """A picture made of frames: a loop that runs round."""
        side = size * PX
        self.put(f"{cls} px", x, y, side, side, "", f'background: url("assets/{name}") 0 0 / {side * frames}px {side}px repeat-x;')
        self.used[cls] = (side, frames)

    def spin(self, cls, at, turns, seconds):
        side, frames = self.used[cls]
        self.do(cls, "fromTo", {"backgroundPosition": "0px 0px"}, {"backgroundPosition": f"{-side * frames}px 0px", "duration": round(seconds / turns, 3), "ease": f"steps({frames})", "repeat": turns - 1}, at)

    # --- the hero
    def hero(self, x=128, pose="stand"):
        self.put("hero px", x, GROUND - 26 * PX, 20 * PX, 26 * PX, "", f'background: url("assets/hero.png") {-160 * art.POSES.index(pose)}px 0 / {160 * len(art.POSES)}px 208px no-repeat;', ui=True)

    def pose(self, name, at):
        self.do("hero", "set", {"backgroundPosition": f"{-160 * art.POSES.index(name)}px 0px"}, at)

    def run(self, at, until, then="stand"):
        i = 0
        while at < until - 0.04:
            self.pose(("run1", "run2")[i % 2], at)
            at, i = at + 0.09, i + 1
        if then:
            self.pose(then, until)

    def jump(self, at, high=120, seconds=0.4, then="stand"):
        self.pose("jump", at)
        self.hop("hero", at, high, seconds)
        self.pose(then, at + seconds)

    def sound(self, name, at, seconds, volume):
        """A sound made by art.py, or a file from the library."""
        if os.path.dirname(name):
            shutil.copy(name, os.path.join(self.folder, "assets", os.path.basename(name)))
            name = os.path.basename(name)
        self.after.append(f'<audio id="{self.id}-{name.split(".")[0]}" class="clip" src="assets/{name}" data-start="{at:g}" data-duration="{seconds:g}" data-volume="{volume:g}" data-track-index="{5 + len(self.after)}"></audio>')

    # --- file
    def save(self):
        me, nl = f'[data-composition-id="{self.id}"]', "\n"
        rules = {}
        for cls, css in self.css:
            rules[cls] = f"{rules.get(cls, '')} {css}".strip()
        own = nl.join(f"      {me} .{cls} {{ {css} }}" for cls, css in rules.items())
        out = f"""<template id="{self.id}-template">
  <div data-composition-id="{self.id}" data-width="1080" data-height="1920" data-duration="{self.seconds:g}">
    <div class="world">
      <div class="sky px"></div>
      <div class="clouds px"></div>
      <div class="hills px"></div>
      <div class="stage">
        {(nl + "        ").join(self.html)}
      </div>
      {(nl + "      ").join(self.ui)}
      <div class="wipe"></div>
      <div class="ground px"></div>
    </div>
    <div class="talk px"><img src="assets/talk.png" alt=""></div>
    {(nl + "    ").join(self.after)}
    <style>
      @font-face {{ font-family: "Press Start 2P"; src: url("assets/PressStart2P-Regular.ttf") format("truetype"); }}
      @font-face {{ font-family: "Jersey 10"; src: url("assets/Jersey10-Regular.ttf") format("truetype"); }}
      {me} {{ position: absolute; inset: 0; overflow: hidden; background: {INK}; }}
      {me} .world, {me} .stage {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }}
      {me} .world > div, {me} .stage > div, {me} .talk {{ position: absolute; }}
      {me} .px, {me} .px img {{ image-rendering: pixelated; }}
      {me} .px img {{ position: absolute; left: 0; top: 0; width: 100%; height: 100%; }}
      {me} .px b {{ position: absolute; left: 4%; top: 0; width: 100%; height: 98%; display: flex; align-items: center; justify-content: center; font: 400 96px/1 "Press Start 2P", monospace; }}
      {me} .big {{ font-family: "Press Start 2P", monospace; line-height: 1; white-space: pre; word-spacing: -.4em; }}
      {me} .small {{ font-family: "Jersey 10", sans-serif; line-height: .8; white-space: pre; }}
      {me} .reel {{ overflow: hidden; }}
      {me} .reel i {{ display: block; font-style: normal; }}
      {me} .sky {{ left: -24px; top: 0; width: 1128px; height: {GROUND}px; background: url("assets/sky-{self.mood}.png") 0 0 / 1128px 984px; }}
      {me} .clouds {{ left: -{TILE}px; top: 24px; width: {TILE * 4}px; height: 320px; background: url("assets/clouds-{self.mood}.png") {-256 * self.place % TILE}px 0 / {TILE}px 320px repeat-x; }}
      {me} .hills {{ left: -{TILE}px; top: {GROUND - 480}px; width: {TILE * 4}px; height: 480px; background: url("assets/hills-{self.mood}.png") {-512 * self.place % TILE}px 0 / {TILE}px 480px repeat-x; }}
      {me} .ground {{ left: -{TILE}px; top: {GROUND - 16}px; width: {TILE * 4}px; height: 936px; background: url("assets/ground.png") 0 0 / {TILE}px 936px repeat-x; }}
      {me} .wipe {{ left: -24px; top: 0; width: 1128px; height: {GROUND}px; background: {INK}; }}
      {me} .talk {{ left: 72px; top: 1016px; width: 936px; height: 248px; }}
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


MENU = 592


def the_end(folder, n, level, next_at, follow_at):
    """The last scene of every reel: clear, then a menu. next_at, follow_at: when "agle" and "follow" are spoken."""
    art.window(folder, "menu.png", 74, 46)
    s = Scene(folder, n, "day", come="wipe", leave="", place=3)
    s.mid("level", f"LEVEL {level}", 288, 56, WHITE, ui=True)
    s.mid("clear", "CLEAR!", 368, 120, GOLD, ui=True)
    s.pop("clear", 0.16, 2)
    for i in range(3):
        s.pic(f"star{i}", "star.png", 408 + i * 152 - 88, 504 - (16 if i == 1 else 0), 14, 13, ui=True, css="width: 84px; height: 78px;")
        s.pop(f"star{i}", 0.3 + i * 0.12, 2.4)
    s.pic("menu", "menu.png", 312, MENU, 74, 46, ui=True)
    s.put("pick", 344, MENU + 32, 528, 96, css="background: #3b5dc9;", ui=True)
    s.do("pick", "set", {"y": 104}, next_at)
    s.do("pick", "set", {"y": 208, "backgroundColor": GOLD}, follow_at)
    s.text("save", "SAVE", 456, MENU + 52, 56, WHITE, ui=True, edge="")
    s.text("next", f"LEVEL {level + 1}", 456, MENU + 156, 56, WHITE, ui=True, edge="")
    s.text("follow", "FOLLOW", 456, MENU + 260, 56, WHITE, ui=True, edge="")
    s.do("follow", "set", {"color": INK}, follow_at)
    s.pic("tick", "tick.png", 744, MENU + 44, 11, 9, ui=True)
    s.pop("tick", 0.3, 2)
    s.pic("hand", "hand.png", 352, MENU + 40, 12, 10, ui=True)
    s.do("hand", "set", {"y": 104}, next_at)
    s.do("hand", "set", {"y": 208}, follow_at)
    s.do("hand", "to", {"x": 16, "duration": 0.1, "ease": "steps(1)", "yoyo": True, "repeat": 5}, follow_at + 0.04)
    s.hop("follow", follow_at + 0.58, 16, 0.2)
    s.hero()
    s.jump(0.2, 72, 0.36)
    s.jump(follow_at + 0.04, 72, 0.36, "up")
    s.sound("coin.wav", round(follow_at + 0.58, 3), 0.33, 0.28)  # after the last word, not on "follow"
    s.save()
