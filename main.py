#!/usr/bin/env python3
"""Loaf Achieved -- a flour-dusted robot's first sourdough.

One earnest little kitchen robot, white with flour from antenna to apron,
hoists its first sourdough overhead on a tilting board.  The loaf is
gloriously lopsided: one flank has slumped clean over the board's edge
while its baker squints with pride through a single glowing eye.

Everything is drawn from scratch with the Python standard library only:
shapes are rasterised on a 2x supersampled canvas with a scanline
polygon filler, box-downsampled to 1024x1024, and written as a PNG by a
small hand-rolled encoder (zlib + struct).  No assets, no network, no
randomness -- every run produces byte-identical output at
/output/entry.png.
"""

import math
import os
import struct
import zlib

SIZE = 1024
SS = 2                      # supersampling factor
BIG = SIZE * SS


def rgb(hexcode):
    h = hexcode.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


class Canvas:
    """RGB canvas at supersampled resolution, one bytearray per row."""

    def __init__(self):
        self.rows = [bytearray(BIG * 3) for _ in range(BIG)]

    # -- low level -----------------------------------------------------
    def span(self, y, x0, x1, colour, alpha):
        if y < 0 or y >= BIG:
            return
        x0 = max(0, x0)
        x1 = min(BIG, x1)
        if x1 <= x0:
            return
        row = self.rows[y]
        if alpha >= 255:
            row[x0 * 3:x1 * 3] = bytes(colour) * (x1 - x0)
        else:
            a = alpha / 255.0
            keep = 1.0 - a
            r, g, b = colour
            for x in range(x0, x1):
                i = x * 3
                row[i] = int(row[i] * keep + r * a)
                row[i + 1] = int(row[i + 1] * keep + g * a)
                row[i + 2] = int(row[i + 2] * keep + b * a)

    def vertical_gradient(self, stops):
        """stops: list of (fraction, colour) from top to bottom."""
        for y in range(BIG):
            t = y / (BIG - 1)
            for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
                if t <= t1 or t1 == stops[-1][0]:
                    u = 0.0 if t1 == t0 else min(1.0, max(0.0, (t - t0) / (t1 - t0)))
                    col = tuple(int(c0[i] + (c1[i] - c0[i]) * u) for i in range(3))
                    break
            self.rows[y][:] = bytes(col) * BIG

    # -- shapes (coordinates in 1024 space) ----------------------------
    def polygon(self, points, colour, alpha=255):
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(BIG - 1, int(math.ceil(max(ys))))
        count = len(pts)
        for y in range(y_lo, y_hi + 1):
            probe = y + 0.5
            crossings = []
            for i in range(count):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % count]
                if (ay <= probe < by) or (by <= probe < ay):
                    crossings.append(ax + (probe - ay) * (bx - ax) / (by - ay))
            crossings.sort()
            for i in range(0, len(crossings) - 1, 2):
                self.span(y, int(round(crossings[i])),
                          int(round(crossings[i + 1])), colour, alpha)

    def ellipse(self, cx, cy, rx, ry, colour, alpha=255, tilt=0.0):
        cos_t, sin_t = math.cos(tilt), math.sin(tilt)
        pts = []
        for i in range(72):
            t = 2 * math.pi * i / 72
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * cos_t - ey * sin_t,
                        cy + ex * sin_t + ey * cos_t))
        self.polygon(pts, colour, alpha)

    def rounded_box(self, x, y, w, h, radius, colour, alpha=255):
        pts = []
        corners = [(x + w - radius, y + radius, -90),
                   (x + w - radius, y + h - radius, 0),
                   (x + radius, y + h - radius, 90),
                   (x + radius, y + radius, 180)]
        for cx, cy, start in corners:
            for i in range(13):
                t = math.radians(start + 90 * i / 12)
                pts.append((cx + radius * math.cos(t),
                            cy + radius * math.sin(t)))
        self.polygon(pts, colour, alpha)

    def stroke(self, points, width, colour, alpha=255):
        """Thick polyline: a quad per segment plus round joints."""
        half = width / 2.0
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / length * half, dx / length * half
            self.polygon([(ax + nx, ay + ny), (bx + nx, by + ny),
                           (bx - nx, by - ny), (ax - nx, ay - ny)],
                         colour, alpha)
            self.ellipse(ax, ay, half, half, colour, alpha)
        self.ellipse(points[-1][0], points[-1][1], half, half, colour, alpha)

    def flour_blob(self, cx, cy, radius, alpha=200, seed=1, squash=1.0):
        """An irregular white splat -- flour never lands in neat circles."""
        pts = []
        for i in range(28):
            t = 2 * math.pi * i / 28
            wobble = (1 + 0.16 * math.sin(3 * t + seed * 1.7)
                      + 0.09 * math.sin(8 * t + seed * 4.1))
            pts.append((cx + radius * wobble * math.cos(t),
                        cy + radius * wobble * squash * math.sin(t)))
        self.polygon(pts, rgb("#fffdf6"), alpha)

    def sparkle(self, cx, cy, radius, colour, alpha=230):
        r = radius
        self.polygon([(cx, cy - r), (cx + r * 0.26, cy - r * 0.26),
                      (cx + r, cy), (cx + r * 0.26, cy + r * 0.26),
                      (cx, cy + r), (cx - r * 0.26, cy + r * 0.26),
                      (cx - r, cy), (cx - r * 0.26, cy - r * 0.26)],
                     colour, alpha)


