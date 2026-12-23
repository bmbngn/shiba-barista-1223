#!/usr/bin/env python3
"""LATTE ART SPRINT - one shiba, one rosetta, no time.

A shiba barista in apron and cap pours a milk rosetta with absurd
concentration - narrowed eyes, tongue out, sweat flying - while the
next cup already waits and the wall clock races.  Pure standard
library: a tiny span rasteriser drawn at 2x and box-downsampled to
1024x1024, plus a hand-written PNG encoder (the grader sandbox has
no Pillow).
"""
import math
import os
import struct
import zlib

SS = 2                 # supersampling factor for smooth edges
W = 1024               # final image is W x W
S = W * SS             # internal canvas side
buf = bytearray(S * S * 3)


def C(h):
    return bytes.fromhex(h)


CLIP = None            # optional (cx, cy, r) circular clip, canvas coords


def span(y, x0, x1, col):
    y = int(y)
    if y < 0 or y >= S:
        return
    x0 = max(0, int(x0))
    x1 = min(S - 1, int(x1))
    if CLIP is not None:
        ccx, ccy, cr = CLIP
        dy = (y + 0.5) / SS - ccy
        if abs(dy) >= cr:
            return
        dx = math.sqrt(cr * cr - dy * dy) * SS
        x0 = max(x0, int(ccx * SS - dx))
        x1 = min(x1, int(ccx * SS + dx))
    if x1 < x0:
        return
    i = (y * S + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = col * (x1 - x0 + 1)


def rect(x, y, w, h, col):
    for yy in range(int(y * SS), int((y + h) * SS)):
        span(yy, x * SS, (x + w) * SS - 1, col)


def poly(pts, col):
    pts = [(x * SS, y * SS) for x, y in pts]
    ys = [p[1] for p in pts]
    for yy in range(max(0, int(min(ys))), min(S - 1, int(max(ys))) + 1):
        yc = yy + 0.5
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, xs[i], xs[i + 1], col)


def ell(cx, cy, rx, ry, col, rot=0.0):
    if rot == 0.0:
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            span(yy, (cx - dx) * SS, (cx + dx) * SS, col)
    else:
        pts = []
        for i in range(56):
            a = 2 * math.pi * i / 56
            x, y = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + x * math.cos(rot) - y * math.sin(rot),
                        cy + x * math.sin(rot) + y * math.cos(rot)))
        poly(pts, col)


def circ(cx, cy, r, col):
    ell(cx, cy, r, r, col)


def line(x1, y1, x2, y2, w, col):
    d = math.hypot(x2 - x1, y2 - y1)
    n = max(2, int(d / (w * 0.35)))
    for i in range(n + 1):
        circ(x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n, w / 2, col)


def path(pts, w, col):
    for a, b in zip(pts, pts[1:]):
        line(a[0], a[1], b[0], b[1], w, col)


def bez(p0, p1, p2, p3, w, col, n=42):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    path(pts, w, col)


def ring(cx, cy, rx, ry, w, col):
    pts = [(cx + rx * math.cos(2 * math.pi * i / 72),
            cy + ry * math.sin(2 * math.pi * i / 72)) for i in range(72)]
    pts.append(pts[0])
    path(pts, w, col)


def arc(cx, cy, rx, ry, a0, a1, w, col):
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / 40),
            cy + ry * math.sin(a0 + (a1 - a0) * i / 40)) for i in range(41)]
    path(pts, w, col)


def rrect(x, y, w, h, r, col):
    rect(x + r, y, w - 2 * r, h, col)
    rect(x, y + r, w, h - 2 * r, col)
    for cx, cy in [(x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)]:
        circ(cx, cy, r, col)


