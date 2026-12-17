#!/usr/bin/env python3
"""World's Worst Alarm Clock: Wake the Cat.

A single caption-free cartoon drawn entirely with the Python standard
library: a frantic red alarm clock screams through a megaphone, rings its
bells and stands in its own spilled bucket of water, while a huge orange
cat in earmuffs sleeps blissfully on a pillow, dreaming of fish.

The scene is rendered at twice the final size and box-downscaled for
smooth edges, then written as a PNG with a hand-rolled encoder
(zlib + struct only, no third-party imaging libraries).
"""

import math
import os
import struct
import zlib

# ---------------------------------------------------------------- canvas

SS = 2                 # supersampling factor
W = H = 1024           # final image size
INK = (43, 32, 54)     # warm near-black used for every outline


class Canvas:
    """A tiny RGB raster canvas with scanline shape fills."""

    def __init__(self, width, height):
        self.w = width
        self.h = height
        self.px = bytearray(width * height * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        row = y * self.w * 3
        r, g, b = color
        seg = bytes((r, g, b)) * (x1 - x0 + 1)
        self.px[row + x0 * 3: row + (x1 + 1) * 3] = seg

    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0), int(y1) + 1):
            self._span(y, x0, x1, color)

    def gradient(self, y0, y1, top, bottom):
        for y in range(int(y0), int(y1) + 1):
            t = (y - y0) / max(1.0, (y1 - y0))
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t)
                          for i in range(3))
            self._span(y, 0, self.w - 1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self._span(y, cx - dx, cx + dx, color)

    def ellipse_ring(self, cx, cy, rx, ry, thick, color):
        irx, iry = rx - thick, ry - thick
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            ti = (y - cy) / iry if iry > 0 else 2.0
            if abs(ti) < 1.0:
                di = irx * math.sqrt(1.0 - ti * ti)
                self._span(y, cx - dx, cx - di, color)
                self._span(y, cx + di, cx + dx, color)
            else:
                self._span(y, cx - dx, cx + dx, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, points, color):
        ys = [p[1] for p in points]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(points)
            for i in range(n):
                x0, y0 = points[i]
                x1, y1 = points[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, nodes[i], nodes[i + 1], color)

    def line(self, x0, y0, x1, y1, thick, color):
        """A thick line with round caps."""
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * thick / 2.0, dx / length * thick / 2.0
        self.polygon([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                      (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color)
        self.circle(x0, y0, thick / 2.0, color)
        self.circle(x1, y1, thick / 2.0, color)

    def polyline(self, points, thick, color):
        for i in range(len(points) - 1):
            self.line(points[i][0], points[i][1],
                      points[i + 1][0], points[i + 1][1], thick, color)

    def arc(self, cx, cy, rx, ry, a0, a1, thick, color):
        """Elliptical arc, angles in degrees, 0 = east, growing clockwise."""
        steps = max(8, int(abs(a1 - a0) / 3))
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, thick, color)

    def rounded_rect(self, x0, y0, x1, y1, r, color):
        self.rect(x0 + r, y0, x1 - r, y1, color)
        self.rect(x0, y0 + r, x1, y1 - r, color)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, color)


# Design-space helpers: every coordinate below is in the 1024x1024
# picture; the canvas itself is SS times larger.
C = Canvas(W * SS, H * SS)


def s(v):
    return v * SS


def ellipse(cx, cy, rx, ry, color, outline=0):
    if outline:
        C.ellipse(s(cx), s(cy), s(rx + outline), s(ry + outline), INK)
    C.ellipse(s(cx), s(cy), s(rx), s(ry), color)


def circle(cx, cy, r, color, outline=0):
    ellipse(cx, cy, r, r, color, outline)


def polygon(points, color, outline=0):
    pts = [(s(x), s(y)) for x, y in points]
    C.polygon(pts, color)
    if outline:
        for i in range(len(pts)):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % len(pts)]
            C.line(x0, y0, x1, y1, s(outline), INK)


def line(x0, y0, x1, y1, thick, color):
    C.line(s(x0), s(y0), s(x1), s(y1), s(thick), color)


def arc(cx, cy, rx, ry, a0, a1, thick, color):
    C.arc(s(cx), s(cy), s(rx), s(ry), a0, a1, s(thick), color)


