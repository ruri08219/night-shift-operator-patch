#!/usr/bin/env python3
"""Night Shift Operator: retro-futuristic mission patch.

Draws one original illustration card for an autonomous night-shift
AI operator as a round mission patch: a cream robot operator with a
single visor eye and a crescent-tipped antenna, an orange orbit ring
crossing the visor with a teal satellite and its fading trail, a
dark city skyline with lit windows below, and
block lettering (NIGHT SHIFT / OPERATOR / 03:00) inside a stitched
orange patch ring on deep navy.

The drawing is done by a small pure-stdlib rasterizer: supersampled
scanline fills for circles, rings, polygons and thick lines, plus a
block-letter font built from rectangles, so the lettering is crisp
and correctly spelled by construction and the emblem stays readable
at sleeve-patch size. The result is written to /output/entry.png
(1024x1024) and then verified against the competition gate: a whole
PNG (signature, IHDR, full chunk CRC walk, terminating IEND), at
most 1 MiB and at most 1024 by 1024 pixels.

Standard library only.
"""

import math
import os
import struct
import sys
import zlib

SS = 3                 # supersampling factor
W = H = 1024
SW, SH = W * SS, H * SS
OUTPUT_DIR = "/output"
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "entry.png")
MAX_BYTES = 1_048_576
MAX_DIMENSION = 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

NAVY = (11, 29, 58)
CREAM = (242, 232, 207)
ORANGE = (255, 122, 41)
TEAL = (46, 196, 182)
RED = (230, 57, 70)
INK = (8, 16, 32)
PAPER = (236, 228, 208)


class Canvas:
    def __init__(self, bg):
        self.px = bytearray(SW * SH * 3)
        r, g, b = bg
        for i in range(0, len(self.px), 3):
            self.px[i] = r
            self.px[i + 1] = g
            self.px[i + 2] = b

    def _span(self, y, x0, x1, col):
        if y < 0 or y >= SH:
            return
        x0 = max(0, int(x0))
        x1 = min(SW - 1, int(x1))
        if x1 < x0:
            return
        base = (y * SW + x0) * 3
        n = (x1 - x0 + 1) * 3
        self.px[base:base + n] = bytes(col) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, col):
        x, y, w, h = x * SS, y * SS, w * SS, h * SS
        for yy in range(int(y), int(y + h)):
            self._span(yy, x, x + w - 1, col)

    def circle(self, cx, cy, r, col):
        cx, cy, r = cx * SS, cy * SS, r * SS
        for yy in range(int(cy - r), int(cy + r) + 1):
            dy = yy - cy
            dx = math.sqrt(max(0.0, r * r - dy * dy))
            self._span(yy, cx - dx, cx + dx, col)

    def ellipse_ring(self, cx, cy, rx, ry, thick, col, tilt=0.0):
        cx, cy, rx, ry, thick = cx * SS, cy * SS, rx * SS, ry * SS, thick * SS
        ct, st = math.cos(tilt), math.sin(tilt)
        R = int(max(rx, ry) + thick + 2)
        for yy in range(int(cy - R), int(cy + R) + 1):
            for xx in range(int(cx - R), int(cx + R) + 1):
                dx, dy = xx - cx, yy - cy
                u = dx * ct + dy * st
                v = -dx * st + dy * ct
                d = math.sqrt((u / rx) ** 2 + (v / ry) ** 2)
                edge = abs(d - 1.0) * min(rx, ry)
                if edge <= thick / 2:
                    self._span(yy, xx, xx, col)

    def polygon(self, pts, col):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, nodes[i], nodes[i + 1], col)

    def line(self, x1, y1, x2, y2, thick, col):
        x1, y1, x2, y2, thick = x1 * SS, y1 * SS, x2 * SS, y2 * SS, thick * SS
        length = max(1, int(math.hypot(x2 - x1, y2 - y1)))
        r = thick / 2
        for i in range(length + 1):
            t = i / length
            cx, cy = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            for yy in range(int(cy - r), int(cy + r) + 1):
                dy = yy - cy
                dx = math.sqrt(max(0.0, r * r - dy * dy))
                self._span(yy, cx - dx, cx + dx, col)

    def crescent(self, cx, cy, r, off, col, bg):
        self.circle(cx, cy, r, col)
        self.circle(cx + off, cy - off * 0.35, r * 0.82, bg)

    def star4(self, cx, cy, r, col):
        pts = []
        for k in range(8):
            ang = math.pi / 4 * k - math.pi / 2
            rad = r if k % 2 == 0 else r * 0.22
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        self.polygon(pts, col)

    def png_bytes(self):
        # box-downsample SSxSS -> 1024x1024
        out = bytearray(W * H * 3)
        for y in range(H):
            for x in range(W):
                r = g = b = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * SW + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        r += self.px[i]
                        g += self.px[i + 1]
                        b += self.px[i + 2]
                o = (y * W + x) * 3
                n = SS * SS
                out[o] = r // n
                out[o + 1] = g // n
                out[o + 2] = b // n
        raw = bytearray()
        stride = W * 3
        for y in range(H):
            raw.append(0)
            raw += out[y * stride:(y + 1) * stride]
        comp = zlib.compress(bytes(raw), 9)

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            c += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
            return c

        png = PNG_SIGNATURE
        png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
        png += chunk(b"IDAT", comp)
        png += chunk(b"IEND", b"")
        return png


