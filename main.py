#!/usr/bin/env python3
"""One Image: A Friendly Robot Trying to Bake Bread.

A tiny, earnest kitchen robot dusted in flour proudly holds a hilariously
lopsided sourdough loaf: one small knob on the left, one ballooning tower
on the right that leans over its head. Rendered deterministically with a
small supersampling polygon rasteriser (Python standard library only) and
written as a 1024x1024 PNG to /output/entry.png.
"""
import math
import os
import random
import struct
import zlib

SS = 2                      # supersample factor (render 2048, average down)
W = 1024 * SS
H = 1024 * SS
buf = bytearray(W * H * 3)


def C(hexstr):
    return (int(hexstr[1:3], 16), int(hexstr[3:5], 16), int(hexstr[5:7], 16))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---- palette -------------------------------------------------------------
OUT = C("#5a3421")        # warm brown outline
CREAM = C("#fff6e8")
CREAM_SH = C("#f3dfc2")
TEAL = C("#2e8b8b")
TEAL_D = C("#1f6b6e")
TEAL_L = C("#6fc4b8")
CORAL = C("#e8763a")
CORAL_D = C("#c65a28")
PINK = C("#f7a8a0")
BROWN_EYE = C("#4a2410")
CRUST = C("#d98a3d")
CRUST_D = C("#b45f24")
CRUST_L = C("#f0b266")
SCORE = C("#ffe3b3")
FLOUR = C("#fffdf6")
WOOD = C("#b4713f")
WOOD_D = C("#96582c")
GOLD = C("#f6c453")


# ---- rasteriser ----------------------------------------------------------
def poly(pts, color):
    """Scanline-fill a polygon given in 1024-space coordinates."""
    p = [(x * SS, y * SS) for x, y in pts]
    ys = [q[1] for q in p]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(H - 1, int(math.ceil(max(ys))))
    row = bytes(color)
    n = len(p)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1e = p[i]
            x2, y2e = p[(i + 1) % n]
            if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                xs.append(x1 + (yc - y1e) * (x2 - x1) / (y2e - y1e))
        if len(xs) < 2:
            continue
        xs.sort()
        base = y * W * 3
        for i in range(0, len(xs) - 1, 2):
            xa = max(0, int(math.ceil(xs[i] - 0.5)))
            xb = min(W - 1, int(math.floor(xs[i + 1] - 0.5)))
            if xb >= xa:
                s = base + xa * 3
                buf[s:base + (xb + 1) * 3] = row * (xb - xa + 1)


def ellipse(cx, cy, rx, ry, color, rot=0.0, seg=72):
    cr, sr = math.cos(rot), math.sin(rot)
    pts = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    poly(pts, color)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color, seg=56)