def rounded_rect(x0, y0, x1, y1, r, color, outline=0):
    if outline:
        C.rounded_rect(s(x0 - outline), s(y0 - outline),
                       s(x1 + outline), s(y1 + outline), s(r + outline), INK)
    C.rounded_rect(s(x0), s(y0), s(x1), s(y1), s(r), color)


def rect(x0, y0, x1, y1, color):
    C.rect(s(x0), s(y0), s(x1), s(y1), color)


# ---------------------------------------------------------------- palette

WALL_TOP = (38, 52, 96)
WALL_BOT = (74, 84, 138)
FLOOR = (146, 96, 62)
FLOOR_DARK = (122, 78, 50)
RUG = (94, 64, 128)
RUG_RING = (122, 88, 160)
RED = (226, 62, 58)
RED_DARK = (178, 40, 44)
CREAM = (255, 243, 214)
GOLD = (250, 190, 64)
GOLD_DARK = (222, 152, 36)
ORANGE = (246, 144, 48)
ORANGE_DARK = (214, 104, 28)
ORANGE_PALE = (255, 205, 140)
PINK = (248, 150, 160)
MINT = (140, 220, 196)
TEAL = (44, 168, 172)
PURPLE = (124, 92, 196)
BLUE = (96, 180, 240)
WHITE = (255, 252, 244)
GREY = (150, 156, 172)


# ---------------------------------------------------------------- scene

def draw_room():
    C.gradient(0, s(760), WALL_TOP, WALL_BOT)
    rect(0, 760, W, H, FLOOR)
    for i, y in enumerate(range(800, 1024, 56)):
        rect(0, y, W, y + 5, FLOOR_DARK)
    # skirting board
    rect(0, 748, W, 764, (52, 60, 104))
    # rug under the whole drama
    ellipse(540, 905, 470, 92, RUG, outline=6)
    C.ellipse_ring(s(540), s(905), s(400), s(70), s(10), RUG_RING)
    C.ellipse_ring(s(540), s(905), s(310), s(50), s(8), RUG_RING)
    # window with the rising sun: it is definitely morning
    rounded_rect(58, 64, 300, 330, 18, (30, 38, 74), outline=8)
    rounded_rect(76, 82, 282, 312, 12, (255, 196, 110))
    circle(238, 250, 46, (255, 226, 140))
    circle(238, 250, 34, (255, 240, 180))
    polygon([(76, 312), (150, 232), (214, 312)], (240, 140, 90))
    polygon([(170, 312), (244, 244), (282, 312)], (226, 118, 80))
    rect(172, 82, 186, 312, (30, 38, 74))
    rect(76, 190, 282, 204, (30, 38, 74))
    # a few sleepy stars the sun has not chased off yet
    for x, y, r in ((392, 96, 7), (470, 150, 5), (356, 196, 5),
                    (920, 84, 6), (862, 150, 5)):
        polygon([(x, y - r * 2), (x + r * 0.45, y - r * 0.45),
                 (x + r * 2, y), (x + r * 0.45, y + r * 0.45),
                 (x, y + r * 2), (x - r * 0.45, y + r * 0.45),
                 (x - r * 2, y), (x - r * 0.45, y - r * 0.45)],
                (255, 232, 160))


def draw_dream_bubble():
    """The cat dreams of fish and the moon, far from any alarm."""
    # trail of small bubbles from the cat's head
    circle(668, 372, 14, WHITE, outline=5)
    circle(700, 322, 22, WHITE, outline=5)
    # main bubble
    ellipse(806, 218, 168, 118, WHITE, outline=7)
    circle(688, 262, 52, WHITE)
    circle(924, 262, 52, WHITE)
    circle(806, 128, 58, WHITE)
    ellipse(806, 218, 160, 110, WHITE)
    # crescent moon inside the dream
    circle(716, 176, 40, GOLD)
    circle(738, 162, 36, WHITE)
    # a happy fish
    ellipse(852, 238, 74, 40, TEAL, outline=6)
    polygon([(916, 238), (966, 200), (966, 276)], TEAL, outline=6)
    ellipse(852, 238, 74, 40, TEAL)
    arc(822, 238, 26, 34, -70, 70, 7, INK)
    circle(800, 226, 8, INK)
    circle(803, 223, 3, WHITE)
    arc(786, 246, 14, 10, 20, 130, 6, INK)
    for x, y in ((770, 300), (806, 312), (900, 300)):
        circle(x, y, 9, BLUE, outline=4)