def bezier(p0, p1, p2, p3, steps=30):
    out = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                    + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                    + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def arc_points(cx, cy, rx, ry, start_deg, end_deg, steps=28):
    return [(cx + rx * math.cos(math.radians(start_deg
                                             + (end_deg - start_deg) * i / steps)),
             cy + ry * math.sin(math.radians(start_deg
                                             + (end_deg - start_deg) * i / steps)))
            for i in range(steps + 1)]


# ----------------------------------------------------------------------
# The scene, back to front
# ----------------------------------------------------------------------

def paint_kitchen(c):
    c.vertical_gradient([(0.0, rgb("#fbeed3")), (0.55, rgb("#f6d7a8")),
                         (1.0, rgb("#eda97a"))])
    # halo of warm light behind the hero
    for radius, alpha in ((590, 24), (470, 28), (360, 32)):
        c.ellipse(512, 480, radius, radius * 0.9, rgb("#fff6dc"), alpha)

    # arched window on the left, morning outside
    arch = ([(64, 652), (64, 316)]
            + arc_points(176, 316, 112, 112, 180, 360)
            + [(288, 652)])
    c.polygon(arch, rgb("#fdf0d2"))
    inner = ([(88, 652), (88, 322)]
             + arc_points(176, 322, 88, 88, 180, 360)
             + [(264, 652)])
    c.polygon(inner, rgb("#bfe3de"))
    c.ellipse(140, 300, 40, 40, rgb("#ffe79e"))                    # sun
    c.polygon([(88, 540), (176, 452), (264, 522), (264, 652), (88, 652)],
              rgb("#a5cda9"))                                      # hills
    c.polygon([(88, 596), (176, 522), (264, 580), (264, 652), (88, 652)],
              rgb("#83b98d"))
    c.stroke([(176, 232), (176, 652)], 11, rgb("#c98d5f"))         # mullions
    c.stroke([(88, 446), (264, 446)], 11, rgb("#c98d5f"))

    # shelf of jars on the right, low enough to clear the loaf's droop
    c.rounded_box(756, 668, 210, 17, 8, rgb("#b4764a"))
    jars = [(776, 48, 72, "#d96f4e"), (838, 40, 54, "#7fb2a5"),
            (890, 50, 82, "#e9b44c")]
    for x, w, h, colour in jars:
        c.rounded_box(x, 668 - h, w, h, 10, rgb(colour))
        c.rounded_box(x + 4, 668 - h - 13, w - 8, 15, 6, rgb("#8a5636"))
        c.rounded_box(x + 8, 668 - h + 13, 9, h - 28, 4, rgb("#ffffff"), 75)
    # little potted herb under the shelf
    c.rounded_box(800, 756, 146, 14, 7, rgb("#b4764a"))
    c.polygon([(832, 716), (882, 716), (870, 756), (844, 756)], rgb("#c25a3d"))
    for dx, dy in ((-18, -26), (0, -40), (18, -26), (-8, -16), (10, -14)):
        c.ellipse(857 + dx, 716 + dy, 12, 19, rgb("#6da87c"), tilt=dx * 0.02)

    # string of warm bulbs across the top corners
    for x0, x1, sag in ((24, 300, 44), (724, 1000, 44)):
        wire = [(x0 + (x1 - x0) * i / 24,
                 22 + sag * math.sin(math.pi * i / 24)) for i in range(25)]
        c.stroke(wire, 4, rgb("#a9744f"), 180)
        for i in range(1, 6):
            bx, by = wire[i * 4]
            c.ellipse(bx, by + 16, 17, 17, rgb("#ffca7a"), 70)
            c.ellipse(bx, by + 16, 9, 11, rgb("#ffd98f"))

    # wooden counter the robot stands on
    c.polygon([(0, 852), (1024, 852), (1024, 1024), (0, 1024)], rgb("#c98a5b"))
    c.polygon([(0, 852), (1024, 852), (1024, 878), (0, 878)], rgb("#e2ac78"))
    for x in range(30, 1024, 165):
        c.stroke([(x, 928), (x + 96, 928)], 5, rgb("#b4764a"), 110)
    c.ellipse(512, 958, 272, 34, rgb("#8a5636"), 48)               # shadow