def grad(y0, y1, c0, c1):
    a = [int(c0[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(c1[i:i + 2], 16) for i in (0, 2, 4)]
    for yy in range(int(y0 * SS), int(y1 * SS)):
        t = (yy / SS - y0) / (y1 - y0)
        span(yy, 0, S - 1,
             bytes(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))


def save(pathname):
    out = bytearray()
    for y in range(W):
        out.append(0)
        r0 = (2 * y) * S * 3
        r1 = (2 * y + 1) * S * 3
        for x in range(W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            out += bytes((
                (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) // 4,
                (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) // 4,
                (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) // 4))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(out), 9)) +
           chunk(b"IEND", b""))
    folder = os.path.dirname(pathname)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(pathname, "wb") as fh:
        fh.write(png)
    print("wrote", pathname, len(png), "bytes")


# ---------------------------------------------------------------- palette
INK = C("3a2418")
WALL0, WALL1 = "ffe3b3", "ffc98a"
WOOD = C("a05a2c")
WOOD_D = C("7c421d")
CREAM = C("fff6e8")
SHIBA = C("e8862e")
SHIBA_D = C("c96a1a")
APRON = C("0e7c7b")
APRON_D = C("0a5e5d")
RED = C("e63946")
PINK = C("ff8fab")
COFFEE = C("7a4322")
FOAM = C("f3d9ae")
MILK = C("ffffff")
STEEL = C("cfd8dc")
STEEL_D = C("90a4ae")
SUN = C("ffd23f")
LEAF = C("2fa84f")


def cafe():
    grad(0, 1024, WALL0, WALL1)
    # back shelf with cups and jars
    rect(36, 302, 176, 18, WOOD_D)
    for x, col in [(56, RED), (132, APRON)]:
        poly([(x, 302), (x + 58, 302), (x + 50, 250), (x + 8, 250)], INK)
        poly([(x + 6, 296), (x + 52, 296), (x + 46, 256), (x + 12, 256)], col)
        arc(x + 62, 274, 17, 17, -1.2, 1.2, 9, INK)
    # menu board: chalk shapes only, no lettering to get wrong
    rrect(636, 64, 332, 216, 18, INK)
    rrect(650, 78, 304, 188, 12, C("2e4a3f"))
    circ(724, 140, 34, CREAM)                       # chalk cup icon
    arc(724, 132, 34, 20, 0, math.pi, 8, CREAM)
    arc(762, 140, 16, 16, -1.2, 1.2, 7, CREAM)
    for i, w in enumerate((150, 190, 120)):
        rect(796, 112 + i * 34, w, 13, C("cfe8d8"))
    for i, w in enumerate((240, 180)):
        rect(682, 204 + i * 32, w, 12, C("9fc8ae"))
    # racing wall clock: hands nearly together, sprint o'clock
    circ(560, 150, 72, INK)
    circ(560, 150, 62, CREAM)
    for i in range(12):
        a = 2 * math.pi * i / 12
        line(560 + 48 * math.cos(a), 150 + 48 * math.sin(a),
             560 + 56 * math.cos(a), 150 + 56 * math.sin(a), 6, INK)
    line(560, 150, 560, 104, 10, INK)
    line(560, 150, 592, 122, 8, RED)
    circ(560, 150, 9, RED)
    # hanging lamps with warm glow
    for cx in (124,):
        line(cx, 0, cx, 74, 8, INK)
        circ(cx, 128, 74, C("ffe9a8"))
        poly([(cx - 58, 116), (cx + 58, 116), (cx + 26, 66), (cx - 26, 66)],
             INK)
        poly([(cx - 50, 110), (cx + 50, 110), (cx + 22, 72), (cx - 22, 72)],
             RED)
        circ(cx, 122, 17, SUN)
def counter():
    # counter across the bottom, occluding the barista's lower body
    rect(0, 796, 1024, 228, WOOD)
    rect(0, 796, 1024, 30, WOOD_D)
    for x in range(64, 1024, 128):
        rect(x, 826, 7, 198, WOOD_D)
    ell(512, 812, 560, 26, C("c47f35"))


def steam(cx, cy, s, col):
    bez((cx, cy), (cx - 26 * s, cy - 44 * s), (cx + 26 * s, cy - 84 * s),
        (cx - 6 * s, cy - 128 * s), 13 * s, col)


def big_cup():
    """Foreground cup receiving the pour, rosetta blooming in the foam."""
    cx, cy = 648, 700
    # saucer
    ell(cx, cy + 118, 215, 42, INK)
    ell(cx, cy + 112, 205, 38, CREAM)
    ell(cx, cy + 110, 140, 25, C("e8dcc4"))
    # cup body, big and red
    poly([(cx - 168, cy - 58), (cx + 168, cy - 58), (cx + 128, cy + 108),
          (cx - 128, cy + 108)], INK)
    poly([(cx - 158, cy - 58), (cx + 158, cy - 58), (cx + 120, cy + 100),
          (cx - 120, cy + 100)], RED)
    poly([(cx - 158, cy - 58), (cx - 84, cy - 58), (cx - 66, cy + 100),
          (cx - 120, cy + 100)], C("c22a38"))
    # handle
    arc(cx + 178, cy + 22, 58, 64, -1.25, 1.25, 30, INK)
    arc(cx + 178, cy + 22, 58, 64, -1.25, 1.25, 19, RED)
    # coffee surface
    ell(cx, cy - 58, 168, 52, INK)
    ell(cx, cy - 60, 158, 46, COFFEE)
    # rosetta latte art: stacked foam leaves down a stem, heart on top
    line(cx, cy - 96, cx, cy - 26, 9, FOAM)
    for i in range(5):
        y = cy - 88 + i * 15
        wdt = 108 - i * 17
        for sx in (-1, 1):
            bez((cx, y + 12), (cx + sx * wdt * 0.6, y + 10),
                (cx + sx * wdt, y - 6), (cx + sx * wdt * 0.82, y - 14),
                11, FOAM)
    # heart crowning the rosetta where the stream lands
    hx, hy = cx, cy - 98
    circ(hx - 17, hy, 19, MILK)
    circ(hx + 17, hy, 19, MILK)
    poly([(hx - 34, hy + 6), (hx + 34, hy + 6), (hx, hy + 44)], MILK)
    # foam dots + crema ring
    ring(cx, cy - 60, 140, 38, 7, C("a06a38"))
    for dx, dy in [(-104, -44), (108, -50), (-78, -84), (86, -82)]:
        circ(cx + dx, cy + dy, 8, FOAM)
    steam(cx - 96, cy - 96, 0.85, C("ffffff"))
    steam(cx + 104, cy - 92, 0.7, C("ffffff"))
    return cx, cy - 104        # where the milk stream lands


def shiba():
    """The barista: huge head, apron, cap, pouring paw raised high.
    Concentration is doing all the comedy - narrowed eyes fixed on
    the stream, tongue poking out, sweat drops flying off."""
    cx = 352
    # body behind the counter, apron over a cream shirt
    ell(cx, 700, 205, 235, INK)
    ell(cx, 700, 195, 225, CREAM)
    poly([(cx - 128, 560), (cx + 128, 560), (cx + 158, 850), (cx - 158, 850)],
         INK)
    poly([(cx - 118, 568), (cx + 118, 568), (cx + 148, 850), (cx - 148, 850)],
         APRON)
    poly([(cx - 118, 568), (cx - 52, 568), (cx - 66, 850), (cx - 148, 850)],
         APRON_D)
    # apron pocket with a spoon + towel over the shoulder
    rrect(cx - 62, 742, 124, 86, 14, APRON_D)
    line(cx + 34, 742, cx + 58, 692, 13, STEEL)
    ell(cx + 62, 682, 17, 24, STEEL, 0.4)
    poly([(cx + 128, 540), (cx + 196, 576), (cx + 168, 700), (cx + 116, 660)],
         C("ffffff"))
    poly([(cx + 128, 540), (cx + 196, 576), (cx + 186, 622), (cx + 122, 592)],
         RED)
    # neck strap + chest badge (paw shape, no lettering)
    line(cx - 84, 500, cx - 60, 572, 17, APRON_D)
    line(cx + 84, 500, cx + 60, 572, 17, APRON_D)
    circ(cx, 640, 30, SUN)
    circ(cx, 648, 14, APRON_D)
    for dx, dy in [(-19, -14), (-7, -21), (7, -21), (19, -14)]:
        circ(cx + dx, 648 + dy, 7, APRON_D)

    # steadying paw flat on the counter by the saucer
    line(cx + 168, 700, 486, 800, 66, INK)
    line(cx + 168, 700, 486, 800, 55, SHIBA)
    ell(498, 808, 52, 30, CREAM, 0.25)
    for dx in (-22, 0, 22):
        line(498 + dx, 790, 506 + dx, 818, 6, INK)

    # head
    hy = 368
    for sx in (-1, 1):                          # triangular shiba ears
        poly([(cx + sx * 78, hy - 108), (cx + sx * 168, hy - 238),
              (cx + sx * 188, hy - 66)], INK)
        poly([(cx + sx * 86, hy - 104), (cx + sx * 161, hy - 222),
              (cx + sx * 178, hy - 72)], SHIBA)
        poly([(cx + sx * 108, hy - 108), (cx + sx * 152, hy - 196),
              (cx + sx * 162, hy - 88)], PINK)
    circ(cx, hy, 172, INK)
    circ(cx, hy, 163, SHIBA)
    # cream cheeks + muzzle (the shiba "urajiro" mask)
    ell(cx - 96, hy + 78, 74, 66, CREAM)
    ell(cx + 96, hy + 78, 74, 66, CREAM)
    ell(cx, hy + 92, 92, 66, CREAM)
    # cream brow dots, angled down in fierce focus
    for sx in (-1, 1):
        ell(cx + sx * 74, hy - 78, 30, 17, CREAM, sx * 0.45)
    # narrowed eyes locked down-right on the milk stream
    for sx in (-1, 1):
        ell(cx + sx * 72, hy - 26, 30, 20, CREAM)
        circ(cx + sx * 72 + 11, hy - 18, 13, INK)
        circ(cx + sx * 72 + 15, hy - 24, 4.5, CREAM)
        line(cx + sx * 40, hy - 48, cx + sx * 104, hy - 34, 13, INK)
    # nose + tongue poking out the side in concentration
    ell(cx + 6, hy + 58, 27, 19, INK)
    circ(cx - 3, hy + 51, 7, CREAM)
    arc(cx - 26, hy + 74, 30, 20, 0.1 * math.pi, 0.9 * math.pi, 8, INK)
    poly([(cx + 34, hy + 84), (cx + 86, hy + 104), (cx + 62, hy + 142),
          (cx + 24, hy + 112)], PINK)
    ell(cx + 66, hy + 122, 22, 15, PINK, 0.6)
    line(cx + 44, hy + 100, cx + 66, hy + 128, 6, C("e56b8c"))
    ell(cx - 128, hy + 58, 30, 19, PINK)        # effort blush
    # barista cap worn backwards-ish, brim over one ear
    arc(cx, hy - 96, 148, 92, math.pi * 1.04, math.pi * 1.96, 62, APRON)
    arc(cx, hy - 96, 148, 92, math.pi * 1.04, math.pi * 1.96, 62, APRON)
    circ(cx, hy - 186, 17, SUN)
    # sweat drops flying off the effort
    for dx, dy, s in [(-196, -70, 1.0), (198, -96, 1.15), (216, -10, 0.85),
                      (-214, 26, 0.8)]:
        px, py = cx + dx, hy + dy
        poly([(px, py - 30 * s), (px + 17 * s, py + 8 * s),
              (px - 17 * s, py + 8 * s)], C("4fc3f7"))
        circ(px, py + 10 * s, 17 * s, C("4fc3f7"))
        circ(px - 6 * s, py + 4 * s, 5 * s, CREAM)


def pouring_arm(land_x, land_y):
    """Raised paw tipping a steel pitcher; a thin, perfect milk
    stream falls exactly onto the rosetta heart.  Speed lines and
    frozen droplets sell the sprint."""
    # speed lines behind the arm
    for i, (y, x0, x1) in enumerate([(318, 796, 896), (362, 812, 926),
                                      (406, 800, 888)]):
        line(x0, y, x1, y - 14, 11, RED if i == 1 else SUN)
    # arm reaching up-right from the shoulder
    line(500, 612, 596, 452, 72, INK)
    line(500, 612, 596, 452, 60, SHIBA)
    line(500, 612, 540, 540, 64, CREAM)         # rolled sleeve
    # pitcher, tipped hard toward the cup
    px, py, tilt = 640, 408, 0.85

    def R(x, y):
        return (px + x * math.cos(tilt) - y * math.sin(tilt),
                py + x * math.sin(tilt) + y * math.cos(tilt))
    poly([R(-66, -78), R(66, -78), R(52, 84), R(-52, 84)], INK)
    poly([R(-58, -78), R(58, -78), R(45, 76), R(-45, 76)], STEEL)
    poly([R(-58, -78), R(-14, -78), R(-8, 76), R(-45, 76)], STEEL_D)
    # spout lip + milk surface about to pour
    poly([R(40, -78), R(96, -104), R(66, -52)], INK)
    poly([R(44, -76), R(88, -98), R(64, -56)], STEEL)
    mx, my = R(6, -78)
    ell(mx, my, 62, 20, MILK, tilt)
    # handle gripped by the paw
    hx, hy = R(-72, -6)
    arc(hx, hy, 40, 52, 1.9, 4.4, 20, INK)
    arc(hx, hy, 40, 52, 1.9, 4.4, 12, STEEL_D)
    circ(596, 452, 44, INK)
    circ(596, 452, 38, SHIBA)
    for dx, dy in [(-26, -22), (0, -32), (26, -20)]:
        circ(596 + dx, 452 + dy, 15, SHIBA_D)
    ell(606, 466, 24, 17, CREAM, 0.5)
    # THE stream: thin, straight, landing dead centre on the heart
    sx, sy = R(88, -96)
    bez((sx, sy), (sx + 26, sy + 70), (land_x + 8, land_y - 90),
        (land_x, land_y), 13, MILK)
    bez((sx, sy), (sx + 26, sy + 70), (land_x + 8, land_y - 90),
        (land_x, land_y), 6, C("e3f2fd"))
    # frozen splash droplets around the landing point
    for dx, dy, r in [(-44, -26, 9), (40, -34, 8), (-24, -52, 7),
                      (58, -8, 7), (-62, -4, 6)]:
        circ(land_x + dx, land_y + dy, r, MILK)
    # a second, empty cup already waiting its turn + service bell
    poly([(58, 756), (152, 756), (136, 818), (74, 818)], INK)
    poly([(66, 756), (144, 756), (130, 812), (80, 812)], APRON)
    ell(105, 756, 47, 15, INK)
    ell(105, 754, 40, 12, CREAM)
    arc(152, 782, 24, 26, -1.25, 1.25, 13, INK)
    steam(105, 738, 0.5, C("ffffff"))
    ell(938, 820, 58, 16, INK)
    arc(938, 820, 48, 44, math.pi, 2 * math.pi, 32, SUN)
    circ(938, 770, 11, RED)


def scene():
    cafe()
    shiba()
    counter()
    land_x, land_y = big_cup()
    pouring_arm(land_x, land_y)


if __name__ == "__main__":
    scene()
    save(os.environ.get("ENTRY_OUT", "/output/entry.png"))