# Block-letter font on a 5x7 grid; each glyph = list of (x, y, w, h) rects.
FONT = {
    "A": [(1, 0, 3, 1), (0, 1, 1, 6), (4, 1, 1, 6), (1, 3, 3, 1)],
    "E": [(0, 0, 5, 1), (0, 1, 1, 5), (1, 3, 3, 1), (0, 6, 5, 1)],
    "F": [(0, 0, 5, 1), (0, 1, 1, 6), (1, 3, 3, 1)],
    "G": [(1, 0, 3, 1), (0, 1, 1, 5), (1, 6, 3, 1), (4, 3, 1, 3), (3, 3, 1, 1)],
    "H": [(0, 0, 1, 7), (4, 0, 1, 7), (1, 3, 3, 1)],
    "I": [(1, 0, 3, 1), (2, 1, 1, 5), (1, 6, 3, 1)],
    "N": [(0, 0, 1, 7), (4, 0, 1, 7), (1, 1, 1, 2), (2, 2, 1, 2), (3, 4, 1, 2)],
    "O": [(1, 0, 3, 1), (0, 1, 1, 5), (4, 1, 1, 5), (1, 6, 3, 1)],
    "P": [(0, 0, 1, 7), (1, 0, 3, 1), (4, 1, 1, 2), (1, 3, 3, 1)],
    "R": [(0, 0, 1, 7), (1, 0, 3, 1), (4, 1, 1, 2), (1, 3, 3, 1), (3, 4, 1, 1), (4, 5, 1, 2)],
    "S": [(1, 0, 3, 1), (0, 1, 1, 2), (1, 3, 3, 1), (4, 4, 1, 2), (1, 6, 3, 1), (4, 1, 1, 1), (0, 5, 1, 1)],
    "T": [(0, 0, 5, 1), (2, 1, 1, 6)],
    "0": [(1, 0, 3, 1), (0, 1, 1, 5), (4, 1, 1, 5), (1, 6, 3, 1), (2, 2, 1, 3)],
    "3": [(1, 0, 3, 1), (4, 1, 1, 2), (2, 3, 2, 1), (4, 4, 1, 2), (1, 6, 3, 1)],
    ":": [(2, 1, 1, 1), (2, 5, 1, 1)],
    " ": [],
}


def draw_text(cv, s, cx, y, u, col):
    x = cx - (len(s) * 6 * u - u) / 2
    for ch in s:
        for gx, gy, gw, gh in FONT[ch]:
            cv.rect(x + gx * u, y + gy * u, gw * u, gh * u, col)
        x += 6 * u


