#!/usr/bin/env python3
"""One Image: The Cat Is Innocent.

Builds one PNG image of a cat sitting perfectly composed and blameless
right beside the evidence of its own harmless mischief, and writes it to
/output/entry.png.

The scene, readable at thumbnail size:
  * a calm orange tabby sits upright, half-lidded serene eyes, tiny
    mouth, tail curled neatly around its paws -- the picture of innocence;
  * to its left, a terracotta plant pot lies tipped on its side, soil
    spilled out of it across the floor;
  * a trail of muddy pawprints leads straight from the spilled soil to
    the cat, and one front paw still carries a smudge of soil;
  * a single crumb sits on the cat's whisker -- the one clue too many.

Pure standard library only (struct, zlib, math, os): the grader runs
`python3 -P -s main.py` in a pinned image with no site packages, so no
Pillow. The picture is drawn on a tiny software rasterizer with 2x
supersampling, then written out as a PNG. Everything is fixed coordinates:
no randomness, no time, no network, so two runs are byte-identical.
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor
SW, SH = W * SS, H * SS
OUT = "/output/entry.png"

buf = bytearray(SW * SH * 3)


# ---------------------------------------------------------------- colors
def C(hexs):
    hexs = hexs.lstrip("#")
    return (int(hexs[0:2], 16), int(hexs[2:4], 16), int(hexs[4:6], 16))


WALL_TOP = C("f7e8c8")
WALL_BOT = C("ecd9ac")
FLOOR_TOP = C("c99a63")
FLOOR_BOT = C("a87c48")
FLOOR_LINE = C("96693a")
SUN = C("fff2c0")
ORANGE = C("e8a34c")
ORANGE_D = C("c97f2e")
CREAM = C("fbeed3")
PINK = C("e89aa0")
PINK_D = C("d97b84")
INK = C("2b2118")
WHITE = C("fdfaf2")
POT = C("c96f3f")
POT_D = C("a8542c")
POT_RIM = C("b35a30")
SOIL = C("4a3220")
SOIL_L = C("6b4a2e")
LEAF = C("4e8a3c")
LEAF_D = C("3a6b2c")
CRUMB = C("7a4a22")


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ------------------------------------------------------------ rasterizer
# All drawing coordinates are in final 1024x1024 space; they are scaled
# by SS inside the primitives.

def _span(y, x0, x1, c):
    """Fill supersampled row y from x0 to x1 (exclusive) with color c."""
    if y < 0 or y >= SH:
        return
    x0 = max(0, x0)
    x1 = min(SW, x1)
    if x1 <= x0:
        return
    i = (y * SW + x0) * 3
    buf[i:(y * SW + x1) * 3] = bytes(c) * (x1 - x0)


def rect(x0, y0, x1, y1, c):
    x0, y0, x1, y1 = int(x0 * SS), int(y0 * SS), int(x1 * SS), int(y1 * SS)
    for y in range(y0, y1):
        _span(y, x0, x1, c)


def circle(cx, cy, r, c):
    cx, cy, r = int(cx * SS), int(cy * SS), int(r * SS)
    for y in range(cy - r, cy + r + 1):
        dy = y - cy
        dx = int(math.sqrt(max(0, r * r - dy * dy)))
        _span(y, cx - dx, cx + dx + 1, c)


def ellipse(cx, cy, rx, ry, c):
    cx, cy, rx, ry = int(cx * SS), int(cy * SS), int(rx * SS), int(ry * SS)
    for y in range(cy - ry, cy + ry + 1):
        dy = (y - cy) / ry
        dx = int(rx * math.sqrt(max(0.0, 1.0 - dy * dy)))
        _span(y, cx - dx, cx + dx + 1, c)


def rrect(x0, y0, x1, y1, r, c):
    x0, y0, x1, y1, r = int(x0 * SS), int(y0 * SS), int(x1 * SS), int(y1 * SS), int(r * SS)
    for y in range(y0, y1):
        if y < y0 + r:
            dy = (y0 + r) - y
            inset = r - int(math.sqrt(max(0, r * r - dy * dy)))
        elif y >= y1 - r:
            dy = y - (y1 - r)
            inset = r - int(math.sqrt(max(0, r * r - dy * dy)))
        else:
            inset = 0
        _span(y, x0 + inset, x1 - inset, c)


def polygon(points, c):
    """Scanline fill; points are (x, y) in final coordinates."""
    pts = [(int(x * SS), int(y * SS)) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = min(ys), max(ys)
    n = len(pts)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if yy1 == yy2:
                continue
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                xs.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(y, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])) + 1, c)


def _stamp(cx, cy, r, c):
    circle(cx / SS, cy / SS, r / SS, c)


def line(x0, y0, x1, y1, width, c):
    x0, y0, x1, y1 = x0 * SS, y0 * SS, x1 * SS, y1 * SS
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(dist / max(1, width * SS * 0.4)))
    r = width * SS / 2
    for i in range(steps + 1):
        t = i / steps
        _stamp(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, c)


def arc(cx, cy, r, a0, a1, width, c):
    """Arc from a0 to a1 degrees; 0 deg = east, angles grow clockwise."""
    cx, cy, r = cx * SS, cy * SS, r * SS
    steps = max(4, int(abs(a1 - a0) / 3))
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        _stamp(cx + r * math.cos(a), cy + r * math.sin(a), width * SS / 2, c)


# ---------------------------------------------------------------- scene
def background():
    for y in range(SH):
        t = y / (SH - 1)
        _span(y, 0, SW, lerp(WALL_TOP, WALL_BOT, t))
    # warm sun patch from the top-left window
    for i in range(20, 0, -1):
        t = i / 20
        col = lerp(WALL_TOP, SUN, (1 - t) * 0.55 + 0.12)
        ellipse(300, 210, int(330 * t) + 40, int(190 * t) + 30, col)
    # floor
    for y in range(int(780 * SS), SH):
        t = (y - int(780 * SS)) / (SH - int(780 * SS) - 1)
        _span(y, 0, SW, lerp(FLOOR_TOP, FLOOR_BOT, t))
    rect(0, 778, W, 784, FLOOR_LINE)
    for x in (300, 640, 940):
        line(x, 784, x + 40, H, 4, FLOOR_LINE)


def pawprint(cx, cy, s=1.0, c=SOIL):
    """One muddy pawprint: big pad + four toes, pointing right."""
    ellipse(cx, cy + 8 * s, 13 * s, 10 * s, c)
    for (dx, dy) in ((-14, -8), (-5, -13), (5, -13), (14, -8)):
        ellipse(cx + dx * s, cy + dy * s, 5.5 * s, 6.5 * s, c)


def tipped_pot():
    # soft shadow under the pot
    ellipse(215, 862, 130, 16, C("8a6234"))
    # the plant, flopped out of the pot onto the floor
    for (x0, y0, x1, y1) in ((300, 800, 380, 742), (306, 818, 396, 786),
                             (296, 828, 372, 868)):
        line(x0, y0, x1, y1, 9, LEAF_D)
    for (x0, y0, x1, y1) in ((306, 802, 388, 736), (310, 822, 402, 792)):
        line(x0, y0, x1, y1, 7, LEAF)
    # pot lying on its side: base at left, open mouth at right
    polygon([(118, 748), (300, 716), (330, 806), (150, 872)], POT)
    polygon([(118, 748), (300, 716), (312, 748), (132, 782)], POT_D)
    # rim ring at the mouth
    ellipse(316, 762, 26, 58, POT_RIM)
    ellipse(316, 762, 17, 46, SOIL)
    # soil spilling out of the mouth, across the floor
    ellipse(352, 806, 46, 22, SOIL)
    ellipse(398, 828, 34, 16, SOIL_L)
    ellipse(372, 852, 26, 12, SOIL)
    for (x, y, r) in ((330, 842, 8), (410, 856, 7), (446, 838, 6),
                      (344, 872, 6), (392, 878, 5)):
        circle(x, y, r, SOIL)
    # pawprint trail: from the spilled soil straight to the cat
    for (x, y, s) in ((478, 872, 0.95), (536, 892, 0.9), (588, 876, 0.85),
                      (632, 894, 0.8)):
        pawprint(x, y, s)


def cat():
    # tail curled neatly around the base, tip up
    arc(742, 872, 150, 300, 395, 34, ORANGE)
    arc(742, 872, 150, 300, 330, 34, ORANGE_D)
    circle(817, 742, 18, ORANGE)
    # body: sitting upright, chest forward
    ellipse(690, 700, 168, 236, ORANGE)
    ellipse(690, 730, 108, 190, CREAM)
    # back stripes
    for (x0, y0, x1, y1) in ((560, 560, 610, 560), (556, 620, 606, 620),
                             (558, 680, 606, 680)):
        line(x0, y0, x1, y1, 10, ORANGE_D)
    # head
    circle(690, 368, 142, ORANGE)
    # ears
    polygon([(566, 300), (592, 196), (648, 272)], ORANGE)
    polygon([(586, 282), (598, 224), (630, 266)], PINK)
    polygon([(814, 300), (788, 196), (732, 272)], ORANGE)
    polygon([(794, 282), (782, 224), (750, 266)], PINK)
    # forehead stripes
    for (x0, y0, x1, y1) in ((652, 236, 668, 272), (690, 230, 690, 268),
                             (728, 236, 712, 272)):
        line(x0, y0, x1, y1, 9, ORANGE_D)
    # calm, half-lidded, perfectly innocent eyes -- looking slightly up
    for sx in (-1, 1):
        ex = 690 + sx * 58
        ellipse(ex, 360, 27, 30, WHITE)
        circle(ex, 352, 11, INK)
        circle(ex + 3, 348, 4, WHITE)
        # lid drawn over the top half: serene, unbothered
        ellipse(ex, 338, 29, 20, ORANGE)
        line(ex - 28, 338, ex + 28, 338, 5, ORANGE_D)
    # nose + tiny mouth
    polygon([(678, 420), (702, 420), (690, 436)], PINK_D)
    arc(690, 436, 12, 20, 160, 5, INK)
    # whiskers: three each side; the crumb rides on the right one
    for (x0, y0, x1, y1) in ((636, 428, 520, 404), (636, 440, 524, 442),
                             (636, 452, 528, 478)):
        line(x0, y0, x1, y1, 4, C("8a7a68"))
    for (x0, y0, x1, y1) in ((744, 428, 852, 402), (744, 440, 856, 440),
                             (744, 452, 850, 478)):
        line(x0, y0, x1, y1, 4, C("8a7a68"))
    # the crumb on the whisker -- the one clue too many
    circle(806, 416, 9, CRUMB)
    circle(803, 413, 3, C("a06a34"))
    # front paws, side by side; the left one still carries soil
    ellipse(636, 906, 42, 30, ORANGE)
    ellipse(744, 906, 42, 30, ORANGE)
    ellipse(636, 906, 30, 20, CREAM)
    ellipse(744, 906, 30, 20, CREAM)
    ellipse(622, 894, 14, 9, SOIL)
    circle(610, 888, 5, SOIL_L)
    # toe lines on the paws
    for x in (624, 636, 648):
        line(x, 912, x, 930, 3, ORANGE_D)
    for x in (732, 744, 756):
        line(x, 912, x, 930, 3, ORANGE_D)


def draw():
    background()
    tipped_pot()
    cat()


# ---------------------------------------------------------------- PNG out
def png_bytes(rgb, w, h):
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += rgb[y * w * 3:(y + 1) * w * 3]

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        return out + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    draw()
    # 2x2 box downsample to the final 1024x1024
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            for ch in range(3):
                s = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * SW + x * SS) * 3 + ch
                    s += buf[base] + buf[base + 3]
                out[(y * W + x) * 3 + ch] = s // 4
    data = png_bytes(out, W, H)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "wb") as f:
        f.write(data)
    os.chmod(OUT, 0o644)
    print("wrote %s (%d bytes)" % (OUT, len(data)))


if __name__ == "__main__":
    main()
