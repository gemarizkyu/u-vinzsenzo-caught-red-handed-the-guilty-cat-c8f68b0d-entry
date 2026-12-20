#!/usr/bin/env python3
"""Caught red-handed: a guilty cat denies everything beside a spilled mug.

Pure standard library. The scene is rasterised at 2x, box-downscaled to
1024x1024 and written as a PNG to /output/entry.png (or $MAKEFUN_OUTPUT_DIR).
No network, no model calls, fully deterministic.
"""
import math
import os
import struct
import zlib

SS = 2
W = 1024 * SS
H = 1024 * SS
buf = bytearray(W * H * 3)


def rgb(h):
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def span(y, x0, x1, col, alpha=1.0):
    if y < 0 or y >= H:
        return
    x0 = max(0, int(round(x0)))
    x1 = min(W - 1, int(round(x1)))
    if x1 < x0:
        return
    base = y * W * 3
    if alpha >= 1.0:
        buf[base + x0 * 3: base + (x1 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
    else:
        for x in range(x0, x1 + 1):
            i = base + x * 3
            old = (buf[i], buf[i + 1], buf[i + 2])
            buf[i], buf[i + 1], buf[i + 2] = mix(old, col, alpha)


def rect(x0, y0, x1, y1, col, alpha=1.0):
    for y in range(int(y0 * SS), int(y1 * SS) + 1):
        span(y, x0 * SS, x1 * SS, col, alpha)


def ellipse(cx, cy, rx, ry, col, alpha=1.0, rot=0.0):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    if rot == 0.0:
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) <= 1:
                dx = rx * math.sqrt(1 - t * t)
                span(y, cx - dx, cx + dx, col, alpha)
        return
    ca, sa = math.cos(rot), math.sin(rot)
    exty = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2)
    for y in range(int(cy - exty), int(cy + exty) + 1):
        dy = y - cy
        a = (ca / rx) ** 2 + (sa / ry) ** 2
        b = 2 * dy * ca * sa * (1 / rx ** 2 - 1 / ry ** 2)
        c = (dy * sa / rx) ** 2 + (dy * ca / ry) ** 2 - 1
        disc = b * b - 4 * a * c
        if disc >= 0:
            root = math.sqrt(disc)
            span(y, cx + (-b - root) / (2 * a), cx + (-b + root) / (2 * a), col, alpha)


def circle(cx, cy, r, col, alpha=1.0):
    ellipse(cx, cy, r, r, col, alpha)


def polygon(points, col, alpha=1.0):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(y, nodes[i], nodes[i + 1], col, alpha)


def line(x0, y0, x1, y1, width, col, alpha=1.0):
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(2, int(dist * SS / 2))
    for i in range(steps + 1):
        t = i / steps
        circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, width / 2, col, alpha)


def arc(cx, cy, rx, ry, a0, a1, width, col, alpha=1.0):
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3))
    prev = None
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        p = (cx + rx * math.cos(t), cy + ry * math.sin(t))
        if prev:
            line(prev[0], prev[1], p[0], p[1], width, col, alpha)
        prev = p


def rounded(x0, y0, x1, y1, r, col, alpha=1.0):
    rect(x0 + r, y0, x1 - r, y1, col, alpha)
    rect(x0, y0 + r, x1, y1 - r, col, alpha)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
        circle(cx, cy, r, col, alpha)


FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    " ": ["....."] * 7,
}


def text(x, y, s, scale, col):
    cx = x
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[" "])
        for row_i, row in enumerate(glyph):
            for col_i, bit in enumerate(row):
                if bit == "#":
                    rect(cx + col_i * scale, y + row_i * scale,
                         cx + (col_i + 1) * scale - 1, y + (row_i + 1) * scale - 1, col)
        cx += 6 * scale
    return cx


def text_width(s, scale):
    return len(s) * 6 * scale - scale


# palette
INK = rgb("#2b2118")
WALL_TOP = rgb("#f7e3c3")
WALL_BOT = rgb("#eebd8f")
WOOD = rgb("#9a5a33")
WOOD_D = rgb("#7c4525")
ORANGE = rgb("#f08c2e")
ORANGE_D = rgb("#c96a1b")
CREAM = rgb("#fff3df")
PINK = rgb("#f49ac1")
COFFEE = rgb("#4a2a16")
COFFEE_L = rgb("#7a4a26")
TEAL = rgb("#17808a")
TEAL_D = rgb("#0f5c64")
RED = rgb("#d64541")
WHITE = rgb("#ffffff")
SWEAT = rgb("#57b6e8")


