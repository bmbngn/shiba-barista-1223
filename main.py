# SPDX-License-Identifier: MIT
"""HE POURED HIMSELF - a shiba barista latte-art self-portrait, pure stdlib.

Composition (total redesign, not a variant of the tongue-out rosetta):
the focused shiba barista pours from a dramatic height and the latte
art in the giant foreground cup is a perfect foam portrait of the shiba
itself - pointy ears, cream muzzle, closed happy eyes. Banner: "HE
POURED HIMSELF". Cafe teal, hanging lamps, menu board, steam heart.

Renderer: scanline shape fills on a 2x supersampled RGB framebuffer,
box-downsampled to 1024x1024 and written as a zlib PNG. No PIL, no assets.
"""

import math
import os
import struct
import zlib

SS = 2
W = H = 1024
SW, SH = W * SS, H * SS
px = bytearray(SW * SH * 3)


def _span(x0, x1, y, c, a=255):
    if y < 0 or y >= SH:
        return
    x0 = max(0, int(x0))
    x1 = min(SW - 1, int(x1))
    if x1 < x0:
        return
    base = (y * SW + x0) * 3
    n = x1 - x0 + 1
    if a >= 255:
        px[base:base + n * 3] = bytes(c) * n
    else:
        ia = 255 - a
        for i in range(n):
            j = base + i * 3
            px[j] = (c[0] * a + px[j] * ia) // 255
            px[j + 1] = (c[1] * a + px[j + 1] * ia) // 255
            px[j + 2] = (c[2] * a + px[j + 2] * ia) // 255


def rect(x, y, w, h, c, a=255):
    for yy in range(int(y * SS), int((y + h) * SS)):
        _span(x * SS, (x + w) * SS - 1, yy, c, a)


def ellipse(cx, cy, rx, ry, c, a=255):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    for yy in range(int(cy - ry), int(cy + ry) + 1):
        t = (yy - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _span(cx - dx, cx + dx, yy, c, a)


def poly(points, c, a=255):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(xs[i], xs[i + 1], yy, c, a)


def rellipse(cx, cy, rx, ry, deg, c, a=255):
    """Rotated ellipse as a filled polygon."""
    th = math.radians(deg)
    pts = []
    for i in range(48):
        t = 2 * math.pi * i / 48
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + ex * math.cos(th) - ey * math.sin(th),
                    cy + ex * math.sin(th) + ey * math.cos(th)))
    poly(pts, c, a)


def line(x1, y1, x2, y2, w, c, a=255):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 2))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, w / 2, c, a)


def arc(cx, cy, rx, ry, start, end, w, c, a=255):
    steps = max(8, int(abs(end - start) * max(rx, ry) / 220))
    prev = None
    for i in range(steps + 1):
        t = math.radians(start + (end - start) * i / steps)
        p = (cx + rx * math.cos(t), cy + ry * math.sin(t))
        if prev:
            line(prev[0], prev[1], p[0], p[1], w, c, a)
        prev = p


def star(cx, cy, r, c, a=255):
    pts = []
    for i in range(10):
        t = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(t), cy + rr * math.sin(t)))
    poly(pts, c, a)


FONT = {
    'A': ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    'B': ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    'C': ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    'D': ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    'E': ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    'F': ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    'G': ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    'H': ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    'I': ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    'L': ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    'M': ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    'N': ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    'O': ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    'P': ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    'R': ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    'S': ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    'T': ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    'U': ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    'W': ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    'X': ("10001", "01010", "00100", "00100", "00100", "01010", "10001"),
    '.': ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    ' ': ("00000",) * 7,
}


def text(cx, cy, s, scale, c, shadow=None):
    w = len(s) * 6 * scale - scale
    x = cx - w / 2
    y = cy - 7 * scale / 2
    for ch in s:
        glyph = FONT[ch]
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == '1':
                    if shadow:
                        rect(x + col * scale + 3, y + row * scale + 3,
                             scale, scale, shadow)
                    rect(x + col * scale, y + row * scale, scale, scale, c)
        x += 6 * scale


# palette - saturated cafe teal against shiba orange, almost no near-black
TEAL_T, TEAL_B = (18, 122, 134), (12, 84, 102)
CREAM = (255, 243, 214)
ORANGE = (232, 132, 44)
ORANGE_D = (196, 98, 30)
BROWN = (110, 62, 28)
DARK = (52, 32, 22)
RED = (206, 52, 52)
PINK = (244, 140, 140)
COFFEE = (122, 72, 36)
COFFEE_D = (92, 50, 24)
FOAM = (255, 238, 204)
SILVER = (200, 210, 220)
SILVER_D = (138, 152, 166)


