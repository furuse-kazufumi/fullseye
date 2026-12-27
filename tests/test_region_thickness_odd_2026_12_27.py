# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""get_region_thickness. Truth: the pixel count across a bar, and the diameter of a drawn disc."""
import numpy as np
import fullseye as fs


def thick(m):
    return float(fs.op.get_region_thickness(np.asarray(m, float), .5, .5))


def bar(w, r0=20):
    m = np.zeros((70, 80))
    m[r0:r0 + w, 10:70] = 1
    return m


def test_every_width_both_directions():
    for w in range(1, 16):
        assert thick(bar(w)) == w and thick(bar(w).T) == w


def test_touching_the_border_empty_and_full():
    assert thick(bar(7, 0)) == 7 and thick(np.ones((61, 80))) == 61 and thick(np.zeros((9, 9))) == 0


def test_discs():
    y, x = np.mgrid[:90, :90]
    for r in (5.3, 10.0, 20.4, 30.7):
        assert abs(thick((y - 45) ** 2 + (x - 45) ** 2 <= r * r) - 2 * r) <= 1.2