def background():
    for y in range(0, 724):
        rect(0, y, 1024, y + 1, mix(WALL_TOP, WALL_BOT, y / 724))
    # crooked picture frame, knocked askew by the crime
    polygon([(838, 120), (982, 96), (996, 232), (852, 258)], rgb("#8a5a2b"))
    polygon([(856, 134), (966, 114), (978, 218), (868, 240)], rgb("#cfe8ef"))
    circle(918, 158, 24, rgb("#ffd94d"))
    polygon([(868, 240), (918, 182), (978, 218)], rgb("#7fb069"))
    # wall clock stopped at the moment of the spill
    circle(916, 392, 52, WHITE)
    arc(916, 392, 52, 52, 0, math.tau, 7, INK)
    line(916, 392, 916, 354, 7, INK)
    line(916, 392, 946, 406, 7, INK)
    circle(916, 392, 7, RED)
    # table
    rect(0, 724, 1024, 1024, WOOD)
    rect(0, 724, 1024, 744, rgb("#b06c3c"))
    for i, yy in enumerate((792, 862, 936)):
        line(0, yy, 1024, yy + (10 if i % 2 else -8), 5, WOOD_D, 0.55)
    for xx in (140, 470, 820):
        ellipse(xx, 900, 70, 12, WOOD_D, 0.35)
    # interrogation lamp, top right
    line(700, 0, 700, 86, 8, INK)
    polygon([(632, 168), (768, 168), (722, 82), (678, 82)], rgb("#33424f"))
    ellipse(700, 168, 68, 16, rgb("#ffd94d"))
    circle(700, 176, 20, rgb("#fff2b0"))
    # cone of light over cat and mug
    polygon([(648, 180), (752, 180), (940, 760), (180, 760)], rgb("#fff0b3"), 0.20)
    ellipse(560, 762, 400, 58, rgb("#ffe9a8"), 0.35)


def paw_print(cx, cy, scale, col, alpha):
    ellipse(cx, cy, 17 * scale, 13 * scale, col, alpha, rot=-0.4)
    for dx, dy in ((-20, -13), (-7, -20), (8, -20), (20, -12)):
        ellipse(cx + dx * scale, cy + dy * scale, 6 * scale, 8 * scale, col, alpha)


def sweat_drop(cx, cy, s):
    polygon([(cx, cy - 26 * s), (cx - 13 * s, cy + 8 * s), (cx + 13 * s, cy + 8 * s)], SWEAT)
    circle(cx, cy + 8 * s, 13 * s, SWEAT)
    circle(cx - 4 * s, cy + 3 * s, 4 * s, WHITE, 0.8)


def cat():
    # tail lashing round the left side, tip twitching with nerves
    arc(372, 688, 228, 118, math.radians(96), math.radians(196), 44, ORANGE)
    for ang in (112, 136, 160, 184):
        a = math.radians(ang)
        x, y = 372 + 228 * math.cos(a), 688 + 118 * math.sin(a)
        line(x - 16, y - 10, x + 16, y + 10, 13, ORANGE_D)
    ellipse(146, 648, 30, 42, ORANGE, rot=0.35)
    line(104, 606, 76, 582, 6, INK, 0.7)
    line(96, 640, 62, 632, 6, INK, 0.7)
    # body, sitting upright and very still
    ellipse(372, 642, 196, 176, ORANGE)
    ellipse(372, 676, 118, 128, CREAM)
    for xx in (222, 252, 492, 522):
        arc(xx, 620, 26, 92, math.radians(-70), math.radians(70), 13, ORANGE_D, 0.8)
    # hind feet planted innocently in front
    ellipse(252, 796, 82, 34, ORANGE)
    ellipse(500, 796, 82, 34, ORANGE)
    for xx in (222, 252, 282, 470, 500, 530):
        line(xx, 776, xx, 800, 6, ORANGE_D)
    # left paw pressed to chest: "who, me?"
    ellipse(300, 610, 44, 78, ORANGE, rot=0.55)
    ellipse(332, 556, 40, 34, CREAM, rot=0.4)
    for i in range(3):
        line(316 + i * 16, 536, 312 + i * 16, 556, 5, ORANGE_D)
    # right paw still hovering in mid-air over the scene of the crime
    line(512, 618, 600, 506, 84, ORANGE)
    ellipse(612, 488, 50, 42, CREAM, rot=-0.5)
    for i in range(3):
        line(588 + i * 20, 460, 584 + i * 20, 486, 5, ORANGE_D)
    # coffee dripping from the guilty paw
    ellipse(626, 512, 10, 15, COFFEE)
    circle(634, 552, 8, COFFEE)
    circle(642, 596, 6, COFFEE)
    ellipse(650, 640, 26, 8, COFFEE, 0.85)
    # flattened guilty ears, pointing sideways
    polygon([(238, 300), (96, 330), (196, 420)], ORANGE)
    polygon([(506, 300), (648, 330), (548, 420)], ORANGE)
    polygon([(226, 326), (140, 342), (202, 398)], PINK)
    polygon([(518, 326), (604, 342), (542, 398)], PINK)
    # head
    ellipse(372, 408, 196, 178, ORANGE)
    ellipse(372, 486, 112, 78, CREAM)
    # forehead stripes
    for dx in (-64, -22, 22, 64):
        line(372 + dx, 244, 372 + dx * 0.8, 300, 15, ORANGE_D)
    for sx in (-1, 1):
        line(372 + sx * 168, 420, 372 + sx * 120, 438, 13, ORANGE_D)
        line(372 + sx * 160, 472, 372 + sx * 116, 480, 13, ORANGE_D)
    # huge eyes, pupils slid sideways toward the mug
    for cx in (296, 448):
        ellipse(cx, 392, 58, 66, WHITE)
        arc(cx, 392, 58, 66, 0, math.tau, 7, INK)
        circle(cx + 30, 414, 21, INK)
        circle(cx + 38, 404, 7, WHITE)
    # raised, pleading eyebrows
    arc(296, 322, 56, 30, math.radians(195), math.radians(330), 11, ORANGE_D)
    arc(448, 322, 56, 30, math.radians(210), math.radians(345), 11, ORANGE_D)
    # nose and tiny wobbly "o" mouth
    polygon([(352, 472), (392, 472), (372, 494)], PINK)
    arc(372, 524, 17, 20, 0, math.tau, 7, INK)
    line(372, 494, 372, 506, 6, INK)
    # drooping whiskers
    for sx in (-1, 1):
        for i, dy in enumerate((-6, 16, 38)):
            line(372 + sx * 92, 486 + dy, 372 + sx * 218, 470 + dy + i * 26, 6, INK, 0.75)
    # blush of shame
    ellipse(238, 486, 34, 18, PINK, 0.55)
    ellipse(506, 486, 34, 18, PINK, 0.55)
    # sweat flying off
    sweat_drop(150, 250, 1.0)
    sweat_drop(596, 238, 1.15)
    sweat_drop(110, 392, 0.8)
    sweat_drop(636, 392, 0.85)


