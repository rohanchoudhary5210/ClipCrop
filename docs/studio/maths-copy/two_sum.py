"""The first reel in the maths copy look, and the example for the next ones: python two_sum.py <project folder>
It writes every scene again, so don't run it after Rohan has changed something in the Studio."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import (CELL, INK, PENCIL, RED, SKY, YELLOW, Scene, arc, box, captions, head, line, paper_piece, ring, start, tick, width,
                 _asset, curve)

P = sys.argv[1]
SFX = os.path.join("tools", "ghosteditor", "library", "sfx")
LIST = [3, 8, 2, 4, 7]
B = 2 * CELL  # one square of the "total 9" strip
start(P, ["3+8=11", "3+2=5", "3+4=7", "3+7=10", "8+2=10", "8+4=12", "8+7=15", "2+4=6"])
for n in LIST + [6, 1, 5]:
    paper_piece(f"sky{n}.svg", n * B, 4 * CELL, SKY, P, cells=n, seed=n)
for n in (2, 7):
    paper_piece(f"yellow{n}.svg", n * B, 4 * CELL, YELLOW, P, cells=n, seed=n + 20)
paper_piece("tile.svg", 148, 148, SKY, P, seed=3)
paper_piece("tile-yellow.svg", 148, 148, YELLOW, P, seed=4)
X = [120 + i * 158 for i in range(5)]


def tiles(s, y):
    for i, n in enumerate(LIST):
        s.piece(f"tile{i}", "tile.svg", X[i], y, 148, 148, n, 104)


# 1. Two loops are being written, the red pen gives them 0/10
s = Scene(P, 1, scroll_in=False)
s.text("title", "Q.1  Two Sum", 120, 286, 92)
s.ink("under", [line(120, 400, 640, 404)], INK, 6)
s.text("outer", "for i in list:", 120, 452, 112)
s.text("inner", "for j in list:", 208, 596, 112)
big, small = ring(262, 900, 118, 110, start=-1.2, turns=0.86), ring(262, 900, 56, 52, start=-1.2, turns=0.84)
s.ink("loop0", [big, head(big, 44)], INK, 13)
s.ink("loop1", [small, head(small, 34)], INK, 11)
s.write("inner", 0.0, 0.62)
s.do("loop0", "fromTo", {"rotation": 0}, {"rotation": 150, "duration": 1.55, "ease": "none"}, 0)
s.do("loop1", "fromTo", {"rotation": 0}, {"rotation": 900, "duration": 1.55, "ease": "none"}, 0)
s.away("blue", 0.66)
s.ink("circle", [ring(500, 590, 430, 172, start=-2.6, turns=1.12, grow=0.03)], RED, 15, amp=4)
s._pen_to("red", 700, 760, 1.28)
s.draw("circle", 1.5, 0.5, "red")
s.text("marks", "0/10", 456, 796, 196, RED, gap=12)
s.write("marks", 2.14, 0.5, "red")
s.ink("marksline", [line(462, 1010, 872, 1000)], RED, 13)
s.draw("marksline", 2.72, 0.12, "red")
s.away("red", 2.9)
s.do("page", "fromTo", {"scale": 1}, {"scale": 1.035, "duration": 0.16, "ease": "power3.out"}, 2.0)
s.sound(os.path.join(SFX, "marker-scribble.wav"), 1.5, 0.54, 0.4)
s.save()

# 2. The question: five numbers on paper, two of them must make 9
s = Scene(P, 2, scroll_out=False)
s.text("name", "list", 120, 300, 100)
s.write("name", 0.34, 0.3)
s.away("blue", 0.68)
tiles(s, 440)
for i, at in enumerate((1.12, 1.18, 1.24, 1.33, 1.42)):
    s.pop(f"tile{i}", at)
s.mark("yellow", 684, 722, 196, 194)
s.ink("gap0", [box(120, 748, 176, 176)], INK, 10)
s.ink("gap1", [box(396, 748, 176, 176)], INK, 10)
s.text("plus", "+", 310, 756, 130)
s.text("equal", "=", 588, 756, 130)
s.text("nine", "9", 712, 702, 230)
s.draw("gap0", 1.84, 0.22, "blue")
s.draw("gap1", 2.14, 0.22, "blue")
for i, (at, lift) in enumerate(((2.3, -26), (2.42, -26), (2.36, -26), (2.52, -26), (2.46, -26))):
    s.do(f"tile{i}", "to", {"y": lift, "duration": 0.14, "ease": "power2.out", "yoyo": True, "repeat": 1}, at)
s.write("plus", 2.84, 0.14)
s.write("equal", 3.1, 0.14)
s.write("nine", 3.42, 0.26)
s.swipe("yellow", 3.62)
s.away("blue", 3.8)
s.sound(os.path.join(SFX, "wood-hit.wav"), 1.16, 0.24, 0.35)
s.save()

# 3. Every pair with every pair: ten arcs, then a mess of five crore
r = random.Random(5)
web = "".join(f'<path d="{curve(arc(20 + 15 * a, 560, 20 + 15 * b, 560, (b - a) * 5.2, 8))}"/>' for a in range(56) for b in range(a + 1, 56) if r.random() < 0.42)
_asset(P, "web.svg", f'<svg xmlns="http://www.w3.org/2000/svg" width="870" height="600" fill="none" stroke="{INK}" stroke-opacity=".34" stroke-width="2.4">{web}</svg>')
s = Scene(P, 3, scroll_in=False, sheet=2)
tiles(s, 440)
for i in range(5):
    s.do(f"tile{i}", "fromTo", {"y": 0}, {"y": 380, "duration": 0.26, "ease": "power2.inOut"}, 0)
pairs = [(a, b) for a in range(5) for b in range(a + 1, 5)]
at = 0.3
for k, (a, b) in enumerate(pairs):
    s.ink(f"arc{k}", [arc(X[a] + 74, 806, X[b] + 74, 806, 52 + (b - a) * 48)], INK, 8)
    s.draw(f"arc{k}", round(at, 3), 0.15, "blue" if k < 3 else None)
    at += 0.155 - k * 0.006
s.away("blue", 0.9)
s.put("web", 108, 300, 870, 600, '<img src="assets/web.svg" width="870" height="600" alt="">')
s.css.append(("web", "clip-path: inset(0% 100% 0% 0%);"))
s.do("web", "fromTo", {"clipPath": "inset(0% 100% 0% 0%)"}, {"clipPath": "inset(0% 0% 0% 0%)", "duration": 1.3, "ease": "power1.in"}, 1.96)
for i in range(5):
    s.do(f"tile{i}", "to", {"scale": 0.12, "y": 414, "duration": 0.24, "ease": "power2.in"}, 1.72 + i * 0.01)
    s.do(f"tile{i}", "set", {"visibility": "hidden"}, 1.97)
for k in range(10):
    s.do(f"arc{k}", "to", {"opacity": 0, "duration": 0.12}, 1.84)
s.text("many", "10,000 number", 120, 896, 108)
s.write("many", 1.98, 0.6)
s.away("blue", 2.62)
s.text("crore", "5,00,00,000", 120, 470, 158, RED, "-webkit-text-stroke: 30px #fdfdf8; paint-order: stroke fill;")
s.show("crore", 3.4)
s.do("crore", "fromTo", {"scale": 1.9, "rotation": -9}, {"scale": 1, "rotation": -5, "duration": 0.24, "ease": "power4.out"}, 3.4)
s.do("crore", "to", {"scale": 1.04, "duration": 0.8, "ease": "none"}, 3.64)
s.sound(os.path.join(SFX, "impact-2.wav"), 3.4, 1.1, 0.4)
s.save()

# 4. The idea on squared paper: 9 squares, a number fills some, the rest is its partner
TOP = 484
HALO = "-webkit-text-stroke: 26px #fdfdf8; paint-order: stroke fill;"


def strip(s, y):
    s.ink("strip", [box(120, y, 9 * B, 4 * CELL, 8)] + [line(120 + i * B, y, 120 + i * B, y + 4 * CELL) for i in range(1, 9)], INK, 7)


s = Scene(P, 4)
strip(s, TOP)
s.draw("strip", 0.26, 0.42, "blue")
s.text("total", "total 9", 120, 322, 116)
s.write("total", 0.0, 0.01, None)
s.away("blue", 0.7)
for k, (n, at) in enumerate(((3, 0.72), (8, 1.0), (4, 1.26), (3, 1.46))):
    s.piece(f"step{k}", f"sky{n}.svg", 120, TOP, n * B, 4 * CELL, n, 140)
    s.show(f"step{k}", at)
    s.do(f"step{k}", "fromTo", {"x": -90}, {"x": 0, "duration": 0.14, "ease": "power3.out"}, at)
    if k < 3:
        s.do(f"step{k}", "set", {"visibility": "hidden"}, (1.0, 1.26, 1.46)[k])
s.ink("rest", [box(120 + 3 * B + 10, TOP + 12, 6 * B - 20, 4 * CELL - 24, 0)], RED, 12)
s.draw("rest", 1.78, 0.36, "red")
s.text("partner", "partner", 470, 700, 130, RED)
s.write("partner", 2.1, 0.36, "red")
s.away("red", 2.5)
s.text("ask", "6?", 120 + 6 * B - width("6?", 150) / 2, TOP + 16, 150, RED, HALO)
s.show("ask", 2.4)
s.do("ask", "fromTo", {"scale": 0.4, "rotation": -14}, {"scale": 1, "rotation": 0, "duration": 0.24, "ease": "back.out(2)"}, 2.4)
s.do("ask", "to", {"rotation": 9, "duration": 0.16, "ease": "sine.inOut", "yoyo": True, "repeat": 3}, 2.72)
s.save()

# 5 and 6 share a page: the strip on top, the hash map below
ROW, TABLE = 2 * CELL, 14 * CELL


def table(s, rows, drawn):
    s.text("mapname", "hash map", 120, TABLE - 106, 92)
    s.ink("frame", [box(120, TABLE, 17 * CELL, 4 * ROW, 8), line(120 + 8.5 * CELL, TABLE, 120 + 8.5 * CELL, TABLE + 4 * ROW)]
          + [line(120, TABLE + i * ROW, 120 + 17 * CELL, TABLE + i * ROW) for i in range(1, 4)], INK, 7)
    for i, n in enumerate(rows):
        y = TABLE + i * ROW + 3
        s.text(f"key{i}", str(n), 120 + 3.8 * CELL, y, 88)
        s.text(f"val{i}", f"index {i}", 120 + 10 * CELL, y + 5, 76)


s = Scene(P, 5, scroll_out=False)
strip(s, 6.5 * CELL)
table(s, [3], False)
s.piece("three", "sky3.svg", 120, 6.5 * CELL, 3 * B, 4 * CELL, 3, 140)
s.piece("copy", "tile.svg", 120 + 1.5 * B - 74, 6.5 * CELL + 14, 148, 148, 3, 104)
s.do("three", "fromTo", {"x": -420}, {"x": 0, "duration": 0.26, "ease": "power3.out"}, 0.04)
s.ink("rest", [box(120 + 3 * B + 10, 6.5 * CELL + 12, 6 * B - 20, 4 * CELL - 24, 0)], RED, 12)
s.draw("rest", 0.5, 0.3, "red")
s.text("ask", "6?", 120 + 6 * B - width("6?", 150) / 2, 6.5 * CELL + 16, 150, RED, HALO)
s.write("ask", 0.84, 0.24, "red")
look = arc(120 + 6.4 * B, 11 * CELL, 120 + 13 * CELL, TABLE + 2 * ROW, -90)
s.ink("look", [look, head(look, 46)], RED, 11)
s.draw("look", 1.2, 0.38, "red")
s.ink("no", [line(600, TABLE + 70, 800, TABLE + 270), line(800, TABLE + 60, 596, TABLE + 282)], RED, 20)
s.draw("no", 1.68, 0.26, "red")
s.away("red", 1.98)
s.do("no", "to", {"opacity": 0, "duration": 0.14}, 2.5)
s.do("look", "to", {"opacity": 0, "duration": 0.14}, 2.5)
s.show("copy", 2.3)
s.do("copy", "fromTo", {"x": 0, "y": 0, "scale": 1, "rotation": 0}, {"x": 60, "y": 312, "scale": 0.55, "rotation": -8, "duration": 0.42, "ease": "power2.inOut"}, 2.34)
s.do("copy", "to", {"opacity": 0, "scale": 0.4, "duration": 0.14}, 3.1)
s.write("key0", 3.18, 0.16)
s.write("val0", 3.4, 0.4)
s.away("blue", 3.86)
s.sound(os.path.join(SFX, "pencil-write.wav"), 3.15, 0.75, 0.5)
s.save()

s = Scene(P, 6, scroll_in=False, sheet=5)
strip(s, 6.5 * CELL)
s.mark("found", 128, TABLE + 2 * ROW + 6, 17 * CELL - 16, ROW - 12)
table(s, LIST[:4], True)
s.piece("three", "sky3.svg", 120, 6.5 * CELL, 3 * B, 4 * CELL, 3, 140)
s.do("three", "to", {"x": -520, "duration": 0.16, "ease": "power2.in"}, 0)
for k, (n, at) in enumerate(((8, 0.14), (2, 0.46), (4, 0.78))):
    s.piece(f"step{k}", f"sky{n}.svg", 120, 6.5 * CELL, n * B, 4 * CELL, n, 140)
    s.show(f"step{k}", at)
    s.do(f"step{k}", "fromTo", {"x": -160}, {"x": 0, "duration": 0.12, "ease": "power3.out"}, at)
    s.do(f"step{k}", "set", {"visibility": "hidden"}, at + 0.32 if k < 2 else 1.24)
    s.write(f"key{k + 1}", at + 0.1, 0.07)
    s.write(f"val{k + 1}", round(at + 0.18, 2), 0.13)
s.away("blue", 1.12)
s.piece("seven", "sky7.svg", 120, 6.5 * CELL, 7 * B, 4 * CELL, 7, 140)
s.show("seven", 1.26)
s.do("seven", "fromTo", {"x": -760}, {"x": 0, "duration": 0.24, "ease": "power3.out"}, 1.26)
s.ink("rest", [box(120 + 7 * B + 10, 6.5 * CELL + 12, 2 * B - 20, 4 * CELL - 24, 0)], RED, 12)
s.draw("rest", 1.62, 0.26, "red")
s.text("ask", "2?", 120 + 8 * B - width("2?", 120) / 2, 6.5 * CELL + 30, 120, RED, HALO)
s.write("ask", 1.94, 0.22, "red")
s.swipe("found", 2.84, 0.26)
s.ink("circle", [ring(120 + 4.2 * CELL, TABLE + 2.5 * ROW, 118, 62, turns=1.1, grow=0.04)], RED, 12)
s.draw("circle", 3.02, 0.36, "red")
s.away("red", 3.5)
s.sound(os.path.join(SFX, "reaction-ding-ding.wav"), 2.9, 0.87, 0.3)
s.save()

# 7. The two pieces close the strip, one loop goes round, five crore becomes ten thousand
s = Scene(P, 7)
Y7 = 7 * CELL
strip(s, Y7)
s.piece("seven", "yellow7.svg", 120, Y7, 7 * B, 4 * CELL, 7, 140)
s.piece("two", "yellow2.svg", 120 + 7 * B, Y7, 2 * B, 4 * CELL, 2, 140)
s.do("two", "fromTo", {"x": 260, "y": -60, "rotation": 14}, {"x": 0, "y": 0, "rotation": 0, "duration": 0.24, "ease": "power3.in"}, 0.16)
s.do("seven", "fromTo", {"x": 0}, {"x": -12, "duration": 0.07, "ease": "power2.out", "yoyo": True, "repeat": 1}, 0.4)
turn = ring(516, Y7 + 2 * CELL, 452, 150, start=-2.0, turns=0.93)
s.ink("once", [turn, head(turn, 52)], INK, 14)
s.draw("once", 0.88, 0.62, "blue")
s.text("crore", "5,00,00,000", 120, 566, 130, RED)
s.show("crore", 1.94)
s.do("crore", "fromTo", {"scale": 1.35}, {"scale": 1, "duration": 0.18, "ease": "power3.out"}, 1.94)
s.away("blue", 1.54)
s.ink("cut", [line(100, 672, 800, 624), line(110, 704, 806, 654)], RED, 16)
s.draw("cut", 2.56, 0.3, "red")
s.away("red", 2.9)
s.mark("yellow", 112, 752, 640, 192)
s.text("few", "10,000", 132, 738, 226)
s.swipe("yellow", 3.24, 0.26)
s.write("few", 3.26, 0.42)
s.away("blue", 3.74)
s.sound(os.path.join(SFX, "wood-hit.wav"), 0.4, 0.24, 0.45)
s.save()

# 8. The rule, in a box, as in every maths copy
s = Scene(P, 8)
s.ink("frame", [box(120, 300, 770, 690, 14)], INK, 12)
s.ink("frame2", [box(140, 320, 730, 650, 10)], INK, 5)
s.draw("frame", 0.02, 0.4, "blue")
s.draw("frame2", 0.3, 0.2)
s.away("blue", 0.43)
for k, x in enumerate((330, 640)):
    lp = ring(x, 474, 96, 92, start=-1.2, turns=0.86)
    s.ink(f"loop{k}", [lp, head(lp, 40)], RED, 14)
    s.draw(f"loop{k}", 0.52 + k * 0.2, 0.2, "red")
    s.do(f"loop{k}", "to", {"rotation": 300, "duration": 2.1, "ease": "none"}, 0.96)
s.away("red", 1.0)
down = line(505, 600, 505, 716)
s.ink("down", [down, [(462, 676), (505, 722), (548, 676)]], INK, 14)
s.draw("down", 1.36, 0.22, "blue")
s.mark("yellow", 166, 740, 680, 160)
s.text("rule", "hash map", 505 - width("hash map", 158) / 2, 740, 158)
s.write("rule", 1.84, 0.4)
s.swipe("yellow", 2.2)
s.away("blue", 2.3)
s.save()

# 9. The end of every reel: the tick, 10/10, the next question
s = Scene(P, 9, scroll_out=False)
s.ink("tick", [tick(120, 300, 300)], RED, 30, amp=1.2)
s.draw("tick", 0.12, 0.26, "red")
s.text("marks", "10/10", 440, 328, 188, RED, gap=10)
s.write("marks", 0.46, 0.34, "red")
s.away("red", 0.84)
s.text("next", "Q.2  ? ? ?", 120, 660, 128)
s.write("next", 0.84, 0.44)
s.mark("yellow", 128, 866, 480, 130)
s.text("follow", "Follow", 370 - width("Follow", 128) / 2, 871, 128)
s.ink("button", [box(120, 858, 500, 146, 12)], INK, 11)
s.write("follow", 1.42, 0.26)
s.draw("button", 1.7, 0.3, "blue")
s.swipe("yellow", 1.86)
s.away("blue", 2.04)
s.do("tick", "to", {"scale": 1.05, "duration": 1.2, "ease": "none"}, 1.0)
s.save()
captions(P)
