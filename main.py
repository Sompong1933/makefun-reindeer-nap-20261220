#!/usr/bin/env python3
"""Santa's reindeer caught napping on the job -- one wordless picture.

Pure-stdlib rasterizer (zlib/struct PNG writer, supersampled 2x) drawing a
sleeping reindeer sprawled in the snow: Santa hat slipped over one eye,
head on a gift, one harness strap buckled and the other dangling loose in
the snow with the reins unattached, the loaded sleigh waiting beside it,
and a tipped-over alarm clock it clearly snoozed through.
"""
import math
import os
import random
import struct
import zlib

SS = 2                      # supersampling factor
W = H = 1024 * SS
buf = bytearray(W * H * 3)


def C(hexstr):
    return tuple(int(hexstr[i:i + 2], 16) for i in (0, 2, 4))


# palette
SKY_TOP, SKY_BOT = C("101d42"), C("2c4a7c")
MOON, MOON_SHADE = C("f7ead0"), C("e8d5ae")
PINE, PINE_DARK = C("173f3a"), C("0f2e33")
SNOW, SNOW_SHADE, SNOW_DEEP = C("f4f8ff"), C("cfdef2"), C("a9c2e4")
BROWN, BROWN_DARK, BROWN_LIGHT = C("9a5a33"), C("6f3d20"), C("b97a45")
CREAM, MUZZLE = C("f3ddba"), C("e9c493")
RED, RED_DARK, GOLD, GOLD_LIGHT = C("c1272d"), C("8e1b22"), C("e0a52e"), C("f6c453")
NOSE, PINK = C("e63b3b"), C("f28bab")
INK = C("2a1a12")
TEAL, GREEN, PURPLE = C("1f7a72"), C("2e7d46"), C("6b4a9e")
WARM = C("ffd98a")


def span(x0, x1, y, color, alpha=1.0):
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0)); x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 1.0:
        buf[i:i + n * 3] = bytes(color) * n
    else:
        r, g, b = color
        ia = 1.0 - alpha
        for k in range(i, i + n * 3, 3):
            buf[k] = int(buf[k] * ia + r * alpha)
            buf[k + 1] = int(buf[k + 1] * ia + g * alpha)
            buf[k + 2] = int(buf[k + 2] * ia + b * alpha)


