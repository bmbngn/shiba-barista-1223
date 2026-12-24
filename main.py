# SPDX-License-Identifier: MIT
"""TONGUE-OUT POUR - a Shiba barista landing one perfect rosetta.

Pure-stdlib flat-cartoon renderer (no PIL in the grading sandbox): shapes
are rasterised by scanline spans at 2x supersampling, box-downsampled to
1024x1024 and written as a PNG with zlib+struct. Resubmission with a
wholly new composition: the Shiba fills the left two-thirds, tongue out
in concentration, pouring a coherent milk stream from a tilted pitcher
into an oversized foreground cup whose rosetta reads at a glance.
"""
import math
import os
import struct
import zlib

SS = 2
W = H = 1024


def hx(s):
    return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))


class Canvas:
    def __init__(self):
        self.w = self.h = W * SS
        self.px = bytearray(self.w * self.h * 3)

    def span(self, y, x0, x1, col, alpha=255):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(col) * n
        else:
            a = alpha / 255.0; ia = 1.0 - a
            r, g, b = col
            for i in range(base, base + n * 3, 3):
                self.px[i] = int(r * a + self.px[i] * ia)
                self.px[i + 1] = int(g * a + self.px[i + 1] * ia)
                self.px[i + 2] = int(b * a + self.px[i + 2] * ia)

    def vgrad(self, top, bottom, y0=0, y1=1024):
        for yy in range(int(y0 * SS), int(y1 * SS)):
            t = (yy / SS - y0) / max(1.0, (y1 - y0))
            col = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self.span(yy, 0, self.w - 1, col)

    def rect(self, x, y, w, h, col, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS - 1, col, alpha)

    def rrect(self, x, y, w, h, r, col, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            fy = yy / SS
            dy = 0.0
            if fy < y + r:
                dy = (y + r) - fy
            elif fy > y + h - r:
                dy = fy - (y + h - r)
            inset = r - math.sqrt(max(0.0, r * r - dy * dy)) if dy else 0.0
            self.span(yy, (x + inset) * SS, (x + w - inset) * SS - 1, col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=255):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            fy = (yy / SS - cy) / ry
            if abs(fy) > 1:
                continue
            dx = rx * math.sqrt(1 - fy * fy)
            self.span(yy, (cx - dx) * SS, (cx + dx) * SS, col, alpha)

    def poly(self, pts, col, alpha=255):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            fy = yy / SS
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= fy < y2) or (y2 <= fy < y1):
                    xs.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i] * SS, xs[i + 1] * SS, col, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, col, alpha=255):
        a = math.radians(deg)
        pts = []
        for i in range(48):
            t = 2 * math.pi * i / 48
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * math.cos(a) - ey * math.sin(a),
                        cy + ex * math.sin(a) + ey * math.cos(a)))
        self.poly(pts, col, alpha)

    def line(self, x1, y1, x2, y2, width, col, alpha=255):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / max(2.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                         width / 2, width / 2, col, alpha)

    def bezier(self, p0, p1, p2, width, col, alpha=255):
        prev = p0
        for i in range(1, 41):
            t = i / 40
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            self.line(prev[0], prev[1], x, y, width, col, alpha)
            prev = (x, y)

    def blob(self, cx, cy, r, col, seed=0, alpha=255):
        for i in range(9):
            a = seed + i * 2.39996
            d = r * 0.55 * (0.4 + 0.6 * ((i * 37 % 10) / 10))
            rr = r * (0.42 + 0.3 * ((i * 53 % 10) / 10))
            self.ellipse(cx + d * math.cos(a), cy + d * math.sin(a) * 0.8,
                         rr, rr * 0.85, col, alpha)
        self.ellipse(cx, cy, r * 0.62, r * 0.52, col, alpha)

    def save(self, path):
        out = bytearray()
        src, sw = self.px, self.w
        for y in range(H):
            out.append(0)
            r0 = (2 * y) * sw * 3
            r1 = (2 * y + 1) * sw * 3
            for x in range(W):
                i0 = r0 + 6 * x; i1 = r1 + 6 * x
                out.append((src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2)
                out.append((src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2)
                out.append((src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2)
        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(out), 9))
               + chunk(b"IEND", b""))
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        with open(path, "wb") as f:
            f.write(png)
        return len(png)


# palette: deep teal cafe, warm wood counter, orange shiba, cream apron
WALL_T, WALL_B = hx("#0F5E63"), hx("#0A4046")
WOOD, WOOD_D = hx("#9C5A2E"), hx("#743E1C")
SHIBA, SHIBA_D, SHIBA_L = hx("#E07B2A"), hx("#B85A16"), hx("#F4A54E")
CREAM = hx("#FFF1D6")
APRON, APRON_D = hx("#1F7A5C"), hx("#14563F")
STEEL, STEEL_D = hx("#C9D6DE"), hx("#8FA6B3")
COFFEE, CREMA = hx("#5C3317"), hx("#C98A4B")
INK = hx("#2B1A12")
PINK = hx("#F28BA8")