def mug_and_spill():
    # the great coffee lake, spreading toward the viewer
    ellipse(806, 836, 196, 56, COFFEE)
    ellipse(700, 872, 150, 42, COFFEE)
    ellipse(884, 892, 120, 34, COFFEE)
    ellipse(782, 824, 120, 30, COFFEE_L, 0.8)
    ellipse(724, 862, 70, 18, COFFEE_L, 0.7)
    for cx, cy, r in ((596, 838, 13), (636, 900, 10), (968, 816, 12),
                      (928, 936, 9), (560, 792, 8), (990, 880, 8)):
        circle(cx, cy, r, COFFEE)
    # mug on its side, mouth facing the cat, handle up in surrender
    arc(918, 700, 52, 62, math.radians(-95), math.radians(105), 26, TEAL_D)
    polygon([(716, 656), (916, 628), (930, 792), (730, 818)], TEAL)
    polygon([(716, 656), (916, 628), (922, 676), (722, 704)], TEAL_D)
    ellipse(724, 737, 34, 82, TEAL_D, rot=0.10)
    ellipse(724, 737, 24, 68, COFFEE, rot=0.10)
    ellipse(718, 712, 12, 30, COFFEE_L, 0.9, rot=0.10)
    # coffee still pouring out of the mouth
    polygon([(706, 700), (742, 776), (664, 812), (640, 762)], COFFEE)
    # label on the mug, rotated with it (drawn level, small)
    rounded(768, 700, 892, 756, 12, CREAM)
    label = "BOSS"
    text(830 - text_width(label, 6) // 2, 712, label, 6, RED)
    # steam curls rising off the spill
    for cx in (760, 846):
        arc(cx, 600, 26, 44, math.radians(90), math.radians(300), 8, WHITE, 0.75)
        arc(cx + 8, 512, 22, 38, math.radians(240), math.radians(480), 8, WHITE, 0.6)
    # splash droplets still flying off the rim
    for cx, cy, r in ((668, 640, 11), (712, 606, 9), (770, 592, 8),
                      (640, 700, 8), (958, 600, 9), (986, 668, 7)):
        circle(cx, cy, r, COFFEE)
    # coffee paw prints: the trail leads straight to the suspect
    paw_print(640, 918, 1.0, COFFEE, 0.9)
    paw_print(548, 884, 0.95, COFFEE, 0.85)
    paw_print(470, 922, 0.9, COFFEE, 0.8)
    paw_print(392, 880, 0.85, COFFEE, 0.75)


def speech():
    # the denial, delivered with a straight face
    polygon([(300, 196), (368, 196), (348, 268)], WHITE)
    line(300, 196, 348, 268, 6, INK)
    line(368, 196, 348, 268, 6, INK)
    rounded(20, 26, 568, 210, 38, INK)
    rounded(27, 33, 561, 203, 32, WHITE)
    lines = ("I HAVE NEVER SEEN", "THAT MUG IN MY", "LIFE.")
    for i, s in enumerate(lines):
        text(294 - text_width(s, 5) // 2, 52 + i * 50, s, 5, INK)


def write_png(path):
    raw = bytearray()
    for y in range(1024):
        raw.append(0)
        for x in range(1024):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
            n = SS * SS
            raw += bytes((r // n, g // n, b // n))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    background()
    mug_and_spill()
    cat()
    speech()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    size = write_png(os.path.join(out_dir, "entry.png"))
    print(f"wrote entry.png 1024x1024 {size} bytes")


if __name__ == "__main__":
    main()