def paint_board_and_loaf(c):
    # The board tilts down to the right -- gravity is winning that side.
    board = [(146, 318), (874, 428), (864, 466), (136, 356)]
    c.polygon([(x, y + 15) for x, y in board], rgb("#9c653c"))
    c.polygon(board, rgb("#dda96e"))
    c.stroke([(188, 340), (852, 446)], 6, rgb("#bd8149"), 150)
    c.stroke([(232, 358), (806, 458)], 5, rgb("#bd8149"), 110)
    c.ellipse(184, 338, 13, 9, rgb("#9c653c"), tilt=0.15)          # handle hole

    # The loaf: a proud dome leaning left, its right flank slumped clean
    # over the board's edge and dangling beside the robot's head like a
    # tired tongue.  Deliberately, hilariously lopsided.
    loaf = (bezier((216, 336), (196, 222), (292, 132), (446, 112))
            + bezier((446, 112), (612, 94), (772, 142), (830, 252))
            + bezier((830, 252), (862, 360), (850, 492), (796, 548))
            + bezier((796, 548), (748, 578), (714, 512), (728, 438))
            + bezier((728, 438), (548, 386), (332, 352), (216, 336)))
    c.polygon([(x + 12, y + 18) for x, y in loaf], rgb("#a8642f"), 105)
    c.polygon(loaf, rgb("#da9046"))
    # crust shading: lighter crown, darker slump and heel
    c.ellipse(478, 202, 300, 104, rgb("#eda95c"), 145, tilt=-0.03)
    c.ellipse(448, 160, 220, 70, rgb("#f8c67f"), 155, tilt=-0.03)
    c.ellipse(788, 368, 66, 112, rgb("#c47a36"), 140, tilt=0.24)
    c.ellipse(262, 282, 54, 66, rgb("#c47a36"), 95, tilt=-0.2)
    c.ellipse(786, 522, 38, 34, rgb("#b96f2e"), 155, tilt=0.35)    # droop tip
    # a darker crust line where the loaf meets (and leaves) the board
    c.stroke(bezier((228, 332), (420, 356), (600, 384), (724, 432)),
             9, rgb("#a8642f"), 160)
    # scoring slashes, opened pale, sliding downhill with the tilt
    for cx, cy, length, angle in ((340, 192, 118, -0.42), (508, 160, 140, -0.38),
                                  (672, 192, 116, -0.26)):
        c.ellipse(cx, cy + 7, length / 2.3, 10, rgb("#b96f2e"), 175, tilt=angle)
        c.ellipse(cx, cy, length / 2.3, 9, rgb("#f6ddae"), tilt=angle)
        c.ellipse(cx, cy - 2, length / 3.6, 4, rgb("#fff6e0"), tilt=angle)
    # flour still clinging to the crust
    for cx, cy, r, seed in ((292, 146, 44, 3), (600, 124, 52, 7),
                            (752, 228, 34, 5), (430, 248, 32, 9),
                            (222, 262, 24, 2)):
        c.flour_blob(cx, cy, r, alpha=130, seed=seed, squash=0.55)
    # crumbs making their escape below the droop
    for cx, cy, r in ((830, 560, 10), (796, 594, 8), (856, 612, 7),
                      (768, 630, 6)):
        c.ellipse(cx, cy, r, r * 0.8, rgb("#e0a35c"))
    # steam curls, fresh from the oven
    for x0, phase in ((348, 0.0), (528, 1.6), (688, 3.1)):
        curl = [(x0 + 24 * math.sin(phase + t * 4.4), 92 - t * 68)
                for t in (i / 22 for i in range(23))]
        c.stroke(curl, 13, rgb("#ffffff"), 100)
        c.stroke(curl, 6, rgb("#ffffff"), 130)