def draw_patch():
    """Operator-eye-over-city-grid: round patch, robot head, orbit ring."""
    cv = Canvas(PAPER)
    cx = cy = 512
    # stitched patch edge
    cv.circle(cx, cy, 478, INK)
    cv.circle(cx, cy, 462, ORANGE)
    cv.circle(cx, cy, 438, NAVY)
    for k in range(48):
        a = 2 * math.pi * k / 48
        cv.circle(cx + 450 * math.cos(a), cy + 450 * math.sin(a), 5, CREAM)
    # stars
    for sx, sy, sr in [(300, 250, 16), (720, 230, 13), (250, 420, 11),
                       (780, 430, 15), (660, 320, 9), (350, 340, 9)]:
        cv.star4(sx, sy, sr, CREAM)
    # orbit ring behind head
    cv.ellipse_ring(cx, 470, 300, 105, 14, ORANGE, tilt=-0.32)
    # operator head silhouette
    cv.rect(392, 300, 240, 210, CREAM)          # head block
    cv.rect(392, 300, 240, 26, TEAL)            # brow band
    cv.rect(412, 360, 200, 62, NAVY)            # visor
    cv.circle(512, 391, 26, ORANGE)             # single operator eye
    cv.circle(512, 391, 11, CREAM)
    cv.rect(472, 452, 80, 12, NAVY)             # mouth grille
    cv.rect(472, 472, 80, 8, NAVY)
    cv.rect(362, 380, 30, 70, TEAL)             # ear pods
    cv.rect(632, 380, 30, 70, TEAL)
    cv.line(512, 300, 512, 252, 12, CREAM)      # antenna
    cv.crescent(512, 224, 30, 14, ORANGE, NAVY)  # crescent tip
    # orbit ring front arc (over head bottom)
    cv.ellipse_ring(cx, 470, 300, 105, 14, ORANGE, tilt=-0.32)
    cv.circle(788, 384, 17, TEAL)               # orbit satellite dot
    cv.circle(788, 384, 7, CREAM)               # satellite core highlight
    # fading trail behind the satellite, along the ring's tilt
    for tx, ty, tr in [(748, 398, 6), (714, 410, 5), (684, 420, 4)]:
        cv.circle(tx, ty, tr, TEAL)
    # neck + shoulders
    cv.rect(472, 510, 80, 26, TEAL)
    cv.polygon([(360, 610), (430, 536), (594, 536), (664, 610)], CREAM)
    cv.circle(512, 578, 24, TEAL)               # chest-light halo ring
    cv.circle(512, 578, 17, RED)                # chest light
    cv.circle(506, 572, 5, CREAM)               # chest-light glint
    # city grid skyline
    sky = [(196, 700), (196, 640), (240, 640), (240, 668), (286, 668),
           (286, 618), (330, 618), (330, 656), (380, 656), (380, 630),
           (430, 630), (430, 700)]
    cv.polygon(sky, INK)
    sky2 = [(594, 700), (594, 634), (644, 634), (644, 664), (694, 664),
            (694, 616), (740, 616), (740, 652), (828, 652), (828, 700)]
    cv.polygon(sky2, INK)
    for wx, wy in [(215, 660), (300, 640), (355, 675), (610, 655),
                   (710, 640), (770, 672), (800, 672)]:
        cv.rect(wx, wy, 12, 12, ORANGE)
    cv.rect(196, 700, 632, 10, TEAL)
    # lettering (kept inside the patch circle)
    draw_text(cv, "NIGHT SHIFT", cx, 148, 8, CREAM)
    draw_text(cv, "OPERATOR", cx, 742, 13, CREAM)
    cv.rect(332, 846, 360, 6, ORANGE)
    draw_text(cv, "03:00", cx, 864, 7, TEAL)
    return cv


def validate_png(data):
    """Check the gate: whole PNG, <=1 MiB, <=1024x1024. Return (w, h)."""
    if len(data) > MAX_BYTES:
        raise ValueError("PNG is %d bytes, over the 1 MiB cap" % len(data))
    if data[:8] != PNG_SIGNATURE:
        raise ValueError("not a PNG file: bad signature")
    if len(data) < 33:
        raise ValueError("not a PNG file: too short for IHDR")
    offset = 8
    width = height = None
    seen_iend = False
    while offset < len(data):
        if offset + 12 > len(data):
            raise ValueError("truncated PNG: chunk header cut off at %d" % offset)
        (length,) = struct.unpack(">I", data[offset:offset + 4])
        chunk_type = data[offset + 4:offset + 8]
        if offset + 12 + length > len(data):
            raise ValueError("truncated PNG: %s chunk overruns file" % chunk_type)
        stored = struct.unpack(">I", data[offset + 8 + length:offset + 12 + length])[0]
        computed = zlib.crc32(chunk_type)
        computed = zlib.crc32(data[offset + 8:offset + 8 + length], computed)
        if stored != computed & 0xFFFFFFFF:
            raise ValueError("corrupt PNG: %s chunk CRC mismatch" % chunk_type)
        if width is None:
            if chunk_type != b"IHDR" or length != 13:
                raise ValueError("not a PNG file: first chunk is not IHDR")
            width, height = struct.unpack(">II", data[offset + 8:offset + 16])
        if chunk_type == b"IEND":
            if length != 0:
                raise ValueError("corrupt PNG: IEND length is not zero")
            seen_iend = True
            offset += 12 + length
            break
        offset += 12 + length
    if not seen_iend:
        raise ValueError("truncated PNG: no IEND chunk")
    if offset != len(data):
        raise ValueError("corrupt PNG: trailing bytes after IEND")
    if width > MAX_DIMENSION or height > MAX_DIMENSION:
        raise ValueError("PNG is %dx%d, over the 1024 cap" % (width, height))
    return width, height


def main():
    png = draw_patch().png_bytes()
    width, height = validate_png(png)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUTPUT_PATH, "wb") as f:
        f.write(png)
    with open(OUTPUT_PATH, "rb") as f:
        written = f.read()
    if written != png:
        raise ValueError("written file differs from the drawn PNG")
    print("wrote %s (%dx%d, %d bytes)" % (OUTPUT_PATH, width, height, len(png)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
