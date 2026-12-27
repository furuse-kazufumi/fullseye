#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Learn from good and bad samples to judge parts, and see how far the answer can be trusted.

Good parts come in many sizes, always 2.5 times as long as wide; the bad ones have the wrong proportion. In a second trial the lamp was changed while the
good parts were pictured, and all bad ones came afterwards: the answer looks perfect, and a note says why not to believe it.

    python examples/learn_good_bad.py
"""
import numpy as np

import fullseye as fs

ITEMS = "width height solidity mean_gray deviation_gray"


def parts(proportion, light, rng):
    """Label image of upright bars, one per cell of 120 x 60 pixels, with a grey picture."""
    lab = np.zeros((120, 60 * len(proportion)), np.int32)
    photo = rng.normal(40, 8, lab.shape)
    for k, p in enumerate(proportion):
        length = int(rng.integers(50, 100))
        width = max(int(round(length / p + rng.normal(0, 0.8))), 4)
        lab[10:10 + length, 60 * k + 4:60 * k + 4 + width] = k + 1
        photo[:, 60 * k:60 * k + 60] += np.where(lab[:, 60 * k:60 * k + 60] > 0, light[k], 0)
    return fs.object_table(lab, image=photo, features=ITEMS)


def tell(title, m):
    h = m["held_back"]
    print("%s\n  held back: %.1f %% of the good dropped, %.1f %% of the bad missed (at most %.0f %%); AUC %.3f" % (
        title, h["dropped"], h["missed"], h["missed_at_most"], h["auc"]))
    print("  most useful:", ", ".join(m["order"]["item"][:3]), "| chosen inside:", m["setting"])
    print("  first half of the good parts against the second: AUC %.2f" % m["series"]["auc"])
    for n in m["notes"]:
        print("  note:", n)


def main():
    rng = np.random.default_rng(0)
    good, bad = list(range(1, 61)), list(range(61, 91))
    proportion = np.r_[np.full(60, 2.5), np.where(rng.random(30) < 0.5, 2.0, 3.2)]
    m = fs.object_learn(parts(proportion, np.full(90, 110), rng), good, bad)
    tell("same light", m)

    new = parts(np.r_[np.full(20, 2.5), np.full(20, 3.2), 0.9], np.full(41, 110), rng)
    judged = fs.object_judge(m, new)["verdict"]
    print("  new parts: %d of 20 good pass, %d of 20 bad pass, a square is %s" % ((judged[:20] == "good").sum(), (judged[20:40] == "good").sum(), judged[40]))
    assert (judged[:20] == "good").sum() >= 17 and (judged[20:40] == "good").sum() <= 2 and judged[40] != "good"
    assert not m["series"]["differ"]

    lamp = np.r_[np.full(30, 110), np.full(60, 150)]
    w = fs.object_learn(parts(np.full(90, 2.5), lamp, rng), good, bad)          # here the "bad" parts have no fault at all
    tell("the lamp was changed, and the bad parts have no fault", w)
    assert w["series"]["differ"] and any("instead of the fault" in n for n in w["notes"])
    print("PASS: the wrong proportion is learned, and a change of light is told")


if __name__ == "__main__":
    main()