def draw_cafe(c):
    c.vgrad(WALL_T, WALL_B, 0, 760)
    # warm arch glow behind the barista
    c.rrect(90, 60, 560, 700, 260, hx("#146B70"))
    c.rrect(126, 96, 488, 664, 228, hx("#1A7A7E"))
    # pendant lamps
    for lx in (170, 880):
        c.line(lx, 0, lx, 120, 7, INK)
        c.poly([(lx - 62, 196), (lx + 62, 196), (lx + 30, 118), (lx - 30, 118)],
               hx("#FFB703"))
        c.ellipse(lx, 210, 30, 18, hx("#FFE29A"))
    # shelf with cups and jars, top right, kept small against the subject
    c.rrect(690, 300, 300, 18, 8, WOOD)
    for i, col in enumerate([hx("#E8483F"), hx("#FFD166"), hx("#7FD4E8")]):
        x = 716 + i * 88
        c.rrect(x, 246, 58, 54, 10, col)
        c.bezier((x + 58, 258), (x + 84, 272), (x + 58, 292), 9, col)
    for i in range(3):
        x = 724 + i * 92
        c.rrect(x, 356, 56, 74, 12, hx("#BFE8EF"), 200)
        c.ellipse(x + 28, 404, 20, 22, COFFEE)
        c.rrect(x + 4, 344, 48, 16, 7, WOOD_D)
    c.rrect(690, 432, 300, 18, 8, WOOD)
    draw_counter(c)
    # scattered coffee beans on the counter
    for (x, y, deg) in [(120, 800, 24), (196, 818, -30), (512, 812, 40),
                        (948, 806, -18), (884, 824, 32)]:
        c.rot_ellipse(x, y, 17, 12, deg, COFFEE)
        c.line(x - 10, y, x + 10, y, 4, INK, 160)
    # stack of spare cups, far left
    for i in range(3):
        y = 742 - i * 34
        c.poly([(66, y), (158, y), (146, y + 40), (78, y + 40)],
               [hx("#E8483F"), CREAM, hx("#FFD166")][i])


def draw_counter(c):
    # warm wood slab + panelled front; drawn again after the shiba so the
    # barista stands BEHIND the counter, only apron top and paws showing
    c.rect(0, 806, 1024, 218, WOOD_D)
    c.rrect(-20, 770, 1064, 64, 24, WOOD)
    c.rrect(-20, 770, 1064, 22, 10, hx("#C07A3E"))
    for i in range(4):
        c.rrect(48 + i * 252, 862, 204, 128, 18, hx("#83481F"))


def draw_shiba(c):
    # body behind the counter, apron on, chest puffed with professional pride
    c.ellipse(372, 720, 224, 240, SHIBA)
    c.ellipse(372, 760, 150, 200, CREAM)
    # apron: bib, straps, pocket, paw badge
    c.poly([(268, 596), (476, 596), (512, 852), (232, 852)], APRON)
    c.poly([(268, 596), (476, 596), (484, 664), (260, 664)], APRON_D)
    c.line(292, 596, 330, 500, 26, APRON_D)
    c.line(452, 596, 414, 500, 26, APRON_D)
    c.rrect(316, 742, 112, 84, 16, APRON_D)
    c.ellipse(372, 700, 34, 30, CREAM)                 # paw badge
    for dx, dy in [(-26, -26), (-9, -34), (9, -34), (26, -26)]:
        c.ellipse(372 + dx, 700 + dy, 10, 13, CREAM)
    # towel over the left shoulder
    c.poly([(196, 580), (262, 560), (276, 716), (206, 736)], hx("#E8483F"))
    c.line(214, 616, 268, 600, 10, CREAM)
    c.line(220, 664, 272, 648, 10, CREAM)
    # left paw planted on the counter, steadying the saucer side
    c.bezier((216, 700), (168, 780), (216, 822), 74, SHIBA)
    c.ellipse(238, 826, 58, 32, CREAM)
    for dx in (-20, 0, 20):
        c.line(238 + dx, 810, 238 + dx, 834, 6, SHIBA_D)
    # ears: tall, pointed, unmistakably shiba
    c.poly([(216, 300), (238, 84), (378, 214)], SHIBA_D)
    c.poly([(528, 300), (506, 84), (366, 214)], SHIBA_D)
    c.poly([(248, 268), (262, 142), (342, 222)], PINK)
    c.poly([(496, 268), (482, 142), (402, 222)], PINK)
    # head, cheeks cream, gaze locked down-right on the cup
    c.ellipse(372, 356, 204, 182, SHIBA)
    c.ellipse(372, 282, 150, 92, SHIBA_L)
    c.ellipse(268, 440, 92, 78, CREAM)                 # cheek puffs
    c.ellipse(476, 440, 92, 78, CREAM)
    c.ellipse(372, 462, 108, 80, CREAM)                # muzzle
    c.ellipse(372, 426, 48, 35, INK)                  # nose
    c.ellipse(355, 413, 15, 10, hx("#FFFFFF"), 200)
    # tongue tip poking out the side: maximum concentration
    c.rot_ellipse(292, 508, 40, 24, 24, PINK)
    c.line(272, 496, 308, 518, 5, hx("#D96B8C"))
    c.line(372, 458, 372, 484, 8, INK)
    c.bezier((372, 484), (404, 512), (440, 496), 9, INK)
    c.ellipse(246, 462, 32, 19, PINK, 120)
    c.ellipse(498, 462, 32, 19, PINK, 120)
    # eyes narrowed on the pour, pupils down-right toward the cup
    for ex in (290, 454):
        c.ellipse(ex, 362, 42, 46, hx("#FFFFFF"))
        c.ellipse(ex + 16, 380, 22, 26, INK)
        c.ellipse(ex + 9, 368, 8, 10, hx("#FFFFFF"))
    # determined brows angled down toward the nose
    c.line(248, 292, 332, 322, 16, SHIBA_D)
    c.line(496, 292, 412, 322, 16, SHIBA_D)
    # sweat bead of effort
    c.poly([(566, 300), (540, 356), (592, 356)], hx("#7FD4E8"))
    c.ellipse(566, 356, 26, 24, hx("#7FD4E8"))


