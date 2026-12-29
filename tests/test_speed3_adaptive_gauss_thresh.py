import numpy as np

import fullseye as fs
import gausskern
from ops import _FLAT_TOL
from speed3_support import assert_same, check_registry, legacy_registry, outcome, rank_cases


def old_impl(v, a, b):
    return (v - gausskern._gaussian_filter(v, 1.0 + 3.0 * a)           # R131: the same weights on every CPU
            > (b - 0.5) * 0.3 + _FLAT_TOL).astype(np.float64)


def test_adaptive_gauss_thresh_matches_original():
    check_registry("adaptive_gauss_thresh", old_impl, rank_cases())


def test_adaptive_gauss_thresh_reuses_only_unchanged_pixels(monkeypatch):
    rng = np.random.default_rng(735)
    x = rng.random((258, 271))
    offsets = (.49, .50, .51, .52, .53, .54)
    a = .61
    original_filter = gausskern._gaussian_filter
    calls = []

    def observe(v, sigma):
        calls.append(sigma)
        return original_filter(v, sigma)

    def call(a, b):
        return fs.apply(x, "adaptive_gauss_thresh", a, b, fast=False, on_error="raise")

    with legacy_registry("adaptive_gauss_thresh", old_impl):
        expected = [call(a, b) for b in offsets]
    monkeypatch.setattr(gausskern, "_gaussian_filter", observe)
    for b, target in zip(offsets, expected):
        assert_same(call(a, b), target, b)
    assert len(calls) == 2

    # 試し読みの対象外の行だけを書き換える。 / Edit only a row outside the preliminary probe.
    x[1, ::3] = .96
    changed = call(a, offsets[-1])
    assert len(calls) == 3
    assert not np.array_equal(changed, expected[-1])
    for aa, bb in ((a, .49), (a, .55), (.2, .55), (a, .55)):
        with legacy_registry("adaptive_gauss_thresh", old_impl):
            target = call(aa, bb)
        assert_same(call(aa, bb), target, (aa, bb))

    x[7, 9] = np.nan
    with legacy_registry("adaptive_gauss_thresh", old_impl):
        error = outcome(call, a, .50)
    assert isinstance(error, tuple)
    assert_same(outcome(call, a, .50), error, "NaN")
