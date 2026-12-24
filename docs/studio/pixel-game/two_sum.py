"""Two Sum as a level of a pixel game: python two_sum.py <project folder>
It writes every scene again, so don't run it after Rohan has changed something in the Studio."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from art import dashed, flat, window
from kit import GOLD, GROUND, INK, LIME, ORANGE, RED, SKY, WHITE, Scene, captions, small, start, the_end

P = sys.argv[1]
LIST = [3, 8, 2, 4, 7]
X = [128 + i * 152 for i in range(5)]
FIVE_CRORE = "5,00,00,000"
start(P)


def blocks(s, y):
    for i, n in enumerate(LIST):
        s.block(f"block{i}", n, X[i], y)


# 1. Two loops against the interviewer: GAME OVER
s = Scene(P, 1, "danger", come="", leave="wipe")
s.mid("level", "LEVEL 1", 296, 56, GOLD, ui=True)
s.mid("title", "TWO SUM", 376, 104, ui=True)
s.pic("beam", "beam.png", 272, 704, 56, 26)
s.strip("outer", "loop-big.png", 30, 296, 736)
s.strip("inner", "loop-small.png", 18, 344, 784)
s.text("word", "for for", 184, 568, small(8), WHITE, False)
s.spin("outer", 0, 5, 2.4)
s.spin("inner", 0, 9, 2.4)
for loop in ("outer", "inner"):
    s.do(loop, "fromTo", {"x": -120, "scale": 0.6}, {"x": 0, "scale": 1, "duration": 0.3, "ease": "power2.out"}, 0)
s.do("word", "fromTo", {"y": 40}, {"y": 0, "duration": 0.24, "ease": "back.out(2)"}, 0)
s.pic("boss", "boss.png", 568, GROUND - 52 * 8 + 8, 44, 52)
s.pic("angry", "boss-angry.png", 568, GROUND - 52 * 8 + 8, 44, 52)
s.fall("boss", 0.94, 760, 0.3)
s.shake(1.05)
s.show("beam", 1.6)
s.show("angry", 1.88)
s.hide("boss", 1.88)
s.blink("outer", 1.9, 3, 0.1)
s.blink("inner", 1.9, 3, 0.1)
s.hero()
s.jump(0.1, 56, 0.3)
s.pose("hurt", 2.0)
s.do("hero", "to", {"x": -40, "duration": 0.2, "ease": "power2.out"}, 2.0)
for thing in ("outer", "inner", "beam", "word"):
    s.hide(thing, 2.22)
s.hide("title", 2.36)
s.hide("level", 2.36)
s.put("dark", 0, 0, 1080, GROUND, css="background: rgba(26,28,44,.66);", ui=True)
s.show("dark", 2.36)
s.text("over1", "GAME", 136, 368, 184, WHITE, ui=True, edge=RED)
s.text("over2", "OVER", 136, 600, 184, WHITE, ui=True, edge=RED)
s.pop("over1", 2.38)
s.pop("over2", 2.46)
s.sound("slam.wav", 1.05, 0.32, 0.4)
s.sound("over.wav", 2.4, 0.81, 0.34)
s.save()

# 2. The question: a list of blocks, and a chest that opens with two numbers that make 9
EQ = 560


def equation(s, y, first="", second=""):
    """[ ] + [ ] = 9"""
    s.pic("want0", "want.png", 128, y, 18, 18)
    s.text("plus", "+", 290, y + 32, 80)
    s.pic("want1", "want.png", 388, y, 18, 18)
    s.text("equal", "=", 552, y + 32, 80)
    s.block("nine", 9, 656, y, "block-gold.png", color=INK)


s = Scene(P, 2, "day", come="wipe", leave="")
s.pic("chest", "chest.png", 584, GROUND - 38 * 8 + 8, 38, 38)
s.text("lock", "9", 700, 832, 72, INK, edge="")
blocks(s, 336)
for i, at in enumerate((1.1, 1.17, 1.24, 1.31, 1.38)):
    s.fall(f"block{i}", at, 440, 0.26)
equation(s, EQ)
s.pop("want0", 1.86)
s.pop("plus", 1.96)
s.pop("want1", 2.04)
for i, at in enumerate((2.3, 2.38, 2.46, 2.54, 2.62)):
    s.hop(f"block{i}", at, 40, 0.16)
s.pop("equal", 3.2)
s.pop("nine", 3.46, 2.2)
s.do("chest", "to", {"keyframes": {"x": [8, -8, 8, -8, 0], "easeEach": "none"}, "duration": 0.3, "ease": "none"}, 3.48)
s.do("lock", "to", {"keyframes": {"x": [8, -8, 8, -8, 0], "easeEach": "none"}, "duration": 0.3, "ease": "none"}, 3.48)
s.hero()
s.do("hero", "fromTo", {"x": -320}, {"x": 104, "duration": 0.62, "ease": "none"}, 0.1)
s.run(0.1, 0.72)
s.jump(3.62, 72, 0.34)
s.sound("drop.wav", 1.2, 0.27, 0.3)
s.save()

# 3. Two loops try every pair. With ten thousand numbers the hero grows old
s = Scene(P, 3, "day", come="", leave="wipe")  # the chest makes room
s.put("red px", -24, 0, 1128, GROUND, css='background: url("assets/sky-danger.png") 0 0 / 1128px 984px;')
s.show("red", 1.9)
s.pic("chest", "chest.png", 584, GROUND - 38 * 8 + 8, 38, 38)
s.text("lock", "9", 700, 832, 72, INK, edge="")
s.do("chest", "to", {"x": 520, "duration": 0.24, "ease": "steps(5)"}, 0)
s.do("lock", "to", {"x": 520, "duration": 0.24, "ease": "steps(5)"}, 0)
s.text("time", "TIME", 128, 300, 56)
s.put("bar", 376, 296, 512, 64, css=f"background: {INK}; box-shadow: 0 0 0 8px {WHITE}, 0 0 0 16px {INK};")
s.put("left", 384, 304, 496, 48, css=f"background: {LIME}; box-shadow: inset 0 -16px 0 #38b764; transform-origin: 0 50%;")
s.do("left", "fromTo", {"scaleX": 1}, {"scaleX": 0.84, "duration": 1.4, "ease": "steps(10)"}, 0.3)
s.do("left", "to", {"scaleX": 0, "duration": 2.0, "ease": "steps(16)"}, 1.9)
s.do("left", "set", {"backgroundColor": RED, "boxShadow": "inset 0 -16px 0 #5d275d"}, 2.7)
blocks(s, 336)
for i in range(5):
    s.do(f"block{i}", "to", {"y": 216, "duration": 0.2, "ease": "steps(4)"}, 0)
    s.hide(f"block{i}", 1.88)
pairs = [(a, b) for a in range(5) for b in range(a + 1, 5)]
for name, y, k in (("i", 432, 0), ("j", 704, 1)):
    s.pic(f"at-{name}", f"cursor-{name}.png", X[0] + 8, y, 16, 14)
    s.text(f"name-{name}", name, X[0] + 44, y + (16 if name == "i" else 40), 56, INK, edge="")
    s.show(f"at-{name}", 0.24)
    s.show(f"name-{name}", 0.24)
    for q, pair in enumerate(pairs):
        s.do(f"at-{name}", "set", {"x": X[pair[k]] - X[0]}, 0.26 + q * 0.15)
        s.do(f"name-{name}", "set", {"x": X[pair[k]] - X[0]}, 0.26 + q * 0.15)
    s.hide(f"at-{name}", 1.88)
    s.hide(f"name-{name}", 1.88)
s.pic("crowd", "crowd.png", 120, 392, 96, 42)
s.show("crowd", 1.92)
s.do("crowd", "fromTo", {"clipPath": "inset(0% 0% 90% 0%)"}, {"clipPath": "inset(0% 0% 0% 0%)", "duration": 0.6, "ease": "steps(12)"}, 1.92)
s.put("shade", 104, 456, 800, 200, css=f"background: {INK}; box-shadow: 0 -8px 0 {WHITE}, 0 8px 0 {WHITE};")
s.show("shade", 1.94)
s.text("many", "10,000", 144, 500, 120, WHITE)
s.pop("many", 1.96)
s.hide("many", 2.78)
steps = ["10", "4,950", "1,24,750", "19,99,000", "1,12,49,250", "2,78,87,615"]
s.reel("count", steps, 120, 464, small(12), ORANGE, [2.78 + i * 0.11 for i in range(6)])
s.css.append(("count", "text-align: center;"))
s.show("count", 2.78)
s.hide("count", 3.42)
s.mid("crore", FIVE_CRORE, 464, small(12), "#ff6b6b", False, edge="")
s.pop("crore", 3.42, 2)
s.shake(3.44, 24)
s.hero(232)
s.pose("old", 2.76)
s.do("hero", "fromTo", {"y": 0}, {"y": 8, "duration": 0.4, "ease": "steps(1)", "yoyo": True, "repeat": 3}, 2.8)
for i, (x, y, size) in enumerate(((400, 784, 40), (448, 744, 56), (512, 736, 40))):
    s.text(f"z{i}", "Z", x, y, size, WHITE)
    s.show(f"z{i}", 3.0 + i * 0.22)
s.sound("slam.wav", 3.42, 0.32, 0.42)
s.sound("tired.wav", 2.76, 0.5, 0.22)
s.save()

# 4. The idea: 9 is a bar of nine; a number fills some of it, the rest is its partner
B = 80
BAR = 424
dashed(P, "want-six.png", 58, 16, RED)
s = Scene(P, 4, "day", come="wipe", leave="scroll")
s.text("total", "TOTAL 9", 144, 296, 80, GOLD)
s.put("frame", 136, BAR - 8, 9 * B + 16, 144, css=f"background: {INK}; box-shadow: 0 0 0 8px {WHITE}, 0 0 0 16px {INK};")
s.put("cells", 144, BAR, 9 * B, 128, css=f"background: repeating-linear-gradient(90deg, #333c57 0 72px, {INK} 72px 80px);")
for k, (n, at) in enumerate(((8, 0.68), (4, 0.95), (3, 1.22))):
    s.put(f"fill{k} px", 144, BAR, n * B, 128, f'<b style="color: {WHITE}; text-shadow: 0 12px 0 {INK}">{n}</b>', f"background: repeating-linear-gradient(90deg, {SKY} 0 72px, {INK} 72px 80px); box-shadow: inset 0 -24px 0 #3b5dc9;")
    s.show(f"fill{k}", at)
    s.do(f"fill{k}", "fromTo", {"clipPath": "inset(0% 100% 0% 0%)"}, {"clipPath": "inset(0% 0% 0% 0%)", "duration": 0.14, "ease": "steps(4)"}, at)
    if k < 2:
        s.hide(f"fill{k}", (0.95, 1.22)[k])
s.pic("rest", "want-six.png", 144 + 3 * B + 4, BAR, 58, 16)
s.pop("rest", 1.78, 1.15)
s.text("ask", "6?", 144 + 6 * B - 104, BAR + 16, 96, WHITE, edge=RED)
s.pop("ask", 2.04, 2.2)
s.text("partner", "PARTNER", 864 - 7 * 56, 600, 56, WHITE, edge=RED)
s.pop("partner", 2.06)
s.pic("bag", "bag.png", 632, GROUND - 28 * 8 + 8, 28, 28)
s.text("what", "?", 704, 672, 80, GOLD)
s.fall("bag", 2.36, 300, 0.26)
s.pop("what", 2.72, 2)
s.hop("bag", 2.96, 48, 0.24)
s.pic("star", "star.png", 160, 640, 14, 13)
s.pop("star", 0.06, 2)
s.hop("star", 0.24, 40, 0.3)
s.hide("star", 0.68)
s.hero()
s.jump(0.2, 64, 0.34)
s.run(s.end - 0.02, s.seconds, None)
s.sound("coin.wav", 2.06, 0.33, 0.24)
s.save()

# 5 and 6: the bag is open, the hash map is a list in it
ROW, TOP, LEFT, SUM = 96, 552, 328, 288
window(P, "bag-window.png", 72, 65)
flat(P, "row-gold.png", 64, 11, GOLD)


def bag(s, rows, ready, found=None):
    s.pic("window", "bag-window.png", LEFT - 8, 456, 72, 65, ui=True)
    s.mid("name", "HASH MAP", 488, 48, GOLD, ui=True, center=LEFT + 280, edge="")
    s.put("lines", LEFT + 24, TOP + 0, 512, 4 * ROW, css="background: repeating-linear-gradient(180deg, #566c86 0 8px, transparent 8px 96px);", ui=True)
    if found is not None:
        s.pic("found", "row-gold.png", LEFT + 24, TOP + found * ROW + 8, 64, 11, ui=True)
    for i, n in enumerate(rows):
        s.block(f"key{i}", n, LEFT + 40, TOP + i * ROW + 12, size=10, ui=True)
        s.text(f"val{i}", f"index {i}", LEFT + 176, TOP + i * ROW + 9, small(6), WHITE, False, ui=True, edge="")
        if i >= ready:
            s.hidden.add(f"key{i}"); s.hidden.add(f"val{i}")
            s.css += [(f"key{i}", "visibility: hidden;"), (f"val{i}", "visibility: hidden;")]


def sum9(s, y=SUM):
    """? + ? = 9, on top of the open bag."""
    s.text("plus", "+", 290, y + 32, 80, ui=True)
    s.text("equal", "=", 552, y + 32, 80, ui=True)
    s.block("nine", 9, 656, y, "block-gold.png", color=INK, ui=True)


def ask(s, n, at, y=SUM):
    s.pic("want", "want-red.png", 388, y, 18, 18, ui=True)
    s.text("ask", f"{n}?", 388 + 8, y + 40, 64, WHITE, ui=True, edge=RED)
    s.pop("want", at)
    s.pop("ask", at, 2)


s = Scene(P, 5, "day", come="scroll", leave="", place=1)
bag(s, [3], 0)
for thing in ("window", "lines", "name"):
    s.do(thing, "fromTo", {"x": 760}, {"x": 0, "duration": 0.3, "ease": "steps(8)"}, 0.04)
sum9(s)
for thing in ("plus", "equal", "nine"):
    s.do(thing, "fromTo", {"x": 960}, {"x": 0, "duration": 0.3, "ease": "steps(8)"}, 0.0)
s.block("now", 3, 128, SUM, ui=True)
s.fall("now", 0.02, 480, 0.28)
ask(s, 6, 0.84)
s.pic("hand", "hand.png", LEFT + 40, TOP + 12, 12, 10, ui=True)
s.show("hand", 1.14)
for i in range(4):
    s.do("hand", "set", {"y": i * ROW}, 1.14 + i * 0.15)
s.hide("hand", 1.76)
s.pic("no", "cross.png", 520, 656, 11, 11, ui=True, css="width: 176px; height: 176px;")
s.pop("no", 1.76, 1.8)
s.hide("no", 2.48)
s.block("copy", 3, 128, SUM, ui=True)
s.show("copy", 2.54)
s.do("copy", "to", {"x": LEFT + 40 - 128 - 32, "duration": 0.46, "ease": "none"}, 2.56)
s.do("copy", "to", {"scale": 0.56, "duration": 0.46, "ease": "steps(4)"}, 2.56)
s.do("copy", "to", {"y": -112, "duration": 0.18, "ease": "power2.out"}, 2.56)
s.do("copy", "to", {"y": TOP + 12 - SUM - 32, "duration": 0.28, "ease": "power2.in"}, 2.74)
s.hide("copy", 3.02)
s.show("key0", 3.02)
s.show("val0", 3.58)
s.do("val0", "fromTo", {"clipPath": "inset(0% 100% 0% 0%)"}, {"clipPath": "inset(0% 0% 0% 0%)", "duration": 0.28, "ease": "steps(7)"}, 3.58)
s.hero()
s.run(0, 0.36)
s.pose("hurt", 1.8)
s.pose("stand", 2.5)
s.jump(3.04, 72, 0.34)
s.sound("no.wav", 1.76, 0.34, 0.3)
s.sound("coin.wav", 3.02, 0.33, 0.26)
s.save()

s = Scene(P, 6, "day", come="", leave="", place=1)
s.scroll(0.04, 1.14, 0, -1, "none")
bag(s, LIST[:4], 1, found=2)
s.show("found", 2.64)
sum9(s)
s.block("now", 3, 128, SUM, ui=True)
s.hide("now", 0.05)
for k, (n, at) in enumerate(((8, 0.05), (2, 0.43), (4, 0.81))):
    s.block(f"now{k}", n, 128, SUM, ui=True)
    s.show(f"now{k}", at)
    s.do(f"now{k}", "fromTo", {"x": -160}, {"x": 0, "duration": 0.1, "ease": "steps(3)"}, at)
    s.hide(f"now{k}", (0.43, 0.81, 1.2)[k])
    s.pop(f"key{k + 1}", at + 0.2, 1.5)
    s.show(f"val{k + 1}", at + 0.26)
s.block("seven", 7, 128, SUM, ui=True)
s.fall("seven", 1.22, 480, 0.24)
ask(s, 2, 1.82)
s.do("found", "fromTo", {"clipPath": "inset(0% 100% 0% 0%)"}, {"clipPath": "inset(0% 0% 0% 0%)", "duration": 0.2, "ease": "steps(5)"}, 2.64)
s.do("val2", "set", {"color": INK}, 2.7)
s.hop("key2", 2.84, 16, 0.2)
s.block("two", 2, 388, SUM, "block-gold.png", color=INK, ui=True)
s.pop("two", 3.18, 2)
s.hide("want", 3.18)
s.hide("ask", 3.18)
s.hero()
s.run(0.04, 1.18)
s.jump(3.2, 88, 0.4)
s.sound("coin.wav", 2.66, 0.33, 0.28)
s.save()

# 7. The chest opens; one loop, and five crore becomes ten thousand
s = Scene(P, 7, "day", come="", leave="wipe", place=1.5)
s.pic("chest", "chest.png", 584, GROUND - 38 * 8 + 8, 38, 38)
s.text("lock", "9", 700, 832, 72, INK, edge="")
s.pic("open", "chest-open.png", 584, GROUND - 38 * 8 + 8, 38, 38)
s.show("open", 0.36)
s.hide("chest", 0.36)
s.hide("lock", 0.36)
for i, (n, x) in enumerate(((7, 128), (2, 388))):
    s.block(f"key{i}", n, x, SUM, "block.png" if i == 0 else "block-gold.png", color=WHITE if i == 0 else INK)
    s.do(f"key{i}", "to", {"x": 664 - x, "duration": 0.3, "ease": "none"}, 0.02 + i * 0.04)
    s.do(f"key{i}", "to", {"y": 520, "scale": 0.4, "duration": 0.3, "ease": "power2.in"}, 0.02 + i * 0.04)
    s.hide(f"key{i}", 0.33 + i * 0.04)
for i, (x, y) in enumerate(((-280, -220), (-170, -330), (-60, -390), (50, -400), (120, -300), (150, -200))):
    s.pic(f"coin{i}", "coin.png", 704, 720, 8, 8)
    s.show(f"coin{i}", 0.38)
    s.do(f"coin{i}", "fromTo", {"x": 0}, {"x": x, "duration": 0.7, "ease": "none"}, 0.38)
    s.do(f"coin{i}", "to", {"keyframes": {"y": [y, 200], "easeEach": "sine.inOut"}, "duration": 0.7, "ease": "none"}, 0.38)
    s.hide(f"coin{i}", 1.08)
s.strip("once", "loop-big.png", 30, 144, 280)
s.show("once", 0.86)
s.spin("once", 0.88, 1, 0.96)
s.text("one", "1 LOOP", 416, 368, 72, WHITE)
s.pop("one", 0.9)
s.mid("crore", FIVE_CRORE, 544, small(10), "#ff6b6b", False)
s.pop("crore", 1.94)
s.put("cut", 152, 600, 704, 24, css=f"background: {RED}; box-shadow: 0 0 0 8px {INK}; transform-origin: 0 50%;")
s.show("cut", 2.48)
s.do("cut", "fromTo", {"scaleX": 0}, {"scaleX": 1, "duration": 0.16, "ease": "steps(5)"}, 2.48)
for thing in ("crore", "cut"):
    s.do(thing, "to", {"y": 520, "duration": 0.36, "ease": "power2.in"}, 2.8)
    s.hide(thing, 3.14)
s.text("few", "10,000", 144, 552, 120, GOLD)
s.pop("few", 3.2, 2.2)
s.hero(232)
s.do("hero", "fromTo", {"x": -104}, {"x": 0, "duration": 0.2, "ease": "none"}, 0)
s.run(0, 0.2)
s.jump(0.4, 136, 0.44)
s.jump(3.24, 40, 0.3)
s.sound("win.wav", 0.36, 0.74, 0.3)
s.sound("slam.wav", 3.2, 0.32, 0.3)
s.save()

# 8. A new skill, held up like a treasure
s = Scene(P, 8, "night", come="wipe", leave="wipe", place=2)
s.put("rays px", -24, 0, 1128, GROUND, css='background: url("assets/rays.png") 0 0 / 1128px 984px;')
s.show("rays", 0.4)
s.do("rays", "fromTo", {"opacity": 1}, {"opacity": 0.45, "duration": 0.5, "ease": "steps(2)", "yoyo": True, "repeat": 4}, 0.4)
s.mid("skill", "NEW SKILL", 304, 72, WHITE, ui=True)
s.pop("skill", 0.4)
s.strip("loop0", "loop-big.png", 30, 152, 424)
s.strip("loop1", "loop-big.png", 30, 616, 424)
for i, at in enumerate((0.6, 0.8)):
    s.pop(f"loop{i}", at)
    s.spin(f"loop{i}", at, 3, 1.05 - i * 0.2)
    s.do(f"loop{i}", "to", {"x": 232 - 464 * i, "scale": 0.2, "duration": 0.24, "ease": "steps(5)"}, 1.6)
    s.hide(f"loop{i}", 1.84)
s.text("gives", "x 2", 436, 500, 64, WHITE)
s.show("gives", 1.0)
s.hide("gives", 1.6)
s.mid("rule", "HASH MAP", 456, 96, GOLD, ui=True)
s.pop("rule", 1.88, 2)
s.pic("bag", "bag.png", 392, 584, 28, 28, ui=True)
s.fall("bag", 1.72, 380, 0.24)
s.do("bag", "to", {"y": -16, "duration": 0.24, "ease": "steps(2)", "yoyo": True, "repeat": 3}, 2.0)
s.hero(424)
s.do("hero", "fromTo", {"x": -296}, {"x": 0, "duration": 0.4, "ease": "none"}, 0)
s.run(0, 0.4)
s.pose("up", 1.7)
s.sound("win.wav", 1.86, 0.74, 0.3)
s.save()

the_end(P, 9, 1, next_at=0.8, follow_at=1.52)
captions(P)