def paint_robot(c):
    shell = rgb("#efe7d6")          # warm enamel
    shell_dark = rgb("#c9bda2")
    teal = rgb("#3f8f86")
    teal_dark = rgb("#2f6f68")

    # stubby legs, feet planted wide with determination
    c.rounded_box(424, 876, 46, 58, 17, shell_dark)
    c.rounded_box(556, 876, 46, 58, 17, shell_dark)
    c.ellipse(442, 942, 60, 21, rgb("#5b5348"))
    c.ellipse(590, 942, 60, 21, rgb("#5b5348"))
    c.flour_blob(442, 934, 26, alpha=150, seed=21, squash=0.45)
    c.flour_blob(592, 936, 22, alpha=140, seed=22, squash=0.45)

    # arms hoisting the board (drawn before the body so shoulders tuck)
    c.stroke([(398, 662), (296, 508), (248, 364)], 54, shell)
    c.stroke([(632, 662), (738, 562), (776, 470)], 54, shell)
    c.ellipse(296, 508, 35, 35, shell_dark)                        # elbows
    c.ellipse(738, 562, 35, 35, shell_dark)
    c.flour_blob(300, 500, 24, alpha=180, seed=31)
    c.flour_blob(734, 556, 24, alpha=180, seed=32)

    # round little body
    c.rounded_box(370, 600, 292, 302, 78, shell)
    c.ellipse(516, 900, 146, 26, shell_dark, 95)
    c.ellipse(420, 664, 34, 84, rgb("#ffffff"), 70, tilt=0.18)     # sheen

    # apron, teal under a snowfall of flour
    apron = (bezier((422, 628), (408, 764), (422, 860), (458, 884))
             + bezier((458, 884), (542, 902), (598, 892), (580, 874))
             + bezier((580, 874), (614, 762), (614, 688), (610, 628))
             + [(422, 628)])
    c.polygon(apron, teal)
    c.stroke([(452, 626), (452, 690)], 15, teal_dark)              # bib straps
    c.stroke([(580, 626), (580, 690)], 15, teal_dark)
    c.stroke([(424, 692), (608, 692)], 12, teal_dark)              # bib edge
    c.stroke([(418, 746), (614, 746)], 14, teal_dark)              # waist strap
    c.rounded_box(468, 782, 96, 76, 15, teal_dark)                 # pocket
    c.rounded_box(468, 782, 96, 21, 10, rgb("#357a72"))
    # embroidered wheat sprig on the chest
    c.stroke([(516, 638), (516, 684)], 6, rgb("#f7d774"))
    for i in range(4):
        y = 644 + i * 10
        c.stroke([(516, y), (499, y - 13)], 6, rgb("#f7d774"))
        c.stroke([(516, y), (533, y - 13)], 6, rgb("#f7d774"))
    # flour: handprints, smears, a dusting along the hem
    c.flour_blob(468, 720, 27, alpha=225, seed=4)
    c.flour_blob(570, 832, 30, alpha=210, seed=8)
    c.flour_blob(516, 872, 42, alpha=170, seed=6, squash=0.5)
    c.flour_blob(446, 820, 19, alpha=200, seed=14)
    c.flour_blob(596, 700, 17, alpha=200, seed=16)

    # neck and head
    c.rounded_box(486, 568, 60, 46, 15, shell_dark)
    c.rounded_box(352, 394, 324, 200, 86, shell)
    c.ellipse(352, 494, 27, 46, teal)                              # ear caps
    c.ellipse(676, 494, 27, 46, teal)
    c.ellipse(352, 494, 13, 25, teal_dark)
    c.ellipse(676, 494, 13, 25, teal_dark)

    # antenna with a warm bulb, wearing a cap of flour
    c.stroke([(414, 404), (390, 356)], 12, shell_dark)
    c.ellipse(386, 346, 26, 26, rgb("#ffb84d"), 60)                # bulb glow
    c.ellipse(386, 346, 16, 16, rgb("#ffcf7d"))
    c.flour_blob(380, 334, 17, alpha=230, seed=11, squash=0.75)

    # face screen
    c.rounded_box(390, 426, 252, 136, 62, rgb("#2e3a42"))
    c.ellipse(468, 454, 92, 26, rgb("#ffffff"), 36, tilt=-0.12)    # sheen

    # THE eye: one big glowing amber eye, squinting up at the loaf with
    # pride -- heavy upper lid, pupil rolled up toward its triumph.
    for radius, alpha in ((92, 28), (70, 44)):
        c.ellipse(516, 478, radius, radius * 0.74, rgb("#ffb84d"), alpha)
    c.ellipse(516, 480, 58, 42, rgb("#ffb84d"))                    # iris
    c.ellipse(516, 484, 58, 38, rgb("#ffc46b"))
    c.ellipse(516, 464, 20, 20, rgb("#5b3a1e"))                    # pupil, up!
    c.ellipse(509, 472, 6, 6, rgb("#fff6e0"))                      # highlight
    # the squinting lid comes down over the top of the eye
    lid = (bezier((454, 466), (486, 426), (546, 426), (578, 466))
           + bezier((578, 466), (546, 448), (486, 448), (454, 466)))
    c.polygon(lid, rgb("#2e3a42"))
    c.stroke(bezier((454, 466), (486, 446), (546, 446), (578, 466)),
             11, rgb("#ffe3a1"))                                   # lid rim
    # proud little grin and blush, clear below the eye
    grin = arc_points(516, 530, 28, 18, 25, 155)
    c.stroke(grin, 10, rgb("#ffd166"))
    c.ellipse(428, 522, 25, 14, rgb("#ff9d8a"), 155)
    c.ellipse(604, 522, 25, 14, rgb("#ff9d8a"), 155)

    # flour all over the face and head -- it lost the fight, happily
    c.flour_blob(404, 418, 29, alpha=175, seed=5)
    c.flour_blob(634, 436, 24, alpha=165, seed=9)
    c.flour_blob(450, 578, 32, alpha=160, seed=13, squash=0.6)
    c.flour_blob(608, 570, 26, alpha=150, seed=2, squash=0.6)
    c.flour_blob(516, 404, 22, alpha=140, seed=23, squash=0.55)
    for cx, cy, r in ((428, 472, 7), (620, 504, 6), (562, 412, 8),
                      (476, 406, 6), (402, 540, 6)):
        c.ellipse(cx, cy, r, r, rgb("#ffffff"), 225)

    # mitten hands gripping the board from underneath
    c.ellipse(248, 362, 36, 28, shell, tilt=-0.2)
    c.ellipse(778, 468, 36, 28, shell, tilt=0.25)
    for dx in (-19, 0, 19):
        c.ellipse(248 + dx, 340, 11, 16, shell)
        c.ellipse(778 + dx, 446, 11, 16, shell)
    c.flour_blob(248, 362, 21, alpha=200, seed=7)
    c.flour_blob(778, 468, 21, alpha=200, seed=12)


