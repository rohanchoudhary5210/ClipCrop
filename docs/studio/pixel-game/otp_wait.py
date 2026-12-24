"""Why an app makes you wait 30 seconds for the next OTP, as a level of the pixel game: python otp_wait.py <project folder>
It writes every scene again, so don't run it after Rohan has changed something in the Studio."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from art import apps, flat, window
from kit import GOLD, GROUND, INK, RED, SKY, WHITE, Scene, captions, small, start, the_end, width

P = sys.argv[1]
start(P)
apps(P)
window(P, "card.png", 34, 15)
window(P, "card-wide.png", 42, 15)
window(P, "log.png", 72, 66)
flat(P, "row-gold.png", 64, 16, GOLD)


def header(s, n, words):
    """The number of the problem and its name."""
    s.block("number", n, 128, 296, "block-red.png", 12)
    s.text("problem", words, 248, 308, 72)


def phone(s, mails):
    """The phone with its RESEND button. mails: when a message flies out."""
    for i, at in enumerate(mails):
        s.pic(f"mail{i}", "mail.png", 632, 624, 20, 14)
        s.show(f"mail{i}", at)
        s.do(f"mail{i}", "fromTo", {"x": 0}, {"x": -860, "duration": 0.62, "ease": "none"}, at)
        s.do(f"mail{i}", "fromTo", {"y": 0}, {"y": -96 + i % 3 * 40, "duration": 0.62, "ease": "power2.out"}, at)
    s.pic("phone", "phone.png", 536, GROUND - 60 * 8 + 8, 44, 60)
    s.text("otp", "OTP", 604, 600, 72, WHITE)
    for i in range(4):
        s.put(f"slot{i}", 576 + i * 72, 704, 56, 72, css=f"background: {INK}; box-shadow: inset 0 -8px 0 {WHITE};")
    s.put("resend", 576, 816, 272, 88, css=f"background: #3b5dc9; box-shadow: inset 0 8px 0 {SKY}, inset 0 -8px 0 #29366f, 0 0 0 8px {INK};")
    s.text("word", "RESEND", 712 - width("RESEND", small(5), False) / 2, 822, small(5), WHITE, False, edge="")
    s.pic("finger", "hand-up.png", 800, 880, 10, 12)


def press(s, times):
    for at in times:
        for thing in ("resend", "word"):
            s.do(thing, "set", {"y": 8}, at)
            s.do(thing, "set", {"y": 0}, at + 0.08)
        s.do("finger", "set", {"y": -16}, at)
        s.do("finger", "set", {"y": 0}, at + 0.08)


# 1. RESEND, RESEND, RESEND: WAIT 0:30
s = Scene(P, 1, "danger", come="", leave="wipe")
s.mid("level", "LEVEL 2", 296, 56, GOLD, ui=True)
s.mid("title", "OTP WAIT", 376, 96, ui=True)
phone(s, (0, 0.32, 0.64, 0.96))
s.do("mail0", "set", {"x": -200}, 0)
press(s, (0.02, 0.18, 0.34, 0.5, 0.66, 0.82, 0.98, 1.14))
s.hero()
s.jump(0.1, 72, 0.34)
s.jump(0.72, 72, 0.34)
s.pose("hurt", 1.4)
s.shake(1.4)
s.put("dark", 0, 0, 1080, GROUND, css="background: rgba(26,28,44,.66);", ui=True)
s.show("dark", 1.38)
s.hide("title", 1.38)
s.hide("level", 1.38)
s.text("stop", "WAIT", 136, 368, 184, WHITE, ui=True, edge=RED)
s.pop("stop", 1.4)
for i, at in enumerate((1.48, 1.96, 2.44)):
    s.text(f"clock{i}", f"0:{30 - i}", 136, 600, 184, WHITE, ui=True, edge=RED)
    s.show(f"clock{i}", at)
    if i < 2:
        s.hide(f"clock{i}", (1.96, 2.44)[i])
s.sound("slam.wav", 1.38, 0.32, 0.24)
s.save()

# 2. Keep pressing and three problems fall down
s = Scene(P, 2, "day", come="wipe", leave="scroll")
phone(s, (0.1, 0.3, 0.5, 0.7, 0.9))
press(s, (0.06, 0.18, 0.3, 0.42, 0.54, 0.66, 0.78, 0.9, 1.02))
for i, at in enumerate((1.24, 1.38, 1.5)):
    s.block(f"trouble{i}", i + 1, 208 + i * 224, 320, "block-red.png")
    s.fall(f"trouble{i}", at, 480, 0.26)
    s.hop(f"trouble{i}", 1.82 + i * 0.1, 40, 0.2)
s.hero()
s.jump(0.24, 72, 0.34)
s.pose("hurt", 1.3)
s.run(s.end - 0.02, s.seconds, None)
s.sound("drop.wav", 1.24, 0.27, 0.18)
s.save()

# 3. The first message is still on its way; a second one makes two codes
s = Scene(P, 3, "day", come="scroll", leave="scroll", place=1)
header(s, 1, "SLOW SMS")
s.pop("number", 0.02)
s.pic("phone", "phone-small.png", 296, GROUND - 44 * 8 + 8, 26, 44)
for i, x in enumerate((688, 900)):
    s.pic(f"snail{i}", "snail.png", x, GROUND - 26 * 8 + 8, 28, 26)
s.do("snail0", "to", {"x": -96, "duration": 2.4, "ease": "steps(12)"}, 0.4)
s.do("snail1", "fromTo", {"x": 260}, {"x": -20, "duration": 0.7, "ease": "steps(7)"}, 1.96)
s.do("snail0", "to", {"x": -168, "duration": 0.16, "ease": "steps(2)"}, 2.82)
for i, (code, x, at) in enumerate((("4821", 216, 2.98), ("7390", 512, 3.2))):
    s.pic(f"card{i}", "card.png", x, 480, 34, 15)
    s.text(f"code{i}", code, x + 136 - width(code, small(7), False) / 2, 488, small(7), (GOLD, WHITE)[i], False, edge="")
    for thing in (f"card{i}", f"code{i}"):
        s.pop(thing, at, 1.4)
        for k in range(4):
            s.do(thing, "to", {"y": -24, "duration": 0.11, "ease": "steps(2)", "yoyo": True, "repeat": 1}, 3.96 + i * 0.12 + k * 0.24)
s.text("dots", "...", 136, 704, 56, WHITE)
s.show("dots", 0.9)
s.hide("dots", 1.9)
s.text("what", "?", 168, 664, 88, GOLD)
s.pop("what", 3.92, 2)
s.hero()
s.run(0, 0.36)
s.jump(2.1, 72, 0.34)
s.pose("hurt", 3.94)
s.run(s.end - 0.02, s.seconds, None)
s.save()

# 4. Every message costs the company a coin
s = Scene(P, 4, "day", come="scroll", leave="wipe", place=2)
s.put("red px", -24, 0, 1128, GROUND, css='background: url("assets/sky-danger.png") 0 0 / 1128px 984px;')
s.show("red", 3.68)
header(s, 2, "SMS BILL")
s.pop("number", 0.02)
s.pic("mail", "mail.png", 232, 472, 20, 14)
s.text("equal", "=", 440, 488, 80)
s.pic("coin", "coin-big.png", 560, 464, 16, 16)
s.pop("mail", 0.66)
s.pop("equal", 1.08)
s.pop("coin", 1.22, 2)
for thing in ("mail", "equal", "coin"):
    s.hide(thing, 2.28)
s.pic("chest", "chest-open.png", 584, GROUND - 38 * 8 + 8, 38, 38)
s.pic("empty", "chest-empty.png", 584, GROUND - 38 * 8 + 8, 38, 38)
s.text("company", "COMPANY", 552, 636, 48, WHITE)
s.pop("company", 1.5)
s.text("bill", "BILL", 128, 484, 56)
s.put("bar", 376, 480, 512, 64, css=f"background: {INK}; box-shadow: 0 0 0 8px {WHITE}, 0 0 0 16px {INK};")
s.put("full", 384, 488, 496, 48, css=f"background: {RED}; box-shadow: inset 0 -16px 0 #5d275d; transform-origin: 0 50%;")
for thing in ("bill", "bar", "full"):
    s.show(thing, 2.28)
s.pic("button", "button.png", 152, GROUND - 12 * 8 + 8, 30, 12)
s.pic("pressed", "button-down.png", 152, GROUND - 12 * 8 + 8, 30, 12)
s.hidden.add("pressed")
s.css.append(("pressed", "visibility: hidden;"))
s.hero(192)
s.run(0, 0.4)
s.pose("jump", 0.4)
s.do("hero", "to", {"keyframes": {"y": [-170, -80], "easeEach": "sine.inOut"}, "duration": 0.3, "ease": "none"}, 0.4)
s.pose("stand", 0.7)
presses = (2.32, 2.7, 3.06, 3.42, 3.8, 4.18)
for i, at in enumerate(presses):
    s.pose("jump", at - 0.22)
    s.do("hero", "to", {"keyframes": {"y": [-168, -44], "easeEach": "sine.inOut"}, "duration": 0.2, "ease": "none"}, at - 0.22)
    s.pose("stand", at)
    s.show("pressed", at)
    s.hide("button", at)
    s.hide("pressed", at + 0.12)
    s.do("button", "set", {"visibility": "visible"}, at + 0.12)
    s.do("hero", "set", {"y": -80}, at + 0.12)
    s.do("full", "set", {"scaleX": round((i + 1) / 6, 3)}, at + 0.14)
    s.pic(f"paid{i}", "coin.png", 704, 736, 8, 8)
    s.show(f"paid{i}", at)
    s.do(f"paid{i}", "to", {"x": -300 + i * 72, "y": -232, "duration": 0.24, "ease": "power1.out"}, at)
    s.hide(f"paid{i}", at + 0.24)
s.do("full", "set", {"scaleX": 0}, 0)
s.show("empty", 4.3)
s.hide("chest", 4.3)
s.hide("company", 4.3)
s.pose("hurt", 4.36)
s.sound("coin.wav", 2.3, 0.33, 0.2)
s.save()

# 5. One script asks for a thousand codes
s = Scene(P, 5, "danger", come="wipe", leave="wipe")
header(s, 3, "BOTS")
s.pic("bot", "bot.png", 640, GROUND - 26 * 8 + 8, 26, 26)
s.fall("bot", 0.2, 700, 0.28)
s.shake(0.32)
s.pic("card", "card-wide.png", 576, 648, 42, 15)
s.text("script", "SCRIPT", 744 - width("SCRIPT", small(5), False) / 2, 672, small(5), WHITE, False, edge="")
for thing in ("card", "script"):
    s.pop(thing, 1.12, 1.4)
    s.hide(thing, 1.46)
for i in range(8):
    s.pic(f"mail{i}", "mail-red.png", 400 + i * 83 % 460, 616, 20, 14)
    at = 2.22 + i * 0.13
    s.show(f"mail{i}", at)
    s.do(f"mail{i}", "fromTo", {"x": 0, "y": 0}, {"x": -160 + i * 131 % 300, "y": -780, "duration": 0.6, "ease": "power1.in"}, at)
s.pic("bots", "bots.png", 288, GROUND - 45 * 8 + 8, 118, 45)
s.show("bots", 1.46)
s.do("bots", "fromTo", {"x": 800}, {"x": 0, "duration": 0.3, "ease": "steps(8)"}, 1.46)
s.do("bots", "to", {"y": -16, "duration": 0.24, "ease": "steps(2)", "yoyo": True, "repeat": 7}, 1.8)
s.hide("bot", 1.76)
s.mid("many", "x 1,000", 456, 104, GOLD)
s.pop("many", 1.5, 2)
s.hero()
s.pose("hurt", 1.5)
s.do("hero", "to", {"x": -64, "duration": 0.2, "ease": "steps(4)"}, 1.5)
s.save()

# 6. The server keeps a list: which number, how often, when
TOP, ROW = 488, 152
s = Scene(P, 6, "day", come="wipe", leave="scroll")
s.mid("name", "SERVER", 296, 104, GOLD)
s.pop("name", 0.3)
s.pic("server", "server.png", 96, GROUND - 46 * 8 + 8, 28, 46)
s.fall("server", 0.2, 760, 0.28)
s.pic("log", "log.png", 336, 448, 72, 66)
for i in (1, 2):
    s.pic(f"pick{i}", "row-gold.png", 368, TOP + i * ROW + 8, 64, 16)
for i, label in enumerate(("NUMBER", "REQUESTS", "TIME")):
    s.text(f"label{i}", label, 384, TOP + i * ROW + 32, small(5), WHITE, False, edge="")


def value(cls, row, words, at, until=None):
    size = small(5 if row == 0 else 6)
    s.text(cls, words, 864 - width(words, size, False), TOP + row * ROW + (32 if row == 0 else 24), size, GOLD if row == 0 else INK, False, edge="")
    s.show(cls, at)
    if until:
        s.hide(cls, until)


s.show("log", 0.62)
s.do("log", "fromTo", {"x": 760}, {"x": 0, "duration": 0.2, "ease": "steps(6)"}, 0.62)
for i, at in enumerate((0.84, 1.26, 1.5)):
    s.show(f"label{i}", at)
value("who", 0, "98*12", 0.96)
s.show("pick1", 1.94)
s.do("label1", "set", {"color": INK}, 1.94)
for i, at in enumerate((1.94, 2.2, 2.46)):
    value(f"count{i}", 1, str(i + 1), at, (2.2, 2.46, None)[i])
s.show("pick2", 3.06)
s.do("label2", "set", {"color": INK}, 3.06)
value("when", 2, "0:05", 3.06)
s.hop("server", 1.94, 32, 0.24)
s.hop("server", 3.06, 32, 0.24)
s.save()

# 7. The first one goes through, the second one meets the gate
s = Scene(P, 7, "day", come="scroll", leave="wipe", place=1)
s.pic("server", "server.png", 664, GROUND - 46 * 8 + 8, 28, 46)
s.pic("ask", "mail.png", 232, 784, 20, 14)
s.show("ask", 0.36)
s.do("ask", "to", {"x": 440, "duration": 0.38, "ease": "none"}, 0.36)
s.do("ask", "to", {"y": -120, "duration": 0.19, "ease": "power2.out", "yoyo": True, "repeat": 1}, 0.36)
s.hide("ask", 0.74)
s.pic("code", "mail-gold.png", 672, 784, 20, 14)
s.show("code", 0.8)
s.do("code", "to", {"x": -440, "duration": 0.36, "ease": "none"}, 0.8)
s.do("code", "to", {"y": -120, "duration": 0.18, "ease": "power2.out", "yoyo": True, "repeat": 1}, 0.8)
s.hide("code", 1.6)
s.pic("tick", "tick.png", 160, 640, 11, 9)
s.pop("tick", 1.18, 2)
s.hide("tick", 1.72)
s.pic("gate", "gate.png", 512, GROUND - 46 * 8 + 8, 14, 46)
s.fall("gate", 1.66, 620, 0.22)
for i, at in enumerate((1.74, 2.2, 2.66, 3.12, 3.58, 4.04)):
    s.mid(f"clock{i}", f"0:{30 - i}", 296, 112, WHITE)
    s.show(f"clock{i}", at)
    if i < 5:
        s.hide(f"clock{i}", (2.2, 2.66, 3.12, 3.58, 4.04)[i])
s.pic("again", "mail-red.png", 232, 784, 20, 14)
s.show("again", 2.74)
s.do("again", "to", {"x": 120, "duration": 0.2, "ease": "none"}, 2.76)
s.do("again", "to", {"x": 24, "duration": 0.3, "ease": "power1.out"}, 2.98)
s.do("again", "to", {"y": 96, "duration": 0.3, "ease": "bounce.out"}, 2.98)
s.do("gate", "to", {"keyframes": {"x": [16, -8, 8, 0], "easeEach": "none"}, "duration": 0.2, "ease": "none"}, 2.98)
s.mid("ruko", "RUKO!", 448, 144, WHITE, edge=RED)
s.pop("ruko", 3.3, 2)
s.shake(3.34)
s.hero()
s.run(0, 0.36)
s.jump(1.2, 72, 0.36)
s.pose("hurt", 3.0)
s.sound("no.wav", 3.76, 0.34, 0.2)  # after "Ruko!", not on it
s.save()

# 8. The new skill, and who asks about it
s = Scene(P, 8, "night", come="wipe", leave="wipe", place=2)
s.put("rays px", -24, 0, 1128, GROUND, css='background: url("assets/rays.png") 0 0 / 1128px 984px;')
s.show("rays", 0.3)
s.do("rays", "fromTo", {"opacity": 1}, {"opacity": 0.45, "duration": 0.5, "ease": "steps(2)", "yoyo": True, "repeat": 5}, 0.3)
s.mid("skill", "NEW SKILL", 304, 72, WHITE, ui=True)
s.pop("skill", 0.24)
s.pic("boss", "boss.png", 544, GROUND - 52 * 8 + 8, 44, 52)
s.fall("boss", 1.36, 900, 0.28)
s.shake(1.5)
s.mid("rule", "RATE LIMIT", 432, 80, GOLD, ui=True)
s.pop("rule", 0.58, 2)
s.pic("shield", "shield.png", 200, 584, 28, 28, ui=True)
s.fall("shield", 0.4, 700, 0.24)
s.do("shield", "to", {"y": -16, "duration": 0.24, "ease": "steps(2)", "yoyo": True, "repeat": 9}, 0.8)
s.text("asks", "?", 504, 584, 88, GOLD)
s.pop("asks", 2.26, 2)
s.hop("boss", 2.48, 32, 0.24)
s.hop("asks", 2.6, 40, 0.24)
s.hero(232)
s.do("hero", "fromTo", {"x": -300}, {"x": 0, "duration": 0.36, "ease": "none"}, 0)
s.run(0, 0.36, "up")
s.sound("win.wav", 2.96, 0.56, 0.2)
s.save()

the_end(P, 9, 2, next_at=0.76, follow_at=1.48)
captions(P)
