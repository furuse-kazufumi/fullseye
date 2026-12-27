# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The area that the regions of a window are compared with: some of the regions, a rectangle, a circle, or an outline drawn by hand.

In words: ``regions 3,7``, ``rect 10,20,100,50`` (first column, first row, width, height), ``circle 60,40,25`` (centre x, y, radius), ``polygon
1,1 80,5 40,60``; several with ``;`` between them are taken together. All in pixels, 0 is the centre of the first one. A pixel belongs to a circle or a
polygon when its centre does (on the outline: at the top and at the left). The numbers are those of ``pattern_overlap`` and ``pattern_overlap_share`` of ``fullseye.object_table(pattern=...)``.

Without a window: this module needs only numpy.
"""
from __future__ import annotations

import math
import re
from fractions import Fraction

import numpy as np

KEYS = ("pattern_overlap", "pattern_overlap_share")
#: What can be asked: the words of the command, and the comparison.
WAYS = {"overlap": ("cmp", "pattern_overlap", ">", ("num", 0)), "inside": ("cmp", "pattern_overlap_share", "==", ("num", 1)),
        "apart": ("cmp", "pattern_overlap", "==", ("num", 0))}
MOST_POINTS = 5000


def _numbers(text, least, words):
    try:
        found = [float(w) for w in re.split(r"[\s,]+", text.strip()) if w]
    except ValueError:
        found = []
    if len(found) < least or not all(map(math.isfinite, found)):
        raise ValueError("the area is not complete: %s" % words)
    return found


def _region(word):
    """The number of a region, exactly: a float would make another number of a long one."""
    try:
        return int(word)
    except ValueError:                                                             # 3.0 and 1e3 are whole as well
        value = Fraction(word)
        if value.denominator != 1:
            raise ValueError("regions takes the numbers of regions: regions 3,7") from None
        return int(value)


def _tidy(value):
    return "%g" % round(value, 2)


def read(text):
    """``[(kind, numbers)]`` of the words above."""
    out = []
    for part in filter(None, (p.strip() for p in str(text).split(";"))):
        kind, _, rest = part.partition(" ")
        kind = kind.casefold()
        if kind == "regions":
            _numbers(rest, 1, "regions 3,7")
            out.append((kind, tuple(dict.fromkeys(_region(w) for w in re.split(r"[\s,]+", rest.strip()) if w))))
        elif kind == "rect":
            found = _numbers(rest, 4, "rect X,Y,WIDTH,HEIGHT")
            if len(found) != 4 or found[2] <= 0 or found[3] <= 0:
                raise ValueError("a rectangle takes X,Y,WIDTH,HEIGHT, and width and height are above 0")
            out.append((kind, tuple(found)))
        elif kind == "circle":
            found = _numbers(rest, 3, "circle X,Y,RADIUS")
            if len(found) != 3 or found[2] <= 0:
                raise ValueError("a circle takes X,Y,RADIUS, and the radius is above 0")
            out.append((kind, tuple(found)))
        elif kind == "polygon":
            found = _numbers(rest, 6, "polygon X1,Y1 X2,Y2 X3,Y3 ...")
            if len(found) % 2 or len(found) > 2 * MOST_POINTS:
                raise ValueError("a polygon takes pairs X,Y, at least 3 and at most %d" % MOST_POINTS)
            out.append((kind, tuple(found)))
        else:
            raise ValueError("unknown area %r: use regions 3,7 or rect X,Y,WIDTH,HEIGHT or circle X,Y,RADIUS or polygon X1,Y1 X2,Y2 X3,Y3" % kind)
    if not out:
        raise ValueError("the area is empty: use regions 3,7 or rect X,Y,WIDTH,HEIGHT or circle X,Y,RADIUS or polygon X1,Y1 X2,Y2 X3,Y3")
    return out


def text_of(shapes):
    """The words for shapes, short enough to be read; :func:`read` gives the same shapes again (to 1/100 pixel)."""
    return "; ".join("%s %s" % (kind, " ".join("%s,%s" % (_tidy(a), _tidy(b)) for a, b in zip(v[::2], v[1::2])) if kind == "polygon"
                                else ",".join(str(n) if kind == "regions" else _tidy(n) for n in v)) for kind, v in shapes)


def mask_of(shapes, shape, layers=None, numbers=()):
    """The area as a mask of *shape*. *layers*: ``(n, height, width)`` with 0 or the row of a region + 1; *numbers*: the number of each row."""
    high, wide = shape
    out = np.zeros(shape, bool)
    for kind, v in shapes:
        if kind == "regions":
            numbers = np.asarray(numbers)
            gone = [n for n in v if n not in set(numbers.tolist())]
            if gone:
                raise ValueError("there is no region %s" % ", ".join(map(str, gone)))
            wanted = np.zeros(len(numbers) + 1, bool)
            wanted[1:] = np.isin(numbers, np.array(v, numbers.dtype))              # of one type: mixed ones are compared as floats
            for layer in layers:
                out |= wanted[layer]
        elif kind == "rect":
            x, y, w, h = v
            rows, cols = (slice(max(0, math.ceil(a - 1e-9)), max(0, min(n, math.ceil(a + b - 1e-9)))) for a, b, n in ((y, h, high), (x, w, wide)))
            out[rows, cols] = True
        elif kind == "circle":
            x, y, r = v
            rows, cols = (slice(max(0, math.ceil(a - r)), max(0, min(n, math.floor(a + r) + 1))) for a, n in ((y, high), (x, wide)))
            yy, xx = np.ogrid[rows, cols]
            out[rows, cols] |= (xx - x) ** 2 + (yy - y) ** 2 <= r * r
        else:
            _polygon(out, np.reshape(v, (-1, 2)))
    if not out.any():
        raise ValueError("no pixel of the picture lies in the area %s" % text_of(shapes))
    return out


def _polygon(out, points):
    """Even-odd filling, row by row: a pixel whose centre lies between the 1st and 2nd, 3rd and 4th ... crossing of its row."""
    high, wide = out.shape
    x0, y0 = points.T
    x1, y1 = np.roll(points, -1, 0).T
    first, last = max(0, math.ceil(y0.min())), min(high - 1, math.floor(y0.max()))
    for y in range(first, last + 1):
        cut = (y0 <= y) != (y1 <= y)
        at = np.sort(x0[cut] + (y - y0[cut]) / (y1[cut] - y0[cut]) * (x1[cut] - x0[cut]))
        for a, b in zip(at[::2], at[1::2]):
            a, b = max(0, math.ceil(a)), min(wide, math.ceil(b))
            if b > a:
                out[y, a:b] = True


def overlap(mask, layers, area):
    """``(pixels of each region in the mask, share of the region)``. Regions may lie over each other: each counts with all its pixels."""
    area = np.asarray(area, float)
    rows, cols = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
    part = slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1)
    inside, common = mask[part], np.zeros(len(area) + 1)
    for layer in layers:
        common += np.bincount(layer[part][inside], minlength=len(area) + 1)
    return common[1:], common[1:] / np.maximum(area, 1)