def paint_foreground(c):
    # flour sack, slumped open on the counter
    c.polygon([(112, 852), (130, 756), (214, 756), (236, 852)], rgb("#e5d3ae"))
    c.rounded_box(124, 744, 96, 27, 12, rgb("#cbb27f"))
    c.ellipse(174, 802, 32, 23, rgb("#d96f4e"), 205)
    c.flour_blob(174, 752, 28, alpha=235, seed=15, squash=0.55)
    c.flour_blob(196, 856, 40, alpha=130, seed=25, squash=0.38)
    # rolling pin, retired for the day
    c.stroke([(792, 916), (924, 888)], 34, rgb("#dda96e"))
    c.stroke([(762, 922), (796, 916)], 16, rgb("#a8642f"))
    c.stroke([(920, 889), (954, 882)], 16, rgb("#a8642f"))
    c.flour_blob(858, 908, 34, alpha=150, seed=17, squash=0.4)
    # spilled flour trail across the counter
    for cx, cy, r, seed in ((300, 884, 30, 41), (706, 896, 34, 42),
                            (512, 918, 26, 43)):
        c.flour_blob(cx, cy, r, alpha=105, seed=seed, squash=0.36)

    # flour still drifting in the air
    motes = [(238, 524, 6), (298, 614, 5), (722, 646, 6), (794, 706, 5),
             (176, 664, 5), (864, 606, 6), (664, 336, 5), (326, 304, 5),
             (908, 306, 6), (118, 436, 5), (704, 796, 5), (346, 806, 5),
             (452, 332, 5), (606, 318, 5)]
    for cx, cy, r in motes:
        c.ellipse(cx, cy, r, r, rgb("#ffffff"), 175)
    # small puffs where the board was lifted
    c.flour_blob(206, 452, 28, alpha=90, seed=51)
    c.flour_blob(852, 540, 22, alpha=80, seed=52)
    # proud sparkles
    for cx, cy, r in ((146, 186, 23), (904, 146, 27), (944, 474, 19),
                      (92, 706, 17), (880, 764, 15)):
        c.sparkle(cx, cy, r, rgb("#ffcf6e"))


# ----------------------------------------------------------------------
# Output: box-downsample, then a minimal PNG encoder
# ----------------------------------------------------------------------

def encode_png(canvas, path):
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)                       # filter type: none
        top, bottom = canvas.rows[2 * y], canvas.rows[2 * y + 1]
        line = bytearray(SIZE * 3)
        for x in range(SIZE):
            i, j = x * 6, x * 3
            line[j] = (top[i] + top[i + 3] + bottom[i] + bottom[i + 3]) >> 2
            line[j + 1] = (top[i + 1] + top[i + 4]
                           + bottom[i + 1] + bottom[i + 4]) >> 2
            line[j + 2] = (top[i + 2] + top[i + 5]
                           + bottom[i + 2] + bottom[i + 5]) >> 2
        raw += line

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(png)
    return len(png)


def main():
    canvas = Canvas()
    paint_kitchen(canvas)
    paint_board_and_loaf(canvas)
    paint_robot(canvas)
    paint_foreground(canvas)
    size = encode_png(canvas, "/output/entry.png")
    print("wrote /output/entry.png %dx%d %d bytes" % (SIZE, SIZE, size))


if __name__ == "__main__":
    main()
