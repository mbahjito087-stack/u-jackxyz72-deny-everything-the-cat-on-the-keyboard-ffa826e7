#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

Pure-stdlib procedural cartoon (zlib + struct PNG encoder, no Pillow).
Draws one close-up comedy frame at 2x supersampling, box-downsamples to
1024x1024 and writes entry.png into MAKEFUN_OUTPUT_DIR (default /output).
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
CW, CH = W * SS, H * SS    # canvas size in device pixels

# ---------------------------------------------------------------- palette
INK      = (58, 36, 24)     # warm dark-brown outline
WALL_TOP = (62, 46, 84)
WALL_BOT = (30, 24, 48)
GLOW     = (92, 78, 122)
BEZEL    = (35, 32, 46)
BEZEL_HI = (64, 60, 84)
SCR_TOP  = (232, 250, 255)
SCR_BOT  = (178, 228, 246)
UI_BAR   = (255, 255, 255)
NAVY     = (34, 48, 92)
GIB      = (52, 74, 140)
SEND_GRN = (46, 184, 96)
SEND_DK  = (28, 140, 70)
RED      = (228, 62, 62)
AMBER    = (245, 176, 65)
DESK_TOP = (122, 80, 54)
DESK_BOT = (74, 46, 32)
KB_BODY  = (46, 42, 62)
KB_EDGE  = (84, 78, 110)
KEY      = (232, 228, 245)
KEY_ALT  = (196, 188, 224)
KEY_HOT  = (255, 214, 84)
FUR      = (245, 154, 60)   # orange tabby
FUR_DK   = (214, 116, 36)   # stripes / shading
FUR_LT   = (255, 184, 96)
CREAM    = (255, 241, 220)
PINK     = (244, 130, 150)
PINK_DK  = (222, 96, 120)
BLUSH    = (250, 170, 140)
EYE_WHT  = (255, 255, 255)
IRIS     = (62, 160, 92)
GOLD     = (255, 205, 64)
SWEAT    = (120, 205, 250)
WHITE    = (255, 255, 255)

buf = bytearray(CW * CH * 3)


def _row_span(y, x0, x1, rgb):
    """Fill device-pixel span [x0, x1] on row y with a solid colour."""
    if y < 0 or y >= CH:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(rgb) * (x1 - x0 + 1)


def rect(x0, y0, x1, y1, rgb):
    for y in range(int(y0 * SS), int(y1 * SS) + 1):
        _row_span(y, int(x0 * SS), int(x1 * SS), rgb)


def vgrad(x0, y0, x1, y1, top, bot):
    steps = max(1, int((y1 - y0) * SS))
    for i in range(steps + 1):
        t = i / steps
        rgb = tuple(int(top[c] + (bot[c] - top[c]) * t) for c in range(3))
        _row_span(int(y0 * SS) + i, int(x0 * SS), int(x1 * SS), rgb)


def ellipse(cx, cy, rx, ry, rgb):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    for y in range(int(cy - ry), int(cy + ry) + 1):
        t = (y - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _row_span(y, int(cx - dx), int(cx + dx), rgb)


def ellipse_ol(cx, cy, rx, ry, rgb, ol=INK, w=7):
    ellipse(cx, cy, rx + w, ry + w, ol)
    ellipse(cx, cy, rx, ry, rgb)


def rrect(x0, y0, x1, y1, r, rgb):
    for y in range(int(y0 * SS), int(y1 * SS) + 1):
        yy = y / SS
        inset = 0.0
        if yy < y0 + r:
            inset = r - math.sqrt(max(0.0, r * r - (y0 + r - yy) ** 2))
        elif yy > y1 - r:
            inset = r - math.sqrt(max(0.0, r * r - (yy - (y1 - r)) ** 2))
        _row_span(y, int((x0 + inset) * SS), int((x1 - inset) * SS), rgb)


def rrect_ol(x0, y0, x1, y1, r, rgb, ol=INK, w=7):
    rrect(x0 - w, y0 - w, x1 + w, y1 + w, r + w, ol)
    rrect(x0, y0, x1, y1, r, rgb)


def polygon(pts, rgb):
    """Scanline polygon fill; pts in final-image coordinates."""
    pts = [(x * SS, y * SS) for x, y in pts]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _row_span(y, int(xs[i]), int(xs[i + 1]), rgb)


def line(x0, y0, x1, y1, w, rgb):
    """Thick line: stamp circles along the segment."""
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(dist / max(1.0, w * 0.16)))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, w / 2, w / 2, rgb)


