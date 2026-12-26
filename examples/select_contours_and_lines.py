"""Select contours and line segments with a condition in words: round coins, long level edges, the two sides of a bar.

    python examples/select_contours_and_lines.py          # prints what was selected and why the rest was dropped
    python examples/select_contours_and_lines.py --show   # also shows the selected coins in a window
"""
from __future__ import annotations

import argparse

import numpy as np

import fullseye as fs


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--show", action="store_true", help="show the selected coins in a window")
    args = p.parse_args(argv)

    # 1. Contours: the outlines of a photo of coins, together with cut off and textured ones.
    photo = fs.sample_photo("coins")
    outlines = fs.apply(fs.apply(photo, "gaussian"), "threshold_sub_pix")
    coins = fs.contour_select(outlines, "closed and area > 500 and circularity > 0.8")
    print("%d of %d outlines: %s" % (len(coins["cs"]), len(outlines["cs"]), coins["condition"]))
    print("  outline %d went: %s" % (coins["dropped"][0], coins["reasons"][0]))
    table = fs.contour_features(coins, ["area", "circularity", "outer_radius", "circle_rms"])
    for number, area, roundness, radius, rms in zip(coins["index"], *table.values()):
        print("  outline %3d: area %6.0f px, circularity %.2f, enclosing radius %.1f px, %.2f px off a circle"
              % (number, area, roundness, radius, rms))
    assert len(coins["cs"]) >= 5 and table["circularity"].min() > 0.8
    if args.show:                                      # a selection goes on into every contour op
        print(fs.show(fs.apply(coins, "contours_to_region"), title="round outlines"))

    # 2. Line segments: the sides of a bar 40 px high and 150 px wide, turned by 10 degrees, among 60 random ones.
    turn = np.radians(10.0)
    along, down = np.array([np.sin(turn), np.cos(turn)]), np.array([np.cos(turn), -np.sin(turn)])     # (row, col)
    corner = [np.array([100.0, 60.0]) + u * 150.0 * along + v * 40.0 * down for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
    bar = [np.r_[corner[i], corner[(i + 1) % 4]] for i in range(4)]
    clutter = np.random.default_rng(4).uniform(0, 300, (60, 2))
    clutter = np.hstack([clutter, clutter + np.random.default_rng(5).uniform(-40, 40, (60, 2))])
    segments = np.vstack([bar, clutter])
    long_ones = fs.line_select(segments, "length > 100 and angle_deg in [170, 15]")     # directions go round at 180
    print("long and nearly level:", long_ones["index"].tolist())
    assert long_ones["index"].tolist() == [0, 2]

    # 3. Pairs: the two long sides, by their distance and by how much they face each other.
    pairs = fs.line_parallel_pairs(segments, max_angle=1.0)
    found = fs.select_rows(pairs, "distance in [35, 45] and overlap > 0.9 and length_ratio > 0.9").kept
    for k in found:
        print("parallel: segments %d and %d, %.3f px apart" % (pairs["first"][k], pairs["second"][k], pairs["distance"][k]))
    assert [(pairs["first"][k], pairs["second"][k]) for k in found] == [(0, 2)]
    assert abs(pairs["distance"][found[0]] - 40.0) < 1e-9
    print("PASS: the coins, the long sides and their distance")


if __name__ == "__main__":
    main()
