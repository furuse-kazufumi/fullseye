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