def draw_cat():
    """A huge orange cat, curled on a pillow, utterly unbothered."""
    # pillow, squashed flat by the cat's magnificence
    rounded_rect(512, 742, 986, 852, 52, MINT, outline=7)
    rounded_rect(540, 762, 958, 800, 30, (172, 236, 214))
    for x in (560, 938):
        circle(x, 796, 12, TEAL, outline=4)
    # body: one great loaf
    ellipse(772, 656, 238, 152, ORANGE, outline=8)
    ellipse(772, 700, 196, 104, ORANGE)
    # back stripes
    for x, y, tilt in ((700, 540, -18), (776, 522, 0), (852, 540, 18),
                       (916, 586, 34)):
        line(x - tilt, y, x + tilt, y + 58, 17, ORANGE_DARK)
    # a purple blanket draped over the rear half, tucked in
    ellipse(902, 668, 112, 136, PURPLE, outline=7)
    ellipse(776, 656, 196, 146, ORANGE)
    arc(830, 656, 108, 142, -64, 64, 9, (96, 68, 164))
    for x, y in ((928, 600), (952, 672), (922, 736)):
        circle(x, y, 13, (168, 140, 226))
    # tail curled around the front, striped, tip flicking in a dream
    arc(772, 712, 246, 102, 20, 160, 62, INK)
    arc(772, 712, 246, 102, 20, 160, 48, ORANGE)
    for a in (30, 60, 90, 120, 150):
        rad = math.radians(a)
        x = 772 + 246 * math.cos(rad)
        y = 712 + 102 * math.sin(rad)
        line(x, y - 17, x, y + 17, 14, ORANGE_DARK)
    ellipse(534, 752, 40, 30, ORANGE_PALE, outline=6)
    # front paw draped over the pillow edge, toe beans up
    ellipse(612, 786, 58, 34, ORANGE, outline=7)
    for dx in (-30, -6, 18):
        circle(612 + dx, 772, 10, PINK)
    ellipse(612, 798, 20, 13, PINK)
    # head resting on the body's left side, facing the noise, ignoring it
    # ears first (behind the earmuff band)
    polygon([(580, 540), (556, 438), (644, 492)], ORANGE, outline=7)
    polygon([(696, 492), (764, 424), (770, 534)], ORANGE, outline=7)
    polygon([(586, 516), (574, 462), (622, 494)], PINK)
    polygon([(714, 494), (752, 452), (754, 516)], PINK)
    circle(664, 592, 118, ORANGE, outline=8)
    # forehead stripes
    for dx in (-38, 0, 38):
        line(664 + dx, 486, 664 + dx, 528, 14, ORANGE_DARK)
    # cheeks and muzzle
    ellipse(664, 648, 76, 52, ORANGE_PALE)
    # closed, blissful eyes: two deep happy arcs
    arc(606, 586, 30, 20, 15, 165, 11, INK)
    arc(722, 586, 30, 20, 15, 165, 11, INK)
    # nose and a small contented smile, tongue just peeking out
    polygon([(646, 626), (682, 626), (664, 646)], PINK, outline=5)
    arc(644, 644, 22, 16, 0, 120, 8, INK)
    arc(684, 644, 22, 16, 60, 180, 8, INK)
    ellipse(664, 678, 17, 12, PINK, outline=4)
    # whiskers, drooping with sleep
    for dy, droop in ((-8, 16), (10, 30)):
        line(580, 636 + dy, 492, 636 + dy + droop, 6, INK)
        line(748, 636 + dy, 836, 636 + dy + droop, 6, INK)
    # earmuffs: the real reason nothing works
    arc(664, 566, 126, 126, 168, 372, 20, TEAL)
    circle(542, 592, 44, TEAL, outline=7)
    circle(542, 592, 26, (110, 214, 216))
    circle(786, 592, 44, TEAL, outline=7)
    circle(786, 592, 26, (110, 214, 216))
    # rosy cheek
    ellipse(588, 648, 22, 14, (250, 170, 150))
    ellipse(740, 648, 22, 14, (250, 170, 150))