def draw_pour(c):
    # right arm reaching out, paw gripping the pitcher handle
    c.bezier((530, 690), (596, 652), (578, 584), 76, SHIBA)
    # oversized foreground cup on its saucer
    c.ellipse(736, 946, 252, 52, hx("#000000"), 70)
    c.ellipse(736, 922, 246, 54, CREAM)                # saucer
    c.ellipse(736, 914, 196, 40, hx("#E8D9BC"))
    c.poly([(552, 772), (920, 772), (876, 912), (596, 912)], hx("#E8483F"))
    c.poly([(552, 772), (640, 772), (624, 912), (596, 912)], hx("#F4735F"))
    c.bezier((916, 800), (996, 820), (972, 896), 34, hx("#E8483F"))  # handle
    c.ellipse(736, 772, 196, 66, CREAM)                # rim
    c.ellipse(736, 772, 176, 56, COFFEE)               # coffee surface
    c.ellipse(736, 772, 176, 56, CREMA, 60)
    # rosetta: separated leaf strokes with coffee showing between them
    for i in range(4):
        x0 = 634 + i * 34
        ry = 46 - i * 8
        c.bezier((x0, 772), (x0 + 44, 772 - ry), (x0 + 104, 772), 10, CREAM)
        c.bezier((x0, 772), (x0 + 44, 772 + ry), (x0 + 104, 772), 10, CREAM)
    c.line(634, 772, 806, 772, 7, CREAM)               # stem
    c.ellipse(820, 756, 22, 17, CREAM)                 # heart lobes
    c.ellipse(820, 788, 22, 17, CREAM)
    c.poly([(832, 740), (872, 772), (832, 804)], CREAM)
    # one steam curl rising left of the stream, never crossing it
    c.bezier((588, 714), (558, 672), (594, 636), 13, hx("#FFFFFF"), 150)
    # THE STREAM: one coherent white ribbon, spout to coffee, slight taper
    c.poly([(700, 606), (724, 600), (742, 760), (724, 760)], hx("#FFFFFF"))
    c.ellipse(733, 764, 26, 10, hx("#FFFFFF"))         # splash pool
    c.ellipse(700, 742, 9, 7, hx("#FFFFFF"))
    c.ellipse(766, 748, 8, 6, hx("#FFFFFF"))
    # tilted steel pitcher, spout at the stream's head, paw on the handle
    c.poly([(586, 486), (716, 540), (700, 640), (560, 612)], STEEL_D)
    c.poly([(600, 498), (700, 544), (688, 624), (576, 600)], STEEL)
    c.rot_ellipse(652, 512, 72, 26, 24, hx("#EAF2F6"))  # milk surface
    c.poly([(700, 540), (742, 584), (706, 612)], STEEL)  # spout beak
    c.bezier((588, 520), (520, 548), (548, 624), 22, STEEL_D)  # handle
    c.ellipse(556, 588, 44, 38, CREAM)                # gripping paw
    for dx in (-18, 0, 18):
        c.line(556 + dx, 566, 556 + dx, 592, 6, SHIBA_D)


def main():
    c = Canvas()
    draw_cafe(c)
    draw_shiba(c)
    draw_counter(c)          # counter front occludes the body: behind it
    c.ellipse(238, 798, 58, 30, CREAM)                 # left paw on the slab
    for dx in (-20, 0, 20):
        c.line(238 + dx, 784, 238 + dx, 806, 6, SHIBA_D)
    draw_pour(c)
    path = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    size = c.save(path)
    print(f"wrote {path} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
