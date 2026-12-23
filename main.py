#!/usr/bin/env python3
"""Caught Red-Pawed: a guilty dog beside the ruined Christmas dinner.

Stdlib-only rasterizer: draws the whole scene at 2x and downsamples to a
1024x1024 PNG. Deterministic: every speckle comes from a seeded generator.
"""
import math
import os
import random
import struct
import zlib

S = 2            # supersample factor
W = 1024         # final width / height
INK = (58, 34, 20)


class Img:
    def __init__(self):
        self.w = W * S
        self.buf = bytearray(self.w * self.w * 3)

    def span(self, y, x0, x1, col, alpha=255):
        if y < 0 or y >= self.w:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.buf[base:base + n * 3] = bytes(col) * n
            return
        a = alpha / 255.0
        ia = 1.0 - a
        r, g, b = col
        buf = self.buf
        for i in range(base, base + n * 3, 3):
            buf[i] = int(r * a + buf[i] * ia)
            buf[i + 1] = int(g * a + buf[i + 1] * ia)
            buf[i + 2] = int(b * a + buf[i + 2] * ia)

    def poly(self, pts, col, alpha=255):
        p = [(x * S, y * S) for x, y in pts]
        ys = [q[1] for q in p]
        y0 = max(0, int(min(ys)))
        y1 = min(self.w - 1, int(max(ys)))
        m = len(p)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(m):
                ax, ay = p[i]
                bx, by = p[(i + 1) % m]
                if (ay <= yc < by) or (by <= yc < ay):
                    xs.append(ax + (yc - ay) * (bx - ax) / (by - ay))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=255, rot=0.0):
        seg = max(18, min(56, int(max(rx, ry) / 3.5)))
        cr = math.cos(rot)
        sr = math.sin(rot)
        pts = []
        for i in range(seg):
            t = 2.0 * math.pi * i / seg
            ex = rx * math.cos(t)
            ey = ry * math.sin(t)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        self.poly(pts, col, alpha)

    def circle(self, cx, cy, r, col, alpha=255):
        self.ellipse(cx, cy, r, r, col, alpha)

    def rect(self, x, y, w, h, col, alpha=255):
        self.poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], col, alpha)

    def capsule(self, p1, p2, width, col, alpha=255):
        x1, y1 = p1
        x2, y2 = p2
        dx = x2 - x1
        dy = y2 - y1
        length = max(1.0, math.hypot(dx, dy))
        nx = -dy / length * width / 2.0
        ny = dx / length * width / 2.0
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col, alpha)
        self.circle(x1, y1, width / 2.0, col, alpha)
        self.circle(x2, y2, width / 2.0, col, alpha)

    def curve(self, pts, width, col, alpha=255):
        """Cubic bezier through 4 control points, stroked as capsules."""
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = pts
        prev = (x0, y0)
        steps = 28
        for i in range(1, steps + 1):
            t = i / steps
            u = 1.0 - t
            x = u**3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x3
            y = u**3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y3
            self.capsule(prev, (x, y), width, col, alpha)
            prev = (x, y)

    def blob(self, cx, cy, r, col, seed, alpha=255, squash=0.72):
        rng = random.Random(seed)
        pts = []
        n = 14
        for i in range(n):
            t = 2.0 * math.pi * i / n
            rr = r * rng.uniform(0.74, 1.12)
            pts.append((cx + rr * math.cos(t), cy + rr * squash * math.sin(t)))
        self.poly(pts, col, alpha)

    def outlined_ellipse(self, cx, cy, rx, ry, col, line=7, rot=0.0, alpha=255):
        self.ellipse(cx, cy, rx + line, ry + line, INK, alpha, rot)
        self.ellipse(cx, cy, rx, ry, col, alpha, rot)


def gradient(img, top, bottom, y_end=1024):
    for y in range(y_end * S):
        t = y / (y_end * S)
        col = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        img.span(y, 0, img.w - 1, col)