def background():
    for y in range(H):
        t = y / H
        c = tuple(int(TEAL_T[i] + (TEAL_B[i] - TEAL_T[i]) * t)
                  for i in range(3))
        rect(0, y, W, 1, c)
    # arched cafe window glow behind the barista
    ellipse(512, 430, 360, 360, (255, 214, 150), 90)
    ellipse(512, 430, 300, 300, (255, 226, 170), 80)
    # hanging lamps
    for lx in (120, 904):
        line(lx, 0, lx, 120, 8, DARK)
        poly([(lx - 62, 196), (lx + 62, 196), (lx + 30, 118), (lx - 30, 118)],
             (255, 170, 60))
        ellipse(lx, 202, 34, 16, (255, 236, 170))
        ellipse(lx, 240, 70, 40, (255, 220, 140), 70)
    # menu board, right
    rect(806, 300, 188, 252, BROWN)
    rect(820, 314, 160, 224, (38, 58, 60))
    text(900, 348, "MENU", 5, CREAM)
    for i, lw in enumerate((118, 92, 126, 84, 108)):
        rect(838, 392 + i * 30, lw, 9, CREAM, 190)
        ellipse(962, 396 + i * 30, 8, 8, (255, 196, 80))
    # shelf with jars, left
    rect(28, 470, 190, 14, BROWN)
    for jx, jc in ((62, (255, 196, 80)), (122, (240, 120, 90)),
                   (182, (150, 210, 190))):
        rect(jx - 24, 404, 48, 66, jc)
        rect(jx - 26, 392, 52, 14, BROWN)
        ellipse(jx, 438, 13, 16, COFFEE_D)
    rect(28, 640, 190, 14, BROWN)
    for jx in (70, 140):
        ellipse(jx, 612, 34, 28, CREAM)
        arc(jx + 38, 612, 16, 18, -80, 80, 8, CREAM)


def banner():
    rect(66, 34, 892, 100, DARK)
    rect(56, 24, 892, 100, CREAM)
    rect(56, 24, 892, 10, RED)
    rect(56, 114, 892, 10, RED)
    text(512, 76, "HE POURED HIMSELF", 8, (16, 96, 110),
         shadow=(255, 214, 150))


def shiba():
    # pointy ears
    poly([(300, 330), (330, 150), (452, 262)], ORANGE_D)
    poly([(724, 330), (694, 150), (572, 262)], ORANGE_D)
    poly([(332, 306), (348, 202), (424, 272)], PINK)
    poly([(692, 306), (676, 202), (600, 272)], PINK)
    # torso: shirt + apron behind the giant cup
    poly([(330, 760), (360, 560), (664, 560), (694, 760)], (36, 84, 110))
    poly([(402, 760), (424, 600), (600, 600), (622, 760)], CREAM)
    line(424, 600, 470, 540, 16, CREAM)
    line(600, 600, 554, 540, 16, CREAM)
    poly([(462, 548), (562, 548), (512, 624)], RED)      # neckerchief
    ellipse(512, 700, 46, 34, (255, 226, 188))           # apron pocket
    ellipse(512, 692, 16, 20, COFFEE_D)                  # bean on pocket
    arc(512, 692, 8, 18, -70, 70, 4, FOAM)
    # head - big, orange, filling the frame
    ellipse(512, 404, 234, 206, ORANGE_D)
    ellipse(512, 394, 226, 200, ORANGE)
    ellipse(428, 302, 112, 64, (248, 168, 84), 160)
    # cream cheeks + muzzle (the shiba mask)
    ellipse(396, 478, 104, 82, FOAM)
    ellipse(628, 478, 104, 82, FOAM)
    ellipse(512, 500, 118, 84, FOAM)
    ellipse(512, 470, 44, 30, DARK)
    ellipse(496, 458, 14, 9, (255, 255, 255), 200)
    arc(512, 500, 40, 30, 20, 160, 7, DARK)              # focused little mouth
    # eyes locked down on the pour, brows knitted in concentration
    for ex in (420, 604):
        ellipse(ex, 392, 40, 46, (255, 255, 255))
        ellipse(ex, 410, 19, 22, DARK)
        ellipse(ex - 6, 400, 6, 6, (255, 255, 255))
        line(ex - 44, 336, ex + 30, 352, 11, BROWN)
    ellipse(340, 482, 38, 22, PINK, 130)
    ellipse(684, 482, 38, 22, PINK, 130)
    # barista headband with a coffee-bean badge
    arc(512, 398, 230, 204, 202, 338, 24, (16, 96, 110))
    ellipse(512, 208, 34, 34, RED)
    ellipse(512, 208, 15, 19, FOAM)
    arc(512, 208, 7, 17, -70, 70, 4, RED)


