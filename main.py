#!/usr/bin/env python3
"""Night Shift Operator - a retro-futuristic mission patch.

Draws one original 1024x1024 emblem card for an autonomous night-shift
AI operator: a cream robot head with glowing gold eyes under a crescent
moon, swept by a coral orbit ring, inside a stitched circular patch with
arched "NIGHT SHIFT" lettering and an "OPERATOR" banner.

Pure Python 3 standard library only (math/os/struct/zlib): hand-written
scanline shapes, a stroke-built block letter font, 2x supersampling and
an own PNG writer. No image libraries, no network, deterministic output.
Writes /output/entry.png.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor
W = SIZE * SS        # working canvas edge

# --- limited retro palette -------------------------------------------------
CREAM = (242, 227, 193)    # warm paper ground
PAPER = (255, 243, 214)    # lightest cream (robot shell, lettering)
NAVY = (16, 42, 76)        # deep space navy (patch field)
INK = (10, 26, 48)         # darkest navy (outlines)
TEAL = (27, 122, 110)      # night-shift teal
CORAL = (228, 87, 46)      # hot accent
CORAL_DK = (178, 58, 30)   # banner fold shadow
GOLD = (242, 169, 59)      # moon / eye glow

buf = bytearray(W * W * 3)
_clip = None  # optional (cx, cy, r) circular clip, in design coordinates


def _span(y, x0, x1, color):
    """Fill one horizontal span on supersampled row y (design coords in)."""
    if y < 0 or y >= SIZE:
        return
    if _clip is not None:
        cx, cy, r = _clip
        dy = y - cy
        if abs(dy) > r:
            return
        dx = math.sqrt(r * r - dy * dy)
        x0 = max(x0, cx - dx)
        x1 = min(x1, cx + dx)
    xa = max(0, int(round(x0 * SS)))
    xb = min(W - 1, int(round(x1 * SS)))
    if xb < xa:
        return
    row = (y * SS) * W * 3
    seg = bytes(color) * (xb - xa + 1)
    for sy in range(SS):
        start = row + sy * W * 3 + xa * 3
        buf[start:start + len(seg)] = seg


def fill_rect(x0, y0, x1, y1, color):
    for y in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
        _span(y, x0, x1, color)


def fill_circle(cx, cy, r, color):
    for y in range(int(math.floor(cy - r)), int(math.ceil(cy + r)) + 1):
        dy = y - cy
        if abs(dy) <= r:
            dx = math.sqrt(r * r - dy * dy)
            _span(y, cx - dx, cx + dx, color)


def ring(cx, cy, r, thick, color):
    """Circle outline of the given stroke thickness (centred on r)."""
    ro, ri = r + thick / 2.0, r - thick / 2.0
    for y in range(int(math.floor(cy - ro)), int(math.ceil(cy + ro)) + 1):
        dy = y - cy
        if abs(dy) > ro:
            continue
        dxo = math.sqrt(ro * ro - dy * dy)
        if abs(dy) < ri:
            dxi = math.sqrt(ri * ri - dy * dy)
            _span(y, cx - dxo, cx - dxi, color)
            _span(y, cx + dxi, cx + dxo, color)
        else:
            _span(y, cx - dxo, cx + dxo, color)


def rounded_rect(x0, y0, x1, y1, rad, color):
    for y in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
        if y < y0 + rad:
            dy = (y0 + rad) - y
        elif y > y1 - rad:
            dy = y - (y1 - rad)
        else:
            dy = 0.0
        inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy)) if dy else 0.0
        _span(y, x0 + inset, x1 - inset, color)


def polygon(points, color):
    """Scanline-fill a simple polygon given in design coordinates."""
    ys = [p[1] for p in points]
    for y in range(int(math.floor(min(ys))), int(math.ceil(max(ys))) + 1):
        nodes = []
        n = len(points)
        for i in range(n):
            x_a, y_a = points[i]
            x_b, y_b = points[(i + 1) % n]
            if (y_a <= y < y_b) or (y_b <= y < y_a):
                nodes.append(x_a + (y - y_a) * (x_b - x_a) / (y_b - y_a))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _span(y, nodes[i], nodes[i + 1], color)


def capsule(x_a, y_a, x_b, y_b, thick, color):
    """Thick line segment with round caps."""
    r = thick / 2.0
    x0, x1 = min(x_a, x_b) - r, max(x_a, x_b) + r
    y0, y1 = min(y_a, y_b) - r, max(y_a, y_b) + r
    dx, dy = x_b - x_a, y_b - y_a
    length2 = dx * dx + dy * dy or 1.0
    for y in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
        # find the x-interval of this row within distance r of the segment
        lo = hi = None
        steps = max(2, int((x1 - x0) / 2.0))
        for i in range(steps + 1):
            x = x0 + (x1 - x0) * i / steps
            t = max(0.0, min(1.0, ((x - x_a) * dx + (y - y_a) * dy) / length2))
            px, py = x_a + t * dx, y_a + t * dy
            if (x - px) ** 2 + (y - py) ** 2 <= r * r:
                if lo is None:
                    lo = x
                hi = x
        if lo is not None:
            _span(y, lo, hi, color)


def polyline(points, thick, color, closed=False):
    pts = list(points)
    if closed:
        pts.append(pts[0])
    for i in range(len(pts) - 1):
        capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                thick, color)


def arc_points(cx, cy, r, a0_deg, a1_deg, steps=48):
    return [(cx + r * math.cos(math.radians(a0_deg + (a1_deg - a0_deg) * i / steps)),
             cy + r * math.sin(math.radians(a0_deg + (a1_deg - a0_deg) * i / steps)))
            for i in range(steps + 1)]


def sparkle(cx, cy, r, color):
    """Four-point retro star."""
    w = r * 0.22
    polygon([(cx, cy - r), (cx + w, cy - w), (cx + r, cy), (cx + w, cy + w),
             (cx, cy + r), (cx - w, cy + w), (cx - r, cy), (cx - w, cy - w)],
            color)


# --- stroke-built block letter font ---------------------------------------
# Each glyph: polylines on a 4-wide x 6-tall grid, y pointing down.
GLYPHS = {
    "A": [[(0, 6), (2, 0), (4, 6)], [(0.9, 4), (3.1, 4)]],
    "E": [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3), (3.2, 3)]],
    "F": [[(4, 0), (0, 0), (0, 6)], [(0, 3), (3.2, 3)]],
    "G": [[(4, 1.6), (3, 0.3), (1.2, 0.3), (0, 1.6), (0, 4.4),
           (1.2, 6), (3, 6), (4, 5), (4, 3.6), (2.4, 3.6)]],
    "H": [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    "I": [[(0.6, 0), (3.4, 0)], [(2, 0), (2, 6)], [(0.6, 6), (3.4, 6)]],
    "N": [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    "O": [[(1.2, 0), (2.8, 0), (4, 1.4), (4, 4.6), (2.8, 6), (1.2, 6),
           (0, 4.6), (0, 1.4), (1.2, 0)]],
    "P": [[(0, 6), (0, 0), (2.9, 0), (4, 1.1), (4, 2.4), (2.9, 3.4),
           (0, 3.4)]],
    "R": [[(0, 6), (0, 0), (2.9, 0), (4, 1.1), (4, 2.4), (2.9, 3.4),
           (0, 3.4)], [(2.2, 3.4), (4, 6)]],
    "S": [[(4, 1.2), (3, 0.2), (1.1, 0.2), (0, 1.3), (0.7, 2.7),
           (3.3, 3.4), (4, 4.7), (3, 6), (1, 6), (0, 4.9)]],
    "T": [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    "U": [[(0, 0), (0, 4.4), (1.2, 6), (2.8, 6), (4, 4.4), (4, 0)]],
    "0": [[(1.2, 0), (2.8, 0), (4, 1.4), (4, 4.6), (2.8, 6), (1.2, 6),
           (0, 4.6), (0, 1.4), (1.2, 0)]],
    "3": [[(0.4, 0.4), (2.8, 0), (4, 1.2), (3.4, 2.8), (1.8, 3)],
          [(1.8, 3), (3.4, 3.3), (4, 4.8), (2.8, 6), (0.4, 5.6)]],
    "7": [[(0, 0), (4, 0), (1.6, 6)]],
    ":": [],  # drawn as two dots below
    ".": [],
    " ": [],
}


def _glyph_strokes(ch, transform, thick, color):
    """Draw one glyph; transform(gx, gy) maps grid coords to design coords."""
    if ch == ":":
        for gy in (1.6, 4.4):
            x, y = transform(2, gy)
            fill_circle(x, y, thick * 0.62, color)
        return
    if ch == ".":
        x, y = transform(2, 5.6)
        fill_circle(x, y, thick * 0.62, color)
        return
    for stroke in GLYPHS[ch]:
        pts = [transform(gx, gy) for gx, gy in stroke]
        if len(pts) == 1:
            fill_circle(pts[0][0], pts[0][1], thick / 2.0, color)
        else:
            polyline(pts, thick, color)


def text_straight(text, cx, cy, height, color, thick=None):
    """Centred horizontal lettering, `height` = cap height in design px."""
    scale = height / 6.0
    advance = 4 * scale * 1.32
    thick = thick or height * 0.17
    total = advance * len(text) - (advance - 4 * scale)
    x_start = cx - total / 2.0
    for i, ch in enumerate(text):
        ox = x_start + i * advance
        _glyph_strokes(ch, lambda gx, gy, ox=ox: (ox + gx * scale,
                                                  cy - height / 2.0 + gy * scale),
                       thick, color)


def text_arc(text, cx, cy, radius, height, color, thick=None):
    """Lettering arched over the top of a circle, tops pointing outward."""
    scale = height / 6.0
    advance = 4 * scale * 1.2           # arc length per character
    thick = thick or height * 0.17
    step = advance / radius             # radians per character
    a_start = -math.pi / 2.0 - step * (len(text) - 1) / 2.0
    for i, ch in enumerate(text):
        a = a_start + i * step
        radial = (math.cos(a), math.sin(a))
        tangent = (-math.sin(a), math.cos(a))
        ccx, ccy = cx + radius * radial[0], cy + radius * radial[1]

        def transform(gx, gy, ccx=ccx, ccy=ccy, radial=radial,
                      tangent=tangent):
            along = (gx - 2) * scale
            out = (3 - gy) * scale
            return (ccx + tangent[0] * along + radial[0] * out,
                    ccy + tangent[1] * along + radial[1] * out)

        _glyph_strokes(ch, transform, thick, color)


# --- the patch --------------------------------------------------------------
def draw():
    global _clip
    cx = cy = SIZE / 2.0

    # warm paper ground + thin double frame
    fill_rect(0, 0, SIZE, SIZE, CREAM)
    for inset, thick in ((26, 7), (44, 3)):
        polyline([(inset, inset), (SIZE - inset, inset),
                  (SIZE - inset, SIZE - inset), (inset, SIZE - inset)],
                 thick, NAVY, closed=True)

    # patch body: coral rim, cream ring, navy field
    fill_circle(cx, cy, 460, CORAL)
    fill_circle(cx, cy, 440, PAPER)
    fill_circle(cx, cy, 418, NAVY)

    # ---- inside the navy field (clipped) ----
    _clip = (cx, cy, 418)

    # (no horizon stripes: the banner and unit line own the lower field,
    #  and stripes behind small lettering would hurt its legibility)

    # star field (kept clear of the arched lettering and the robot)
    for sx, sy, sr, col in ((196, 420, 17, PAPER), (238, 560, 12, GOLD),
                            (806, 560, 13, PAPER), (770, 672, 16, GOLD),
                            (252, 672, 13, PAPER), (168, 640, 10, TEAL),
                            (852, 640, 10, TEAL)):
        sparkle(sx, sy, sr, col)
    for sx, sy in ((300, 300), (724, 268), (180, 500), (844, 470),
                   (330, 716), (700, 724)):
        fill_circle(sx, sy, 6, PAPER)

    # big gold crescent moon peeking from behind the robot's head
    # (kept low and right so it never sits behind the arched lettering)
    fill_circle(690, 392, 112, GOLD)
    fill_circle(644, 360, 98, NAVY)

    # orbit ring, back half (front half redrawn over the robot below)
    orbit = []
    tilt = math.radians(-16)
    for i in range(129):
        t = 2 * math.pi * i / 128
        ex, ey = 428 * math.cos(t), 146 * math.sin(t)
        orbit.append((cx + ex * math.cos(tilt) - ey * math.sin(tilt),
                      548 + ex * math.sin(tilt) + ey * math.cos(tilt)))
    polyline(orbit, 15, CORAL, closed=True)
    _clip = None
    # let the ring tips cross the patch rim like a space-agency vector
    polyline(orbit, 15, CORAL, closed=True)

    # ---- the operator robot ----
    # torso
    rounded_rect(362, 628, 662, 812, 64, TEAL)
    polygon([(438, 640), (586, 640), (548, 706), (476, 706)], NAVY)  # collar
    # gold crescent badge worn on the collar, clear of banner and orbit
    fill_circle(512, 672, 21, GOLD)
    fill_circle(502, 665, 17, NAVY)
    # ear caps
    rounded_rect(308, 442, 362, 548, 24, TEAL)
    rounded_rect(662, 442, 716, 548, 24, TEAL)
    fill_circle(335, 495, 15, CORAL)
    fill_circle(689, 495, 15, CORAL)
    # head shell with ink outline
    rounded_rect(337, 330, 687, 640, 76, INK)
    rounded_rect(349, 342, 675, 628, 66, PAPER)
    # antenna + beacon orb
    capsule(512, 346, 512, 296, 17, INK)
    fill_circle(512, 268, 31, CORAL)
    fill_circle(501, 257, 10, PAPER)
    # face screen
    rounded_rect(389, 388, 635, 586, 56, NAVY)
    # glowing eyes
    for ex in (462, 562):
        fill_circle(ex, 472, 35, GOLD)
        fill_circle(ex, 472, 15, PAPER)
    # smile + cheek lights
    polyline(arc_points(512, 498, 56, 28, 152, 40), 14, CORAL)
    fill_circle(428, 540, 13, TEAL)
    fill_circle(596, 540, 13, TEAL)
    # forehead status lamp
    fill_circle(512, 420, 11, TEAL)

    # orbit ring, front arc sweeping across the torso
    front = orbit[10:55]  # lower sweep of the ellipse
    polyline(front, 15, CORAL)
    # little ringed satellite riding the orbit's upper-left sweep,
    # balancing the crescent moon on the right
    sx, sy = orbit[84]
    fill_circle(sx, sy, 24, GOLD)
    ring(sx, sy, 37, 9, PAPER)

    # ---- lettering ----
    text_arc("NIGHT SHIFT", cx, cy, 338, 82, PAPER)

    # coral banner across the lower patch, folded ends behind
    polygon([(196, 762), (150, 724), (150, 826), (196, 796)], CORAL_DK)
    polygon([(828, 762), (874, 724), (874, 826), (828, 796)], CORAL_DK)
    rounded_rect(196, 746, 828, 844, 18, CORAL)
    text_straight("OPERATOR", cx, 796, 70, PAPER)
    sparkle(244, 796, 20, PAPER)
    sparkle(780, 796, 20, PAPER)

    # small unit line under the banner, inside the field, flanked by
    # gold service dashes
    text_straight("UNIT 07", cx, 888, 36, PAPER)
    capsule(352, 888, 398, 888, 9, GOLD)
    capsule(626, 888, 672, 888, 9, GOLD)

    # stitched seam dashes on the cream ring
    for i in range(72):
        a = 2 * math.pi * i / 72
        fill_circle(cx + 429 * math.cos(a), cy + 429 * math.sin(a), 5, NAVY)


# --- PNG output ---------------------------------------------------------------
def write_png(path):
    # box-downsample the supersampled buffer to SIZE x SIZE
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)  # filter: none
        top = (y * SS) * W * 3
        for x in range(SIZE):
            i = top + x * SS * 3
            for ch in range(3):
                total = (buf[i + ch] + buf[i + 3 + ch] +
                         buf[i + W * 3 + ch] + buf[i + W * 3 + 3 + ch])
                raw.append(total // 4)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    draw()
    write_png("/output/entry.png")


if __name__ == "__main__":
    main()
