#!/usr/bin/env python3
"""Steward icon options, round two.

Draws each option with pycairo at 1024x1024 (no SVG step, so strokes and round
caps are real), makes the 256/64/32 px copies by downscaling the finished PNG
with ImageMagick, and lays them out on one contact sheet (sheet.png).

Brand reference: engen-website favicon.svg and index.html.
  tile    #330D15, corner radius 22 of 100, transparent corners
  bars    44 x 15, rx 4; rose #D24A5E top and bottom, off-white #F6EFEE middle
          set 10 to the left; 5.5 between bars
  site    page #F6EFEE, ink #3C1019, on-light accent #B7364A, muted #8A666D

Usage:  python3 make.py          the options in FINAL, their small copies, sheet.png
        python3 make.py all      also the rejected sketches, into _work/
"""
import math
import os
import subprocess
import sys

import cairo

OUT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(OUT, "_work")
S = 1024
U = S / 100.0  # one unit of the favicon's 100-unit grid

BG = "#330D15"
ROSE = "#D24A5E"
WHITE = "#F6EFEE"
MUTED = "#8A666D"
LISTING_DARK = "#1C1C1E"


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def fill(ctx, colour):
    ctx.set_source_rgb(*rgb(colour))
    ctx.fill()


def rrect(ctx, x, y, w, h, r):
    """Rounded rectangle path. r is one radius or (tl, tr, br, bl)."""
    tl, tr, br, bl = (r, r, r, r) if isinstance(r, (int, float)) else r
    ctx.new_sub_path()
    ctx.arc(x + w - tr, y + tr, tr, -math.pi / 2, 0)
    ctx.arc(x + w - br, y + h - br, br, 0, math.pi / 2)
    ctx.arc(x + bl, y + h - bl, bl, math.pi / 2, math.pi)
    ctx.arc(x + tl, y + tl, tl, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def bar(ctx, x, y, w, h, colour, r=None):
    """An Engen bar: corner radius 4/15 of its height unless given."""
    rrect(ctx, x, y, w, h, h * 4 / 15 if r is None else r)
    fill(ctx, colour)


def ring(ctx, cx, cy, r_outer, thick, colour):
    ctx.new_sub_path()
    ctx.arc(cx, cy, r_outer - thick / 2, 0, 2 * math.pi)
    ctx.set_line_width(thick)
    ctx.set_source_rgb(*rgb(colour))
    ctx.stroke()


def capsule(ctx, x1, y1, x2, y2, w, colour):
    ctx.new_sub_path()
    ctx.move_to(x1, y1)
    ctx.line_to(x2, y2)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_width(w)
    ctx.set_source_rgb(*rgb(colour))
    ctx.stroke()


def tile(ctx):
    rrect(ctx, 0, 0, S, S, 22 * U)
    fill(ctx, BG)


def keeper(ctx, cx, head_y, head_r, floor, colour, neck=44, foot=122):
    """A keyhole that is also a figure standing in a doorway."""
    ctx.new_sub_path()
    ctx.arc(cx, head_y, head_r, 0, 2 * math.pi)
    fill(ctx, colour)
    ctx.new_sub_path()
    ctx.move_to(cx - neck, head_y + head_r * 0.45)
    ctx.line_to(cx + neck, head_y + head_r * 0.45)
    ctx.line_to(cx + foot, floor)
    ctx.line_to(cx - foot, floor)
    ctx.close_path()
    fill(ctx, colour)


# --------------------------------------------------------------------------
# A. Key. The steward keeps the owner's keys. The bit is the Engen mark:
#    three bars, rose / off-white / rose, the middle one set back.
# --------------------------------------------------------------------------
def key(ctx):
    sw = 112                 # shaft width
    th, gap = 92, 60         # tooth height, gap between teeth
    yb = 912                 # bottom of the key
    long_t, short_t = 292, 184
    R, thick = 160, 96       # bow
    bx = 418                 # shaft centre line
    by = 112 + R
    x0 = bx - sw / 2
    r = th * 4 / 15
    ys = [yb - th - i * (th + gap) for i in range(3)]   # bottom up
    for y in (ys[0], ys[2]):
        bar(ctx, x0 + sw - 40, y, long_t + 40, th, ROSE, r)
    bar(ctx, x0 + sw - 40, ys[1], short_t + 40, th, WHITE, r)
    top = by + R - thick / 2
    rrect(ctx, x0, top, sw, yb - top, (0, 0, 0, r))
    fill(ctx, WHITE)
    ring(ctx, bx, by, R, thick, WHITE)


# --------------------------------------------------------------------------
# B. Hall-ward. Old English stigweard: stig, hall or house, and weard,
#    keeper. A house on its threshold; the keyhole is also the keeper
#    standing in the door.
# --------------------------------------------------------------------------
def hall_ward(ctx):
    cx = 512
    top, eave, floor, half, over = 120, 376, 794, 266, 44
    ctx.new_sub_path()
    ctx.move_to(cx, top)
    ctx.line_to(cx + half + over, eave)
    ctx.line_to(cx + half, eave)
    ctx.line_to(cx + half, floor)
    ctx.line_to(cx - half, floor)
    ctx.line_to(cx - half, eave)
    ctx.line_to(cx - half - over, eave)
    ctx.close_path()
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_width(40)
    ctx.set_source_rgb(*rgb(WHITE))
    ctx.stroke_preserve()
    ctx.fill()
    keeper(ctx, cx, 476, 90, floor + 22, BG, neck=46, foot=128)
    bar(ctx, cx - 322, floor + 20, 644, 100, ROSE)


# --------------------------------------------------------------------------
# C. Gate tally. The delegation gate is a count of direct edits, and a group
#    of five tally marks is a "five-bar gate": four posts and the bar that
#    closes them. One post is the main thread's own edit; the rest are the
#    hands'; the off-white bar closes the gate.
# --------------------------------------------------------------------------
def gate_tally(ctx):
    w, gap, h, sw = 92, 60, 500, 92
    total = 4 * w + 3 * gap
    x0 = (S - total) / 2
    y0 = (S - h) / 2
    xa, ya = x0 - 60, y0 + h - 112
    xb, yb = x0 + total + 60, y0 + 112
    ang = math.atan2(yb - ya, xb - xa)
    length = math.hypot(xb - xa, yb - ya)

    def strike(grow, colour):
        ctx.save()
        ctx.translate(xa, ya)
        ctx.rotate(ang)
        bar(ctx, -sw / 2 - grow, -sw / 2 - grow, length + sw + 2 * grow, sw + 2 * grow,
            colour, sw * 4 / 15)
        ctx.restore()

    for i in range(4):
        bar(ctx, x0 + i * (w + gap), y0, w, h, WHITE if i == 0 else ROSE, w * 4 / 15)
    ctx.save()                      # part the bar from the off-white post only
    ctx.rectangle(x0 - 40, 0, w + 70, S)
    ctx.clip()
    strike(34, BG)
    ctx.restore()
    strike(0, WHITE)


# --------------------------------------------------------------------------
# D. Office. The two badges of a household officer, crossed: the white staff
#    the Lord Steward carries "as the emblem and warrant of his authority",
#    and the key of the house. The staff runs unbroken over the key so that
#    it leads, and the option does not read as option A turned on its side.
# --------------------------------------------------------------------------
def office(ctx):
    c = (518, 512)
    # key behind: bow top-left, bit bottom-right; drawn pointing down, then turned
    ctx.save()
    ctx.translate(*c)
    ctx.rotate(-math.pi / 4)
    kw, th, gap, tl = 96, 84, 58, 122
    y_end = 372
    for i in range(2):
        bar(ctx, -kw / 2 - tl, y_end - th - i * (th + gap), tl + 30, th, ROSE)
    rrect(ctx, -kw / 2, -250, kw, y_end + 250, (0, 0, th * 4 / 15, 0))
    fill(ctx, WHITE)
    ring(ctx, 0, -338, 144, 86, WHITE)
    ctx.restore()
    # staff over it: bottom-left to top-right; plain wand, rose collar, knob
    ctx.save()
    ctx.translate(*c)
    ctx.rotate(-math.pi / 4)
    sh = 92
    ctx.rectangle(-170, -sh / 2 - 46, 340, sh + 92)     # part the staff from the key
    fill(ctx, BG)
    bar(ctx, -430, -sh / 2, 430 + 392, sh, WHITE)
    ctx.rectangle(240, -sh / 2, 92, sh)
    fill(ctx, ROSE)
    ctx.new_sub_path()
    ctx.arc(392, 0, 82, 0, 2 * math.pi)
    fill(ctx, WHITE)
    ctx.restore()


# --------------------------------------------------------------------------
# Rejected sketches (python3 make.py all draws them into _work/)
# --------------------------------------------------------------------------
def withheld(ctx):                  # beside the Engen mark it reads as that mark with a colour fault
    w, h, r = 44 * U, 15 * U, 4 * U
    t = 46
    bar(ctx, 30 * U, 22 * U, w, h, WHITE, r)
    bar(ctx, 20 * U, 42.5 * U, w, h, WHITE, r)
    bar(ctx, 20 * U + t, 42.5 * U + t, w - 2 * t, h - 2 * t, BG, 12)
    bar(ctx, 30 * U, 63 * U, w, h, ROSE, r)


def arch_door(ctx):                 # read as a headstone on a plinth
    cx, half, top, floor = 512, 236, 118, 800
    ctx.new_sub_path()
    ctx.arc(cx, top + half, half, math.pi, 2 * math.pi)
    ctx.line_to(cx + half, floor)
    ctx.line_to(cx - half, floor)
    ctx.close_path()
    fill(ctx, WHITE)
    keeper(ctx, cx, 430, 88, floor + 2, BG)
    bar(ctx, cx - 322, floor, 644, 104, ROSE)


def household(ctx):                 # triangle over bars reads as "eject"
    cx = 512
    ctx.new_sub_path()
    ctx.move_to(cx, 150)
    ctx.line_to(cx + 330, 404)
    ctx.line_to(cx - 330, 404)
    ctx.close_path()
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_width(60)
    ctx.set_source_rgb(*rgb(WHITE))
    ctx.stroke_preserve()
    ctx.fill()
    w, h, g = 460, 108, 44
    y = 492
    bar(ctx, cx - w / 2 + 44, y, w, h, ROSE)
    bar(ctx, cx - w / 2 - 44, y + h + g, w, h, WHITE)
    bar(ctx, cx - w / 2 + 44, y + 2 * (h + g), w, h, ROSE)


def key_ring(ctx):                  # at 32 px a rosette or a walking figure
    cx, cy, R, thick = 512, 290, 168, 84
    for ang, colour, length in ((-27, ROSE, 470), (27, ROSE, 470), (0, WHITE, 540)):
        ctx.save()
        ctx.translate(cx, cy + 40)
        ctx.rotate(math.radians(ang))
        capsule(ctx, 0, R - 70, 0, length, 100, colour)
        capsule(ctx, 0, length - 10, 96, length - 10, 84, colour)
        ctx.restore()
    ring(ctx, cx, cy, R + 26, thick + 52, BG)
    ring(ctx, cx, cy, R, thick, WHITE)


FINAL = [
    ("A-key", key, "Key",
     "Keeps the owner's keys. The bit is the Engen mark; three teeth, three plugins."),
    ("B-hallward", hall_ward, "Hall-ward",
     "stigweard: keeper of the house. The keyhole is the keeper in the door."),
    ("C-tally", gate_tally, "Gate tally",
     "The gate keeps count. Tally marks are a five-bar gate: one post is the "
     "main thread's, its bar closes the gate."),
    ("D-office", office, "Office",
     "The steward's white staff of office over the house key: authority held in trust."),
]
REJECTED = [("x-withheld", withheld), ("x-archdoor", arch_door),
            ("x-household", household), ("x-keyring", key_ring)]


def render(name, draw, folder):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S)
    ctx = cairo.Context(surface)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    tile(ctx)
    draw(ctx)
    path = os.path.join(folder, name + ".png")
    surface.write_to_png(path)
    return path