def pour_and_cup():
    # counter
    rect(0, 884, W, 140, (146, 88, 48))
    rect(0, 884, W, 14, (178, 116, 66))
    for xx in range(60, W, 150):
        line(xx, 920, xx + 90, 920, 6, (122, 70, 36), 160)
    # left paw steadying the saucer
    line(360, 700, 262, 856, 62, ORANGE)
    # giant cup, foreground centre
    ellipse(512, 952, 378, 60, SILVER_D)                 # saucer shade
    ellipse(512, 942, 372, 60, (255, 252, 246))
    arc(842, 856, 62, 56, -78, 78, 34, SILVER_D)         # handle shade
    arc(838, 852, 62, 56, -78, 78, 26, (255, 252, 246))
    poly([(188, 758), (836, 758), (778, 962), (246, 962)], SILVER_D)
    poly([(196, 762), (828, 762), (772, 958), (252, 958)], (255, 252, 246))
    poly([(196, 762), (828, 762), (816, 830), (208, 830)], RED)
    text(512, 902, "EXTRA FOAM", 6, RED)
    # coffee surface
    ellipse(512, 762, 316, 104, COFFEE_D)
    ellipse(512, 758, 300, 96, COFFEE)
    # THE latte art: a foam portrait of the shiba himself
    poly([(404, 742), (420, 668), (478, 716)], FOAM)     # foam ears
    poly([(620, 742), (604, 668), (546, 716)], FOAM)
    ellipse(512, 766, 132, 74, FOAM)                     # foam face
    ellipse(512, 792, 62, 34, (255, 248, 230))           # foam muzzle
    arc(462, 752, 26, 16, 15, 165, 8, COFFEE_D)          # closed happy eyes
    arc(562, 752, 26, 16, 15, 165, 8, COFFEE_D)
    ellipse(512, 784, 20, 13, COFFEE_D)                  # foam nose
    arc(512, 792, 26, 16, 20, 160, 6, COFFEE_D)
    ellipse(420, 786, 22, 12, PINK, 170)                 # foam blush
    ellipse(604, 786, 22, 12, PINK, 170)
    ellipse(512, 716, 17, 17, RED)                       # foam headband badge
    # right arm + tilted steel pitcher, pouring from a dramatic height
    line(668, 672, 792, 590, 62, ORANGE)
    ellipse(822, 596, 50, 46, ORANGE)                    # paw behind the jug
    arc(896, 598, 38, 54, -80, 80, 17, SILVER_D)         # pitcher handle
    poly([(748, 500), (886, 536), (868, 682), (762, 668)], SILVER_D)
    poly([(756, 510), (878, 544), (860, 672), (768, 658)], SILVER)
    poly([(756, 510), (878, 544), (872, 588), (762, 556)], (226, 233, 240))
    poly([(756, 510), (692, 552), (764, 580)], SILVER)   # spout
    poly([(756, 510), (692, 552), (726, 548)], SILVER_D)
    ellipse(858, 668, 30, 24, ORANGE)                    # paw heel under jug
    # the milk stream, arcing down into the portrait
    pts = [(700, 556), (664, 614), (618, 672), (566, 720), (528, 748)]
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], 13,
             (255, 252, 246))
    for dx, dy in ((688, 596), (642, 650), (592, 700)):
        ellipse(dx, dy, 8, 11, (255, 252, 246))
    star(650, 612, 17, (255, 236, 150))
    star(574, 686, 13, (255, 236, 150))
    # steam curls + a steam heart over the cup
    for sx, sy, sr in ((292, 700, 17), (272, 644, 22), (296, 584, 27)):
        ellipse(sx, sy, sr, sr * 0.72, (255, 255, 255), 120)
    ellipse(226, 906, 56, 42, ORANGE)                    # paw on saucer edge
    for tx in (-32, 0, 32):
        ellipse(226 + tx, 878, 15, 17, FOAM)
    ellipse(226, 914, 18, 14, PINK)
    # scattered beans on the counter
    for bx, by, ba in ((120, 962, 24), (186, 986, -30), (852, 970, 40),
                       (920, 946, -18), (96, 1000, 60)):
        rellipse(bx, by, 24, 16, ba, COFFEE_D)
        arc(bx, by, 12, 8, -70, 70, 4, FOAM, 200)


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * SW * 3
        r1 = (2 * y + 1) * SW * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = (y * W + x) * 3
            out[j] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) // 4
            out[j + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) // 4
            out[j + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) // 4
    return out


def write_png(path, rgb):
    raw = b''.join(b'\x00' + bytes(rgb[y * W * 3:(y + 1) * W * 3])
                   for y in range(H))

    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data
                + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))

    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(raw, 9))
           + chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)
    return len(png)


def validate(path, rgb, size):
    assert size <= 1048576, f'PNG {size} bytes over 1 MiB gate'
    with open(path, 'rb') as f:
        head = f.read(24)
    assert head[:8] == b'\x89PNG\r\n\x1a\n'
    w, h = struct.unpack('>II', head[16:24])
    assert (w, h) == (1024, 1024), f'dimensions {w}x{h}'
    saturated = sum(1 for i in range(0, len(rgb), 3 * 7)
                    if max(rgb[i:i + 3]) - min(rgb[i:i + 3]) > 80)
    frac = saturated / (len(rgb) // 21)
    assert frac > 0.30, f'saturated fraction {frac:.2f} too pale'
    print(f'PASS {path}: {w}x{h}, {size} bytes, saturated {frac:.2f}')


def main():
    background()
    shiba()
    pour_and_cup()
    banner()
    rgb = downsample()
    out = os.environ.get('OUTPUT_PATH', '/output/entry.png')
    try:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        size = write_png(out, rgb)
    except OSError:
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           'entry.png')
        size = write_png(out, rgb)
    validate(out, rgb, size)


if __name__ == '__main__':
    main()
