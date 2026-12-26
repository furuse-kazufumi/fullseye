#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Time of ``object_table`` and ``object_select`` for many regions, item by item, next to scikit-image and OpenCV.

    python tools/bench_object_table.py            # 100, 10,000 and 100,000 regions, a million single pixels
    python tools/bench_object_table.py --small    # without the million
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import tracemalloc

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from objitems import ITEMS  # noqa: E402
from objtable import _GIVES, object_select, object_table  # noqa: E402


def grains(count, seed=0):
    """About *count* irregular grains of some 60 pixels, as a label image with its grey picture."""
    from scipy import ndimage
    side = int(np.sqrt(count) * 13)
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:side, :side]
    k = int(np.ceil(side / 13))
    c = rng.uniform(4.5, 8.5, (k, k, 2))
    r = rng.uniform(3, 5, (k, k))
    i, j = y // 13, x // 13
    wave = ndimage.gaussian_filter(rng.normal(size=(side, side)), 1) * 3
    inside = np.hypot(y - 13 * i - c[i, j, 0], (x - 13 * j - c[i, j, 1]) * 1.3) + wave < r[i, j]
    return ndimage.label(inside)[0].astype(np.int32), rng.random((side, side))


def best(fn, repeat=3):
    times = []
    for _ in range(repeat):
        t = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t)
        if times[-1] > 5:
            break
    return min(times)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--small", action="store_true")
    a = p.parse_args(argv)
    import cv2
    from skimage.measure import regionprops_table
    cv2.setNumThreads(1)
    same = ("area", "centroid", "bbox", "perimeter", "eccentricity", "major_axis_length", "minor_axis_length", "orientation", "solidity",
            "euler_number")
    ours = "area row col row_min col_min row_max col_max perimeter eccentricity major minor orientation_deg solidity euler_number"
    print("| regions | picture | OpenCV: area, box, centre (labels it too) | ours: the same | scikit-image: 10 properties | ours: the same |\n"
          "|---|---|---|---|---|---|")
    for count in (100, 10000, 100000):
        lab, _ = grains(count)
        mask = (lab > 0).astype(np.uint8)
        one = best(lambda: cv2.connectedComponentsWithStats(mask, connectivity=4))
        two = best(lambda: object_table(lab, features="area row col row_min col_min row_max col_max"))
        three = best(lambda: regionprops_table(lab, properties=same), 1)
        four = best(lambda: object_table(lab, features=ours))
        print("| %d | %d x %d | %.4f s | %.4f s | %.2f s | %.3f s |" % (lab.max(), *lab.shape, one, two, three, four))
    lab, grey = grains(10000)
    colour = np.stack([grey, grey[::-1], grey.T], -1)
    pattern = lab == 5
    groups: dict = {}
    for (name, d), (fn, cost) in _GIVES.items():
        if d == 2:
            groups.setdefault(fn, (cost, []))[1].append(name)
    print("\n| items | %d grains |%s\n|---|---|%s" % (lab.max(), "" if a.small else " 1,000,000 single pixels |", "" if a.small else "---|"))
    many = np.zeros((2000, 2000), np.int32)
    many[::2, ::2] = np.arange(1, 1000001).reshape(1000, 1000)
    shade = np.random.default_rng(1).random(many.shape)
    paint = np.stack([shade] * 3, -1)
    for fn, (cost, names) in groups.items():
        t = best(lambda: object_table(lab, colour if ITEMS[names[0]].needs == "color" else grey, names, pattern=pattern), 1)
        row = "| %s | %.3f s |" % (" ".join("`%s`" % n for n in names), t)
        if not a.small:
            u = best(lambda: object_table(many, paint if ITEMS[names[0]].needs == "color" else shade, names, pattern=many == 5), 1)
            row += " %.2f s |" % u
        print(row, flush=True)
    if a.small:
        return 0
    print()
    for title, call in (("basic", lambda: object_table(many, features="basic")),
                        ("basic and shape", lambda: object_table(many)),
                        ("basic, sorted by row", lambda: object_table(many, features="basic", sort="-row")),
                        ("select area and place", lambda: object_select(many, "area < 5 and row > 1000", sort="-col")),
                        ("select by roundness (no value in any)", lambda: object_select(many, "circularity > 0.5"))):
        t = best(call, 2)
        tracemalloc.start()
        call()
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        print("1,000,000 single pixels, %s: %.2f s, extra memory %.1f x the label image" % (title, t, peak / many.nbytes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
