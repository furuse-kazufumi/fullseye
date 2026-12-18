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


def _nine_lead_family():
    m = np.zeros((2,) * 9 + (6,), bool)
    m[(0,) * 9 + (slice(1, 3),)] = True
    m[(1,) * 9 + (slice(2, 5),)] = True
    return F.connection(R.RunSet.from_dense(m, native="off"), 2, native="off")


@pytest.mark.parametrize("nat", ["off", "auto"])
def test_nine_leading_axes_stay_in_numpy(nat):
    G = _nine_lead_family()
    assert G.count() == 2
    L = F.to_labels(G, native="off")
    assert np.array_equal(F.to_labels(G, native=nat), L)
    assert F.from_labels(L, native=nat).equals(F.from_labels(L, native="off"))
    assert F.union_all(G, native=nat).equals(F.union_all(G, native="off"))
    a = F._moment_parts(G, nat)
    b = F._moment_parts(G, "off")
    assert len(a) == len(b) > 0
    assert all(np.array_equal(u, v) for u, v in zip(a, b))
    el = R.se.box((1,) * 10)
    assert F.morph_each(G, el, ("dilate",), native=nat).equals(
        F.morph_each(G, el, ("dilate",), native="off"))
    assert F.setop("union", G, G, "each", nat).equals(G)


def test_native_family_entry_refuses_nine_leading_axes():
    if not _native.available():
        pytest.skip("native library not built: %s" % _native.status()["reason"])
    G = _nine_lead_family()
    with pytest.raises(ValueError, match="leading axes"):
        F.setop("union", G, G, "each", "on")
    with pytest.raises(ValueError, match="leading axes"):
        F.to_labels(G, native="on")
    with pytest.raises(ValueError, match="leading axes"):
        F.from_labels(F.to_labels(G, native="off"), native="on")
    with pytest.raises(ValueError, match="leading axes"):
        F.morph_each(G, R.se.box((1,) * 10), ("dilate",), native="on")
    # the C entry itself refuses before reading the arrays
    z = np.zeros(1, np.int64)
    assert _native.fam_build(1, 9, z, np.zeros((1, 9), np.int64), z, z + 1) is None
    assert _native.fam_build(1, 0, z, np.zeros((1, 0), np.int64), z, z + 1) is None


@pytest.mark.parametrize("nat", NATIVE)
def test_grey_nan_inside_the_domain_is_refused(nat):
    rng = np.random.default_rng(3)
    v = rng.random((12, 15))
    m = rng.random((12, 15)) < 0.8
    v[3, 4] = v[8, 10] = np.nan
    m[3, 4] = m[8, 10] = False
    img = R.DomainImage(v, R.RunSet.from_dense(m))
    for op in (R.grey_dilate, R.grey_erode):
        # NaN outside the Domain is never read: both layers agree
        a = op(img, (1, 2), native=nat).values
        b = op(img, (1, 2), native="off").values
        assert np.array_equal(a, b, equal_nan=True)
    m[3, 4] = True
    with pytest.raises(ValueError, match="NaN"):
        R.grey_dilate(R.DomainImage(v, R.RunSet.from_dense(m)), (1, 1), native=nat)


@pytest.mark.parametrize("radii", [(1.9, 1), (1, 0.5), (-1, 1), (True, 1), (1,)])
def test_grey_radii_must_be_integers(radii):
    img = R.DomainImage(np.zeros((4, 5)), R.RunSet.from_dense(np.ones((4, 5), bool)))
    with pytest.raises(ValueError, match="radii"):
        R.grey_dilate(img, radii)
    assert R.grey_dilate(img, (2.0, 1)).values.shape == (4, 5)


def test_short_runs_are_dropped_and_counted_or_refused():
    q = 2.0 ** -4
    info = {}
    A = R.RunSet.from_rows([0, 0, 1], [0.0, 2.01, 1.0], [1.0, 2.02, 1.0], quantum=q,
                           info=info)
    assert info["short_runs_dropped"] == 1      # [2.01, 2.02) rounds to [2, 2); [1, 1) was empty
    assert len(A) == 1
    with pytest.raises(ValueError, match="become empty"):
        R.RunSet.from_rows([0, 0], [0.0, 2.01], [1.0, 2.02], quantum=q, short_runs="error")
    assert len(R.RunSet.from_rows([0], [0.0], [1.0], quantum=q, short_runs="error")) == 1
    with pytest.raises(ValueError, match="short_runs"):
        R.RunSet.from_rows([0], [0.0], [1.0], short_runs="keep")


