#!/usr/bin/env python3
"""Write the Key icon masters from the drawing code in make.py.

    python3 export_key.py      A-key.svg (vector), A-key.png (1024), A-key@2048.png

The same tile() and key() paths go to a cairo SVG surface and to PNG
surfaces, so the SVG and the PNGs are one drawing. Needs pycairo.
"""
import os
import sys

import cairo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make  # noqa: E402


def draw(ctx, scale):
    ctx.scale(scale, scale)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    make.tile(ctx)
    make.key(ctx)


def png(size, name):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    draw(cairo.Context(surface), size / make.S)
    path = os.path.join(HERE, name)
    surface.write_to_png(path)
    return path


def svg(name):
    path = os.path.join(HERE, name)
    surface = cairo.SVGSurface(path, make.S, make.S)
    surface.set_document_unit(cairo.SVGUnit.PX)
    draw(cairo.Context(surface), 1)
    surface.finish()
    # cairo leaves the bow's full-circle stroke open, so SVG renderers draw a
    # hairline seam where its butt caps meet. Closing it removes the seam
    # without moving any edge.
    with open(path) as f:
        text = f.read()
    text = text.replace('530 210.144531 530 272 "/>', '530 210.144531 530 272 Z"/>')
    with open(path, "w") as f:
        f.write(text)
    return path


if __name__ == "__main__":
    print(svg("A-key.svg"))
    print(png(make.S, "A-key.png"))
    print(png(2 * make.S, "A-key@2048.png"))