def draw_clock():
    """The alarm clock: every trick at once, all of them failing."""
    cx, cy = 292, 566
    # vibration arcs around the whole body: it is rattling itself apart
    for r, a0, a1 in ((196, 120, 220), (228, 132, 208),
                      (196, -40, 60), (228, -28, 48)):
        arc(cx, cy, r, r, a0, a1, 11, GOLD)
    # spilled bucket and puddle at its feet (that trick backfired)
    ellipse(292, 884, 196, 34, BLUE, outline=6)
    ellipse(240, 876, 90, 18, (150, 210, 250))
    polygon([(120, 806), (206, 782), (222, 862), (140, 880)], GREY,
            outline=7)
    polygon([(120, 806), (206, 782), (222, 862), (140, 880)], GREY)
    ellipse(163, 794, 48, 16, (196, 202, 216), outline=6)
    arc(168, 806, 52, 34, 190, 340, 9, INK)
    for x, y in ((238, 852), (352, 862), (412, 848)):
        circle(x, y, 9, BLUE, outline=4)
    # legs mid-jump, shoes splashing in the puddle
    line(238, 716, 196, 806, 30, INK)
    line(348, 716, 404, 796, 30, INK)
    ellipse(182, 826, 52, 26, RED_DARK, outline=7)
    ellipse(424, 816, 52, 26, RED_DARK, outline=7)
    for x, y in ((150, 786), (196, 770), (448, 778)):
        polygon([(x, y - 18), (x + 8, y + 8), (x - 8, y + 8)], BLUE,
                outline=4)
    # left arm out wide, shaking a hand bell for all it is worth
    line(168, 560, 78, 486, 30, INK)
    polygon([(30, 486), (108, 486), (92, 408), (46, 408)], GOLD, outline=7)
    polygon([(30, 486), (108, 486), (92, 408), (46, 408)], GOLD)
    circle(69, 502, 15, GOLD_DARK, outline=5)
    rect(59, 378, 79, 412, (122, 78, 50))
    circle(72, 492, 22, CREAM, outline=6)
    for r in (58, 88):
        arc(69, 448, r, r, 140, 230, 10, GOLD)
        arc(69, 448, r, r, -50, 40, 10, GOLD)
    # bells on top, hammer flailing between them
    line(cx - 92, cy - 128, cx - 138, cy - 196, 20, INK)
    line(cx + 92, cy - 128, cx + 138, cy - 196, 20, INK)
    ellipse(cx - 158, cy - 208, 74, 52, GOLD, outline=8)
    ellipse(cx + 158, cy - 208, 74, 52, GOLD, outline=8)
    ellipse(cx - 182, cy - 228, 26, 15, (255, 224, 150))
    ellipse(cx + 134, cy - 228, 26, 15, (255, 224, 150))
    line(cx, cy - 150, cx + 34, cy - 238, 16, INK)
    circle(cx + 40, cy - 246, 22, RED, outline=6)
    for r in (118, 152):
        arc(cx - 158, cy - 208, r, r * 0.8, 150, 230, 10, GOLD)
        arc(cx + 158, cy - 208, r, r * 0.8, -50, 30, 10, GOLD)
    # a screw pops out of the left bell
    circle(58, 300, 11, GREY, outline=4)
    line(50, 300, 66, 300, 5, INK)
    # body: red case, cream face, tilted with effort
    circle(cx, cy, 168, RED, outline=9)
    circle(cx, cy, 140, CREAM, outline=7)
    # tick dots instead of numbers (no text anywhere in this picture)
    for k in range(12):
        a = math.radians(k * 30)
        r = 118
        big = (k % 3 == 0)
        circle(cx + r * math.cos(a), cy + r * math.sin(a),
               9 if big else 5, RED_DARK if big else GREY)
    # hands stuck at seven o'clock sharp, trembling
    line(cx, cy + 16, cx - 54, cy + 46, 16, INK)
    line(cx, cy + 16, cx + 12, cy - 30, 12, INK)
    circle(cx, cy + 16, 11, RED_DARK, outline=4)
    # bulging eyes above the hands
    circle(cx - 56, cy - 62, 34, WHITE, outline=7)
    circle(cx + 58, cy - 62, 34, WHITE, outline=7)
    circle(cx - 44, cy - 56, 13, INK)
    circle(cx + 70, cy - 56, 13, INK)
    circle(cx - 40, cy - 61, 4, WHITE)
    circle(cx + 74, cy - 61, 4, WHITE)
    # furious eyebrows
    line(cx - 92, cy - 116, cx - 24, cy - 92, 15, INK)
    line(cx + 92, cy - 116, cx + 24, cy - 92, 15, INK)
    # screaming mouth, wide open
    ellipse(cx + 6, cy + 84, 52, 42, (120, 30, 44), outline=7)
    ellipse(cx + 6, cy + 104, 34, 20, PINK)
    rounded_rect(cx - 34, cy + 48, cx + 46, cy + 72, 8, WHITE, outline=5)
    # flushed, straining cheeks
    ellipse(cx - 104, cy + 44, 26, 17, (250, 150, 140))
    ellipse(cx + 112, cy + 44, 26, 17, (250, 150, 140))
    # sweat flying off in every direction
    for x, y, tilt in ((118, 640, -1), (104, 252, -1), (512, 330, 1),
                       (500, 700, 1), (478, 392, 1)):
        polygon([(x, y - 26), (x + 15 * tilt, y + 14), (x - 15 * tilt, y + 14)],
                BLUE, outline=5)
        circle(x, y + 12, 15, BLUE)
    # right arm thrusting a megaphone at the cat's earmuffed ear
    line(438, 600, 478, 540, 30, INK)
    polygon([(452, 478), (452, 560), (578, 592), (578, 446)], RED,
            outline=8)
    polygon([(452, 478), (452, 560), (514, 572), (514, 466)], WHITE)
    ellipse(578, 519, 24, 73, RED_DARK, outline=8)
    ellipse(578, 519, 14, 58, (120, 30, 44))
    circle(472, 519, 23, CREAM, outline=6)
    # sound arcs blasting out, bouncing uselessly off the earmuff
    for r in (38, 68, 98):
        arc(592, 519, r, r, -50, 50, 13, GOLD)
    for x, y in ((688, 448), (716, 540)):
        polygon([(x, y - 20), (x + 7, y - 7), (x + 20, y), (x + 7, y + 7),
                 (x, y + 20), (x - 7, y + 7), (x - 20, y), (x - 7, y - 7)],
                GOLD, outline=4)