def capsule(p1, p2, w, color):
    """Thick line with round caps."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * w / 2, dx / ln * w / 2
    poly([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
          (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)], color)
    circle(p1[0], p1[1], w / 2, color)
    circle(p2[0], p2[1], w / 2, color)


def stroke(pts, w, color):
    for a, b in zip(pts, pts[1:]):
        capsule(a, b, w, color)


def bez(p0, p1, p2, p3, n=28):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def rrect(x, y, w, h, r, color):
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                       (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for i in range(13):
            a = math.radians(a0 + 90 * i / 12)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    poly(pts, color)


def blob(pts, color):
    """Closed smooth blob through control points (Catmull-Rom)."""
    out = []
    n = len(pts)
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        for j in range(10):
            t = j / 10
            t2, t3 = t * t, t * t * t
            out.append(tuple(
                0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t +
                       (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 +
                       (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                for k in (0, 1)))
    poly(out, color)
    return out


def star(cx, cy, r, color):
    pts = []
    for i in range(8):
        a = math.pi / 2 + i * math.pi / 4
        rr = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rr * math.cos(a), cy - rr * math.sin(a)))
    poly(pts, color)


def heart(cx, cy, s, color):
    pts = []
    for i in range(48):
        a = 2 * math.pi * i / 48
        x = 16 * math.sin(a) ** 3
        y = (13 * math.cos(a) - 5 * math.cos(2 * a) -
             2 * math.cos(3 * a) - math.cos(4 * a))
        pts.append((cx + x * s / 16, cy - y * s / 16))
    poly(pts, color)


# ---- scene ---------------------------------------------------------------
def background():
    top, bot = C("#f6cf96"), C("#eda15f")
    for y in range(1024):
        poly([(0, y), (1024, y), (1024, y + 1), (0, y + 1)],
             mix(top, bot, y / 1023))
    # arched kitchen window behind the robot
    arch = [(140, 860), (140, 330)]
    for i in range(33):
        a = math.pi - math.pi * i / 32
        arch.append((512 + 372 * math.cos(a), 330 - 262 * math.sin(a)))
    arch.append((884, 860))
    poly(arch, C("#fbe3b4"))
    # soft sun glow in the arch's top-left, clear of hat and steam
    circle(206, 178, 46, C("#ffd98a"))
    # hanging utensils, left
    capsule((96, 250), (96, 330), 9, OUT)
    ellipse(96, 362, 26, 34, TEAL)
    ellipse(96, 362, 16, 24, TEAL_L)
    capsule((96, 440), (96, 520), 9, OUT)
    for dx in (-18, -6, 6, 18):
        capsule((96 + dx, 520), (96 + dx, 566), 7, TEAL)
    capsule((78, 520), (114, 520), 12, TEAL)
    # wheat stalk in a little jug on the right, echoing the sourdough
    capsule((944, 470), (928, 392), 7, C("#c9973f"))
    capsule((944, 470), (962, 396), 7, C("#c9973f"))
    for (x, y, r) in ((922, 382, -0.5), (936, 366, -0.2), (958, 372, 0.35),
                      (970, 390, 0.6), (946, 352, 0.05)):
        ellipse(x, y, 11, 24, GOLD, rot=r)
        ellipse(x, y, 5, 15, C("#ffe9a8"), rot=r)
    rrect(892, 536, 104, 14, 7, WOOD_D)             # little wall shelf
    blob([(908, 470), (982, 470), (972, 536), (918, 536)], OUT)
    blob([(914, 476), (976, 476), (968, 530), (922, 530)], TEAL)
    ellipse(945, 503, 20, 13, TEAL_L)
    # wooden counter / floor
    poly([(0, 838), (1024, 838), (1024, 1024), (0, 1024)], WOOD)
    poly([(0, 838), (1024, 838), (1024, 856), (0, 856)], WOOD_D)
    for x in (128, 340, 560, 780):
        capsule((x, 862), (x - 46, 1024), 6, WOOD_D)
    capsule((0, 936), (1024, 936), 5, WOOD_D)
    # soft contact shadow (stepped ellipses)
    for i, (rx, ry) in enumerate(((350, 46), (308, 38), (258, 30))):
        ellipse(500, 930, rx, ry, mix(WOOD, C("#6e3d1c"), 0.16 + 0.11 * i))


def loaf():
    """The hilariously lopsided sourdough: small knob left, tower right."""
    # one tiny knob on the left, one ballooning tower leaning right
    pts = [(316, 736), (300, 676), (348, 622), (436, 606), (512, 622),
           (562, 566), (578, 462), (634, 368), (728, 322), (812, 372),
           (850, 478), (838, 616), (786, 706), (668, 752), (540, 772),
           (420, 760), (372, 744)]
    cx, cy = 576, 540
    blob([(cx + (x - cx) * 1.032, cy + (y - cy) * 1.032 + 4) for x, y in pts], OUT)
    blob(pts, CRUST)
    # baked shading: darker base band + lighter domes
    blob([(336, 718), (470, 694), (680, 698), (800, 676), (786, 706),
          (668, 752), (540, 772), (420, 760), (372, 744)], CRUST_D)
    ellipse(714, 448, 104, 92, CRUST_L, rot=-0.45)
    ellipse(414, 646, 56, 30, CRUST_L, rot=-0.2)
    ellipse(792, 560, 40, 96, mix(CRUST, CRUST_D, 0.45), rot=0.12)
    # the sourdough "ear": a crisp scored ridge along the tower top
    stroke(bez((656, 366), (716, 326), (772, 330), (812, 380)), 20, CRUST_D)
    stroke(bez((662, 358), (718, 320), (768, 324), (804, 370)), 12, SCORE)
    # flour dusting on top
    ellipse(724, 356, 66, 22, mix(CRUST_L, FLOUR, 0.65), rot=-0.3)
    ellipse(424, 618, 40, 14, mix(CRUST_L, FLOUR, 0.6), rot=-0.15)
    # score slashes (4): pale curved cuts with a darker lip
    slashes = [((636, 452), (696, 418), (764, 430)),
               ((632, 542), (700, 510), (776, 524)),
               ((652, 632), (714, 606), (786, 616)),
               ((380, 660), (424, 642), (470, 650))]
    for a, m, b in slashes:
        stroke(bez(a, m, m, b), 17, CRUST_D)
        stroke(bez((a[0], a[1] - 5), (m[0], m[1] - 5), (m[0], m[1] - 5),
                   (b[0], b[1] - 5)), 13, SCORE)
    # sesame-like speckles + toasted spots (deterministic)
    rng = random.Random(11)
    for _ in range(46):
        x = rng.uniform(340, 820)
        y = rng.uniform(380, 720)
        if (x - 576) ** 2 / 270 ** 2 + (y - 545) ** 2 / 205 ** 2 < 0.9:
            ellipse(x, y, rng.uniform(3, 6), rng.uniform(2, 4),
                    mix(CRUST, CRUST_D, rng.uniform(0.3, 0.8)),
                    rot=rng.uniform(0, 3))


def robot():
    # legs + feet (right foot lifted on tiptoe: wobbling under the loaf)
    capsule((352, 828), (338, 900), 44, TEAL_D)
    capsule((452, 828), (512, 884), 44, TEAL_D)
    ellipse(330, 922, 62, 30, OUT)
    ellipse(330, 916, 56, 26, CORAL)
    ellipse(330, 906, 56, 16, CORAL_D)
    ellipse(540, 900, 58, 28, OUT, rot=-0.55)
    ellipse(540, 894, 52, 24, CORAL, rot=-0.55)
    ellipse(528, 884, 50, 14, CORAL_D, rot=-0.55)
    # wobble motion arcs by the lifted foot
    for r in (52, 78):
        pts = [(560 + r * math.cos(a), 872 + r * 0.62 * math.sin(a))
               for a in [math.radians(d) for d in range(-38, 46, 6)]]
        stroke(pts, 8, mix(C("#f0ac72"), OUT, 0.45))
    # body
    ellipse(402, 706, 168, 158, OUT)
    ellipse(402, 700, 160, 150, TEAL)
    ellipse(402, 716, 128, 122, TEAL_L)
    # apron
    blob([(318, 626), (486, 626), (508, 800), (402, 838), (296, 800)], OUT)
    blob([(326, 634), (478, 634), (498, 796), (402, 828), (306, 796)], CREAM)
    capsule((326, 640), (306, 560), 17, CREAM)      # apron straps
    capsule((478, 640), (498, 560), 17, CREAM)
    rrect(356, 768, 92, 54, 14, CORAL)              # pocket, below the loaf
    rrect(356, 768, 92, 15, 8, CORAL_D)
    heart(402, 802, 15, CREAM)
    # flour smears on apron
    ellipse(352, 692, 30, 16, FLOUR, rot=0.4)
    ellipse(462, 716, 22, 12, FLOUR, rot=-0.3)
    # arms reaching to hold the loaf (drawn before loaf hands)
    capsule((272, 648), (300, 726), 52, OUT)
    capsule((272, 648), (300, 726), 42, TEAL)
    capsule((524, 636), (668, 700), 52, OUT)
    capsule((524, 636), (668, 700), 42, TEAL)
    circle(272, 648, 30, TEAL_D)                    # shoulder joints
    circle(524, 636, 30, TEAL_D)


def head():
    # ear caps
    ellipse(196, 408, 40, 62, OUT)
    ellipse(196, 408, 32, 54, TEAL)
    ellipse(196, 408, 15, 30, GOLD)
    ellipse(612, 408, 40, 62, OUT)
    ellipse(612, 408, 32, 54, TEAL)
    ellipse(612, 408, 15, 30, GOLD)
    # head shell, leaning back a touch under the loaf's weight
    ellipse(404, 404, 214, 198, OUT)
    ellipse(404, 398, 206, 190, CREAM)
    ellipse(404, 372, 206, 168, C("#fffaf0"))
    # small teal cheek bolts where the ear caps meet the shell
    circle(226, 500, 13, TEAL)
    circle(226, 500, 6, GOLD)
    circle(582, 500, 13, TEAL)
    circle(582, 500, 6, GOLD)
    # coral neckerchief tails tucked at the side of the chin
    circle(516, 556, 15, CORAL_D)
    blob([(516, 564), (548, 608), (520, 620), (500, 582)], CORAL)
    blob([(508, 568), (526, 612), (502, 618), (492, 584)], CORAL_D)
    # chef hat, tilted, flour-dusted
    for (x, y, r) in ((300, 196, 66), (392, 158, 80), (486, 192, 64),
                      (392, 214, 74)):
        circle(x, y + 7, r + 7, OUT)
    for (x, y, r) in ((300, 196, 66), (392, 158, 80), (486, 192, 64),
                      (392, 214, 74)):
        circle(x, y, r, FLOUR)
    ellipse(360, 168, 52, 30, C("#ffffff"), rot=-0.4)
    rrect(282, 238, 244, 56, 24, OUT)
    rrect(290, 242, 228, 46, 20, CREAM)
    for x in (330, 380, 430, 478):
        capsule((x, 250), (x, 282), 7, CREAM_SH)
    ellipse(468, 252, 30, 12, FLOUR, rot=-0.2)      # flour on the band
    # raised earnest brows
    stroke(bez((282, 330), (316, 306), (352, 306), (380, 326)), 11, OUT)
    stroke(bez((452, 326), (482, 304), (518, 304), (546, 328)), 11, OUT)
    # huge glossy eyes, glancing up at the tall side of the loaf
    for ex in (332, 500):
        ellipse(ex, 404, 47, 56, OUT)
        ellipse(ex + 7, 396, 41, 50, BROWN_EYE)     # glancing up at the tower
        ellipse(ex + 15, 380, 24, 30, C("#7a4520"))
        circle(ex + 21, 368, 13, C("#ffffff"))
        circle(ex - 5, 416, 7, C("#ffd9a8"))
    # two little lashes on the outer corners
    capsule((292, 372), (272, 356), 9, OUT)
    capsule((548, 372), (568, 356), 9, OUT)
    # blush
    ellipse(272, 478, 38, 20, PINK, rot=0.15)
    ellipse(548, 478, 38, 20, PINK, rot=-0.15)
    # flour handprint on the left cheek (warm shadow so it reads on cream)
    hand = mix(FLOUR, C("#e8c9a0"), 0.45)
    ellipse(258, 442, 23, 26, hand, rot=0.3)
    ellipse(256, 440, 19, 22, FLOUR, rot=0.3)
    for dx, dy in ((-20, -30), (-7, -38), (7, -38), (19, -29)):
        ellipse(258 + dx, 442 + dy, 8, 14, hand, rot=dx / 60)
        ellipse(256 + dx, 440 + dy, 6, 12, FLOUR, rot=dx / 60)
    # flour smudge across the forehead
    ellipse(452, 316, 44, 15, mix(CREAM, FLOUR, 0.8), rot=-0.18)
    # proud open smile
    blob([(366, 478), (462, 478), (452, 536), (414, 552), (378, 534)], OUT)
    blob([(374, 484), (454, 484), (446, 530), (414, 544), (384, 528)],
         C("#8a3b2a"))
    ellipse(414, 532, 26, 13, C("#e88a7a"))          # tongue
    rrect(384, 482, 60, 15, 7, C("#ffffff"))        # top teeth
    # tiny nose dot
    ellipse(416, 452, 9, 6, CORAL)


def hands_and_extras():
    # open flour sack on the floor, left foreground
    blob([(66, 946), (58, 868), (92, 838), (158, 838), (188, 868),
          (182, 946)], OUT)
    blob([(74, 940), (68, 872), (96, 848), (154, 848), (178, 872),
          (174, 940)], C("#e8d3ae"))
    ellipse(124, 850, 44, 17, FLOUR)                # flour mound
    ellipse(112, 842, 26, 12, C("#ffffff"))
    capsule((74, 884), (176, 884), 7, CORAL)        # sack stripe
    heart(124, 916, 16, CORAL)
    # forearms + hands cupping the loaf from underneath its base edge
    capsule((300, 726), (356, 762), 46, OUT)
    capsule((300, 726), (356, 762), 36, TEAL)
    capsule((668, 700), (742, 748), 46, OUT)
    capsule((668, 700), (742, 748), 36, TEAL)
    for hx, hy in ((372, 758), (756, 742)):
        ellipse(hx, hy, 48, 34, OUT)
        ellipse(hx, hy - 4, 42, 28, CREAM)
        for dx in (-24, -8, 8, 24):      # fingertips curling over the crust
            ellipse(hx + dx, hy - 30, 11, 17, OUT)
            ellipse(hx + dx, hy - 32, 8, 14, CREAM)
        ellipse(hx - 14, hy - 14, 17, 9, FLOUR, rot=0.3)   # floury palm
    # steam: three curls off the tower, the middle one a heart
    steam = mix(C("#fcebc9"), C("#ffffff"), 0.8)
    stroke(bez((664, 296), (640, 254), (688, 228), (664, 180)), 15, steam)
    stroke(bez((812, 330), (790, 290), (838, 262), (816, 214)), 15, steam)
    heart(744, 228, 30, C("#f2a49a"))
    # one strain sweat-drop flying off the head
    blob([(622, 252), (602, 292), (622, 312), (642, 292)], C("#7ec8e3"))
    ellipse(614, 292, 6, 9, C("#dff4fc"), rot=0.3)
    # flour dust puddles at the feet + drifting specks
    for (x, y, r) in ((252, 936, 40), (618, 942, 36), (690, 930, 24),
                      (452, 956, 28)):
        ellipse(x, y, r, r * 0.32, mix(WOOD, FLOUR, 0.75))
        ellipse(x - r * 0.3, y - 4, r * 0.45, r * 0.2, FLOUR)
    rng = random.Random(7)
    for _ in range(70):
        x, y = rng.uniform(120, 920), rng.uniform(140, 900)
        if (x - 404) ** 2 / 230 ** 2 + (y - 400) ** 2 / 220 ** 2 > 1:
            circle(x, y, rng.uniform(2.5, 5.5), FLOUR)
    # proud sparkles around the loaf
    for (x, y, r) in ((224, 540, 26), (898, 470, 30), (910, 660, 22),
                      (188, 730, 20), (548, 268, 20)):
        star(x, y, r, GOLD)
        star(x, y, r * 0.45, C("#ffe9a8"))


def render():
    background()
    robot()          # body + arms behind the loaf
    loaf()
    head()           # head overlaps the loaf's small side
    hands_and_extras()
    # downsample 2x2
    out = bytearray(1024 * 1024 * 3)
    stride = W * 3
    for y in range(1024):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * 1024 * 3
        for x in range(1024):
            i = r0 + 6 * x
            j = r1 + 6 * x
            k = o + 3 * x
            out[k] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3] + 2) >> 2
            out[k + 1] = (buf[i + 1] + buf[i + 4] + buf[j + 1] + buf[j + 4] + 2) >> 2
            out[k + 2] = (buf[i + 2] + buf[i + 5] + buf[j + 2] + buf[j + 5] + 2) >> 2
    return bytes(out)


def write_png(path, rgb):
    raw = b"".join(b"\x00" + rgb[y * 3072:(y + 1) * 3072] for y in range(1024))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


if __name__ == "__main__":
    n = write_png("/output/entry.png", render())
    print(f"wrote /output/entry.png ({n} bytes)")
