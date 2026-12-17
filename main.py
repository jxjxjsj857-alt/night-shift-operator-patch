#!/usr/bin/env python3
"""Night Shift Operator - retro-futuristic mission patch.

Pure-stdlib procedural illustration: a small supersampled rasteriser draws
the patch (robot operator, crescent moon, orbit ring, ribbon lettering)
and a stdlib PNG encoder writes /output/entry.png at 1024x1024.
"""
import math
import os
import struct
import zlib

SIZE = 1024
SS = 2  # supersampling factor, downscaled for clean edges

# --- palette: mid-century screen print on deep night navy -----------------
INK = (10, 14, 38)        # outer ground
NAVY = (16, 24, 64)       # patch sky, top
NAVY2 = (24, 52, 96)      # patch sky, horizon
CREAM = (246, 234, 200)
PAPER = (252, 246, 224)
ORANGE = (240, 118, 44)
RED = (208, 64, 48)
GOLD = (244, 178, 64)
TEAL = (36, 164, 168)
CYAN = (120, 232, 240)
DARK = (12, 18, 44)       # silhouettes / visor
STEEL = (70, 96, 140)


class Canvas:
    def __init__(self, size, ss):
        self.size = size
        self.ss = ss
        self.w = size * ss
        self.px = bytearray(self.w * self.w * 3)

    def _set(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.w:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(color)

    def fill(self, color):
        row = bytes(color) * self.w
        for y in range(self.w):
            i = y * self.w * 3
            self.px[i:i + len(row)] = row

    def rect(self, x, y, w, h, color):
        s = self.ss
        x0, y0 = int(x * s), int(y * s)
        x1, y1 = int((x + w) * s), int((y + h) * s)
        seg = bytes(color) * max(0, x1 - x0)
        for yy in range(max(0, y0), min(self.w, y1)):
            i = (yy * self.w + max(0, x0)) * 3
            self.px[i:i + len(seg)] = seg

    def circle(self, cx, cy, r, color):
        s = self.ss
        for yy in range(int((cy - r) * s), int((cy + r) * s) + 1):
            dy = yy / s - cy
            half = math.sqrt(max(0.0, r * r - dy * dy))
            self.rect(cx - half, yy / s, half * 2, 1 / s, color)

    def ring(self, cx, cy, r, width, color, a0=None, a1=None):
        s = self.ss
        outer = r + width / 2
        for yy in range(int((cy - outer) * s), int((cy + outer) * s) + 1):
            for xx in range(int((cx - outer) * s), int((cx + outer) * s) + 1):
                dx, dy = xx / s - cx, yy / s - cy
                d = math.hypot(dx, dy)
                if abs(d - r) <= width / 2:
                    if a0 is not None:
                        ang = math.degrees(math.atan2(dy, dx)) % 360
                        if not (a0 <= ang <= a1):
                            continue
                    self._set(xx, yy, color)

    def ellipse_ring(self, cx, cy, rx, ry, width, color, rot_deg,
                     a0=None, a1=None):
        s = self.ss
        rot = math.radians(rot_deg)
        cosr, sinr = math.cos(rot), math.sin(rot)
        bound = max(rx, ry) + width
        for yy in range(int((cy - bound) * s), int((cy + bound) * s) + 1):
            for xx in range(int((cx - bound) * s), int((cx + bound) * s) + 1):
                dx, dy = xx / s - cx, yy / s - cy
                u = dx * cosr + dy * sinr
                v = -dx * sinr + dy * cosr
                t = math.hypot(u / rx, v / ry)
                if abs(t - 1.0) * min(rx, ry) <= width / 2:
                    if a0 is not None:
                        ang = math.degrees(math.atan2(v / ry, u / rx)) % 360
                        if not (a0 <= ang <= a1):
                            continue
                    self._set(xx, yy, color)

    def polygon(self, points, color):
        s = self.ss
        ys = [p[1] for p in points]
        for yy in range(int(min(ys) * s), int(max(ys) * s) + 1):
            y = yy / s
            nodes = []
            for i in range(len(points)):
                x1, y1 = points[i]
                x2, y2 = points[(i + 1) % len(points)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.rect(nodes[i], y, nodes[i + 1] - nodes[i], 1 / s, color)

    def line(self, x1, y1, x2, y2, width, color):
        s = self.ss
        pad = width / 2 + 1
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy or 1.0
        for yy in range(int((min(y1, y2) - pad) * s),
                        int((max(y1, y2) + pad) * s) + 1):
            for xx in range(int((min(x1, x2) - pad) * s),
                            int((max(x1, x2) + pad) * s) + 1):
                px_, py_ = xx / s, yy / s
                t = max(0.0, min(1.0, ((px_ - x1) * dx + (py_ - y1) * dy)
                                 / length2))
                if math.hypot(px_ - (x1 + t * dx),
                              py_ - (y1 + t * dy)) <= width / 2:
                    self._set(xx, yy, color)

    def rounded_rect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    def star4(self, cx, cy, r, color):
        """Four-point sparkle star."""
        k = r * 0.22
        self.polygon([(cx, cy - r), (cx + k, cy - k), (cx + r, cy),
                      (cx + k, cy + k), (cx, cy + r), (cx - k, cy + k),
                      (cx - r, cy), (cx - k, cy - k)], color)

    def downscale(self):
        """Box-downscale the supersampled buffer to SIZE x SIZE bytes."""
        s, w = self.ss, self.w
        out = bytearray(self.size * self.size * 3)
        area = s * s
        for y in range(self.size):
            for x in range(self.size):
                acc = [0, 0, 0]
                for dy in range(s):
                    base = ((y * s + dy) * w + x * s) * 3
                    for dx in range(s):
                        i = base + dx * 3
                        acc[0] += self.px[i]
                        acc[1] += self.px[i + 1]
                        acc[2] += self.px[i + 2]
                o = (y * self.size + x) * 3
                out[o] = acc[0] // area
                out[o + 1] = acc[1] // area
                out[o + 2] = acc[2] // area
        return bytes(out)


# --- 5x7 block lettering ---------------------------------------------------
GLYPHS = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["###..", "#..#.", "#...#", "#...#", "#...#", "#..#.", "###.."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "X": ["#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "0": [".###.", "#..##", "#.#.#", "##..#", "#...#", "#...#", ".###."],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["#####", "...#.", "..#..", "...#.", "....#", "#...#", ".###."],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    "5": ["#####", "#....", "####.", "....#", "....#", "#...#", ".###."],
    "6": ["..#..", ".#...", "#....", "####.", "#...#", "#...#", ".###."],
    "7": ["#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."],
    "8": [".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."],
    "9": [".###.", "#...#", "#...#", ".####", "....#", "...#.", ".#..."],
    ":": [".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."],
    "-": [".....", ".....", ".....", "#####", ".....", ".....", "....."],
    "/": ["....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    " ": ["....."] * 7,
}


def text_width(text, unit):
    return len(text) * 6 * unit - unit


def draw_text(cv, text, cx, top, height, color):
    """Centred block lettering; height is the cap height in pixels."""
    unit = height / 7.0
    x = cx - text_width(text, unit) / 2
    for ch in text:
        glyph = GLYPHS[ch]
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == "#":
                    cv.rect(x + col * unit, top + row * unit,
                            unit * 0.94, unit * 0.94, color)
        x += 6 * unit


def draw_arc_text(cv, text, cx, cy, radius, height, color, flip=False):
    """Block lettering bent along a circular arc (mission-patch style).

    Letters sit on the top arc with their tops pointing outward; with
    flip=True they sit on the bottom arc, still reading left to right.
    """
    unit = height / 7.0
    step = 6 * unit / radius  # radians per character
    start = -step * (len(text) - 1) / 2
    for n, ch in enumerate(text):
        theta = (-math.pi / 2 if not flip else math.pi / 2) + \
            (start + n * step) * (1 if not flip else -1)
        radial = (math.cos(theta), math.sin(theta))
        tangent = (-math.sin(theta), math.cos(theta))
        if flip:
            tangent = (-tangent[0], -tangent[1])
        for row in range(7):
            for col in range(5):
                if GLYPHS[ch][row][col] != "#":
                    continue
                along = (col - 2) * unit
                out = (3 - row) * unit * (1 if not flip else -1)
                px_ = cx + (radius + out) * radial[0] + along * tangent[0]
                py_ = cy + (radius + out) * radial[1] + along * tangent[1]
                h = unit * 0.47
                corners = []
                for du, dv in ((-h, -h), (h, -h), (h, h), (-h, h)):
                    corners.append((px_ + du * tangent[0] + dv * radial[0],
                                    py_ + du * tangent[1] + dv * radial[1]))
                cv.polygon(corners, color)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw_patch(cv):
    cx = cy = SIZE / 2
    cv.fill(INK)

    # faint halftone dots in the corners, screen-print texture
    for gy in range(36, SIZE, 52):
        for gx in range(36 + (26 if (gy // 52) % 2 else 0), SIZE, 52):
            if math.hypot(gx - cx, gy - cy) > 486:
                cv.circle(gx, gy, 4, (28, 36, 78))

    # patch body: cream rim, orange ring, navy sky with a soft gradient
    cv.circle(cx, cy, 478, CREAM)
    cv.circle(cx, cy, 462, ORANGE)
    cv.circle(cx, cy, 438, NAVY)
    for y in range(74, 950):
        t = (y - 74) / 876
        half = math.sqrt(max(0.0, 438 ** 2 - (y - cy) ** 2))
        cv.rect(cx - half, y, half * 2, 1.2, lerp(NAVY, NAVY2, t))

    # stitched dashes around the rim
    for i in range(72):
        a = math.radians(i * 5)
        if i % 2 == 0:
            cv.circle(cx + 470 * math.cos(a), cy + 470 * math.sin(a),
                      3.4, INK)

    # stars in the sky
    stars = [(210, 250, 13), (300, 176, 9), (724, 196, 12), (812, 300, 9),
             (168, 420, 9), (856, 470, 11), (250, 640, 8), (790, 660, 8),
             (648, 140, 8), (392, 138, 8), (150, 560, 7), (880, 590, 7)]
    for sx, sy, sr in stars:
        cv.star4(sx, sy, sr, CREAM)
    for sx, sy in [(260, 330), (760, 390), (190, 720), (840, 730),
                   (560, 120), (450, 700), (700, 760), (330, 760)]:
        cv.circle(sx, sy, 4, GOLD)

    # big crescent moon cradling the operator from the upper left
    cv.circle(308, 402, 172, GOLD)
    cv.circle(308, 402, 172 - 13, CREAM)
    cv.circle(376, 364, 147, NAVY)
    # re-tint the bite to the local sky gradient, top rows only matter
    for y in range(190, 500):
        t = (y - 74) / 876
        dy = y - 364
        if abs(dy) < 147:
            half = math.sqrt(147 ** 2 - dy ** 2)
            cv.rect(376 - half, y, half * 2, 1.2, lerp(NAVY, NAVY2, t))

    # retro horizon stripes behind the console
    stripe_cols = [RED, ORANGE, GOLD, TEAL]
    for i, col in enumerate(stripe_cols):
        y = 668 + i * 26
        half = math.sqrt(max(0.0, 438 ** 2 - (y - cy) ** 2)) - 6
        cv.rect(cx - half, y, half * 2, 15, col)

    # orbit swoosh around the helmet, with a small satellite
    cv.ellipse_ring(cx, 452, 336, 112, 9, TEAL, -16, a0=8, a1=196)
    cv.ellipse_ring(cx, 452, 336, 112, 9, TEAL, -16, a0=232, a1=352)

    # --- the operator ------------------------------------------------------
    # shoulders / jacket silhouette
    cv.polygon([(300, 812), (330, 668), (420, 616), (604, 616),
                (694, 668), (724, 812)], TEAL)
    cv.polygon([(300, 812), (330, 668), (420, 616), (470, 616),
                (440, 812)], (28, 132, 140))
    # collar and chest light
    cv.polygon([(452, 612), (572, 612), (512, 690)], DARK)
    cv.circle(512, 716, 30, CREAM)
    cv.circle(512, 716, 21, ORANGE)
    cv.star4(512, 716, 13, CREAM)
    # epaulettes along the shoulder slope
    cv.line(348, 682, 428, 634, 14, GOLD)
    cv.line(676, 682, 596, 634, 14, GOLD)
    # chest name tag: always on duty
    cv.rounded_rect(366, 724, 96, 44, 8, DARK)
    draw_text(cv, "24/7", 414, 733, 28, CYAN)

    # neck
    cv.rect(476, 566, 72, 58, STEEL)
    for i in range(3):
        cv.rect(476, 578 + i * 16, 72, 6, DARK)

    # helmet dome
    cv.circle(512, 428, 168, CREAM)
    cv.circle(512, 428, 168, CREAM)
    cv.ring(512, 428, 168, 10, ORANGE)
    # dome highlight band
    cv.ring(512, 428, 146, 12, GOLD, a0=196, a1=296)

    # face visor
    cv.rounded_rect(396, 356, 232, 168, 74, DARK)
    cv.rounded_rect(396, 356, 232, 168, 74, DARK)
    # glowing eyes: calm, awake, on watch
    for ex in (462, 562):
        cv.circle(ex, 434, 27, CYAN)
        cv.circle(ex, 434, 27, CYAN)
        cv.circle(ex, 434, 13, PAPER)
    # small contented smile: awake, unbothered, on watch
    cv.ring(512, 472, 30, 9, CYAN, a0=28, a1=152)
    # cheek lights
    cv.circle(428, 486, 9, ORANGE)
    cv.circle(596, 486, 9, ORANGE)

    # headset ear cups + microphone boom (night-shift gear)
    for ex in (344, 680):
        cv.rounded_rect(ex - 30, 404, 60, 104, 26, ORANGE)
        cv.rounded_rect(ex - 16, 428, 32, 56, 14, DARK)
        cv.circle(ex, 456, 9, GOLD)
    cv.line(680, 500, 622, 552, 13, DARK)
    cv.circle(614, 556, 15, DARK)
    cv.circle(614, 556, 7, RED)

    # antenna with a star beacon
    cv.line(512, 264, 512, 224, 12, CREAM)
    cv.star4(512, 208, 26, GOLD)
    cv.circle(512, 208, 8, ORANGE)

    # beacon star riding the orbit, upper right
    cv.star4(822, 326, 30, GOLD)
    cv.circle(822, 326, 9, ORANGE)
    cv.circle(822, 326, 4, CREAM)

    # coffee mug on the console, lower left: fuel for the shift
    cv.rounded_rect(188, 724, 74, 62, 10, CREAM)
    cv.ring(276, 755, 20, 10, CREAM, a0=300, a1=360)
    cv.ring(276, 755, 20, 10, CREAM, a0=0, a1=60)
    cv.rect(188, 724, 74, 14, ORANGE)
    cv.star4(225, 760, 13, ORANGE)
    for wx in (212, 240):
        cv.line(wx, 708, wx - 6, 690, 6, CYAN)
        cv.line(wx - 6, 690, wx + 3, 672, 6, CYAN)
        cv.line(wx + 3, 672, wx - 2, 656, 6, CYAN)

    # clock badge, lower right: 03:00, deep in the shift
    cv.circle(764, 748, 52, CREAM)
    cv.circle(764, 748, 42, DARK)
    for i in range(12):
        a = math.radians(i * 30)
        cv.circle(764 + 34 * math.cos(a), 748 + 34 * math.sin(a), 3, CREAM)
    cv.line(764, 748, 764, 716, 7, ORANGE)        # minute hand to 12
    cv.line(764, 748, 790, 748, 9, GOLD)          # hour hand to 3: 03:00
    cv.circle(764, 748, 7, CREAM)

    # --- lettering ---------------------------------------------------------
    draw_arc_text(cv, "NIGHT SHIFT", cx + 4, cy + 5, 374, 58, RED)
    draw_arc_text(cv, "NIGHT SHIFT", cx, cy, 374, 58, CREAM)
    cv.star4(232, 300, 14, GOLD)
    cv.star4(792, 452, 14, GOLD)

    # redraw the rim rings clean over anything that crossed them
    cv.ring(cx, cy, 470, 16, CREAM)
    cv.ring(cx, cy, 449, 12, ORANGE)
    for i in range(72):
        a = math.radians(i * 5)
        if i % 2 == 0:
            cv.circle(cx + 470 * math.cos(a), cy + 470 * math.sin(a),
                      3.4, INK)

    # bottom ribbon banner, laid over the rim like a sewn name tape
    cv.polygon([(202, 844), (822, 844), (862, 890), (822, 936),
                (202, 936), (162, 890)], RED)
    cv.polygon([(220, 857), (804, 857), (834, 890), (804, 923),
                (220, 923), (190, 890)], ORANGE)
    draw_text(cv, "OPERATOR", cx, 863, 54, DARK)


def write_png(path, size, rgb):
    raw = bytearray()
    stride = size * 3
    for y in range(size):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2,
                                         0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    cv = Canvas(SIZE, SS)
    draw_patch(cv)
    rgb = cv.downscale()
    try:
        os.makedirs("/output", exist_ok=True)
        path = "/output/entry.png"
        write_png(path, SIZE, rgb)
    except OSError:
        path = "entry.png"
        write_png(path, SIZE, rgb)
    print("wrote", path, os.path.getsize(path), "bytes")


if __name__ == "__main__":
    main()
