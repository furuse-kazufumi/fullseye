# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Grey box morphology inside a Domain against a brute-force dense reference."""
import itertools

import numpy as np
import pytest

import realrun as R
from realrun import _native
from realrun.runset import RunSet


def brute(values, dom, out_dom, radii, erode):
    """out(p) = max (min) of values over (p + box) ∩ dom for p in out_dom; others unchanged."""
    fill = np.inf if erode else -np.inf
    v = np.where(dom, values, fill)
    acc = np.full(values.shape, fill)
    for off in itertools.product(*[range(-r, r + 1) for r in radii]):
        sh = np.full(values.shape, fill)
        src, dst = [], []
        ok = True
        for d, n in zip(off, values.shape):
            if abs(d) >= n:
                ok = False
                break
            src.append(slice(max(0, d), n - max(0, -d)))
            dst.append(slice(max(0, -d), n - max(0, d)))
        if not ok:
            continue
        sh[tuple(dst)] = v[tuple(src)]
        acc = np.minimum(acc, sh) if erode else np.maximum(acc, sh)
    return np.where(out_dom, acc, values)


CASES = [((1, 1), (0, 0)), ((1, 12), (0, 2)), ((15, 1), (3, 0)), ((19, 27), (1, 1)),
         ((19, 27), (2, 4)), ((32, 33), (5, 0)), ((5, 6, 7), (1, 1, 1)), ((6, 9, 11), (2, 0, 3)),
         ((8, 8, 8), (3, 2, 1))]


@pytest.mark.parametrize("shape,radii", CASES)
@pytest.mark.parametrize("seed", [0, 1, 2])
@pytest.mark.parametrize("erode", [False, True])
def test_grey_in_domain_matches_brute_force(shape, radii, seed, erode):
    rng = np.random.default_rng(seed)
    vals = rng.normal(size=shape) * 10
    for p in (0.0, 0.3, 0.8, 1.0):
        dmask = rng.random(shape) < p
        img = R.DomainImage(vals, RunSet.from_dense(dmask))
        op = R.grey_erode if erode else R.grey_dilate
        got = op(img, radii, native="off")
        assert np.array_equal(got.values, brute(vals, dmask, dmask, radii, erode))
        assert got.domain.equals(img.domain)
        # an output Domain different from the input one
        omask = rng.random(shape) < 0.5
        got2 = op(img, radii, out_domain=RunSet.from_dense(omask), native="off")
        assert np.array_equal(got2.values, brute(vals, dmask, omask, radii, erode))


def test_full_domain_equals_plain_box_filter_with_ignored_border():
    rng = np.random.default_rng(9)
    vals = rng.random((12, 14, 16))
    img = R.DomainImage(vals)                   # full Domain by default
    got = R.grey_dilate(img, (1, 2, 3), native="off").values
    assert np.array_equal(got, brute(vals, np.ones(vals.shape, bool),
                                     np.ones(vals.shape, bool), (1, 2, 3), False))
    op = R.grey_opening(img, (1, 1, 1), native="off").values
    assert np.all(op <= vals)


def test_domain_must_be_on_pixel_boundaries_and_match_the_array():
    vals = np.zeros((4, 5))
    with pytest.raises(ValueError):
        R.DomainImage(vals, RunSet.from_rows([0], [0.5], [2.0], extent=((0, 4), (0, 5))))
    with pytest.raises(ValueError):
        R.DomainImage(vals, RunSet.from_dense(np.ones((4, 6), bool)))
    snapped = RunSet.from_rows([0], [0.5], [2.0], extent=((0, 4), (0, 5))).snap("center")
    assert R.DomainImage(vals, snapped).domain.to_dense()[0].tolist() == [1, 1, 0, 0, 0]


def test_grey_native_matches_numpy_when_present():
    if not _native.available():
        pytest.skip("native library not built: %s" % _native.status()["reason"])
    rng = np.random.default_rng(4)
    for shape, radii in (((40, 50), (3, 2)), ((10, 12, 14), (2, 3, 1)), ((7, 9, 11), (0, 0, 4))):
        vals = rng.normal(size=shape)
        img = R.DomainImage(vals, RunSet.from_dense(rng.random(shape) < 0.4))
        for op in (R.grey_dilate, R.grey_erode):
            info = {}
            a = op(img, radii, native="on", info=info).values
            assert info["native"] is True
            assert np.array_equal(a, op(img, radii, native="off").values)
