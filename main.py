#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted robot's first sourdough.

Draws one 1024x1024 PNG to /output/entry.png using only the Python
standard library: a small scanline polygon rasterizer (2x supersampled,
then box-downsampled) plus a hand-written PNG encoder. No network, no
external assets, fully deterministic.
"""
import math
import os
import struct
import zlib

S = 2                 # supersampling factor
W = H = 1024
SW, SH = W * S, H * S

# canvas: one bytearray per row, RGB
rows = [bytearray(SW * 3) for _ in range(SH)]


def C(hexstr):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def blend_row(y, x0, x1, col, alpha):
    if x1 <= x0 or y < 0 or y >= SH:
        return
    x0 = max(0, x0); x1 = min(SW, x1)
    row = rows[y]
    if alpha >= 255:
        row[x0 * 3:x1 * 3] = bytes(col) * (x1 - x0)
    else:
        a = alpha / 255.0
        ia = 1.0 - a
        r, g, b = col
        for x in range(x0, x1):
            i = x * 3
            row[i] = int(row[i] * ia + r * a)
            row[i + 1] = int(row[i + 1] * ia + g * a)
            row[i + 2] = int(row[i + 2] * ia + b * a)


def fill_poly(pts, col, alpha=255):
    """Scanline polygon fill. pts in 1024-space."""
    p = [(x * S, y * S) for x, y in pts]
    ys = [q[1] for q in p]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(SH - 1, int(math.ceil(max(ys))))
    n = len(p)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            ax, ay = p[i]
            bx, by = p[(i + 1) % n]
            if (ay <= yc < by) or (by <= yc < ay):
                xs.append(ax + (yc - ay) * (bx - ax) / (by - ay))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            blend_row(y, int(round(xs[i])), int(round(xs[i + 1])), col, alpha)


def ellipse(cx, cy, rx, ry, col, alpha=255, rot=0.0, seg=72):
    pts = []
    cr, sr = math.cos(rot), math.sin(rot)
    for i in range(seg):
        t = 2 * math.pi * i / seg
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    fill_poly(pts, col, alpha)


def rrect(x, y, w, h, r, col, alpha=255):
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                       (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for i in range(13):
            t = math.radians(a0 + 90 * i / 12)
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    fill_poly(pts, col, alpha)


def thick_line(pts, width, col, alpha=255):
    """Polyline with round joints/caps, drawn as capsules per segment."""
    r = width / 2.0
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        dx, dy = bx - ax, by - ay
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * r, dx / ln * r
        fill_poly([(ax + nx, ay + ny), (bx + nx, by + ny),
                   (bx - nx, by - ny), (ax - nx, ay - ny)], col, alpha)
        ellipse(ax, ay, r, r, col, alpha, seg=28)
    ellipse(pts[-1][0], pts[-1][1], r, r, col, alpha, seg=28)


def bez(p0, p1, p2, p3, n=28):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def blob(cx, cy, r, col, alpha=255, seed=1, squash=1.0):
    """Irregular flour-splat blob (deterministic wobble)."""
    pts = []
    for i in range(26):
        t = 2 * math.pi * i / 26
        w = 1 + 0.15 * math.sin(3 * t + seed) + 0.08 * math.sin(7 * t + seed * 2.3)
        pts.append((cx + r * w * math.cos(t), cy + r * w * squash * math.sin(t)))
    fill_poly(pts, col, alpha)


# ---------------------------------------------------------------- scene
def background():
    top, mid, bot = C("#f9e7c3"), C("#f3cf9e"), C("#e8a877")
    for y in range(SH):
        t = y / SH
        if t < 0.55:
            a, b, u = top, mid, t / 0.55
        else:
            a, b, u = mid, bot, (t - 0.55) / 0.45
        col = tuple(int(a[i] + (b[i] - a[i]) * u) for i in range(3))
        rows[y][:] = bytes(col) * SW
    # warm radial glow behind the hero
    for r, a in ((560, 26), (450, 30), (350, 34)):
        ellipse(512, 470, r, r * 0.92, C("#fff3d6"), a)
    # arched window, left
    arch = [(70, 640), (70, 300)] + [(70 + 105 + 105 * math.cos(math.radians(180 - 180 * i / 20)),
                                      300 - 105 * math.sin(math.radians(180 - 180 * i / 20))) for i in range(21)] + [(280, 640)]
    fill_poly(arch, C("#fdeed0"))
    arch2 = [(92, 640), (92, 308)] + [(175 + 83 * math.cos(math.radians(180 - 180 * i / 20)),
                                       308 - 83 * math.sin(math.radians(180 - 180 * i / 20))) for i in range(21)] + [(258, 640)]
    fill_poly(arch2, C("#bfe0dd"))
    ellipse(150, 300, 42, 42, C("#ffe9a8"))          # sun
    fill_poly([(92, 520), (180, 440), (258, 505), (258, 640), (92, 640)], C("#9fc9a8"))
    fill_poly([(92, 575), (175, 505), (258, 560), (258, 640), (92, 640)], C("#7fb28a"))
    thick_line([(175, 228), (175, 640)], 10, C("#c98d5f"))
    thick_line([(92, 430), (258, 430)], 10, C("#c98d5f"))
    # shelf with jars, right
    rrect(768, 572, 196, 16, 7, C("#b4764a"))
    for x, w, h, col in ((788, 46, 74, "#d96f4e"), (848, 38, 56, "#7fb2a5"), (898, 44, 84, "#e9b44c")):
        rrect(x, 572 - h, w, h, 9, C(col))
        rrect(x + 4, 572 - h - 12, w - 8, 14, 6, C("#8a5636"))
        rrect(x + 7, 572 - h + 12, 9, h - 26, 4, C("#ffffff"), 70)
    rrect(800, 668, 150, 13, 6, C("#b4764a"))
    ellipse(845, 644, 30, 24, C("#d96f4e"))           # little plant pot
    fill_poly([(822, 628), (868, 628), (858, 668), (832, 668)], C("#c25a3d"))
    for dx, dy in ((-16, -26), (0, -38), (16, -26), (-7, -18), (9, -16)):
        ellipse(845 + dx, 628 + dy, 11, 17, C("#6da87c"), rot=dx * 0.02)
    # counter
    fill_poly([(0, 838), (1024, 838), (1024, 1024), (0, 1024)], C("#c98a5b"))
    fill_poly([(0, 838), (1024, 838), (1024, 862), (0, 862)], C("#e0aa76"))
    for x in range(40, 1024, 150):
        thick_line([(x, 900), (x + 90, 900)], 5, C("#b4764a"), 120)
    ellipse(512, 948, 260, 34, C("#8a5636"), 45)     # ground shadow


def loaf_and_board():
    # board, tilted: right side lower (the loaf is escaping that way)
    board = [(150, 344), (848, 414), (842, 456), (142, 386)]
    fill_poly([(x, y + 14) for x, y in board], C("#9c653c"))
    fill_poly(board, C("#d9a066"))
    thick_line([(185, 368), (848, 440)], 6, C("#bd8149"), 160)
    thick_line([(230, 386), (788, 454)], 5, C("#bd8149"), 120)
    # the loaf: huge, lopsided, right flank drooping over the board edge
    loaf = (bez((205, 372), (185, 235), (300, 130), (470, 112)) +
            bez((470, 112), (640, 94), (800, 140), (855, 250)) +
            bez((855, 250), (898, 345), (884, 452), (802, 466)) +   # droopy overhang
            bez((802, 466), (758, 478), (730, 438), (742, 392)) +
            bez((742, 392), (560, 372), (330, 372), (205, 372)))
    fill_poly([(x + 10, y + 16) for x, y in loaf], C("#a8642f"), 110)  # shade under
    fill_poly(loaf, C("#d98e45"))
    # baked gradient bands (clipped by re-drawing smaller loaves is complex;
    # layered translucent ellipses give the crust its glow)
    ellipse(500, 210, 330, 118, C("#eda95c"), 150, rot=-0.04)
    ellipse(470, 168, 250, 82, C("#f7c47e"), 160, rot=-0.04)
    ellipse(795, 350, 84, 104, C("#c47a36"), 130, rot=0.25)   # droop shading
    ellipse(270, 300, 70, 78, C("#c47a36"), 90, rot=-0.2)
    # scoring slashes, opening pale
    for cx, cy, ln, ang in ((360, 196, 128, -0.32), (525, 168, 150, -0.30), (685, 196, 128, -0.24)):
        ellipse(cx, cy + 7, ln / 2.3, 12, C("#b96f2e"), 170, rot=ang)
        ellipse(cx, cy, ln / 2.3, 11, C("#f6ddae"), rot=ang)
        ellipse(cx, cy - 2, ln / 3.4, 5, C("#fff6e0"), rot=ang)
    # flour dusting on crust
    for cx, cy, r, sd in ((300, 150, 44, 3), (610, 128, 52, 7), (770, 230, 36, 5),
                          (440, 250, 34, 9), (215, 280, 26, 2)):
        blob(cx, cy, r, C("#fffaf0"), 120, seed=sd, squash=0.55)
    # crumbs escaping with the droop
    for cx, cy, r in ((858, 470, 9), (828, 505, 7), (884, 525, 6), (800, 545, 5)):
        ellipse(cx, cy, r, r * 0.8, C("#e0a35c"))
    # steam curls
    for x0, ph in ((360, 0.0), (540, 1.6), (700, 3.1)):
        pts = [(x0 + 26 * math.sin(ph + t * 4.4), 96 - t * 74) for t in
               (i / 22 for i in range(23))]
        thick_line(pts, 13, C("#ffffff"), 105)
        thick_line(pts, 6, C("#ffffff"), 130)


def robot():
    metal, metal_d = C("#e8e2d4"), C("#b9b09c")
    teal, teal_d = C("#3f8f86"), C("#2f6f68")
    # legs + feet
    rrect(432, 872, 44, 58, 16, metal_d)
    rrect(552, 872, 44, 58, 16, metal_d)
    ellipse(448, 938, 56, 20, C("#5b5348"))
    ellipse(584, 938, 56, 20, C("#5b5348"))
    # arms raised to the board (drawn before body so shoulders tuck in)
    thick_line([(392, 660), (300, 520), (262, 412)], 52, metal)
    thick_line([(392, 660), (300, 520), (262, 412)], 52, C("#000000"), 0)
    thick_line([(640, 660), (748, 545), (792, 452)], 52, metal)
    ellipse(300, 520, 34, 34, metal_d)               # elbow joints
    ellipse(748, 545, 34, 34, metal_d)
    # body
    rrect(372, 596, 288, 300, 74, metal)
    rrect(372, 596, 288, 300, 74, C("#000000"), 0)
    ellipse(516, 896, 144, 26, metal_d, 90)
    # apron
    apron = bez((424, 624), (412, 760), (424, 856), (458, 880)) + \
        bez((458, 880), (540, 896), (596, 888), (578, 872)) + \
        bez((578, 872), (612, 760), (612, 684), (608, 624)) + \
        [(424, 624)]
    fill_poly(apron, teal)
    thick_line([(424, 624), (516, 672), (608, 624)], 16, teal_d)   # neck strap V
    thick_line([(420, 742), (612, 742)], 13, teal_d)               # waist strap
    rrect(470, 776, 92, 74, 14, teal_d)              # pocket
    rrect(470, 776, 92, 20, 9, C("#357a72"))
    thick_line([(516, 800), (516, 838)], 7, C("#f3cf9e"))          # pocket stitch
    # a tiny wheat sprig embroidered on the apron chest
    thick_line([(516, 700), (516, 744)], 6, C("#f7d774"))
    for i in range(4):
        y = 706 + i * 10
        thick_line([(516, y), (500, y - 12)], 6, C("#f7d774"))
        thick_line([(516, y), (532, y - 12)], 6, C("#f7d774"))
    # flour handprints + dust on apron
    blob(472, 716, 26, C("#ffffff"), 150, seed=4)
    blob(566, 828, 30, C("#ffffff"), 130, seed=8)
    blob(516, 868, 40, C("#ffffff"), 90, seed=6, squash=0.5)
    # neck + head
    rrect(486, 566, 60, 44, 14, metal_d)
    rrect(356, 392, 320, 196, 84, metal)
    ellipse(356, 490, 26, 44, teal)                  # ear caps
    ellipse(676, 490, 26, 44, teal)
    ellipse(356, 490, 12, 24, teal_d)
    ellipse(676, 490, 12, 24, teal_d)
    # antenna with a flour puff instead of a bulb
    thick_line([(516, 398), (500, 352)], 13, metal_d)
    blob(494, 340, 21, C("#ffffff"), 235, seed=11)
    blob(494, 340, 12, C("#fdf6ea"), 255, seed=3)
    # face screen
    rrect(392, 424, 248, 132, 60, C("#2e3a42"))
    rrect(392, 424, 248, 132, 60, C("#000000"), 0)
    ellipse(470, 452, 90, 26, C("#ffffff"), 36, rot=-0.12)   # screen sheen
    # THE eye: one big amber eye, squinted shut with pride (happy arc)
    for r, a in ((82, 30), (62, 44)):
        ellipse(516, 478, r, r * 0.8, C("#ffb84d"), a)       # glow
    squint = [(516 + 56 * math.cos(math.radians(180 - 180 * i / 28)),
               492 - 44 * math.sin(math.radians(180 - 180 * i / 28))) for i in range(29)]
    thick_line(squint, 24, C("#ffb84d"))                     # the squinting eye
    thick_line(squint, 12, C("#ffe3a1"))
    thick_line([(458, 494), (442, 482)], 10, C("#ffb84d"))   # lash ticks
    thick_line([(574, 494), (590, 482)], 10, C("#ffb84d"))
    # proud little grin + blush
    grin = [(490 + 26 * math.cos(math.radians(25 + 130 * i / 16)),
             522 + 18 * math.sin(math.radians(25 + 130 * i / 16))) for i in range(17)]
    thick_line(grin, 9, C("#ffd166"))
    ellipse(430, 522, 24, 13, C("#ff9d8a"), 150)
    ellipse(602, 522, 24, 13, C("#ff9d8a"), 150)
    # flour dust all over the face/head
    blob(408, 420, 27, C("#ffffff"), 165, seed=5)
    blob(632, 432, 22, C("#ffffff"), 155, seed=9)
    blob(452, 574, 30, C("#ffffff"), 150, seed=13, squash=0.6)
    blob(606, 566, 24, C("#ffffff"), 140, seed=2, squash=0.6)
    for cx, cy, r in ((430, 470, 7), (618, 500, 6), (560, 410, 8), (478, 404, 6)):
        ellipse(cx, cy, r, r, C("#ffffff"), 220)
    # hands gripping the board (over it)
    ellipse(262, 404, 34, 27, metal, rot=-0.2)
    ellipse(792, 446, 34, 27, metal, rot=0.25)
    for dx in (-18, 0, 18):
        ellipse(262 + dx, 386, 10, 15, metal)
        ellipse(792 + dx, 428, 10, 15, metal)
    blob(262, 404, 20, C("#ffffff"), 170, seed=7)
    blob(792, 446, 20, C("#ffffff"), 170, seed=12)


def foreground():
    # flour sack + rolling pin on the counter, kept small
    fill_poly([(120, 838), (138, 748), (212, 748), (232, 838)], C("#e5d3ae"))
    rrect(132, 736, 88, 26, 11, C("#cbb27f"))
    ellipse(176, 792, 30, 22, C("#d96f4e"), 200)
    blob(176, 748, 26, C("#ffffff"), 230, seed=15, squash=0.55)
    thick_line([(796, 884), (928, 862)], 30, C("#d9a066"))
    thick_line([(772, 888), (800, 884)], 15, C("#b4764a"))
    thick_line([(924, 863), (954, 858)], 15, C("#b4764a"))
    blob(860, 884, 34, C("#ffffff"), 110, seed=17, squash=0.4)
    # drifting flour motes + proud sparkles
    motes = [(240, 520, 6), (300, 610, 5), (720, 640, 6), (790, 700, 5),
             (180, 660, 5), (860, 600, 6), (660, 330, 5), (330, 300, 5),
             (905, 300, 6), (120, 430, 5), (700, 790, 5), (350, 800, 5)]
    for cx, cy, r in motes:
        ellipse(cx, cy, r, r, C("#ffffff"), 170)
    for cx, cy, r in ((150, 190, 22), (902, 150, 26), (940, 470, 18), (96, 700, 16)):
        spark = [(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
                 (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
                 (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
                 (cx - r * 0.28, cy - r * 0.28)]
        fill_poly(spark, C("#ffcf6e"), 225)


def downsample_and_encode(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)                                # filter: none
        r0, r1 = rows[2 * y], rows[2 * y + 1]
        out = bytearray(W * 3)
        for x in range(W):
            i = x * 6
            j = x * 3
            out[j] = (r0[i] + r0[i + 3] + r1[i] + r1[i + 3]) >> 2
            out[j + 1] = (r0[i + 1] + r0[i + 4] + r1[i + 1] + r1[i + 4]) >> 2
            out[j + 2] = (r0[i + 2] + r0[i + 5] + r1[i + 2] + r1[i + 5]) >> 2
        raw += out

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    background()
    loaf_and_board()
    robot()
    foreground()
    size = downsample_and_encode("/output/entry.png")
    print(f"wrote /output/entry.png {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
