# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""From pictures of good parts to a verdict on the outline: contour -> corresponding points -> model -> ok / unsure / defect.

Drawn parts (a rounded bracket that varies in two ways, turned and shifted at random, blurred, with noise), so the truth
is known: a chipped edge, a part that is 1 % too large, and a part turned over. Run::

    python examples/good_shape_from_pictures.py
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fullseye  # noqa: E402
from goodshape import good_shape_inspect, good_shape_model, good_shape_outline  # noqa: E402

SIDE = 260


def picture(rng, chip=0.0, size=1.0, turned_over=False, light=1.0, glow=0.0):
    """An L-shaped part, 1 = part; the edge is about 2 px wide. *chip*: depth in px of a dent in the long edge."""
    yy, xx = np.mgrid[:SIDE, :SIDE].astype(float)
    t = rng.uniform(-math.pi, math.pi)
    cy, cx = SIDE / 2 + rng.uniform(-8, 8, 2)
    x = (math.cos(t) * (xx - cx) + math.sin(t) * (yy - cy)) / size
    y = (-math.sin(t) * (xx - cx) + math.cos(t) * (yy - cy)) / size
    if turned_over:
        x = -x
    arm, bow = 22 + rng.normal(0, 0.4), rng.normal(0, 0.5)                    # how good parts vary
    y = y + bow * (x / 80) ** 2

    def box(x0, x1, y0, y1, r=8.0):
        qx, qy = np.abs(x - (x0 + x1) / 2) - (x1 - x0) / 2 + r, np.abs(y - (y0 + y1) / 2) - (y1 - y0) / 2 + r
        return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r

    inside = np.minimum(box(-80, 80, -50, -50 + 2 * arm), box(-80, -30, -50, 60))
    if chip:
        inside = np.maximum(inside, 7.0 - np.hypot(x - 30, y + 50 + 7.0 - chip))
    return glow + light / (1 + np.exp(2.0 * inside)) + rng.normal(0, 0.02, (SIDE, SIDE))


def contour(img):
    """The outline half way between background and part, so that it stays where it is when the light changes."""
    dark, bright = np.percentile(img, [2, 98])                                 # each covers far more than 2 % of the picture
    even = np.clip((img - dark) / (bright - dark), 0, 1)
    return fullseye.apply(even, "threshold_sub_pix", 0.6, device="cpu")         # level 0.2 + 0.5 * 0.6 = 0.5


def main(n_good=20, n_new=4, seed=1):
    rng = np.random.default_rng(seed)
    contours = [contour(picture(rng)) for _ in range(n_good)]
    first = good_shape_outline(contours[0], n_points=120)
    model = good_shape_model([good_shape_outline(c, first) for c in contours])
    print("%d good parts, %d components, spread at a point %.3f px, set aside: %s"
          % (model["n_parts"], model["n_components"], float(np.median(model["point_sd"])), model["suspects"]))
    out = {}
    for name, kw in (("good", {}), ("chip of 1.5 px", {"chip": 1.5}), ("1 % too large", {"size": 1.01}),
                     ("turned over", {"turned_over": True})):
        rs = [good_shape_inspect(model, good_shape_outline(contour(picture(rng, **kw)), model)) for _ in range(n_new)]
        out[name] = rs
        print("%-15s %s" % (name, ", ".join("%s%s %.2f" % (r["verdict"], " (%s)" % r["kind"] if r["kind"] else "", r["score"])
                                            for r in rs)))
        if name != "good":
            print("%-15s %s" % ("", rs[0]["why"][0]))
    print("note:", out["good"][0]["notes"][-1])
    return out


if __name__ == "__main__":
    main()