def rect(x, y, w, h, color, alpha=1.0):
    for yy in range(int(y * SS), int((y + h) * SS)):
        span(x * SS, (x + w) * SS, yy, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    if rot == 0.0:
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            span(cx - dx, cx + dx, yy, color, alpha)
    else:
        ca, sa = math.cos(rot), math.sin(rot)
        ext = math.hypot(rx, ry)
        for yy in range(int(cy - ext), int(cy + ext) + 1):
            # solve |R^-1 (p-c)| ellipse eq for x on this row
            dy = yy - cy
            # local coords: u = ca*dx + sa*dy ; v = -sa*dx + ca*dy
            # (u/rx)^2 + (v/ry)^2 = 1  -> quadratic in dx
            A = (ca / rx) ** 2 + (sa / ry) ** 2
            B = 2 * dy * (ca * sa / rx ** 2 - sa * ca / ry ** 2)
            Cc = (sa * dy / rx) ** 2 + (ca * dy / ry) ** 2 - 1
            disc = B * B - 4 * A * Cc
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            span(cx + (-B - sq) / (2 * A), cx + (-B + sq) / (2 * A), yy, color, alpha)


def circle(cx, cy, r, color, alpha=1.0):
    ellipse(cx, cy, r, r, color, alpha)


def polygon(pts, color, alpha=1.0):
    pts = [(x * SS, y * SS) for x, y in pts]
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) / (y2 - y1) * (x2 - x1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(xs[i], xs[i + 1], yy, color, alpha)


def line(x1, y1, x2, y2, width, color, alpha=1.0):
    """Thick round-capped segment, stamped circles along its length."""
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist / max(1.0, width * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, color, alpha)


def polyline(pts, width, color, alpha=1.0):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        line(x1, y1, x2, y2, width, color, alpha)


def arc(cx, cy, rx, ry, a0, a1, width, color, alpha=1.0, rot=0.0):
    pts = []
    steps = max(8, int(abs(a1 - a0) * 40))
    ca, sa = math.cos(rot), math.sin(rot)
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
    polyline(pts, width, color, alpha)


def bezier(p0, p1, p2, p3, n=40):
    pts = []
    for i in range(n + 1):
        t = i / n; u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def sparkle(cx, cy, r, color, alpha=1.0):
    polygon([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
             (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
             (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
             (cx - r * 0.22, cy - r * 0.22)], color, alpha)


def gift(x, y, w, h, body, ribbon, rot=0.0):
    """Gift box centred at (x, y); simple axis-aligned with a bow."""
    rect(x - w / 2, y - h / 2, w, h, body)
    rect(x - w / 2 - 4, y - h / 2 - 10, w + 8, 14, body)
    rect(x - 6, y - h / 2 - 10, 12, h + 10, ribbon)
    ellipse(x - 14, y - h / 2 - 18, 16, 9, ribbon, rot=-0.5)
    ellipse(x + 14, y - h / 2 - 18, 16, 9, ribbon, rot=0.5)


def pine(x, base, h, color):
    w = h * 0.42
    rect(x - 6, base - 18, 12, 22, C("4a2f1d"))
    for i, (yy, ww) in enumerate([(base - h * 0.55, w), (base - h * 0.78, w * 0.74),
                                  (base - h, w * 0.46)]):
        polygon([(x - ww / 2, yy + h * 0.34), (x + ww / 2, yy + h * 0.34), (x, yy)], color)
        # snow dusting on the tier
        polygon([(x - ww * 0.22, yy + h * 0.16), (x + ww * 0.22, yy + h * 0.16),
                 (x, yy + 2)], SNOW, 0.38)


def bell(cx, cy, r):
    circle(cx, cy, r, GOLD)
    circle(cx - r * 0.35, cy - r * 0.35, r * 0.32, GOLD_LIGHT)
    line(cx - r * 0.7, cy + r * 0.45, cx + r * 0.7, cy + r * 0.45, 3, C("9a6a14"))


def draw():
    rng = random.Random(20261224)
    # ---- sky gradient ----
    for yy in range(H):
        t = yy / H
        col = tuple(int(SKY_TOP[i] + (SKY_BOT[i] - SKY_TOP[i]) * t) for i in range(3))
        span(0, W - 1, yy, col)
    # stars
    for _ in range(170):
        x, y = rng.uniform(0, 1024), rng.uniform(0, 560)
        r = rng.uniform(1.2, 3.2)
        circle(x, y, r, C("dfe9ff"), rng.uniform(0.35, 0.95))
    for x, y, r in [(120, 110, 15), (330, 70, 11), (560, 140, 13), (905, 300, 11), (70, 330, 10)]:
        sparkle(x, y, r, C("eaf1ff"), 0.9)
    # moon + glow (top right)
    for r, a in [(168, 0.05), (146, 0.06), (126, 0.07), (108, 0.08), (94, 0.09)]:
        circle(852, 148, r, C("f7ead0"), a)
    circle(852, 148, 74, MOON)
    circle(826, 122, 13, MOON_SHADE, 0.8)
    circle(878, 176, 10, MOON_SHADE, 0.8)
    circle(862, 108, 7, MOON_SHADE, 0.7)
    # sleepy crescent shadow so the moon looks drowsy too
    circle(886, 132, 62, C("1a2c55"), 0.16)

    # ---- distant pines + hills ----
    for x, h in [(40, 300), (120, 230), (205, 320), (700, 260), (790, 330),
                 (965, 300), (1010, 220), (610, 210)]:
        pine(x, 640, h, PINE_DARK)
    ellipse(180, 700, 420, 130, SNOW_SHADE)
    ellipse(880, 690, 430, 140, SNOW_SHADE)
    # foreground snowfield
    ellipse(512, 1010, 760, 330, SNOW)
    ellipse(150, 830, 300, 90, SNOW)
    ellipse(900, 850, 320, 100, SNOW)
    # soft blue drifts
    for cx, cy, rx, ry in [(240, 920, 190, 26), (760, 950, 230, 30), (520, 985, 260, 26)]:
        ellipse(cx, cy, rx, ry, SNOW_DEEP, 0.35)
    # sleigh tracks curving in from the right
    for off in (0, 26):
        pts = bezier((1024, 800 + off), (900, 790 + off), (800, 815 + off), (700, 828 + off))
        polyline(pts, 5, SNOW_DEEP, 0.55)

    # decorated pine at left with warm string lights
    pine(88, 760, 430, PINE)
    for i in range(26):
        t = i / 25
        ang = t * 5.2
        x = 88 + math.sin(ang) * (78 - t * 58)
        y = 712 - t * 330
        col = [RED, GOLD_LIGHT, TEAL, PINK][i % 4]
        circle(x, y, 9, col, 0.25)
        circle(x, y, 4.5, col)
    sparkle(88, 318, 20, GOLD_LIGHT)

    # ================= SLEIGH (waiting, right) =================
    # warm lantern glow pool
    ellipse(800, 800, 240, 46, WARM, 0.20)
    # gifts + sack piled in the sleigh
    ellipse(838, 548, 92, 78, C("7a4a8e"))                 # toy sack
    ellipse(838, 486, 34, 22, C("7a4a8e"))
    gift(770, 540, 86, 70, TEAL, GOLD_LIGHT)
    gift(905, 560, 76, 62, RED, CREAM)
    gift(838, 500, 64, 52, GREEN, RED)
    # candy cane poking out of the sack
    arc(892, 452, 26, 30, math.pi, math.pi * 2.05, 13, CREAM)
    line(918, 452, 918, 512, 13, CREAM)
    for yy in (462, 486, 508):
        line(910, yy, 926, yy - 8, 7, RED)
    arc(892, 452, 26, 30, math.pi * 1.15, math.pi * 1.45, 7, RED)
    # sleigh body: curved red hull with gold trim
    hull = (bezier((648, 618), (660, 716), (740, 752), (838, 752)) +
            bezier((838, 752), (934, 752), (972, 700), (968, 606)) +
            [(930, 640), (700, 640)])
    polygon(hull, RED)
    polygon([(648, 618), (700, 640), (930, 640), (968, 606), (958, 586),
             (672, 586)], RED_DARK)
    polyline(bezier((656, 632), (680, 716), (752, 740), (840, 740)) +
             bezier((840, 740), (924, 740), (958, 696), (960, 622)), 7, GOLD)
    # gold scroll at the front (right) and back curl
    arc(962, 592, 30, 30, -1.2, 3.6, 11, GOLD)
    arc(962, 592, 14, 14, -1.2, 3.6, 9, GOLD_LIGHT)
    arc(652, 600, 24, 24, 2.2, 7.4, 10, GOLD)
    # runners
    polyline(bezier((620, 812), (700, 838), (900, 838), (986, 796)) +
             bezier((986, 796), (1006, 782), (1002, 758), (984, 748)), 10, GOLD)
    for x in (700, 800, 905):
        line(x, 748, x - 6, 822, 9, GOLD)
    # lantern hanging at the sleigh front, still lit and waiting
    line(968, 600, 968, 648, 5, INK)
    for r, a in [(64, 0.16), (44, 0.22)]:
        circle(968, 682, r, WARM, a)
    rect(950, 650, 36, 10, INK)
    rect(952, 660, 32, 44, WARM)
    rect(950, 704, 36, 9, INK)
    circle(968, 682, 10, C("fff3cf"))

    # loose reins: from the sleigh, trailing slack across the snow,
    # ending unattached beside the reindeer -- the half-done job.
    polyline(bezier((660, 640), (600, 720), (640, 796), (560, 818)), 7, RED_DARK)
    polyline(bezier((560, 818), (500, 834), (452, 812), (430, 826)), 7, RED_DARK)

    # ================= REINDEER (sprawled asleep) =================
    # contact shadow
    ellipse(430, 800, 300, 52, SNOW_DEEP, 0.55)
    # far-side legs splayed behind the body
    line(560, 730, 680, 786, 44, BROWN_DARK)               # hind leg kicked back
    ellipse(694, 792, 30, 20, INK, rot=0.5)                # hoof
    line(330, 742, 238, 800, 40, BROWN_DARK)               # front leg stretched out
    ellipse(226, 806, 30, 19, INK, rot=-0.4)
    # tail
    ellipse(640, 600, 34, 46, CREAM, rot=0.7)
    # body, rolled onto its side, big and round
    ellipse(452, 662, 228, 138, BROWN, rot=-0.06)
    ellipse(452, 706, 196, 102, BROWN_LIGHT, rot=-0.06)
    ellipse(470, 724, 158, 76, CREAM, rot=-0.05)          # belly
    # near hind leg bent up in the air, hoof flopped -- deep sleep
    line(576, 700, 642, 628, 48, BROWN)
    line(642, 628, 692, 652, 40, BROWN)
    ellipse(704, 660, 29, 20, INK, rot=0.6)
    # near front leg draped forward over the snow
    line(356, 736, 262, 776, 46, BROWN)
    ellipse(248, 784, 32, 20, INK, rot=-0.3)
    # spots on the flank
    for x, y, r in [(520, 612, 15), (576, 652, 11), (478, 588, 10), (606, 612, 9)]:
        ellipse(x, y, r, r * 0.72, CREAM, 0.75, rot=0.4)

    # ---- harness: one strap buckled round the belly, bells on ----
    strap = bezier((512, 538), (566, 620), (566, 724), (516, 796))
    polyline(strap, 30, RED)
    polyline(strap, 7, GOLD)
    for bx, by in [(540, 592), (562, 662), (548, 732)]:
        bell(bx + 14, by, 15)
    # buckle
    rect(636, 596, 30, 38, GOLD)
    rect(644, 604, 14, 22, RED_DARK)
    # ---- the OTHER strap: slipped off, dangling loose in the snow ----
    polyline(bezier((640, 640), (700, 720), (664, 806), (576, 830)), 20, RED)
    polyline(bezier((640, 640), (700, 720), (664, 806), (576, 830)), 5, GOLD)
    bell(612, 838, 15)
    bell(552, 830, 13)
    rect(528, 812, 28, 34, GOLD)                            # unbuckled buckle in snow
    rect(536, 820, 12, 18, SNOW)

    # ---- gift pillow under the head ----
    gift(196, 742, 150, 96, PURPLE, GOLD_LIGHT)
    ellipse(196, 700, 86, 20, SNOW, 0.85)

    # ---- neck + head resting sideways on the gift ----
    line(320, 640, 248, 646, 96, BROWN)
    ellipse(232, 628, 104, 84, BROWN, rot=0.35)
    ellipse(206, 660, 84, 60, BROWN_LIGHT, rot=0.35)
    # muzzle
    ellipse(146, 686, 62, 44, MUZZLE, rot=0.3)
    # glowing red nose (dimmed to a sleepy ember)
    for r, a in [(52, 0.07), (40, 0.09), (30, 0.11)]:
        circle(104, 668, r, NOSE, a)
    circle(104, 668, 21, NOSE)
    circle(97, 660, 7, C("ffb3ab"))
    # nostril + contented smile + tongue lolling out
    circle(138, 700, 5, INK)
    arc(150, 694, 34, 24, 0.25, 1.75, 6, INK)
    ellipse(168, 728, 17, 26, PINK, rot=0.25)
    line(168, 710, 172, 742, 4, C("d96b8c"))
    # drool bubble at the corner of the mouth
    circle(196, 716, 13, C("cfe6ff"), 0.55)
    circle(191, 711, 4, C("ffffff"), 0.9)
    # rosy cheek
    ellipse(214, 682, 24, 15, PINK, 0.55, rot=0.3)
    # closed eye: a happy downward curve, long lashes
    arc(224, 640, 30, 22, 0.15 * math.pi, 0.95 * math.pi, 8, INK)
    for dx, dy in [(-26, 12), (0, 20), (26, 12)]:
        line(224 + dx, 640 + dy, 224 + dx * 1.25, 640 + dy + 13, 5, INK)
    # relaxed brow
    arc(228, 606, 32, 18, 1.15 * math.pi, 1.85 * math.pi, 7, BROWN_DARK)
    # flopped ear
    ellipse(300, 600, 52, 24, BROWN_DARK, rot=0.85)
    ellipse(302, 606, 34, 13, PINK, 0.8, rot=0.85)

    # ---- antlers sprawling up from the resting head ----
    def antler(pts_main, branches, color):
        polyline(pts_main, 17, color)
        for b in branches:
            polyline(b, 12, color)
    antler([(268, 566), (252, 472), (262, 384), (296, 312)],
           [[(256, 486), (196, 442), (168, 392)],
            [(258, 420), (322, 378), (344, 322)],
            [(272, 356), (222, 308), (214, 258)]], C("8a6844"))
    antler([(316, 578), (348, 492), (392, 420), (448, 372)],
           [[(356, 482), (420, 452), (458, 408)],
            [(384, 432), (382, 362), (404, 312)]], C("75552f"))
    # a bauble + tinsel caught on one antler
    line(344, 322, 344, 352, 4, GOLD)
    circle(344, 368, 16, RED)
    circle(338, 362, 5, C("ffb3ab"))
    arc(262, 400, 40, 26, 0.4, 2.6, 6, GOLD_LIGHT)

    # ---- Santa hat slipped down over the top of the head ----
    polygon(bezier((196, 574), (240, 486), (330, 452), (402, 492)) +
             bezier((402, 492), (356, 540), (300, 578), (252, 596)) +
             [(210, 596)], RED)
    polyline(bezier((196, 574), (260, 612), (340, 600), (396, 540)), 30, CREAM)
    for x, y, r in [(404, 500, 26), (420, 522, 20), (388, 524, 18)]:
        circle(x, y, r, CREAM)                              # pompom cluster

    # ---- collar strap: buckled on, bells resting in the snow ----
    arc(292, 646, 66, 92, -1.35, 1.5, 24, RED, rot=0.25)
    bell(268, 742, 15)
    bell(312, 726, 14)

    # ---- Zzz drifting up from the nose, growing as they rise ----
    def zed(cx, cy, s, alpha):
        polyline([(cx - s, cy - s), (cx + s, cy - s), (cx - s, cy + s),
                  (cx + s, cy + s)], max(6, s * 0.42), C("bcd6ff"), alpha)
    zed(96, 584, 17, 0.95)
    zed(142, 500, 26, 0.85)
    zed(208, 396, 38, 0.75)

    # ---- alarm clock tipped over in the snow, snoozed through ----
    ellipse(104, 912, 74, 18, SNOW_DEEP, 0.5)
    line(68, 884, 50, 920, 9, GOLD)                         # legs
    line(140, 884, 160, 918, 9, GOLD)
    circle(104, 840, 62, RED)                               # case
    circle(104, 840, 50, CREAM)                             # face
    for i in range(12):                                     # hour ticks
        a = i * math.pi / 6
        line(104 + 40 * math.cos(a), 840 + 40 * math.sin(a),
             104 + 46 * math.cos(a), 840 + 46 * math.sin(a), 5, INK)
    line(104, 840, 104, 804, 8, INK)                        # hands at midnight
    line(104, 840, 126, 850, 8, INK)
    circle(104, 840, 7, RED)
    # bells on top, one bent from the fall
    ellipse(60, 776, 26, 17, GOLD, rot=-0.6)
    ellipse(152, 784, 26, 17, GOLD, rot=0.9)
    line(68, 790, 84, 810, 7, GOLD)
    line(142, 796, 126, 812, 7, GOLD)
    circle(104, 770, 9, GOLD)                               # hammer knob
    # little motion arcs: it rang, nobody came
    arc(104, 840, 84, 84, -2.5, -1.9, 6, C("bcd6ff"), 0.8)
    arc(104, 840, 84, 84, -1.25, -0.65, 6, C("bcd6ff"), 0.8)

    # slack reins lying across the snow, still clipped to the loose strap
    polyline(bezier((664, 652), (628, 756), (640, 846), (560, 856)), 9, RED_DARK)
    polyline(bezier((664, 652), (628, 756), (640, 846), (560, 856)), 3, GOLD)
    # near front leg draped over the gift pillow
    line(348, 724, 268, 788, 44, BROWN)
    ellipse(254, 796, 31, 20, INK, rot=-0.3)

    # scattered gifts + candy cane in the snow foreground
    gift(880, 902, 92, 66, PURPLE, GOLD_LIGHT)
    gift(742, 928, 70, 52, TEAL, RED)
    arc(352, 884, 22, 26, math.pi, math.pi * 2.05, 12, CREAM)
    line(374, 884, 374, 946, 12, CREAM)
    for yy in (896, 918, 938):
        line(367, yy, 381, yy - 7, 6, RED)
    # footprints wandering off (someone gave up waiting)
    for x, y in [(660, 902), (706, 924), (756, 900), (806, 926)]:
        ellipse(x, y, 17, 9, SNOW_DEEP, 0.6, rot=0.4)

    # falling snow, soft foreground flakes
    for _ in range(240):
        x, y = rng.uniform(0, 1024), rng.uniform(0, 1024)
        r = rng.uniform(1.6, 4.6)
        circle(x, y, r, C("ffffff"), rng.uniform(0.35, 0.9))
    for x, y in [(180, 240), (470, 170), (700, 330), (940, 470), (60, 540)]:
        sparkle(x, y, 13, C("ffffff"), 0.75)


def write_png(path):
    # downscale 2x2 box average to 1024x1024
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        src = (2 * y) * W * 3
        dst = y * 1024 * 3
        for x in range(1024):
            i = src + 6 * x
            j = dst + 3 * x
            for k in range(3):
                out[j + k] = (buf[i + k] + buf[i + 3 + k] +
                              buf[i + W * 3 + k] + buf[i + W * 3 + 3 + k]) // 4
    raw = b"".join(b"\x00" + bytes(out[y * 3072:(y + 1) * 3072]) for y in range(1024))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw()
    write_png(os.environ.get("ENTRY_PNG", "/output/entry.png"))


if __name__ == "__main__":
    main()
