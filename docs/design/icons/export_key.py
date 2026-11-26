#!/usr/bin/env python3
"""Write the A3 Key icon masters from the drawing code in make.py.

    python3 export_key.py      A3.svg (vector), A3.png (1024), A3@2048.png

make.py turns the A3 entry of KEY_REVISIONS into one list of filled shapes.
The SVG and both PNGs come from that list, so they are one drawing. Only the
A3 files are written; run make.py itself for the whole round. Needs pycairo.
"""
import math
import os
import sys

import cairo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make  # noqa: E402

NAME = "A3"


def placed():
    params = {name: p for name, p, _title, _note in make.KEY_REVISIONS}[NAME]
    return make.key_shapes(params)


def png(size, filename):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surface)
    ctx.scale(size / make.S, size / make.S)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    make.tile(ctx)
    make.draw_shapes(ctx, *placed())
    path = os.path.join(HERE, filename)
    surface.write_to_png(path)
    return path


if __name__ == "__main__":
    make.OUT = HERE
    print(make.write_svg(NAME, *placed()))
    print(png(make.S, NAME + ".png"))
    print(png(2 * make.S, NAME + "@2048.png"))