def test_merge_keeps_int64_where_the_default_integer_is_32_bit(monkeypatch):
    """NumPy 1.x on Windows sums booleans into 32-bit integers.  The group offsets of the
    run merge must stay int64 there, or rows past 2**31 / span lattice units merge wrongly."""
    from realrun import runset as RS
    k = np.repeat(np.arange(20000, dtype=np.int64), 2)
    s = np.tile(np.array([0, 4096 * 32 - 4], np.int64), 20000)
    e = s + 2
    want = RS._merge_sorted(k, s, e)

    class _Int32Default:
        def __getattr__(self, name):
            return getattr(np, name)

        def cumsum(self, a, axis=None, dtype=None, out=None):
            a = np.asarray(a)
            if dtype is None and out is None and a.dtype.kind == "b":
                dtype = np.int32
            return np.cumsum(a, axis=axis, dtype=dtype, out=out)

    monkeypatch.setattr(RS, "np", _Int32Default())
    got = RS._merge_sorted(k, s, e)
    assert len(got[0]) == len(want[0]) == 40000
    for g, w in zip(got, want):
        assert np.array_equal(g, w)


def test_from_rows_and_union_match_with_a_32_bit_default_integer(monkeypatch):
    """Reduced case from a Windows NumPy 1.x report: 257 rows of 256 runs, period
    1024 pixels, at the default quantum.  Row offsets of the merge pass 2**31 lattice units
    after a few dozen rows; the result must not depend on the default integer width."""
    from realrun import runset as RS
    nrow, nrun, period = 257, 256, 1024.0
    rows = np.repeat(np.arange(nrow), nrun)
    starts = np.tile(np.arange(nrun) * period, nrow)
    ends = starts + period / 2
    want = R.RunSet.from_rows(rows, starts, ends)
    want_u = R.union(want, R.RunSet.from_rows(rows, starts + 256.0, ends + 256.0),
                     native="off")

    class _Int32Default:
        def __getattr__(self, name):
            return getattr(np, name)

        def cumsum(self, a, axis=None, dtype=None, out=None):
            a = np.asarray(a)
            if dtype is None and out is None and a.dtype.kind == "b":
                dtype = np.int32
            return np.cumsum(a, axis=axis, dtype=dtype, out=out)

    monkeypatch.setattr(RS, "np", _Int32Default())
    got = R.RunSet.from_rows(rows, starts, ends)
    got_u = R.union(got, R.RunSet.from_rows(rows, starts + 256.0, ends + 256.0),
                    native="off")
    assert len(want) == nrow * nrun
    assert len(got) == len(want)
    assert len(want_u) == nrow * nrun
    assert len(got_u) == len(want_u)
    assert got.equals(want)
    assert got_u.equals(want_u)


def test_numpy_run_engine_cuts_large_work_into_row_blocks(monkeypatch):
    """The numpy run engine holds one shifted copy of the runs per element row.  Past
    WORK_RUNS it works in blocks of output rows, with the same result; an element with more
    rows than WORK_RUNS is refused before any work."""
    from realrun import morph as M
    rng = np.random.default_rng(7)
    for shape in ((40, 60), (9, 10, 12)):
        A = R.RunSet.from_dense(rng.random(shape) < 0.4, extent=True)
        for el in (R.se.box((2,) * len(shape)), R.se.sphere(len(shape), 3)):
            for op in (R.dilate, R.erode, R.opening, R.closing):
                monkeypatch.setattr(M, "WORK_RUNS", 1 << 22)
                want = op(A, el, path="runs", native="off")
                for budget in (30, 300):
                    monkeypatch.setattr(M, "WORK_RUNS", budget)
                    assert op(A, el, path="runs", native="off").equals(want)
    monkeypatch.setattr(M, "WORK_RUNS", 3)
    with pytest.raises(MemoryError, match="WORK_RUNS"):
        R.dilate(R.RunSet.from_rows([0], [0.0], [1.0]), R.se.sphere(2, 3), path="runs",
                 native="off")
