# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Grey dilation and erosion inside a Domain by a flat element (disc, ball, any footprint)."""
import itertools

import numpy as np
import pytest

import realrun as R
from realrun.runset import RunSet


def _brute(v, dmask, fp, origin, erode):
    """max_{b} v(p - b) (dilation) / min_{b} v(p + b) (erosion) over the Domain."""
    out = np.full(v.shape, np.inf if erode else -np.inf)
    offs = [tuple(i - o for i, o in zip(idx, origin))
            for idx in itertools.product(*[range(n) for n in fp.shape]) if fp[idx]]
    for p in itertools.product(*[range(n) for n in v.shape]):
        for b in offs:
            q = tuple(pi + bi if erode else pi - bi for pi, bi in zip(p, b))
            if all(0 <= qi < n for qi, n in zip(q, v.shape)) and dmask[q]:
                out[p] = min(out[p], v[q]) if erode else max(out[p], v[q])
    res = v.astype(np.float64).copy()
    res[dmask] = out[dmask]
    return res


def _img(rng, shape, p=0.8):
    v = rng.integers(0, 50, shape).astype(np.float64)
    d = rng.random(shape) < p
    D = RunSet.from_dense(d)
    return R.DomainImage(v, D), v, d


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize("r", [1, 2, 2.5, 3])
def test_disc_matches_brute_force(seed, r):
    rng = np.random.default_rng(seed)
    img, v, d = _img(rng, (9, 11))
    se = R.disc(r)
    fp, org = se.footprint()
    for erode, f in ((False, R.grey_dilate), (True, R.grey_erode)):
        got = f(img, se).values
        assert np.array_equal(got, _brute(v, d, fp, org, erode))


@pytest.mark.parametrize("seed", range(2))
def test_ball_matches_brute_force(seed):
    rng = np.random.default_rng(10 + seed)
    img, v, d = _img(rng, (5, 6, 7))
    se = R.ball(2)
    fp, org = se.footprint()
    for erode, f in ((False, R.grey_dilate), (True, R.grey_erode)):
        assert np.array_equal(f(img, se).values, _brute(v, d, fp, org, erode))


def test_asymmetric_footprint_reflects_for_dilation():
    rng = np.random.default_rng(3)
    img, v, d = _img(rng, (7, 9))
    fp = np.array([[1, 1, 0, 0], [0, 1, 1, 1]], bool)
    se = R.from_footprint(fp, center=(0, 1))
    for erode, f in ((False, R.grey_dilate), (True, R.grey_erode)):
        assert np.array_equal(f(img, se).values, _brute(v, d, fp, (0, 1), erode))


def test_box_element_matches_the_box_path():
    rng = np.random.default_rng(4)
    img, _, _ = _img(rng, (12, 14))
    for rad in ((1, 2), (2, 0), (0, 3)):
        a = R.grey_dilate(img, rad, native="off").values
        b = R.grey_dilate(img, R.box(rad)).values
        assert np.array_equal(a, b)
        a = R.grey_erode(img, rad, native="off").values
        b = R.grey_erode(img, R.box(rad)).values
        assert np.array_equal(a, b)


def test_thresholding_commutes_with_disc_dilation():
    rng = np.random.default_rng(5)
    img, v, d = _img(rng, (14, 16))
    se = R.disc(3)
    out = R.grey_dilate(img, se).values
    D = img.domain
    for t in (10, 25, 40):
        lhs = RunSet.from_dense((out >= t) & d)
        rhs = R.dilate(RunSet.from_dense((v >= t) & d), se) & D
        assert lhs.equals(rhs)


def test_out_domain_and_errors():
    rng = np.random.default_rng(6)
    img, v, d = _img(rng, (6, 8), p=1.0)
    O = RunSet.from_dense(np.eye(6, 8, dtype=bool))
    got = R.grey_dilate(img, R.disc(1), out_domain=O).values
    ref = _brute(v, d, *R.disc(1).footprint(), False)
    eye = np.eye(6, 8, dtype=bool)
    assert np.array_equal(got[eye], ref[eye]) and np.array_equal(got[~eye], v[~eye])
    with pytest.raises(ValueError, match="axes"):
        R.grey_dilate(img, R.ball(1))
    with pytest.raises(ValueError, match="native grey engine"):
        R.grey_dilate(img, R.disc(1), native="on")
    with pytest.raises(ValueError, match="integer element"):
        R.grey_dilate(img, R.box((1, 0.5)))
    o = R.grey_opening(img, R.disc(2)).values
    c = R.grey_closing(img, R.disc(2)).values
    assert np.all(o <= v) and np.all(c >= v)
