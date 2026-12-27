#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Good and bad parts are marked; which features tell them apart, and where are the limits?

The good parts come in many sizes, always 2.5 times as long as wide. The bad ones have the same sizes but the wrong proportion, so neither the length
nor the width alone gives them away.

    python examples/mt_good_bad.py
"""
import numpy as np

import fullseye as fs


def parts(count, proportion, rng):
    """Label image of upright bars, one per cell of 120 x 60 pixels, with a grey picture."""
    lab = np.zeros((120, 60 * count), np.int32)
    for k in range(count):
        length = int(rng.integers(50, 100))
        width = max(int(round(length / proportion[k] + rng.normal(0, 0.8))), 4)
        lab[10:10 + length, 60 * k + 4:60 * k + 4 + width] = k + 1
    return lab, np.where(lab > 0, 150, 40) + rng.normal(0, 8, lab.shape)


def main():
    rng = np.random.default_rng(0)
    proportion = np.r_[np.full(60, 2.5), np.where(rng.random(30) < 0.5, 2.0, 3.2)]
    labels, photo = parts(90, proportion, rng)
    good, bad = list(range(1, 61)), list(range(61, 91))
    table = fs.object_table(labels, image=photo, features="width height solidity mean_gray deviation_gray")
    o = fs.mt_optimize(table, good, bad)
    for name, gain in zip(o["items"]["item"], o["items"]["gain"]):
        print("  %-16s gain %6.1f dB  %s" % (name, gain, "used" if name in o["items"]["use"] else "not used"))
    for kind, where in (("md", o["where_md"]), ("box", o["where"] or "(no limit helps)")):
        w = o["compare"]["held_back"][kind]
        print("%-4s %s\n     held-back samples: %d of 60 good dropped, %d of 30 bad missed" % (kind, where, len(w["dropped_good"]), len(w["missed_bad"])))
    print("advice:", o["advice"])

    # New parts: the same table, the distance as a further column, the limit as a condition.
    labels, photo = parts(40, np.r_[np.full(20, 2.5), np.full(20, 3.2)], rng)
    new = fs.mt_distance(o["space"], fs.object_table(labels, image=photo, features="width height solidity mean_gray deviation_gray"))
    kept = fs.select_rows(new, o["where_md"]).kept
    right = int((kept < 20).sum()), int((kept >= 20).sum())
    print("new parts: %d of 20 good kept, %d of 20 bad kept" % right)
    assert o["advice"] == "md" and right[0] >= 18 and right[1] <= 2
    print("PASS: the distance tells the wrong proportion, single limits do not")


if __name__ == "__main__":
    main()