def background(img, rng):
    gradient(img, (18, 52, 42), (46, 92, 62))
    # warm glow behind the dog
    for i in range(10):
        img.circle(480, 420, 450 - i * 40, (255, 196, 110), 12)
    # bokeh lights
    cols = [(255, 205, 92), (255, 110, 96), (120, 220, 205), (255, 240, 190)]
    for i in range(46):
        x = rng.uniform(0, 1024)
        y = rng.uniform(0, 560)
        img.circle(x, y, rng.uniform(4, 15), cols[i % 4], rng.randint(40, 110))
    # garland arcs across the top
    for sway, ybase in ((0, 26), (1, 96)):
        pts = []
        for i in range(41):
            x = i * 1024 / 40
            y = ybase + 62 * abs(math.sin(math.pi * (i / 40) * 2 + sway))
            pts.append((x, y))
        for a, b in zip(pts, pts[1:]):
            img.capsule(a, b, 17, (24, 84, 48))
            img.capsule(a, b, 8, (38, 118, 66))
        for i in range(0, 41, 2):
            x, y = pts[i]
            img.circle(x, y + 12, 9, cols[(i // 2 + sway) % 4])
            img.circle(x - 3, y + 9, 3, (255, 255, 240), 200)
    # christmas tree, left edge
    for i, (ty, tw) in enumerate(((150, 120), (300, 175), (470, 225))):
        img.poly([(78, ty), (78 - tw / 2, ty + 240), (78 + tw / 2, ty + 240)],
                 (22, 78, 46) if i % 2 else (28, 94, 54))
    img.rect(60, 690, 36, 70, (92, 58, 34))
    star = []
    for i in range(10):
        t = -math.pi / 2 + i * math.pi / 5
        rr = 34 if i % 2 == 0 else 15
        star.append((78 + rr * math.cos(t), 128 + rr * math.sin(t)))
    img.poly(star, (255, 205, 72))
    for i in range(34):
        x = rng.uniform(-10, 185)
        y = rng.uniform(190, 700)
        img.circle(x, y, rng.uniform(5, 10), cols[i % 4], 230)


def paw(img, cx, cy, tilt):
    """Raised surrender paw with cranberry-red pads: the red paw itself."""
    img.outlined_ellipse(cx, cy, 66, 82, (222, 166, 104), 7, tilt)
    for dx, dy, r in ((-40, -58, 17), (-14, -72, 19), (14, -72, 19), (40, -56, 17)):
        img.outlined_ellipse(cx + dx, cy + dy, r, r + 6, (222, 166, 104), 5)
        img.ellipse(cx + dx, cy + dy + 4, r - 7, r - 3, (176, 30, 44))
    img.ellipse(cx, cy + 22, 34, 28, (196, 36, 52))
    img.ellipse(cx - 10, cy + 12, 13, 9, (226, 84, 96))
    img.blob(cx + 30, cy + 52, 20, (176, 30, 44), seed=int(cx), squash=0.8)


def dog(img, rng):
    fur = (198, 134, 76)
    fur_dark = (152, 94, 50)
    cream = (247, 224, 190)
    # raised arms (surrender) behind the table edge
    for shoulder, wrist in (((272, 680), (182, 470)), ((668, 680), (788, 478))):
        img.capsule(shoulder, wrist, 96, INK)
        img.capsule(shoulder, wrist, 80, fur)
        img.capsule(shoulder, wrist, 34, fur_dark, 90)
    # body and chest
    img.outlined_ellipse(470, 720, 262, 300, fur, 8)
    img.ellipse(470, 726, 152, 214, cream)
    # ears, flat with guilt
    img.outlined_ellipse(248, 408, 80, 196, (110, 64, 38), 8, rot=0.30)
    img.outlined_ellipse(694, 408, 80, 196, (110, 64, 38), 8, rot=-0.30)
    img.ellipse(262, 430, 42, 140, (146, 90, 54), 255, rot=0.30)
    img.ellipse(680, 430, 42, 140, (146, 90, 54), 255, rot=-0.30)
    # mashed potato splat stuck on the right ear
    img.blob(712, 300, 34, (250, 238, 205), seed=71, squash=0.85)
    img.blob(690, 338, 18, (250, 238, 205), seed=72, squash=0.9)
    # head
    img.outlined_ellipse(470, 388, 254, 236, fur, 8)
    img.ellipse(470, 300, 168, 128, (216, 154, 92))
    img.ellipse(322, 486, 104, 92, (222, 166, 104))
    img.ellipse(618, 486, 104, 92, (222, 166, 104))
    # fur strokes on the cheeks and forehead
    for i in range(90):
        side = -1 if i % 2 else 1
        x = 470 + side * rng.uniform(150, 235)
        y = rng.uniform(300, 560)
        img.capsule((x, y), (x + side * rng.uniform(4, 14), y + rng.uniform(12, 26)),
                    4, fur_dark, 80)
    for i in range(40):
        x = rng.uniform(330, 610)
        y = rng.uniform(185, 270)
        img.capsule((x, y), (x + rng.uniform(-8, 8), y + rng.uniform(10, 20)),
                    4, fur_dark, 70)
    # muzzle
    img.outlined_ellipse(470, 512, 152, 104, cream, 6)
    img.ellipse(470, 470, 60, 40, (52, 36, 34))
    img.ellipse(448, 456, 20, 11, (150, 128, 124))
    img.circle(492, 484, 7, (30, 20, 20))
    img.circle(448, 484, 7, (30, 20, 20))
    img.capsule((470, 508), (470, 540), 7, INK)
    # tight wavy mouth, holding very still
    img.curve([(392, 556), (424, 538), (452, 566), (470, 552)], 8, INK)
    img.curve([(470, 552), (492, 538), (516, 564), (548, 554)], 8, INK)
    # gravy all over the muzzle
    img.blob(402, 540, 30, (122, 72, 34), seed=31, squash=0.8)
    img.blob(548, 528, 24, (122, 72, 34), seed=32, squash=0.8)
    img.capsule((410, 556), (406, 606), 13, (122, 72, 34))
    img.circle(406, 612, 9, (122, 72, 34))
    img.capsule((540, 544), (546, 588), 11, (122, 72, 34))
    img.circle(547, 594, 8, (122, 72, 34))
    # drumstick bone sticking out of the mouth corner
    img.capsule((566, 548), (706, 624), 30, INK)
    img.capsule((566, 548), (706, 624), 19, (250, 242, 226))
    img.outlined_ellipse(722, 618, 27, 23, (250, 242, 226), 5)
    img.outlined_ellipse(706, 648, 25, 22, (250, 242, 226), 5)
    img.blob(578, 550, 40, (156, 84, 40), seed=41, squash=0.82)
    img.blob(562, 536, 24, (186, 108, 54), seed=42, squash=0.85)
    # eyes: huge, pupils slid far away from the turkey
    for cx in (372, 568):
        img.outlined_ellipse(cx, 360, 63, 74, (255, 252, 246), 7)
        img.circle(cx - 30, 348, 27, (46, 30, 22))
        img.circle(cx - 30, 348, 13, (12, 8, 8))
        img.circle(cx - 39, 338, 9, (255, 255, 255))
        img.circle(cx - 18, 362, 5, (255, 255, 255), 220)
    # worried raised brows
    img.curve([(306, 288), (340, 252), (398, 244), (432, 272)], 15, (96, 56, 32))
    img.curve([(512, 272), (548, 244), (606, 252), (638, 288)], 15, (96, 56, 32))
    # forehead guilt wrinkles
    img.curve([(404, 238), (442, 222), (500, 222), (538, 238)], 6, fur_dark, 150)
    img.curve([(424, 262), (454, 250), (490, 250), (518, 262)], 5, fur_dark, 130)
    # crooked santa hat, flopped sideways clear of both eyes
    img.poly([(316, 226), (398, 124), (548, 104), (632, 188), (566, 238),
              (436, 214), (342, 250)], INK)
    img.poly([(330, 220), (406, 136), (542, 118), (614, 188), (556, 226),
              (438, 204), (352, 238)], (196, 40, 48))
    img.poly([(406, 136), (470, 126), (452, 206), (392, 216)], (222, 66, 72))
    img.capsule((408, 132), (292, 216), 66, INK)
    img.capsule((408, 132), (292, 216), 50, (196, 40, 48))
    for dx, dy, r in ((0, 0, 36), (-28, 14, 25), (27, 12, 26), (-4, 30, 24)):
        img.circle(272 + dx, 232 + dy, r, (252, 250, 246))
    img.ellipse(474, 216, 188, 34, INK, 255, rot=-0.05)
    img.ellipse(474, 212, 182, 28, (252, 250, 246), 255, rot=-0.05)
    for x in range(330, 640, 44):
        img.circle(x, 206 + (x - 474) * -0.05, 17, (252, 250, 246))
    # tinsel scarf dragged around the neck
    for i, col in enumerate(((240, 190, 64), (196, 40, 48), (64, 170, 120))):
        img.curve([(300, 618 + i * 22), (400, 676 + i * 20),
                   (545, 676 + i * 20), (644, 614 + i * 22)], 15, col)
    # cranberry evidence splashed across the chest
    img.blob(424, 700, 52, (176, 30, 44), seed=51, squash=0.78)
    img.blob(486, 730, 30, (196, 36, 52), seed=52, squash=0.8)
    img.capsule((412, 724), (408, 782), 15, (176, 30, 44))
    img.circle(408, 788, 10, (176, 30, 44))
    img.blob(392, 668, 18, (196, 36, 52), seed=53, squash=0.85)
    # the surrender paws themselves
    paw(img, 168, 392, -0.16)
    paw(img, 800, 400, 0.16)


def paw_print(img, cx, cy, scale, rot):
    cr = math.cos(rot)
    sr = math.sin(rot)
    def place(dx, dy):
        return (cx + (dx * cr - dy * sr) * scale,
                cy + (dx * sr + dy * cr) * scale)
    x, y = place(0, 10)
    img.ellipse(x, y, 26 * scale, 20 * scale, (176, 30, 44), 235, rot)
    for dx, dy in ((-30, -14), (-11, -24), (11, -24), (30, -14)):
        x, y = place(dx, dy)
        img.ellipse(x, y, 10 * scale, 13 * scale, (176, 30, 44), 235, rot)


def table(img, rng):
    # cloth: top surface then hanging front, red checks
    img.poly([(0, 768), (1024, 724), (1024, 1024), (0, 1024)], (250, 244, 232))
    img.poly([(0, 852), (1024, 818), (1024, 1024), (0, 1024)], (238, 228, 210))
    for x in range(-40, 1080, 92):
        img.poly([(x, 760), (x + 30, 758), (x + 74, 1024), (x + 34, 1024)],
                 (206, 64, 64), 72)
    for y in (806, 892, 978):
        img.poly([(0, y), (1024, y - 34), (1024, y - 6), (0, y + 28)],
                 (206, 64, 64), 72)
    img.capsule((0, 768), (1024, 724), 9, (196, 170, 140))
    # gravy puddle and cranberry spill
    img.blob(238, 872, 118, (132, 80, 38), seed=61, squash=0.42)
    img.blob(238, 866, 84, (152, 96, 48), seed=62, squash=0.42)
    img.blob(96, 796, 74, (176, 30, 44), seed=63, squash=0.45)
    # overturned gravy boat
    img.outlined_ellipse(196, 838, 92, 46, (236, 240, 244), 6, rot=0.5)
    img.ellipse(158, 820, 52, 30, (196, 206, 214), 255, rot=0.5)
    img.curve([(258, 800), (312, 782), (330, 826), (292, 856)], 13, (214, 222, 228))
    img.blob(150, 830, 34, (132, 80, 38), seed=64, squash=0.6)
    # tipped cranberry bowl, holly sprig, fallen candle
    img.outlined_ellipse(84, 762, 58, 34, (64, 120, 140), 6, rot=-0.4)
    for dx, dy in ((-16, -8), (8, -14), (24, 4), (-2, 10)):
        img.circle(120 + dx, 786 + dy, 13, (196, 36, 52))
        img.circle(116 + dx, 782 + dy, 4, (255, 170, 170))
    for dx, dy, rot in ((0, 0, 0.5), (34, 10, -0.4), (16, -18, 0.1)):
        img.ellipse(392 + dx, 806 + dy, 30, 13, (36, 110, 62), 255, rot)
    for dx, dy in ((10, 0), (24, 8), (16, -10)):
        img.circle(400 + dx, 802 + dy, 10, (206, 44, 56))
    img.capsule((286, 884), (416, 862), 32, INK)
    img.capsule((286, 884), (416, 862), 22, (250, 246, 238))
    img.blob(430, 860, 24, (250, 246, 238), seed=65, squash=0.7)
    img.ellipse(442, 842, 12, 23, (255, 170, 60), 255, rot=0.7)
    img.ellipse(442, 846, 6, 12, (255, 226, 140), 255, rot=0.7)
    # broken plate shards
    for pts in (((300, 940), (392, 918), (372, 972), (312, 978)),
                ((398, 952), (462, 934), (452, 984), (404, 988)),
                ((338, 990), (420, 986), (398, 1018), (348, 1018))):
        img.poly(pts, INK)
        img.poly([(x + 4, y + 3) for x, y in pts], (240, 244, 248))
    # the platter with the picked-clean turkey skeleton
    img.outlined_ellipse(796, 862, 218, 78, (206, 214, 222), 7)
    img.ellipse(796, 856, 188, 62, (232, 238, 244))
    img.outlined_ellipse(796, 850, 132, 56, (168, 104, 58), 6, rot=-0.04)
    img.blob(760, 840, 82, (196, 132, 76), seed=67, squash=0.5)
    img.blob(856, 862, 58, (146, 88, 46), seed=671, squash=0.5)
    # ribcage arcs
    for i in range(6):
        x = 706 + i * 34
        img.curve([(x, 806), (x - 8, 838), (x - 4, 872), (x + 14, 892)],
                  11, (250, 242, 226))
    img.capsule((688, 824), (906, 812), 15, (250, 242, 226))
    # neck bone and the one leg bone nobody took
    img.capsule((892, 820), (956, 772), 17, (250, 242, 226))
    img.circle(964, 764, 17, (250, 242, 226))
    img.circle(946, 748, 15, (250, 242, 226))
    img.capsule((700, 886), (626, 928), 16, (250, 242, 226))
    img.circle(618, 934, 16, (250, 242, 226))
    img.circle(636, 946, 14, (250, 242, 226))
    # garnish scattered around, not over, the skeleton
    for i in range(12):
        x = rng.uniform(590, 1000)
        y = rng.choice((rng.uniform(782, 806), rng.uniform(918, 962)))
        img.ellipse(x, y, rng.uniform(14, 26), 7, (52, 130, 72), 220,
                    rng.uniform(-0.4, 0.4))
    # wine spill trailing off the right edge
    img.blob(972, 972, 64, (150, 28, 48), seed=68, squash=0.4)
    img.blob(918, 946, 34, (150, 28, 48), seed=681, squash=0.45)
    # red paw prints marching from the platter back to the culprit
    paw_print(img, 640, 952, 1.0, -0.5)
    paw_print(img, 540, 900, 0.92, -0.35)
    paw_print(img, 452, 852, 0.85, -0.2)
    # peas everywhere, including a suspicious few in a line
    for i in range(42):
        x = rng.uniform(20, 1004)
        y = rng.uniform(762, 1006)
        img.circle(x, y, rng.uniform(7, 11), (74, 160, 76))
        img.circle(x - 3, y - 3, 3, (170, 226, 150))
    # mashed potato splats
    img.blob(520, 972, 52, (250, 238, 205), seed=69, squash=0.5)
    img.blob(150, 972, 44, (250, 238, 205), seed=70, squash=0.5)
    # bent fork
    img.capsule((252, 986), (356, 952), 10, (188, 198, 206))
    for i in range(4):
        img.capsule((356, 952 - i * 2), (398, 934 - i * 9), 6, (188, 198, 206))


def render():
    rng = random.Random(20261223)
    img = Img()
    background(img, rng)
    dog(img, rng)
    table(img, rng)
    # soft vignette
    for i in range(26):
        a = 3
        img.rect(0, i * 2, 1024, 2, (10, 20, 16), a)
        img.rect(0, 1024 - i * 2 - 2, 1024, 2, (10, 20, 16), a)
        img.rect(i * 2, 0, 2, 1024, (10, 20, 16), a)
        img.rect(1024 - i * 2 - 2, 0, 2, 1024, (10, 20, 16), a)
    return img


def downsample(img):
    src = img.buf
    sw = img.w
    out = bytearray(W * W * 3)
    for y in range(W):
        r0 = (2 * y) * sw * 3
        r1 = (2 * y + 1) * sw * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), downsample(render()))


if __name__ == "__main__":
    main()
