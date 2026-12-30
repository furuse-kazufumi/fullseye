# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Measure the moment-gap bound and angle retention / 二次モーメント差の上界と角度の保持率を測る。"""
import math
import time

import numpy as np

from backends_auto import _orientation01, _region_props
from region_axis import sampling_gap_bound


def legacy_angle(pr):
    """The previous orientation formula / 変更前の向きの式。"""
    mu = pr.moments_central
    a, b, c = mu[2, 0], mu[0, 2], mu[1, 1]
    if a + b > 0 and abs(a - b) <= 1e-12 * (a + b) and abs(c) <= 1e-12 * (a + b):
        return 0.5
    v = (pr.orientation + np.pi / 2) / np.pi
    return 0.0 if v >= 1.0 else float(v)


def isotropic_shapes():
    """Test known zero-gap shapes at random places and turns / 等方な図形をさまざまな位置と向きで測る。"""
    rng = np.random.default_rng(3188832)
    total_failures = 0
    for n in [0, *range(4, 13)]:
        failures = []
        fraction = 0
        oldcount = 0
        for _ in range(600):
            r = rng.uniform(5, 60)
            cy, cx = rng.random(2)
            phase = rng.uniform(0, 2 * np.pi)
            span = math.ceil(r) + 2
            yy, xx = np.ogrid[-span:span + 1, -span:span + 1]
            y, x = yy - cy, xx - cx
            if n:
                a = phase + 2 * np.pi / n * np.arange(n)
                mask = np.logical_and.reduce([
                    x * np.cos(t) + y * np.sin(t) <= r * np.cos(np.pi / n) for t in a
                ])
                perimeter = 2 * r * n * np.sin(np.pi / n)
            else:
                mask = x * x + y * y <= r * r
                perimeter = 2 * np.pi * r
            pr = _region_props(mask)
            mu = pr.moments_central
            gap = np.hypot(mu[2, 0] - mu[0, 2], 2 * mu[1, 1])
            frac = gap / sampling_gap_bound(pr.area, perimeter, r)
            assert frac <= 1, (n, r, cy, cx, phase, frac)
            fraction = max(fraction, frac)
            oldcount += legacy_angle(pr) != 0.5
            if _orientation01(pr) != 0.5:
                failures.append((r, cy, cx, phase))
        print(n, 600 - len(failures), oldcount, fraction, failures[:3], flush=True)
        total_failures += len(failures)
    assert total_failures == 0, total_failures


def ellipse_matrix():
    """Compare unchanged angles with phase scatter / 角度の保持を平行移動による散らばりと比較する。"""
    rng = np.random.default_rng(73928)
    for ratio in (1.01, 1.02, 1.03, 1.05, 1.1, 1.2, 1.3):
        for r in (5, 8, 12, 16, 20, 25, 30, 40, 50, 60):
            errors = []
            same = []
            span = math.ceil(r) + 2
            yy, xx = np.ogrid[-span:span + 1, -span:span + 1]
            for t in np.linspace(0.10, np.pi - 0.10, 8):
                for cy, cx in rng.random((8, 2)):
                    y, x = yy - cy, xx - cx
                    a = np.cos(t) * x - np.sin(t) * y
                    b = np.sin(t) * x + np.cos(t) * y
                    pr = _region_props((a / r) ** 2 + (b / (r / ratio)) ** 2 <= 1)
                    before, after = legacy_angle(pr), _orientation01(pr)
                    errors.append((before * np.pi - t + np.pi / 2) % np.pi - np.pi / 2)
                    same.append(np.float64(before).tobytes() == np.float64(after).tobytes())
            errors = np.rad2deg(errors).reshape(8, 8)
            same = np.asarray(same).reshape(8, 8)
            centered = errors - errors.mean(axis=1, keepdims=True)
            scat = np.sqrt(np.mean(centered**2))
            rms = np.sqrt(np.mean(errors**2))
            print(ratio, r, round(rms, 2), round(scat, 2), same.sum(),
                  np.sum(same & (np.abs(errors) <= scat)), np.sum(np.abs(errors) <= scat), flush=True)


if __name__ == "__main__":
    start = time.monotonic()
    print("sides fallback old_non_fallback max_gap_fraction examples_of_misses")
    isotropic_shapes()
    print("ratio radius rms_deg scatter_deg bit_identical within_scatter_and_identical within_scatter")
    ellipse_matrix()
    print("seconds", time.monotonic() - start)