def draw_scene():
    draw_room()
    draw_dream_bubble()
    draw_cat()
    draw_clock()


# ---------------------------------------------------------------- output

def downscale(canvas, factor):
    """Box-average the supersampled canvas down to the final size."""
    w, h = canvas.w // factor, canvas.h // factor
    out = bytearray(w * h * 3)
    src = canvas.px
    sw = canvas.w
    area = factor * factor
    for y in range(h):
        for x in range(w):
            r = g = b = 0
            base = (y * factor * sw + x * factor) * 3
            for dy in range(factor):
                row = base + dy * sw * 3
                for dx in range(factor):
                    i = row + dx * 3
                    r += src[i]
                    g += src[i + 1]
                    b += src[i + 2]
            j = (y * w + x) * 3
            out[j] = r // area
            out[j + 1] = g // area
            out[j + 2] = b // area
    return w, h, bytes(out)


def write_png(path, width, height, rgb):
    def chunk(kind, data):
        body = kind + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)  # filter type: none
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height,
                                        8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    draw_scene()
    width, height, rgb = downscale(C, SS)
    out_dir = "/output" if os.path.isdir("/output") else "."
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, width, height, rgb)
    # read the file back and verify it is a whole PNG of the right size
    with open(path, "rb") as fh:
        head = fh.read(33)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    got_w, got_h = struct.unpack(">II", head[16:24])
    assert (got_w, got_h) == (width, height), "unexpected dimensions"
    assert size <= 1024 * 1024, "image over the 1 MiB gate"
    print("wrote %s (%dx%d, %d bytes)" % (path, width, height, size))


if __name__ == "__main__":
    main()
