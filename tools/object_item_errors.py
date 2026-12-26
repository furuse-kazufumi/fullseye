#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""How far the items of ``object_table`` are from the formula, by size: discs, ellipses, rectangles, rings, L-shapes, balls,
ellipsoids and boxes, drawn on the pixel grid at random places and angles. Prints the largest error of each item.

    python tools/object_item_errors.py            # Markdown tables
    python tools/object_item_errors.py --trials 5 # quicker
"""
from __future__ import annotations

import argparse
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from objtable import object_table  # noqa: E402

PI = math.pi


def _ellipse_length(a, b):
    t = (np.arange(4096) + 0.5) * (2 * PI / 4096)
    return float(np.hypot(a * np.sin(t), b * np.cos(t)).mean() * 2 * PI)


def _disc(u, v, d):
    r = d / 2
    return u * u + v * v <= r * r, {
        "area": PI * r * r, "perimeter": 2 * PI * r, "circularity": 1, "circularity_farthest": 1, "compactness": 1, "solidity": 1,
        "roundness": 1, "major": d, "minor": d, "elongation": 1, "anisometry": 1, "bulkiness": 1, "outer_radius": r, "inner_radius": r,
        "feret_max": d, "feret_min": d, "max_diameter": d, "equiv_diameter": d, "dist_mean": r, "contlength": 2 * PI * r, "ra": r, "rb": r,
        "inner_width": d / math.sqrt(2), "moments_phi1": 1 / (2 * PI), "moments_psi1": 1 / (16 * PI * PI)}


def _long_ellipse(u, v, d):
    a, b = d / 2, d / 4
    length = _ellipse_length(a, b)
    return (u / a) ** 2 + (v / b) ** 2 <= 1, {
        "area": PI * a * b, "perimeter": length, "circularity": 4 * PI * PI * a * b / length ** 2, "circularity_farthest": b / a, "solidity": 1,
        "major": 2 * a, "minor": 2 * b, "elongation": 2, "eccentricity": math.sqrt(0.75), "ra": a, "rb": b, "anisometry": 2, "bulkiness": 1,
        "struct_factor": 1, "outer_radius": a, "inner_radius": b, "feret_max": 2 * a, "feret_min": 2 * b, "max_diameter": 2 * a, "orientation_deg": 0,
        "moments_phi1": (a * a + b * b) / 4 / (PI * a * b), "moments_psi1": 1 / (16 * PI * PI), "thickness_max": None}


def _rectangle(u, v, d):
    w, h = d, d / 2
    return (np.abs(u) <= w / 2) & (np.abs(v) <= h / 2), {
        "area": w * h, "perimeter": 2 * (w + h), "circularity": 4 * PI * w * h / (2 * (w + h)) ** 2, "solidity": 1, "rectangularity": 1, "rect_fill": 1,
        "circularity_farthest": 4 * w * h / (PI * (w * w + h * h)), "rect_length": w, "rect_width": h, "rect_angle_deg": 0, "orientation_deg": 0,
        "feret_max": math.hypot(w, h), "feret_min": h, "outer_radius": math.hypot(w, h) / 2, "inner_radius": h / 2, "elongation": 2,
        "anisometry": 2, "bulkiness": PI / 3, "thickness_max": h, "moments_psi1": 1 / 144}


def _ring(u, v, d):
    r, q = d / 2, d / 4
    s = u * u + v * v
    return (s <= r * r) & (s >= q * q), {
        "area": PI * (r * r - q * q), "perimeter": 2 * PI * (r + q), "contlength": 2 * PI * r, "solidity": 0.75, "circularity_farthest": 0.75,
        "holes": 1, "area_holes": PI * q * q, "euler_number": 0, "inner_radius": q / 2, "outer_radius": r, "bulkiness": 5 / 3}


def _ell(u, v, d):
    t = d / 2
    a = (np.abs(u) <= t) & (np.abs(v) <= t) & ~((u > 0) & (v > 0))
    return a, {"area": 0.75 * d * d, "perimeter": 4 * d, "solidity": 6 / 7, "rect_fill": None, "holes": 0,
               "inner_radius": d / 4 if False else None, "feret_max": d * math.sqrt(2)}


def _ball(u, v, w, d):
    r = d / 2
    return u * u + v * v + w * w <= r * r, {"volume": 4 / 3 * PI * r ** 3, "surface_area_crofton": 4 * PI * r * r, "sphericity_crofton": 1,
                                            "axis1": d, "axis2": d, "axis3": d, "equivalent_diameter": d, "isotropy": 1}


def _ellipsoid(u, v, w, d):
    a, b, c = d / 2, d / 3, d / 4
    p = 1.6075
    s = 4 * PI * (((a * b) ** p + (a * c) ** p + (b * c) ** p) / 3) ** (1 / p)
    vol = 4 / 3 * PI * a * b * c
    return (u / a) ** 2 + (v / b) ** 2 + (w / c) ** 2 <= 1, {
        "volume": vol, "surface_area_crofton": s, "sphericity_crofton": PI ** (1 / 3) * (6 * vol) ** (2 / 3) / s, "axis1": 2 * a, "axis2": 2 * b,
        "axis3": 2 * c, "elongation": a / b, "linearity": 1 - (b / a) ** 2, "planarity": (b * b - c * c) / (a * a), "isotropy": (c / a) ** 2}


def _box(u, v, w, d):
    a, b, c = d, d / 2, d / 2
    vol, s = a * b * c, 2 * (a * b + a * c + b * c)
    return (np.abs(u) <= a / 2) & (np.abs(v) <= b / 2) & (np.abs(w) <= c / 2), {
        "volume": vol, "surface_area_crofton": s, "sphericity_crofton": PI ** (1 / 3) * (6 * vol) ** (2 / 3) / s, "elongation": 2,
        "axis1": a * math.sqrt(5 / 3), "axis2": b * math.sqrt(5 / 3), "axis3": c * math.sqrt(5 / 3)}


def _sample(shape, size, rng):
    half = int(math.ceil(size * 0.9)) + 2
    if shape in (_ball, _ellipsoid, _box):
        g = np.stack(np.meshgrid(*[np.arange(-half, half + 1)] * 3, indexing="ij"), -1) - rng.uniform(-0.5, 0.5, 3)
        q, _ = np.linalg.qr(rng.normal(size=(3, 3)))
        g = g @ q
        mask, truth = shape(g[..., 0], g[..., 1], g[..., 2], size)
        return mask, truth, None
    y, x = np.mgrid[-half:half + 1, -half:half + 1].astype(float)
    dy, dx = rng.uniform(-0.5, 0.5, 2)
    t = rng.uniform(-PI / 2, PI / 2)
    y, x = y - dy, x - dx
    mask, truth = shape(x * math.cos(t) + y * math.sin(t), y * math.cos(t) - x * math.sin(t), size)
    return mask, truth, math.degrees(t)


def errors(shape, sizes, trials, seed=0):
    """``{item: [largest error per size]}``: percent, degrees for angles, a count for whole numbers; None without a value."""
    out: dict = {}
    for k, size in enumerate(sizes):
        rng = np.random.default_rng(seed + k)
        worst: dict = {}
        for _ in range(trials):
            mask, truth, turn = _sample(shape, size, rng)
            truth = {n: v for n, v in truth.items() if v is not None}
            t = object_table([mask], features=list(truth))
            for n, want in truth.items():
                got = float(t[n][0])
                if n.endswith("_deg"):
                    e = abs((got + turn + 90) % 180 - 90)
                elif n in ("holes", "euler_number"):
                    e = abs(got - want)
                else:
                    e = 100 * abs(got - want) / want
                worst[n] = max(worst.get(n, 0.0), e) if e == e and worst.get(n, 0.0) is not None else None
        for n, e in worst.items():
            out.setdefault(n, []).append(e)
    return out


SHAPES = (("disc, diameter d", _disc, (3, 5, 8, 12, 20, 40, 100)), ("ellipse d x d/2", _long_ellipse, (4, 6, 10, 16, 30, 60, 120)),
          ("rectangle d x d/2, turned", _rectangle, (4, 6, 10, 16, 30, 60, 120)), ("ring d, hole d/2", _ring, (6, 10, 16, 30, 60, 120)),
          ("L-shape d", _ell, (4, 6, 10, 16, 30, 60, 120)), ("ball, diameter d", _ball, (3, 5, 8, 12, 20, 40)),
          ("ellipsoid d x 2d/3 x d/2", _ellipsoid, (5, 8, 12, 20, 40)), ("box d x d/2 x d/2, turned", _box, (5, 8, 12, 20, 40)))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--trials", type=int, default=40)
    a = p.parse_args(argv)
    for title, shape, sizes in SHAPES:
        found = errors(shape, sizes, a.trials)
        print("\n%s\n\n| item | %s |\n|---|%s" % (title, " | ".join("d = %d" % s for s in sizes), "---|" * len(sizes)))
        for n, row in found.items():
            unit = "deg" if n.endswith("_deg") else "" if n in ("holes", "euler_number") else "%"
            print("| `%s` | %s |" % (n, " | ".join("no value" if e is None else ("%.1f %s" % (e, unit)).strip() for e in row)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
