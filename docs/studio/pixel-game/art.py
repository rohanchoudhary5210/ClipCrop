"""Pixel game: every picture and sound of it, made here. Nothing is taken from a real game."""
import math
import os
import random
import struct
import wave
import zlib

INK, PLUM, RED, ORANGE, GOLD, LIME, GREEN, TEAL = "#1a1c2c", "#5d275d", "#b13e53", "#ef7d57", "#ffcd75", "#a7f070", "#38b764", "#257179"
NAVY, BLUE, SKY, CYAN, WHITE, SILVER, GREY, SLATE = "#29366f", "#3b5dc9", "#41a6f6", "#73eff7", "#f4f4f4", "#94b0c2", "#566c86", "#333c57"
SKIN, TAN, DIRT, MUD, DEEP = "#f3c8a0", "#d99a6c", "#9e5b3a", "#7a4030", "#4a2530"
PX = 8  # one pixel of the art on the 1080x1920 screen
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


class Art:
    def __init__(self, w, h, fill=None):
        self.w, self.h, self.p = w, h, [[fill] * w for _ in range(h)]

    def dot(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.p[int(y)][int(x)] = c

    def rect(self, x, y, w, h, c):
        for j in range(y, y + h):
            for i in range(x, x + w):
                self.dot(i, j, c)

    def ell(self, cx, cy, rx, ry, c):
        for j in range(int(cy - ry) - 1, int(cy + ry) + 2):
            for i in range(int(cx - rx) - 1, int(cx + rx) + 2):
                if ((i + .5 - cx) / rx) ** 2 + ((j + .5 - cy) / ry) ** 2 <= 1:
                    self.dot(i, j, c)

    def rows(self, x, y, lines, key):
        for j, line in enumerate(lines):
            for i, ch in enumerate(line):
                if ch in key:
                    self.dot(x + i, y + j, key[ch])

    def outline(self, c=INK):
        edge = [(x, y) for y in range(self.h) for x in range(self.w) if self.p[y][x] is None and any(
            0 <= x + a < self.w and 0 <= y + b < self.h and self.p[y + b][x + a] for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
        for x, y in edge:
            self.p[y][x] = c

    def paste(self, other, x, y):
        for j, row in enumerate(other.p):
            for i, c in enumerate(row):
                if c:
                    self.dot(x + i, y + j, c)

    def save(self, folder, name):
        raw = b"".join(b"\0" + b"".join(bytes.fromhex(c[1:]) + (b"\xff" if len(c) == 7 else b"") if c else b"\0\0\0\0" for c in row) for row in self.p)
        chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        with open(os.path.join(folder, "assets", name), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


# --- the hero: a coder with a bag. Each pose is a head, a body and legs
KEY = {"K": INK, "H": SLATE, "h": GREY, "S": SKIN, "s": TAN, "O": ORANGE, "o": RED, "B": GREEN, "b": TEAL, "W": WHITE, "w": SILVER, "P": BLUE, "p": NAVY, "R": RED}
HEAD = ["......KKKKKKKK......", "....KKHHHHHHHHKK....", "...KHHHhhhhHHHHHK...", "...KHHhhHHHHHHHHK...", "..KHHHHHHHHHHHHHHK..", "..KHHHHHSSHHSSHSHK..",
        "..KHHHSSSSSSSSSSSK..", "..KHHSSSSKSSSSKSSK..", "..KHsSSSSKSSSSKSSK..", "..KHsSSSSSSSSSSSSK..", "...KsSSSSSSKKSSSK...", "....KssSSSSSSSSK....", ".....KKKKKKKKKK....."]
HAPPY = HEAD[:7] + ["..KHHSSSKSKSSKSKSK..", "..KHsSSSSSSSSSSSSK..", "..KHsSSSSSKKKSSSSK..", "...KsSSSSSKRKSSSK..."] + HEAD[11:]
HURT = HEAD[:6] + ["..KHHHSSKSKSSKSKSK..", "..KHHSSSSKSSSSKSSK..", "..KHsSSSKSKSSKSKSK..", "..KHsSSSSSSSSSSSSK..", "...KsSSSSSKKKSSSK..."] + HEAD[11:]
OLD = ["......KKKKKKKK......", "....KKwwwwwwwwKK....", "...KwwwWWWWwwwwwK...", "...KwwWWwwwwwwwwK...", "..KwwwwwwwwwwwwwwK..", "..KwwwwwSSwwSSwSwK..",
       "..KwwwSSWWWSSWWWSK..", "..KwwSSSSSSSSSSSSK..", "..KwsSSSKKKSSKKKSK..", "..KwsSSWWWWWWWWWSK..", "...KsWWWWWKKWWWWK...", "....KWWWWWWWWWWWK...", ".....KWWWWWWWWWK...."]
BODY = ["..KKKKOOOOOOOOK.....", ".KBBBKOOOOOOOOOK....", ".KBbBKoOOOWOWOOK....", ".KBbBKoOOOOOOOOK....", ".KBbBKoOOOOOOOSK....", ".KBBBKooOOOOOOSK....", "..KKKKKooooooooK...."]
BEARD = ["..KKKKOKWWWWWWWK....", ".KBBBKOOKWWWWWWK....", ".KBbBKoOKWWWWWWK....", ".KBbBKoOOKWWWWK.....", ".KBbBKoOOKWWWWK.....", ".KBBBKooOOKWWKSK....", "..KKKKKooooKKooK...."]
LEGS = {"stand": [".....KPPPPPPPPK.....", ".....KPPPKKPPPK.....", ".....KPPK..KPPK.....", ".....KpPK..KpPK.....", ".....KWWWK.KWWWK....", ".....KKKKK.KKKKK...."],
        "run1": [".....KPPPPPPPPK.....", "....KPPPPKKPPPPK....", "...KPPPK....KPPPK...", "..KWWpK......KpPK...", "..KWWK.......KWWWK..", "...KK........KKKKK.."],
        "run2": [".....KPPPPPPPPK.....", "......KPPPPPPK......", ".......KPPPPK.......", ".....KKKpPPK........", "....KWWWKWWWK.......", "....KKKKKKKKK......."],
        "jump": [".....KPPPPPPPPK.....", "....KPPPPPPPPPPK....", "...KPPPKKKKKPPPK....", "...KWWWK...KWWWK....", "...KKKKK...KKKKK....", "...................."]}
POSES = ["stand", "run1", "run2", "jump", "hurt", "old", "up"]


def hero(folder):
    strip = Art(20 * len(POSES), 26)
    for i, pose in enumerate(POSES):
        head = {"jump": HAPPY, "up": HAPPY, "hurt": HURT, "old": OLD}.get(pose, HEAD)
        strip.rows(20 * i, 0, head, KEY)
        strip.rows(20 * i, 13, BEARD if pose == "old" else BODY, KEY)
        strip.rows(20 * i, 20, LEGS.get(pose, LEGS["stand"]), KEY)
        if pose in ("up", "jump"):  # both arms in the air
            for x in (0, 18):
                strip.rows(20 * i + x - (x > 0), 4, ["KKK", "KSK", "KSK", "KOK", "KOK", "KOK", "KOK", "KOK", "KOK", "KOK"], KEY)
    strip.save(folder, "hero.png")


def boss(folder):
    for name, lens, glint in (("boss.png", CYAN, WHITE), ("boss-angry.png", RED, GOLD)):
        a = Art(44, 52)
        a.rect(13, 44, 8, 7, SLATE); a.rect(24, 44, 8, 7, SLATE)
        a.ell(22, 34, 17, 9, SLATE); a.rect(6, 33, 32, 12, SLATE); a.rect(8, 31, 4, 13, GREY)
        a.rect(16, 25, 12, 5, WHITE); a.rect(18, 30, 8, 5, WHITE); a.rect(20, 34, 4, 4, WHITE)
        a.rect(20, 28, 4, 3, RED); a.rect(21, 31, 2, 8, RED); a.rect(20, 34, 4, 3, RED)
        a.ell(22, 15, 12, 13, SKIN); a.ell(24, 17, 10, 11, SKIN); a.rect(10, 13, 3, 7, GREY); a.rect(31, 13, 3, 7, GREY); a.ell(17, 6, 4, 2, "#ffe3c4")
        a.rect(11, 13, 10, 7, INK); a.rect(23, 13, 10, 7, INK); a.rect(20, 15, 4, 2, INK)
        for x in (12, 24):
            a.rect(x, 14, 8, 5, lens); a.rect(x + 1, 14, 2, 2, glint); a.dot(x + 3, 16, glint)
        for i in range(8):
            a.dot(12 + i, 9 + i // 3, INK); a.dot(31 - i, 9 + i // 3, INK); a.dot(12 + i, 10 + i // 3, INK); a.dot(31 - i, 10 + i // 3, INK)
        a.rect(18, 23, 8, 1, INK); a.dot(17, 24, INK); a.dot(26, 24, INK); a.rect(21, 20, 3, 2, TAN)
        a.rect(1, 32, 13, 16, TAN); a.rect(2, 34, 11, 13, WHITE); a.rect(5, 31, 5, 2, SILVER)
        for y, c in ((36, GREY), (39, GREY), (42, RED)):
            a.rect(4, y, 7, 1, c)
        a.rect(12, 40, 4, 4, SKIN)
        a.outline(); a.save(folder, name)


def ring(folder, name, size, color, light, frames=12):
    """A loop that runs round and round: one picture for each step."""
    strip, c = Art(size * frames, size), size / 2
    for f in range(frames):
        one = Art(size, size)
        for y in range(size):
            for x in range(size):
                r, a = math.hypot(x + .5 - c, y + .5 - c), (math.atan2(y + .5 - c, x + .5 - c) - 6.283 * f / frames) % 6.283
                if c - 5.2 < r < c - 1.4 and a > 1.15:
                    one.p[y][x] = light if a > 5.2 or r > c - 2.4 else color
        end = 6.283 * f / frames
        hx, hy = c + math.cos(end) * (c - 3.3), c + math.sin(end) * (c - 3.3)
        for k in range(big := 5 if size > 20 else 3):  # the arrow head
            for j in range(k + 1 - big, big - k):
                one.dot(round(hx - math.sin(end) * (k - 1) + math.cos(end) * j - .5), round(hy + math.cos(end) * (k - 1) + math.sin(end) * j - .5), light)
        one.outline(); strip.paste(one, size * f, 0)
    strip.save(folder, name)


def block(folder, name, n, face, light, dark):
    a = Art(n, n, INK)
    a.rect(1, 1, n - 2, n - 2, face); a.rect(1, 1, n - 2, 1, light); a.rect(1, 1, 1, n - 2, light)
    a.rect(1, n - 3, n - 2, 2, dark); a.rect(n - 2, 2, 1, n - 3, dark)
    if n > 12:
        for x, y in ((3, 3), (n - 4, 3), (3, n - 5), (n - 4, n - 5)):
            a.dot(x, y, dark)
    for x, y in ((0, 0), (n - 1, 0), (0, n - 1), (n - 1, n - 1)):
        a.p[y][x] = None
    a.save(folder, name)


def dashed(folder, name, w, h, color):
    a = Art(w, h)
    for i in range(w):
        for t in (0, 1):
            if i // 3 % 2 == 0:
                a.dot(i, t, color); a.dot(i, h - 1 - t, color)
    for j in range(h):
        for t in (0, 1):
            if j // 3 % 2 == 0:
                a.dot(t, j, color); a.dot(w - 1 - t, j, color)
    a.save(folder, name)


def window(folder, name, w, h, fill=NAVY, edge=WHITE):
    """The game's text box."""
    a = Art(w, h, INK)
    a.rect(1, 1, w - 2, h - 2, edge); a.rect(2, 2, w - 4, h - 4, SILVER if edge == WHITE else ORANGE); a.rect(3, 3, w - 6, h - 6, INK)
    for y in range(4, h - 4):
        for x in range(4, w - 4):
            a.p[y][x] = SLATE if fill == NAVY and (y - 4) / (h - 8) * .5 > BAYER[y % 4][x % 4] / 16 + .3 else fill
    for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        a.p[y][x] = None
    a.save(folder, name)


def flat(folder, name, w, h, color):
    Art(w, h, color).save(folder, name)


def bag(folder):
    """The hash map: the hero's bag, with a # on it."""
    a = Art(28, 28)
    a.rect(10, 1, 8, 2, TEAL); a.rect(9, 2, 2, 4, TEAL); a.rect(17, 2, 2, 4, TEAL)
    a.ell(14, 12, 11, 9, GREEN); a.rect(3, 11, 22, 15, GREEN); a.rect(3, 11, 2, 14, LIME); a.ell(9, 7, 3, 2, LIME); a.rect(22, 12, 3, 14, TEAL); a.rect(3, 24, 22, 2, TEAL)
    a.rect(4, 11, 20, 1, TEAL); a.rect(12, 10, 4, 4, GOLD)
    for x in (10, 15):
        a.rect(x, 14, 2, 9, WHITE)
    for y in (16, 19):
        a.rect(8, y, 11, 2, WHITE)
    a.outline(); a.save(folder, "bag.png")


def chest(folder):
    for name, is_open in (("chest.png", False), ("chest-open.png", True)):
        a = Art(38, 38)
        a.rect(2, 21, 34, 15, DIRT); a.rect(2, 21, 34, 2, TAN); a.rect(2, 33, 34, 3, MUD)
        for x in (4, 29):
            a.rect(x, 21, 5, 15, GOLD); a.rect(x + 4, 21, 1, 15, ORANGE)
        if is_open:
            a.rect(2, 3, 34, 9, MUD); a.rect(4, 5, 30, 7, DEEP); a.rect(2, 3, 34, 1, TAN)
            a.rect(4, 12, 30, 9, GOLD); a.ell(12, 13, 5, 4, GOLD); a.ell(25, 12, 6, 5, GOLD)
            for x, y in ((9, 12), (14, 16), (21, 10), (27, 14), (31, 17), (18, 14)):
                a.rect(x, y, 2, 2, WHITE)
        else:
            a.ell(19, 15, 17, 7, DIRT); a.rect(2, 13, 34, 8, DIRT); a.ell(16, 11, 11, 2, TAN); a.rect(2, 19, 34, 2, MUD)
            for x in (4, 29):
                a.rect(x, 11, 5, 10, GOLD); a.rect(x + 4, 11, 1, 10, ORANGE)
        a.rect(12, 18, 14, 14, GOLD); a.rect(12, 30, 14, 2, ORANGE); a.rect(24, 18, 2, 14, ORANGE)
        a.outline(); a.save(folder, name)


def small_things(folder):
    k = {"K": INK, "W": WHITE, "w": SILVER, "G": GOLD, "g": ORANGE, "Y": "#fff3c4", "R": RED}
    hand = ["..KKKK......", ".KWWWWKKKKK.", "KWWWWWWWWWWK", "KWWWWWWWWWWK", "KWWWWKKKKKK.", "KWWWWWWK....", "KwWWWKK.....", "KwWWWWK.....", ".KwwwK......", "..KKK......."]
    star = ["......KK......", ".....KGGK.....", ".....KGGK.....", "....KYGGGK....", "KKKKKYGGGKKKKK", "KYYYYGGGGGGGgK", ".KYGGGGGGGGgK.", "..KGGGGGGGgK..", "..KGGGGGGGgK..", ".KGGGGggGGGgK.", ".KGGggKKggGgK.", ".KggKK..KKggK.", "..KK......KK.."]
    coin = ["..KKKK..", ".KYYGGK.", "KYGGGGgK", "KYGYgGgK", "KYGYgGgK", "KYGGGGgK", ".KGggggK", "..KKKKK."]
    tick = [".........KK", "........KLK", ".......KLLK", "KK....KLLK.", "KLK..KLLK..", "KLLKKLLK...", ".KLLLLK....", "..KLLK.....", "...KK......"]
    cross = ["KK.......KK", "KRK.....KRK", "KRRK...KRRK", ".KRRK.KRRK.", "..KRRKRRK..", "...KRRRK...", "..KRRKRRK..", ".KRRK.KRRK.", "KRRK...KRRK", "KRK.....KRK", "KK.......KK"]
    down = ["KKKKKKKKKKKKKKKK", "KCCCCCCCCCCCCCCK", "KCCCCCCCCCCCCCCK", "KCCCCCCCCCCCCCCK", "KCCCCCCCCCCCCCCK", "KCCCCCCCCCCCCCCK", "KCCCCCCCCCCCCCCK", "KCCCCCCCCCCCCCCK", "KCCCCCCCCCCCCCCK",
            "KKKKCCCCCCCCKKKK", "...KKCCCCCCKK...", "....KKCCCCKK....", ".....KKCCKK.....", "......KKKK......"]
    up = ["".join(line[len(hand[0]) - 1 - i] for line in hand) for i in range(len(hand[0]))]
    for name, lines, key in (("hand.png", hand, k), ("hand-up.png", up, k), ("star.png", star, k), ("coin.png", coin, k), ("tick.png", tick, dict(k, L=LIME)), ("cross.png", cross, k),
                             ("cursor-i.png", down, dict(k, C=ORANGE)), ("cursor-j.png", down[::-1], dict(k, C=CYAN))):
        a = Art(len(lines[0]), len(lines)); a.rows(0, 0, lines, key); a.save(folder, name)
    a = Art(56, 26)  # the boss looks for the mistake: light from the glasses, falling to the left
    for y in range(26):
        for x in range(56):
            t = (56 - x) / 56
            if abs(y - 3 - t * 12) < 2 + t * 9 and (x + y) % 2 == 0:
                a.p[y][x] = GOLD
    a.save(folder, "beam.png")
    a = Art(96, 42)  # ten thousand numbers
    for j in range(14):
        for i in range(32):
            a.rect(3 * i, 3 * j, 2, 2, (SKY, BLUE, CYAN)[(i * 7 + j * 5) % 3])
    a.save(folder, "crowd.png")
    a = Art(135, 123)  # rays behind something new
    for y in range(123):
        for x in range(135):
            if int((math.atan2(y - 74, x - 63) + 6.283) / 6.283 * 20) % 2 and (x + y) % 2:
                a.p[y][x] = BLUE
    a.save(folder, "rays.png")


def apps(folder):
    """How an app works: phone, message, server, bots. For the reels that need them."""
    for name, w, h in (("phone.png", 44, 60), ("phone-small.png", 26, 44)):
        a = Art(w, h)
        a.rect(1, 1, w - 2, h - 2, SLATE); a.rect(1, 1, 1, h - 2, GREY); a.rect(2, 1, w - 4, 1, SILVER)
        a.rect(3, 6, w - 6, h - 13, INK); a.rect(4, 7, w - 8, h - 15, NAVY); a.rect(w // 2 - 4, 3, 8, 1, INK); a.ell(w / 2, h - 3.5, 2, 1.6, SILVER)
        a.outline(); a.p[0][1] = a.p[0][w - 2] = a.p[1][1] = a.p[1][w - 2] = None; a.save(folder, name)
    for name, face, flap in (("mail.png", WHITE, SILVER), ("mail-gold.png", GOLD, ORANGE), ("mail-red.png", "#ff8a80", RED)):
        a = Art(20, 14)
        a.rect(1, 1, 18, 12, face)
        for i in range(9):
            a.dot(1 + i, 1 + i * 7 // 9, flap); a.dot(18 - i, 1 + i * 7 // 9, flap); a.dot(1 + i, 12 - i // 2, flap); a.dot(18 - i, 12 - i // 2, flap)
        a.rect(9, 7, 2, 2, RED if face != "#ff8a80" else INK); a.outline(); a.save(folder, name)
    a = Art(28, 26)  # the slow way of a message, going left
    a.rect(3, 21, 22, 4, LIME); a.rect(3, 24, 22, 1, GREEN); a.rect(3, 13, 5, 10, LIME); a.rect(7, 15, 1, 8, GREEN)
    a.rect(3, 9, 1, 4, LIME); a.rect(6, 9, 1, 4, LIME); a.dot(3, 8, INK); a.dot(6, 8, INK); a.dot(4, 15, INK); a.rect(3, 18, 2, 1, INK)
    a.ell(17, 17, 7.5, 6.5, ORANGE); a.ell(17.5, 17.5, 5, 4.4, GOLD); a.ell(18, 18, 2.6, 2.3, ORANGE)
    a.rect(9, 1, 16, 10, WHITE); a.outline()
    for i in range(8):
        a.dot(9 + i, 1 + i * 5 // 8, SILVER); a.dot(24 - i, 1 + i * 5 // 8, SILVER)
    a.rect(16, 5, 2, 2, RED); a.save(folder, "snail.png")
    a = Art(26, 26)  # a bot
    a.rect(12, 1, 2, 4, SILVER); a.rect(11, 0, 4, 2, RED); a.rect(4, 5, 18, 11, SILVER); a.rect(4, 5, 18, 1, WHITE); a.rect(4, 15, 18, 1, GREY)
    a.rect(6, 7, 14, 6, INK); a.rect(8, 9, 3, 2, RED); a.rect(15, 9, 3, 2, RED); a.rect(9, 14, 8, 1, INK)
    a.rect(7, 17, 12, 6, GREY); a.rect(7, 17, 12, 1, SILVER); a.rect(10, 19, 6, 2, GOLD); a.rect(2, 17, 4, 5, SILVER); a.rect(20, 17, 4, 5, SILVER)
    a.rect(8, 23, 3, 2, SLATE); a.rect(15, 23, 3, 2, SLATE); a.outline(); a.save(folder, "bot.png")
    many = Art(118, 45)
    for j in range(3):
        for i in range(8):
            x, y = 14 * i + (j % 2) * 4, 15 * j
            many.rect(x + 1, y + 2, 10, 7, SILVER); many.rect(x + 2, y + 4, 8, 3, INK); many.rect(x + 3, y + 5, 2, 1, RED); many.rect(x + 7, y + 5, 2, 1, RED)
            many.rect(x + 5, y, 2, 2, RED); many.rect(x + 3, y + 9, 6, 4, GREY); many.rect(x + 3, y + 13, 2, 1, INK); many.rect(x + 7, y + 13, 2, 1, INK)
    many.outline(); many.save(folder, "bots.png")
    a = Art(28, 46)  # the server: it keeps watch
    a.rect(6, 1, 16, 3, RED); a.rect(3, 4, 22, 2, RED); a.rect(12, 1, 4, 3, GOLD); a.rect(2, 6, 24, 35, GREY); a.rect(2, 6, 2, 35, SILVER); a.rect(24, 6, 2, 35, SLATE)
    a.rect(5, 9, 18, 10, INK); a.rect(8, 11, 4, 5, CYAN); a.rect(16, 11, 4, 5, CYAN); a.rect(8, 11, 2, 2, WHITE); a.rect(16, 11, 2, 2, WHITE); a.rect(12, 17, 4, 1, WHITE)
    for y in (22, 28, 34):
        a.rect(5, y, 18, 4, SLATE); a.rect(6, y + 1, 9, 1, INK); a.rect(6, y + 2, 9, 1, INK); a.rect(17, y + 1, 2, 2, LIME); a.rect(20, y + 1, 2, 2, GOLD if y == 28 else LIME)
    a.rect(5, 41, 6, 4, SLATE); a.rect(17, 41, 6, 4, SLATE); a.outline(); a.save(folder, "server.png")
    a = Art(14, 46)  # a gate that falls shut
    a.rect(1, 1, 12, 44, RED)
    for y in range(1, 45):
        for x in range(1, 13):
            if (x + y) // 5 % 2:
                a.p[y][x] = WHITE
    a.rect(1, 1, 1, 44, WHITE); a.rect(12, 1, 1, 44, PLUM); a.outline(); a.save(folder, "gate.png")
    a = Art(16, 16)
    a.ell(8, 8, 7, 7, GOLD); a.ell(9, 9, 6, 6, ORANGE); a.ell(8, 8, 5.4, 5.4, GOLD); a.rect(7, 4, 2, 8, ORANGE); a.rect(4, 4, 2, 2, "#fff3c4"); a.outline(); a.save(folder, "coin-big.png")
    for name, down in (("button.png", 0), ("button-down.png", 5)):
        a = Art(30, 12)
        a.rect(4, 1 + down, 22, 9 - down, RED); a.rect(4, 1 + down, 22, 2, "#ff8a80"); a.rect(1, 8, 28, 3, SLATE); a.rect(1, 8, 28, 1, GREY); a.outline(); a.save(folder, name)
    block(folder, "block-red.png", 18, RED, "#ff8a80", PLUM)
    a = Art(28, 28)  # rate limiting: a shield with a clock
    for y in range(1, 27):
        half = 12 if y < 13 else 12 - (y - 13) * 12 // 14
        a.rect(14 - half, y, 2 * half, 1, SKY); a.rect(14, y, half, 1, BLUE)
    a.outline(); a.ell(14, 12, 7.5, 7.5, INK); a.ell(14, 12, 6.4, 6.4, WHITE); a.rect(13, 7, 2, 6, INK); a.rect(13, 11, 5, 2, RED); a.save(folder, "shield.png")
    a = Art(38, 38)  # the chest when nothing is left
    a.rect(2, 21, 34, 15, DIRT); a.rect(2, 21, 34, 2, TAN); a.rect(2, 33, 34, 3, MUD); a.rect(2, 3, 34, 9, MUD); a.rect(4, 5, 30, 7, DEEP); a.rect(2, 3, 34, 1, TAN); a.rect(4, 12, 30, 9, DEEP); a.rect(6, 17, 26, 4, INK)
    for x in (4, 29):
        a.rect(x, 21, 5, 15, GOLD); a.rect(x + 4, 21, 1, 15, ORANGE)
    a.rect(12, 21, 14, 11, GOLD); a.rect(12, 30, 14, 2, ORANGE); a.outline(); a.save(folder, "chest-empty.png")


# --- the world. Each layer repeats every 128 pixels
SKIES = {"day": ([BLUE, SKY, SKY, CYAN, "#c9fbff"], (TEAL, GREEN, "#d8f6ff", WHITE)), "danger": ([INK, PLUM, RED, ORANGE, GOLD], (PLUM, "#7d2f52", "#d8644f", ORANGE)),
         "night": ([INK, INK, NAVY, NAVY, BLUE], (NAVY, SLATE, NAVY, SLATE))}


def world(folder):
    for mood, (bands, (far, near, shade, cloud)) in SKIES.items():
        a, r = Art(135, 123), random.Random(4)
        for y in range(123):
            t = y / 123 * (len(bands) - 1)
            for x in range(135):
                a.p[y][x] = bands[min(len(bands) - 1, int(t) + (t % 1 > BAYER[y % 4][x % 4] / 16 + .03))]
        if mood == "night":
            for _ in range(70):
                a.dot(r.randrange(135), r.randrange(90), r.choice([WHITE, SILVER, CYAN]))
        a.save(folder, f"sky-{mood}.png")
        a = Art(128, 60)
        for x in range(128):
            u = 6.2832 * x / 128
            top = 24 - round(12 * math.sin(u + 1) + 6 * math.sin(3 * u))
            for y in range(max(0, top), 60):
                a.p[y][x] = far
            top = 42 - round(6 * math.sin(2 * u) + 3 * math.sin(5 * u + 2))
            for y in range(top, 60):
                a.p[y][x] = near
        a.save(folder, f"hills-{mood}.png")
        a = Art(128, 40)
        for x, y, z in ((22, 12, 1), (78, 27, .8), (112, 8, .6)):
            for dx, dy, q in ((-9, 2, 6), (0, -1, 8), (9, 2, 6)):
                a.ell(x + dx * z, y + dy * z + 2, q * z, q * z * .7, shade)
            for dx, dy, q in ((-9, 1, 5), (0, -2, 7), (9, 1, 5)):
                a.ell(x + dx * z, y + dy * z, q * z, q * z * .7, cloud)
        a.save(folder, f"clouds-{mood}.png")
    a, r = Art(128, 117), random.Random(9)
    for y in range(117):
        for x in range(128):
            t = y / 117 * 2.4
            a.p[y][x] = [DIRT, MUD, DEEP, DEEP][int(t) + (t % 1 > BAYER[y % 4][x % 4] / 16 + .03)]
    for _ in range(90):
        x, y = r.randrange(124), r.randrange(8, 112)
        a.rect(x, y, r.choice([2, 3]), 1, MUD if y < 45 else "#5d3038")
    for x, y, rx, ry in ((12, 50, 6, 4), (96, 46, 8, 5), (58, 64, 5, 3), (30, 84, 9, 5), (112, 92, 7, 5), (74, 104, 8, 4)):
        a.ell(x, y, rx + 1, ry + 1, INK); a.ell(x, y, rx, ry, GREY); a.ell(x - 1, y - 1, rx * .6, ry * .5, SILVER)
    for x, y, c, d in ((44, 48, CYAN, SKY), (84, 78, GOLD, ORANGE), (8, 74, LIME, GREEN), (52, 96, ORANGE, RED), (118, 66, CYAN, SKY)):
        a.rows(x, y, ["..KKKK..", ".KCCCDK.", "KCCCDDDK", ".KCCDDK.", "..KCDK..", "...KK..."], {"K": INK, "C": c, "D": d})
    for x in range(128):
        depth = 3 + (x * 7 % 5 > 2) + (x % 9 == 4)
        a.rect(x, 0, 1, depth, GREEN); a.dot(x, depth, TEAL); a.dot(x, 0, LIME); a.dot(x, 1, LIME if x % 3 else GREEN)
    a.save(folder, "ground.png")


# --- the sounds of an old console: square waves
def chip(folder, name, notes, duty=.25, volume=.5, noise=False):
    """notes: (Hz at the start, Hz at the end, seconds)."""
    rate, out, phase, r, hold = 44100, [], 0.0, random.Random(3), 0.0
    for a, b, seconds in notes:
        n = int(rate * seconds)
        for i in range(n):
            before, k = phase, i / n
            phase = (phase + (a + (b - a) * k) / rate) % 1
            if noise and phase < before:
                hold = r.uniform(-1, 1)
            out.append((hold if noise else (1 if phase < duty else -1) if a else 0) * min(1, (n - i) / 400, i / 40 + .2) * (1 - .55 * k))
    with wave.open(os.path.join(folder, "assets", name), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(32767 * volume * x)) for x in out))


def sounds(folder):
    chip(folder, "slam.wav", [(2600, 300, .32)], noise=True, volume=.7)
    chip(folder, "over.wav", [(494, 494, .13), (392, 392, .13), (330, 330, .13), (247, 180, .42)], .5)
    chip(folder, "drop.wav", [(300, 620, .05), (300, 700, .05), (300, 780, .05), (300, 880, .05), (300, 990, .07)])
    chip(folder, "tired.wav", [(420, 110, .5)], .5)
    chip(folder, "no.wav", [(150, 150, .1), (0, 0, .04), (120, 120, .2)], .5)
    chip(folder, "coin.wav", [(988, 988, .07), (1319, 1319, .26)])
    chip(folder, "win.wav", [(523, 523, .08), (659, 659, .08), (784, 784, .08), (1047, 1047, .08), (784, 784, .08), (1047, 1047, .34)])


def everything(folder):
    os.makedirs(os.path.join(folder, "assets"), exist_ok=True)
    for make in (hero, boss, bag, chest, small_things, world, sounds):
        make(folder)
    ring(folder, "loop-big.png", 30, ORANGE, GOLD)
    ring(folder, "loop-small.png", 18, SKY, CYAN)
    block(folder, "block.png", 18, BLUE, SKY, NAVY)
    block(folder, "block-gold.png", 18, GOLD, "#fff3c4", ORANGE)
    dashed(folder, "want.png", 18, 18, WHITE)
    dashed(folder, "want-red.png", 18, 18, RED)
    window(folder, "talk.png", 117, 31)