def small(path, size):
    """Downscale the finished PNG, as a directory listing would."""
    out = os.path.join(WORK, "%s@%d.png" % (os.path.basename(path)[:-4], size))
    subprocess.run(["magick", path, "-resize", "%dx%d" % (size, size),
                    "-define", "png:color-type=6", out], check=True)
    return out


def zoom(path32, bgcolour):
    """8x point-filter enlargement of a 32 px copy on a listing background."""
    out = path32[:-4] + "-x8-%s.png" % bgcolour.lstrip("#")
    subprocess.run(["magick", path32, "-background", bgcolour, "-flatten",
                    "-filter", "point", "-resize", "800%", out], check=True)
    return out


def text(ctx, x, y, s, size, colour, bold=False):
    ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL,
                         cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    ctx.set_source_rgb(*rgb(colour))
    ctx.move_to(x, y)
    ctx.show_text(s)


def wrap(ctx, s, size, width):
    ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    lines, line = [], ""
    for word in s.split():
        trial = (line + " " + word).strip()
        if ctx.text_extents(trial).x_advance > width and line:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line]


def paint(ctx, path, x, y):
    img = cairo.ImageSurface.create_from_png(path)
    ctx.set_source_surface(img, x, y)
    ctx.paint()


def sheet(items):
    """Every option at 256 px, with 64 and 32 px copies on a dark and a light ground."""
    col, pad, head = 344, 44, 76
    W = pad * 2 + col * len(items) - (col - 256)
    H = head + 256 + 28 + 96 + 150
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surface)
    ctx.set_source_rgb(*rgb(LISTING_DARK))
    ctx.paint()
    text(ctx, pad, 46, "steward icon options, round two", 20, "#E8E6E3", bold=True)
    text(ctx, pad + 372, 46, "256 px, then 64 and 32 px downscaled from the 1024 px file, "
         "on a dark and a light listing", 14, "#9A9A9E")
    for i, (name, _draw, title, idea) in enumerate(items):
        x = pad + i * col
        p = os.path.join(OUT, name + ".png")
        paint(ctx, small(p, 256), x, head)
        y = head + 256 + 28
        paint(ctx, small(p, 64), x, y)
        paint(ctx, small(p, 32), x + 64 + 16, y + 32)
        rrect(ctx, x + 132, y - 12, 124, 88, 10)        # light listing chip
        fill(ctx, WHITE)
        paint(ctx, small(p, 64), x + 144, y)
        paint(ctx, small(p, 32), x + 144 + 64 + 12, y + 32)
        y += 96 + 22
        text(ctx, x, y, name[0], 20, ROSE, bold=True)
        text(ctx, x + 24, y, title, 20, "#E8E6E3", bold=True)
        text(ctx, x, y + 22, name + ".png", 12, "#77777B")
        for k, line in enumerate(wrap(ctx, idea, 13.5, 268)):
            text(ctx, x, y + 46 + k * 19, line, 13.5, "#B9B7B4")
    out = os.path.join(OUT, "sheet.png")
    surface.write_to_png(out)
    return out


if __name__ == "__main__":
    os.makedirs(WORK, exist_ok=True)
    for name, draw, _title, _idea in FINAL:
        p = render(name, draw, OUT)
        zoom(small(p, 32), LISTING_DARK)
        zoom(small(p, 32), WHITE)
        print(p)
    if "all" in sys.argv:
        for name, draw in REJECTED:
            p = render(name, draw, WORK)
            zoom(small(p, 32), LISTING_DARK)
            small(p, 256)
            print(p)
    print(sheet(FINAL))
