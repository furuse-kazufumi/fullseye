# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Inputs outside the valid range are refused or reported, never a crash (both layers)."""
import numpy as np
import pytest

import realrun as R
from realrun import _native
from realrun import family as F

NATIVE = ["off"] + (["on"] if _native.available() else [])


def test_huge_family_count_is_memory_error():
    L = np.zeros((4, 5), np.int64)
    L[1, 1:3] = 1
    for nat in ["off", "auto"]:
        with pytest.raises(MemoryError):
            F.from_labels(L, count=2 ** 61, native=nat)
    # the library still works after the failed call
    fam = F.from_labels(L, native="auto")
    assert fam.count() == 1


def test_native_allocation_failure_is_memory_error():
    if not _native.available():
        pytest.skip("native library not built: %s" % _native.status()["reason"])
    with pytest.raises(MemoryError):
        _native._load().rr_alloc_f64(2 ** 62)
    with pytest.raises(MemoryError):
        _native._load().rr_alloc_f64(-5)
    # still usable
    assert len(_native.float64_copy(np.arange(5.0))) == 5


@pytest.mark.parametrize("nat", NATIVE)
def test_grey_radius_beyond_the_array_equals_the_whole_axis(nat):
    rng = np.random.default_rng(7)
    img = R.DomainImage(rng.random((20, 30)), R.RunSet.from_dense(rng.random((20, 30)) < 0.6))
    for op in (R.grey_dilate, R.grey_erode):
        for big, same in (((0, 2 ** 60), (0, 29)), ((2 ** 60, 0), (19, 0)),
                          ((2 ** 40, 2 ** 40), (19, 29)), ((3, 40), (3, 29))):
            a = op(img, big, native=nat).values
            b = op(img, same, native=nat).values
            assert np.array_equal(a, b)


@pytest.mark.parametrize("q", [2.0, 4.0, 2.0 ** 10])
def test_quantum_above_one_pixel_is_refused(q):
    with pytest.raises(ValueError, match="at most one pixel"):
        R.RunSet.from_rows([0], [0.0], [3.0], quantum=q)
    with pytest.raises(ValueError, match="at most one pixel"):
        R.RunSet.full(((0, 2), (0, 3)), quantum=q)


def test_quantum_of_one_pixel_works():
    A = R.RunSet.from_dense(np.array([[0, 1, 1, 0]], bool), quantum=1.0)
    for nat in NATIVE:
        assert R.erode(A, R.se.box((0, 0)), native=nat).equals(A)


@pytest.mark.parametrize("make", [
    lambda: R.se.line((1, 1), 2, -2),            # n_lo > n_hi: empty element
    lambda: R.se.line((1, 1), 0.5, 2),           # non-integer step count
    lambda: R.se.line((0.5, 1), 0, 2),           # non-integer leading component
    lambda: R.se.line((1, float("nan")), 0, 2),
    lambda: R.se.from_rows([0], [2.0], [1.0]),   # lo > hi
    lambda: R.se.from_rows([0.5], [0.0], [1.0]),  # fractional row offset
    lambda: R.se.from_rows([0, 1], [0.0], [1.0]),  # lengths differ
    lambda: R.se.from_rows(np.zeros((0, 1)), [], []),  # empty element
    lambda: R.se.from_rows([0], [0.0], [np.inf]),
    lambda: R.se.from_footprint(np.zeros((3, 3), bool)),
    lambda: R.se.box((1, float("nan"))),
    lambda: R.se.box((1, -1)),
    lambda: R.se.box((-1, 1)),
    lambda: R.se.cross((1, -1)),
    lambda: R.se.disc(float("inf")),
    lambda: R.se.ball(-1),
])
def test_invalid_structuring_elements_are_refused(make):
    with pytest.raises(ValueError):
        make()


def test_valid_elements_still_build():
    assert R.se.line((1, 1), -2, 2).count_rows() == 5
    assert R.se.line((0, 1), 0, 0).count_rows() == 1
    assert R.se.from_rows([0, 1], [0.0, -1.5], [0.0, 1.5]).count_rows() == 2
    assert R.se.from_rows(np.array([0.0, 1.0]), [0.0, 0.0], [0.0, 0.0]).count_rows() == 2


def test_digital_ball_uses_the_exact_square_of_the_radius():
    import math
    r = np.nextafter(math.sqrt(26.0), 0.0)        # r**2 rounds to 26.0 in float64
    o, lo, hi = R.se.ball(r).rows()
    worst = max(int(np.dot(a, a)) + int(h) ** 2 for a, h in zip(o, hi))
    assert worst == 25                             # |d|**2 = 26 lies outside
    o, lo, hi = R.se.ball(np.nextafter(math.sqrt(26.0), 10.0)).rows()
    assert max(int(np.dot(a, a)) + int(h) ** 2 for a, h in zip(o, hi)) == 26
