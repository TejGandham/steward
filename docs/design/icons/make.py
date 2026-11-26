#!/usr/bin/env python3
"""Steward icon options, round two, and the proportion revisions of option A.

Draws each option with pycairo at 1024x1024 (strokes and round caps are real),
makes the 256/64/32 px copies by downscaling the finished PNG with ImageMagick,
and lays them out on contact sheets.

Brand reference: engen-website favicon.svg and index.html.
  tile    #330D15, corner radius 22 of 100, transparent corners
  bars    44 x 15, rx 4; rose #D24A5E top and bottom, off-white #F6EFEE middle
          set 10 to the left; 5.5 between bars
  site    page #F6EFEE, ink #3C1019, on-light accent #B7364A, muted #8A666D

Usage:  python3 make.py          the four options and sheet.png; the key
                                 revisions A1-A3 as PNG and SVG, and A-revisions.png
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
LISTING_LIGHT = "#FAFAF8"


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


# --------------------------------------------------------------------------
# A, revised. Proportions of a real key: the bow is the largest part, a bare
# shaft shows between the bow and the bit, the teeth are shorter than the bow
# is wide, and the bit sits compact at the end of the shaft. The bit is still
# the Engen mark's three bars: rose / off-white / rose, the middle one set back.
#
# One list of filled shapes feeds both the PNG (cairo) and the SVG, so the two
# files of a variant cannot drift apart. The SVG uses fills only, no strokes.
#
#   D      bow outer diameter          t      bow ring thickness
#   sw     shaft width                 bare   bare shaft from bow to first tooth
#   th     tooth height                gap    gap between teeth
#   long   outer teeth, past the shaft short  middle tooth, past the shaft
#   tip    shaft past the last tooth   angle  degrees, clockwise; side -1 puts
#                                             the teeth on the left
# --------------------------------------------------------------------------
KEY_REVISIONS = [
    ("A1", dict(D=404, t=112, sw=110, bare=140, th=78, gap=28, long=194, short=126),
     "Upright, bold",
     "Bow 404, teeth 194, bare shaft 140. Bit flush with the end of the shaft."),
    ("A2", dict(D=368, t=104, sw=100, bare=172, th=72, gap=24, long=164, short=106, tip=30),
     "Upright, slender",
     "Bow 368, teeth 164, bare shaft 172. Smaller bit, shaft tip past it."),
    ("A3", dict(D=380, t=106, sw=104, bare=150, th=76, gap=28, long=176, short=114, tip=30,
                angle=-30, side=-1),
     "Leaning, 30 degrees",
     "Bow 380, teeth 176, bare shaft 150. Bow top left, shaft tip past the bit."),
]
KEY_CURRENT_NOTE = "As picked: bow 320, teeth 292, bare shaft 84."


def key_shapes(p):
    """The key as filled shapes, centred on the tile.

    Returns (shapes, pivot, angle): shapes in tile coordinates before the turn,
    the bow centre they turn about, and the turn in degrees.
    """
    R, t, sw, th, gap = p["D"] / 2, p["t"], p["sw"], p["th"], p["gap"]
    side, tip, angle = p.get("side", 1), p.get("tip", 0), p.get("angle", 0)
    r = th * 4 / 15                             # the Engen bar's corner radius
    y1 = R + p["bare"]
    y_end = y1 + 3 * th + 2 * gap + tip
    shapes = []                                 # bow centre at 0,0 for now
    for i, (colour, length) in enumerate(((ROSE, p["long"]), (WHITE, p["short"]),
                                          (ROSE, p["long"]))):
        y = y1 + i * (th + gap)
        if side > 0:
            shapes.append(("rrect", 0, y, sw / 2 + length, th, (0, r, r, 0), colour))
        else:
            shapes.append(("rrect", -sw / 2 - length, y, sw / 2 + length, th, (r, 0, 0, r), colour))
    tip_r = r if tip else 0                     # a flush bit keeps a square inner corner
    corners = (0, 0, tip_r, r) if side > 0 else (0, 0, r, tip_r)
    shapes.append(("rrect", -sw / 2, R - t / 2, sw, y_end - (R - t / 2), corners, WHITE))
    shapes.append(("ring", 0, 0, R, t, WHITE))

    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    xs, ys = [-R, R], [-R, R]                   # the bow, then every corner, turned
    for _kind, x, y, w, h, _r, _colour in shapes[:-1]:
        for px, py in ((x, y), (x + w, y), (x, y + h), (x + w, y + h)):
            xs.append(px * c - py * s)
            ys.append(px * s + py * c)
    bx = S / 2 - (min(xs) + max(xs)) / 2
    by = S / 2 - (min(ys) + max(ys)) / 2
    placed = []
    for sh in shapes:
        if sh[0] == "ring":
            placed.append(("ring", bx, by, sh[3], sh[4], sh[5]))
        else:
            placed.append(("rrect", sh[1] + bx, sh[2] + by) + sh[3:])
    return placed, (bx, by), angle


def draw_shapes(ctx, shapes, pivot, angle):
    ctx.save()
    ctx.translate(*pivot)
    ctx.rotate(math.radians(angle))
    ctx.translate(-pivot[0], -pivot[1])
    for sh in shapes:
        if sh[0] == "ring":
            _kind, cx, cy, R, t, colour = sh
            ctx.new_sub_path()
            ctx.arc(cx, cy, R, 0, 2 * math.pi)
            ctx.new_sub_path()
            ctx.arc(cx, cy, R - t, 0, 2 * math.pi)
            ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
            fill(ctx, colour)
            ctx.set_fill_rule(cairo.FILL_RULE_WINDING)
        else:
            _kind, x, y, w, h, r, colour = sh
            rrect(ctx, x, y, w, h, r)
            fill(ctx, colour)
    ctx.restore()


def num(v):
    return ("%.2f" % v).rstrip("0").rstrip(".")


def svg_path(sh):
    if sh[0] == "ring":
        _kind, cx, cy, R, t, _colour = sh
        d = ""
        for rad in (R, R - t):
            d += "M%s %sa%s %s 0 1 0 %s 0a%s %s 0 1 0 %s 0Z" % (
                num(cx - rad), num(cy), num(rad), num(rad), num(2 * rad),
                num(rad), num(rad), num(-2 * rad))
        return d
    _kind, x, y, w, h, (tl, tr, br, bl), _colour = sh

    def corner(rad, px, py):
        return "A%s %s 0 0 1 %s %s" % (num(rad), num(rad), num(px), num(py)) if rad else ""

    return ("M%s %sH%s" % (num(x + tl), num(y), num(x + w - tr)) + corner(tr, x + w, y + tr)
            + "V%s" % num(y + h - br) + corner(br, x + w - br, y + h)
            + "H%s" % num(x + bl) + corner(bl, x, y + h - bl)
            + "V%s" % num(y + tl) + corner(tl, x + tl, y) + "Z")


def write_svg(name, shapes, pivot, angle):
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
             % (S, S, S, S),
             '  <rect width="%d" height="%d" rx="%s" fill="%s"/>' % (S, S, num(22 * U), BG)]
    turn = ' transform="rotate(%s %s %s)"' % (num(angle), num(pivot[0]), num(pivot[1])) if angle else ""
    lines.append("  <g%s>" % turn)
    for sh in shapes:
        rule = ' fill-rule="evenodd"' if sh[0] == "ring" else ""
        lines.append('    <path fill="%s"%s d="%s"/>' % (sh[-1], rule, svg_path(sh)))
    lines += ["  </g>", "</svg>", ""]
    path = os.path.join(OUT, name + ".svg")
    with open(path, "w") as f:
        f.write("\n".join(lines))
    return path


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


def revisions_sheet(items, out_name):
    """Each key at 256, 64 and 32 px: a dark listing band, then a light one."""
    col, pad, head, band = 356, 44, 76, 304
    W = pad * 2 + col * (len(items) - 1) + 332
    H = head + 2 * band + 150
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surface)
    ctx.set_source_rgb(*rgb(LISTING_DARK))
    ctx.paint()
    ctx.rectangle(0, head + band, W, band)
    fill(ctx, LISTING_LIGHT)
    text(ctx, pad, 46, "steward icon A, key proportions", 20, "#E8E6E3", bold=True)
    text(ctx, pad + 372, 46, "256 px, then 64 and 32 px downscaled from each 1024 px file; "
         "dark listing above, light listing below", 14, "#9A9A9E")
    for i, (name, title, note) in enumerate(items):
        x = pad + i * col
        p = os.path.join(OUT, name + ".png")
        for y in (head + 24, head + band + 24):
            paint(ctx, small(p, 256), x, y)
            paint(ctx, small(p, 64), x + 268, y)
            paint(ctx, small(p, 32), x + 268, y + 64 + 20)
        y = head + 2 * band + 38
        label = name.split("-")[0]
        text(ctx, x, y, label, 20, ROSE, bold=True)
        text(ctx, x + 14 * len(label) + 12, y, title, 20, "#E8E6E3", bold=True)
        files = name + ".png" if name == "A-key" else name + ".png, " + name + ".svg"
        text(ctx, x, y + 22, files, 12, "#77777B")
        for k, line in enumerate(wrap(ctx, note, 13.5, 310)):
            text(ctx, x, y + 46 + k * 19, line, 13.5, "#B9B7B4")
    out = os.path.join(OUT, out_name)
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
    for name, params, _title, _note in KEY_REVISIONS:
        placed = key_shapes(params)
        p = render(name, lambda ctx, placed=placed: draw_shapes(ctx, *placed), OUT)
        zoom(small(p, 32), LISTING_DARK)
        zoom(small(p, 32), LISTING_LIGHT)
        print(p)
        print(write_svg(name, *placed))
    print(revisions_sheet([("A-key", "current", KEY_CURRENT_NOTE)]
                          + [(n, t, note) for n, _p, t, note in KEY_REVISIONS],
                          "A-revisions.png"))