def polyline(pts, w, rgb):
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, rgb)


def arc(cx, cy, rx, ry, a0, a1, w, rgb):
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / max(1.0, w * 0.4)))
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            line(prev[0], prev[1], p[0], p[1], w, rgb)
        prev = p


def sparkle(cx, cy, r, rgb):
    polygon([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
             (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
             (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
             (cx - r * 0.22, cy - r * 0.22)], rgb)


# ------------------------------------------------------------- 5x7 font
FONT = {
    'A': ".###.#...##...#######...##...##...#", 'B': "####.#...##...#####.#...##...#####.",
    'C': ".###.#...##....#....#....#...#.###.", 'D': "####.#...##...##...##...##...#####.",
    'E': "######....#....####.#....#....#####", 'F': "######....#....####.#....#....#....",
    'G': ".###.#...##....#.####...##...#.###.", 'H': "#...##...##...#######...##...##...#",
    'I': ".###...#....#....#....#....#...###.", 'J': "..###...#....#....#....##...#..##..",
    'K': "#...##..#.#.#..##...#.#..#..#.#...#", 'L': "#....#....#....#....#....#....#####",
    'M': "#...###.###.#.##.#.##...##...##...#", 'N': "#...###..###..##.#.##..###..###...#",
    'O': ".###.#...##...##...##...##...#.###.", 'P': "####.#...##...#####.#....#....#....",
    'Q': ".###.#...##...##...##.#.##..#..##.#", 'R': "####.#...##...#####.#.#..#..#.#...#",
    'S': ".#####....#.....###.....#....#####.", 'T': "#####..#....#....#....#....#....#..",
    'U': "#...##...##...##...##...##...#.###.", 'V': "#...##...##...##...##...#.#.#...#..",
    'W': "#...##...##...##.#.##.#.###.###...#", 'X': "#...#.#.#...#....#....#...#.#.#...#",
    'Y': "#...##...#.#.#...#....#....#....#..", 'Z': "#####....#...#...#...#...#....#####",
    ';': ".##...##........##...##...#...#....", ':': "......#....#...........#....#......",
    '!': "..#....#....#....#....#.........#..", '.': "..........................##...##..",
    ',': "..........................##...#...", '>': "#.....#.....#.....#...#...#...#....",
    "'": "..#....#...#........................", '-': "...............#####...............",
    ' ': "...................................",
}


def text(x, y, s, scale, rgb):
    """Draw uppercase text; (x, y) is the top-left, scale = px per font cell."""
    cx = x
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[' '])
        for gy in range(7):
            for gx in range(5):
                if glyph[gy * 5 + gx] == '#':
                    rect(cx + gx * scale, y + gy * scale,
                         cx + (gx + 1) * scale - 1, y + (gy + 1) * scale - 1, rgb)
        cx += 6 * scale
    return cx


def text_w(s, scale):
    return len(s) * 6 * scale - scale


# ------------------------------------------------------------------ scene
def draw_room_and_screen():
    vgrad(0, 0, W, H, WALL_TOP, WALL_BOT)
    ellipse(512, 360, 560, 380, GLOW)          # screen glow on the wall
    ellipse(512, 360, 500, 330, (108, 92, 140))

    # monitor
    rrect_ol(70, 55, 954, 640, 38, BEZEL, INK, 8)
    rrect(88, 73, 936, 622, 28, BEZEL_HI)
    vgrad(108, 92, 916, 588, SCR_TOP, SCR_BOT)
    rrect(108, 92, 916, 588, 20, SCR_TOP)      # soften top corners
    vgrad(108, 150, 916, 588, (224, 246, 255), SCR_BOT)
    rect(462, 640, 562, 700, BEZEL)            # stand neck
    ellipse_ol(512, 712, 195, 27, BEZEL, INK, 6)

    # mail window chrome
    rect(108, 92, 916, 148, UI_BAR)
    for i, c in enumerate((RED, AMBER, SEND_GRN)):
        ellipse(140 + i * 42, 120, 13, 13, c)
    text(300, 104, "MAIL", 5, NAVY)
    text(648, 104, "TO: BOSS", 5, RED)

    # the crime, in writing: gibberish columns flanking the cat's head
    for i, s in enumerate(("ASDF", "GHJK", "L;;;")):
        text(128, 182 + i * 66, s, 7, GIB)
    for i, s in enumerate(("QWER", "TYUI", "OP;;")):
        text(728, 182 + i * 66, s, 7, GIB)
    rect(128, 386, 158, 430, NAVY)             # cursor, still blinking
    text(748, 448, "MEOW!", 5, GIB)

    # SEND button, already pressed
    rrect_ol(742, 502, 906, 572, 18, SEND_GRN, SEND_DK, 6)
    text(762, 519, "SEND", 5, WHITE)
    polyline([(868, 532), (880, 548), (900, 518)], 10, WHITE)
    ellipse_ol(906, 502, 29, 29, RED, INK, 5)  # alarm badge
    text(898, 483, "!", 6, WHITE)

    # desk
    vgrad(0, 700, W, H, DESK_TOP, DESK_BOT)
    rect(0, 700, W, 712, (150, 104, 70))


def draw_keyboard():
    polygon([(58, 1024), (148, 756), (876, 756), (966, 1024)], INK)
    polygon([(72, 1024), (158, 768), (866, 768), (952, 1024)], KB_BODY)
    polygon([(158, 768), (866, 768), (878, 800), (146, 800)], KB_EDGE)

    rows = [(786, 826, 12), (840, 882, 12), (896, 940, 11), (954, 1006, 9)]
    for ri, (y0, y1, n) in enumerate(rows):
        t0, t1 = (y0 - 768) / 256, (y1 - 768) / 256
        lx0, rx0 = 158 - 86 * t0, 866 + 86 * t0
        lx1, rx1 = 158 - 86 * t1, 866 + 86 * t1
        for k in range(n):
            f0, f1 = k / n, (k + 1) / n
            gap = 0.012
            pts = [(lx0 + (rx0 - lx0) * (f0 + gap), y0),
                   (lx0 + (rx0 - lx0) * (f1 - gap), y0),
                   (lx1 + (rx1 - lx1) * (f1 - gap), y1),
                   (lx1 + (rx1 - lx1) * (f0 + gap), y1)]
            col = KEY_ALT if (k + ri) % 4 == 0 else KEY
            polygon(pts, col)
            letters = ("1234567890-=", "QWERTYUIOP[]",
                       "ASDFGHJKL;;", "ZXCVBNM,.")
            ch = letters[ri][k] if k < len(letters[ri]) else ""
            if ch and ch not in "[]-=":
                kx = (pts[0][0] + pts[1][0]) / 2 - 10
                text(kx, y0 + 6, ch, 4, NAVY)
    # spacebar
    polygon([(352, 958), (672, 958), (690, 1004), (334, 1004)], KEY)
    # the key being stomped glows
    ellipse(762, 902, 66, 30, KEY_HOT)


def draw_tail():
    pts = [(688, 806), (812, 838), (878, 912), (846, 982),
           (726, 1006), (612, 994)]
    polyline(pts, 74, INK)
    polyline(pts, 58, FUR)
    for p in [(838, 876), (866, 940), (792, 990), (688, 1000)]:
        line(p[0] - 8, p[1] - 26, p[0] + 8, p[1] + 26, 17, FUR_DK)
    ellipse(612, 994, 30, 27, CREAM)           # cream tail tip


def draw_cat():
    # haunches + body sitting squarely on the keys
    ellipse_ol(330, 826, 118, 104, FUR, INK, 7)
    ellipse_ol(694, 826, 118, 104, FUR, INK, 7)
    ellipse_ol(512, 712, 238, 222, FUR, INK, 8)
    # arms first, so their shoulder caps hide behind the belly
    line(420, 700, 232, 540, 104, INK)         # raised "stop" arm
    line(420, 700, 232, 540, 86, FUR)
    line(600, 660, 742, 846, 104, INK)         # arm stomping the keys
    line(600, 660, 742, 846, 86, FUR)
    ellipse(512, 762, 142, 152, CREAM)         # belly
    ellipse(420, 600, 120, 90, FUR_LT)         # chest light
    for x, y in ((356, 660), (348, 724), (668, 660), (676, 724)):
        line(x - 34, y, x + 34, y + 14, 16, FUR_DK)   # flank stripes

    # hind feet planted on the keyboard
    ellipse_ol(322, 938, 86, 44, CREAM, INK, 7)
    ellipse_ol(700, 938, 86, 44, CREAM, INK, 7)
    for fx in (322, 700):
        for dx in (-30, 0, 30):
            line(fx + dx, 912, fx + dx, 938, 6, INK)

    # raised paw, palm out: "stop. wasn't me."
    ellipse_ol(212, 468, 64, 80, FUR, INK, 7)
    ellipse(212, 486, 38, 46, CREAM)
    ellipse(212, 500, 24, 19, PINK)            # main pad
    for dx, dy in ((-34, -44), (-12, -58), (12, -58), (34, -44)):
        ellipse(212 + dx, 468 + dy, 11, 14, PINK)

    # ears
    polygon([(296, 356), (318, 148), (478, 252)], INK)
    polygon([(728, 356), (706, 148), (546, 252)], INK)
    polygon([(312, 336), (330, 182), (452, 262)], FUR)
    polygon([(712, 336), (694, 182), (572, 262)], FUR)
    polygon([(336, 308), (344, 216), (420, 268)], PINK)
    polygon([(688, 308), (680, 216), (604, 268)], PINK)

    # head: the whole gag lives here
    ellipse_ol(512, 448, 226, 204, FUR, INK, 8)
    ellipse(512, 366, 172, 92, FUR_LT)         # forehead light
    for dx in (-64, 0, 64):                    # forehead stripes
        line(512 + dx, 262, 512 + dx * 1.15, 330, 19, FUR_DK)
    for sx in (-1, 1):                         # cheek stripes
        line(512 + sx * 176, 478, 512 + sx * 216, 460, 15, FUR_DK)
        line(512 + sx * 174, 530, 512 + sx * 212, 524, 15, FUR_DK)
    ellipse(362, 536, 42, 25, BLUSH)
    ellipse(662, 536, 42, 25, BLUSH)
    # red collar + bell, half-hidden under the chin
    arc(512, 596, 148, 62, 0.12 * math.pi, 0.88 * math.pi, 26, RED)
    ellipse_ol(512, 668, 24, 24, GOLD, INK, 5)
    line(496, 678, 528, 678, 6, INK)

    # muzzle, nose, denying mouth
    ellipse(512, 540, 132, 82, CREAM)
    polygon([(484, 500), (540, 500), (512, 532)], PINK_DK)
    line(512, 532, 512, 550, 7, INK)
    arc(486, 548, 27, 20, 0.15 * math.pi, 0.95 * math.pi, 8, INK)
    arc(538, 548, 27, 20, 0.05 * math.pi, 0.85 * math.pi, 8, INK)

    # whiskers
    for sx in (-1, 1):
        for dy, tilt in ((-16, -26), (2, 0), (20, 26)):
            line(512 + sx * 92, 528 + dy, 512 + sx * 232, 528 + dy + tilt,
                 6, WHITE)

    # eyes: huge, round, looking up-and-away (innocent!)
    for ex in (408, 616):
        ellipse_ol(ex, 428, 56, 66, EYE_WHT, INK, 7)
        ellipse(ex - 20, 404, 30, 38, IRIS)
        ellipse(ex - 22, 402, 17, 24, INK)
        ellipse(ex - 30, 388, 9, 12, WHITE)
        ellipse(ex - 12, 420, 5, 7, WHITE)
        arc(ex, 424, 58, 68, 1.12 * math.pi, 1.88 * math.pi, 10, INK)  # lid
    # raised, pleading eyebrows (inner ends up)
    line(356, 338, 452, 316, 13, INK)
    line(572, 316, 668, 338, 13, INK)

    # halo, worn at a guilty tilt
    arc(512, 196, 104, 30, 0, 2 * math.pi, 17, INK)
    arc(512, 196, 104, 30, 0, 2 * math.pi, 11, GOLD)
    sparkle(382, 168, 20, GOLD)
    sparkle(648, 150, 15, GOLD)

    # head-shake motion arcs + one nervous sweat drop
    arc(512, 448, 272, 232, 0.84 * math.pi, 1.10 * math.pi, 11, WHITE)
    polygon([(800, 262), (773, 326), (827, 326)], SWEAT)
    ellipse(800, 330, 28, 26, SWEAT)
    ellipse(790, 322, 8, 11, WHITE)

    # front paw still stomping the keys
    ellipse_ol(756, 884, 74, 50, FUR, INK, 7)
    ellipse(756, 896, 46, 30, CREAM)
    for dx in (-36, -12, 12, 36):
        line(756 + dx, 848, 756 + dx, 878, 6, INK)
    # impact starburst where paw meets key
    for ang in (-2.6, -2.0, -1.4, -0.7, -0.15):
        line(756 + 84 * math.cos(ang), 884 + 56 * math.sin(ang),
             756 + 122 * math.cos(ang), 884 + 84 * math.sin(ang), 9, AMBER)


def draw_flying_letters():
    for ch, x, y, s, c in (("A", 852, 738, 8, AMBER),
                           ("S", 906, 656, 7, RED),
                           ("D", 812, 646, 6, WHITE),
                           ("F", 118, 800, 7, AMBER),
                           (";", 92, 712, 7, WHITE)):
        text(x + 3, y + 4, ch, s, INK)
        text(x, y, ch, s, c)


# ------------------------------------------------------------------- output
def downsample():
    """Box-average the 2x canvas down to 1024x1024 RGB rows."""
    rows = []
    src = bytes(buf)
    stride = CW * 3
    for y in range(H):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        row = bytearray(W * 3)
        for x in range(W):
            i = 6 * x
            j = 3 * x
            row[j]     = (src[r0 + i]     + src[r0 + i + 3] +
                          src[r1 + i]     + src[r1 + i + 3]) >> 2
            row[j + 1] = (src[r0 + i + 1] + src[r0 + i + 4] +
                          src[r1 + i + 1] + src[r1 + i + 4]) >> 2
            row[j + 2] = (src[r0 + i + 2] + src[r0 + i + 5] +
                          src[r1 + i + 2] + src[r1 + i + 5]) >> 2
        rows.append(b"\x00" + bytes(row))
    return b"".join(rows)


def write_png(path, raw):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    draw_room_and_screen()
    draw_keyboard()
    draw_tail()
    draw_cat()
    draw_flying_letters()

    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        probe = os.path.join(out_dir, ".probe")
        with open(probe, "wb"):
            pass
        os.remove(probe)
    except OSError:
        out_dir = "."
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, downsample())
    print(f"wrote {path} ({W}x{H}, {size} bytes)")


if __name__ == "__main__":
    main()
