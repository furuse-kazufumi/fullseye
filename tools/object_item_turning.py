#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""How much every item of ``object_table`` changes when the same part lies in another direction: the source of the ``wobble`` columns.

Seven parts are drawn from their formulas (nothing is resampled), turned by 0, 5, ... 90 degrees, three times each and every time on
another place between the pixels. The *swing* of an item is its largest minus its smallest value over all that, divided by the mean size of the value;
for an item one takes the largest of the seven parts. A part on which an item is 0 by symmetry (the third moments of an ellipse)
says nothing about it and is left out for that item.

    python tools/object_item_turning.py            # the swings, as they stand in objitems._WOBBLE
    python tools/object_item_turning.py --all      # also of the items that must change
    python tools/object_item_turning.py --resample # what turning the picture itself (order 1) adds to the grey items
"""
from __future__ import annotations

import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import objitems  # noqa: E402
from objtable import object_table  # noqa: E402

SIZES = (10, 30, 100, 300)
SIZES_3D = (10, 30, 100)


# ---- parts, u to the right and v down in units of the largest diameter (about 1) ------------------------------------------ #
def _rectangle(u, v):
    return (abs(u) <= 0.447) & (abs(v) <= 0.2235)


def _ellipse(u, v):
    return (u / 0.5) ** 2 + (v / 0.25) ** 2 <= 1


def _angle(u, v):
    u, v = u + 0.4, v + 0.25
    return ((u >= 0) & (u <= 0.85) & (v >= 0) & (v <= 0.22)) | ((u >= 0) & (u <= 0.25) & (v >= 0) & (v <= 0.6))


def _triangle(u, v):
    return (v <= 0.2) & (v >= -0.35 + 0.55 * (u + 0.1) / 0.6) & (v >= -0.35 - 0.55 * (u + 0.1) / 0.4)


def _bracket(u, v):
    m = ((abs(u) <= 0.45) & (abs(v) <= 0.13)) | ((abs(u - 0.32) <= 0.13) & (v >= 0) & (v <= 0.36))
    return m & ~((u + 0.25) ** 2 + v ** 2 <= 0.07 ** 2)


def _pear(u, v):
    t = np.arctan2(v, u)
    return np.hypot(u, v) <= 0.36 + 0.12 * np.cos(t) + 0.05 * np.cos(2 * t + 0.6)


def _star(u, v):
    t = np.arctan2(v, u)
    return np.hypot(u, v) <= 0.38 + 0.12 * np.cos(5 * t) + 0.03 * np.cos(t)


PARTS = {f.__name__[1:]: f for f in (_rectangle, _ellipse, _angle, _triangle, _bracket, _pear, _star)}


def _box3(u, v, w):
    return (abs(u) <= 0.4) & (abs(v) <= 0.25) & (abs(w) <= 0.15)


def _ellipsoid(u, v, w):
    return (u / 0.5) ** 2 + (v / 0.33) ** 2 + (w / 0.2) ** 2 <= 1


def _angle3(u, v, w):
    return ((abs(u) <= 0.42) & (abs(v + 0.12) <= 0.12) & (abs(w) <= 0.13)) | ((abs(u + 0.28) <= 0.14) & (abs(v - 0.1) <= 0.34) & (abs(w) <= 0.13))


def _club(u, v, w):
    r = 0.2 + 0.08 * np.clip(u * 2, -1, 1)
    return (abs(u) <= 0.46) & (v ** 2 + (w * 1.3) ** 2 <= r * r)


def _plate(u, v, w):
    return (np.hypot(u, v * 1.4) <= 0.48) & (abs(w) <= 0.1) & (np.hypot(u - 0.2, v) >= 0.1)


# The smallest rectangle around a triangle can lie on any of its three sides, all three have the same area; around the star it is nearly
# so. Length and width then jump by 22 %: a property of the part, not of the pixels.
UNCLEAR = {n: ("triangle", "star") for n in ("rect_length", "rect_width", "rect2_len1", "rect2_len2")}
PARTS_3D = {f.__name__[1:]: f for f in (_box3, _ellipsoid, _angle3, _club, _plate)}


def _paint(u, v, stripe=0.0, d=1.0):
    """Colour of the part at its own coordinates; *stripe* > 0 adds stripes of that many pixels, a texture with a direction."""
    base = 120 + 50 * u + 30 * v + 25 * np.sin(5 * u + 1) * np.cos(4 * v)
    if stripe:
        base = 125 + 90 * np.sin(2 * np.pi * u * d / stripe)
    return np.stack([base, 0.7 * base + 30 * v + 10, 0.4 * base - 20 * u + 20], -1)


def draw(part, d, degrees, shift=(0.0, 0.0), stripe=0.0, sub=4, room=1.25):
    """Label image and colour picture of a part of the size *d*, turned counter-clockwise; the grey value is that of the pixel centre."""
    n = int(np.ceil(d * room)) + 6
    s = (np.arange(n * sub) + 0.5) / sub - n / 2
    a = np.radians(degrees)

    def own(axis_x, axis_y):
        x, y = np.meshgrid(axis_x - shift[1], axis_y - shift[0])
        return (x * np.cos(a) - y * np.sin(a)) / d, (x * np.sin(a) + y * np.cos(a)) / d
    inside = PARTS[part](*own(s, s)).reshape(n, sub, n, sub).mean((1, 3)) >= 0.5
    c = np.arange(n) + 0.5 - n / 2
    picture = np.where(inside[..., None], _paint(*own(c, c), stripe, d), 30.0)
    return inside.astype(np.int32), np.clip(np.rint(picture), 0, 255).astype(np.uint8)


def draw3(part, d, turn, shift, sub=2):
    n = int(np.ceil(d * 1.15)) + 4
    s = ((np.arange(n * sub) + 0.5) / sub - n / 2).astype(np.float32)
    out = np.zeros((n, n, n), np.int32)
    y, x = np.meshgrid(s - shift[1], s - shift[2], indexing="ij")
    for k in range(n):
        z = (s[k * sub:(k + 1) * sub] - shift[0])[:, None, None]
        u, v, w = ((turn[i, 0] * x + turn[i, 1] * y + turn[i, 2] * z) / d for i in range(3))
        out[k] = PARTS_3D[part](u, v, w).reshape(sub, n, sub, n, sub).mean((0, 2, 4)) >= 0.5
    return out


def _swing(rows, names):
    v = np.array([[np.nan if t[n][0] is None else float(t[n][0]) for n in names] for t in rows])
    return v.max(0) - v.min(0), np.abs(v).mean(0)


def swings(sizes=SIZES, angles=tuple(range(0, 91, 5)), stripe=0.0, items=None, places=1):
    """``{item: [swing for each size]}`` of the flat items, places and angles left out, and the parts it was taken from."""
    names = items or [n for n, i in objitems.ITEMS.items() if (n, 2) in _given() and i.turning != "follows" and i.needs != "pattern"]
    rng = np.random.default_rng(0)
    spread, size = np.zeros((2, len(PARTS), len(sizes), len(names)))
    for p, part in enumerate(PARTS):
        for k, d in enumerate(sizes):
            rows = []
            for a in tuple(angles) * places:
                lab, pic = draw(part, d, a, rng.uniform(-0.5, 0.5, 2), stripe)
                rows.append(object_table(lab, image=pic, features=names))
            spread[p, k], size[p, k] = _swing(rows, names)
    for p, part in enumerate(PARTS):
        for i, n in enumerate(names):
            if part in UNCLEAR.get(n, ()):
                size[p, :, i] = 0.0
    return _worst(names, sizes, spread, size)


def swings3(sizes=SIZES_3D, count=12):
    """The same for the items that only a volume has, over *count* random directions."""
    names = [n for n, i in objitems.ITEMS.items() if (n, 3) in _given() and (n, 2) not in _given() and i.turning != "follows" and n != "form"]
    rng = np.random.default_rng(0)
    turns = [np.eye(3)] + [_random_turn(rng) for _ in range(count - 1)]
    spread, size = np.zeros((2, len(PARTS_3D), len(sizes), len(names)))
    for p, part in enumerate(PARTS_3D):
        for k, d in enumerate(sizes):
            rows = [object_table(draw3(part, d, t, rng.uniform(-0.5, 0.5, 3)), features=names) for t in turns]
            spread[p, k], size[p, k] = _swing(rows, names)
    return _worst(names, sizes, spread, size)


def _given():
    from objtable import _GIVES
    return _GIVES


def _random_turn(rng):
    q, r = np.linalg.qr(rng.normal(size=(3, 3)))
    q = q * np.sign(np.diag(r))
    return q if np.linalg.det(q) > 0 else -q


def _worst(names, sizes, spread, size):
    """Largest relative swing over the parts that have the item at all (at least 10 % of the largest value among the parts, in the finest picture)."""
    fine = size[:, -1]
    has = (fine > 0) & (fine > 0.10 * np.nanmax(fine, axis=0))
    with np.errstate(invalid="ignore", divide="ignore"):
        rel = np.where(size > 0, spread / size, 0.0)
    rel = np.where(has[:, None], rel, -np.inf)
    return {n: [float(x) if x >= 0 else float("nan") for x in rel[:, :, i].max(0)] for i, n in enumerate(names)}


def resampled(d=100, angles=tuple(range(0, 91, 5))):
    """Swing of the grey, colour and texture items when the finished picture is turned (order 1), next to the drawn one."""
    from scipy.ndimage import rotate
    names = [n for n, i in objitems.ITEMS.items() if i.group in ("gray", "color", "texture") and i.turning != "follows" and (n, 2) in _given()]
    out = {}
    for kind in ("drawn", "resampled"):
        rows = {p: [] for p in PARTS}
        for p in PARTS:
            lab0, pic0 = draw(p, d, 0, room=1.6)
            for a in angles:
                if kind == "drawn":
                    lab, pic = draw(p, d, a, room=1.6)
                else:
                    lab = (rotate(lab0.astype(float), a, reshape=False, order=1) >= 0.5).astype(np.int32)
                    pic = np.clip(np.rint(rotate(pic0.astype(float), a, reshape=False, order=1, cval=30.0)), 0, 255).astype(np.uint8)
                rows[p].append(object_table(lab, image=pic, features=names))
        s = np.array([_swing(r, names) for r in rows.values()])
        out[kind] = _worst(names, (d,), s[:, 0][:, None], s[:, 1][:, None])
    return {n: (out["drawn"][n][0], out["resampled"][n][0]) for n in names}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--all", action="store_true")
    p.add_argument("--resample", action="store_true")
    a = p.parse_args(argv)
    if a.resample:
        for n, (x, y) in resampled().items():
            print("%-24s drawn %6.1f %%   turned picture %6.1f %%" % (n, 100 * x, 100 * y))
        return 0
    for found in (swings(places=3), swings3(count=24)):
        for n, v in found.items():
            kind = objitems.ITEMS[n].turning
            if a.all or kind == "same":
                print("%s|%s%s" % (n, "|".join("%.2g" % (100 * x) for x in v), "" if kind == "same" else "|" + kind))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
