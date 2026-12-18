# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The border rule "ignore" handled inside the native engines against the padded reference
(the outside of the extent within the element's reach filled in as foreground, a plain
erosion, the cut back to the extent): random 2-D and 3-D inputs that touch the extent's
edge, offset extents and real endpoints, every kind of element (with and without the
origin, rows that do not span x = 0, several terms), every native engine, the public
operations and the region families.  Skipped when the native library is not built."""
import numpy as np
import pytest

import realrun as R
from realrun import _native, morph as M, se as S
from realrun.runset import RunSet

pytestmark = pytest.mark.skipif(not _native.available(), reason="native layer not built")

SEEDS = [0, 1, 2, 3]


def _padded(A, el):
    """The reference: padding in numpy, the numpy run engine, the cut."""
    Y, pd = M._erosion_input(A, el, "ignore")
    got = M._run_runs(Y, el, True)
    return M._crop(got, pd) if pd is not None else got


def _masks(shape, rng):
    """Inputs that touch the extent's edge: dense, blocky (long runs, whole rows), sparse,
    a frame of the edge cells and a corner block."""
    yield rng.random(shape) < 0.9
    blk = np.ones(shape, bool)
    for _ in range(4):
        sl = tuple(slice(int(rng.integers(0, n)), None if rng.random() < 0.5 else
                         int(rng.integers(0, n + 1))) for n in shape)
        blk[sl] = rng.random() < 0.4
    yield blk
    yield rng.random(shape) < 0.3
    fr = np.zeros(shape, bool)
    for d in range(len(shape)):
        idx = [slice(None)] * len(shape)
        idx[d] = [0, -1]
        fr[tuple(idx)] = True
    yield fr
    cb = np.zeros(shape, bool)
    cb[tuple(slice(n // 2, n) for n in shape)] = True
    yield cb | (rng.random(shape) < 0.05)


def _elements(nd, rng):
    z = (0,) * (nd - 1)
    one = (1,) + (0,) * (nd - 2)
    out = [S.box((1,) * nd), S.box((2,) * (nd - 1) + (5,)), S.box((0,) * (nd - 1) + (3,)),
           S.box((3,) + (0,) * (nd - 1)), S.cross((2,) * nd), S.sphere(nd, 3, exact=False),
           S.sphere(nd, 3, exact=True), S.sphere(nd, 4.5, exact=True),
           S.line((1,) * nd, -2, 2), S.line((1,) * (nd - 1) + (-2,), -1, 2),
           S.line((1,) * nd, 1, 3),                                     # no origin
           # own row off-centre, origin kept
           S.from_rows([z, one], [0.0, -1.0], [3.0, 2.0], ndim=nd),
           # no origin: rows beside it only
           S.from_rows([one, [-v for v in one]], [-1.0, 0.0], [1.0, 2.0], ndim=nd),
           # real endpoints, origin inside the own row
           S.from_rows([z, one, [-v for v in one]], [-1.5, -0.75, -2.25], [2.25, 0.5, 1.0],
                       ndim=nd),
           # a row at offset 0 that does not hold x = 0, beside one that does
           S.from_rows([z, z, one], [-3.0, 0.0, -1.0], [-2.0, 1.0, 1.0], ndim=nd),
           S.box((1,) * nd).reflected()]
    fp = rng.random((3,) * nd) < 0.5
    fp[(1,) * nd] = True
    out.append(S.from_footprint(fp))
    fp = rng.random((3,) * (nd - 1) + (5,)) < 0.5
    fp[(1,) * (nd - 1) + (2,)] = False
    if fp.any():
        out.append(S.from_footprint(fp))                             # maybe no origin
    return out


def _engines(A, el):
    """The native engines that the dispatch may pick for this input: the pixel engines only
    where the switch to pixels is lossless."""
    out = [_native.ENGINE_RUNS]
    if el.is_integer() and A.on_pixel_boundaries():
        out.append(_native.ENGINE_BITS)
        if _native.sphere_r2(el) is not None and A.nlead <= 2:
            out.append(_native.ENGINE_DIST)
    return out


def _inputs(nd, seed):
    rng = np.random.default_rng(seed)
    shapes = [(1, 9), (7, 1), (13, 29), (31, 70)] if nd == 2 else \
        [(1, 1, 7), (3, 1, 9), (6, 9, 23), (9, 8, 40)]
    for shape in shapes:
        for m in _masks(shape, rng):
            yield RunSet.from_dense(m)
            # an offset extent with a real x origin, the same data
            D = RunSet.from_dense(m)
            off = (3,) * (nd - 1)
            rows = D.rows() + np.asarray(off)
            ext = tuple((o, o + n) for o, n in zip(off, shape[:-1])) + \
                ((-4.25, shape[-1] - 4.25),)
            yield RunSet.from_rows(rows, D.starts - 4.25, D.ends - 4.25, extent=ext)


def _check_all(nd, seed):
    rng = np.random.default_rng(100 + seed)
    inputs = list(_inputs(nd, seed))
    assert inputs
    for A in inputs:
        elements = _elements(nd, rng)
        assert elements
        for el in elements:
            ref = _padded(A, el)
            engines = _engines(A, el)
            assert engines
            for eng in engines:
                got = _native.morph(A, el, True, eng, ignore=True)
                assert got is not None
                assert got.extent == A.extent
                assert got.equals(ref), (A.space.shape, el, eng)


@pytest.mark.parametrize("seed", SEEDS)
def test_native_ignore_matches_padding_2d(seed):
    _check_all(2, seed)


@pytest.mark.parametrize("seed", SEEDS)
def test_native_ignore_matches_padding_3d(seed):
    _check_all(3, seed)


def test_native_ignore_real_endpoints():
    """Runs and elements off the pixel grid (the virtual edge runs, the bands)."""
    rng = np.random.default_rng(11)
    for _ in range(40):
        nrow = int(rng.integers(1, 9))
        rows, st, en = [], [], []
        for r in range(nrow):
            x = 0.0
            while True:
                x += float(rng.integers(0, 3)) + 0.25 * int(rng.integers(0, 4))
                w = 0.25 + 0.25 * int(rng.integers(0, 12))
                if x + w > 12.0:
                    break
                rows.append(r)
                st.append(x)
                en.append(x + w)
                x += w + 0.25
            if rng.random() < 0.5:                       # a run touching the right edge
                rows.append(r)
                st.append(max(x, 11.5))
                en.append(12.0)
        A = RunSet.from_rows(np.asarray(rows, np.int64), np.asarray(st), np.asarray(en),
                             extent=((0, nrow), (0.0, 12.0)))
        lo = -0.25 * int(rng.integers(0, 9))
        hi = 0.25 * int(rng.integers(0, 9))
        for el in (S.from_rows([[0]], [lo], [hi]),
                   S.from_rows([[0], [1], [-1]], [lo, lo / 2, 0.0], [hi, 0.0, hi / 2]),
                   S.from_rows([[1], [-1]], [lo, 0.5], [hi, 1.0]),
                   S.box((1, 0.75))):
            ref = _padded(A, el)
            engines = _engines(A, el)
            assert engines
            for eng in engines:
                got = _native.morph(A, el, True, eng, ignore=True)
                assert got.equals(ref), (el, eng)


@pytest.mark.parametrize("seed", SEEDS[:2])
@pytest.mark.parametrize("op", ["erode", "opening", "closing"])
def test_public_operations_native_matches_numpy(seed, op):
    rng = np.random.default_rng(seed)
    for shape in ((17, 45), (5, 7, 30)):
        nd = len(shape)
        for m in _masks(shape, rng):
            A = RunSet.from_dense(m)
            for el in _elements(nd, rng):
                for path in ("auto", "runs", "dense"):
                    if path == "dense" and not el.is_integer():
                        continue
                    a = getattr(R, op)(A, el, path=path, native="on")
                    b = getattr(R, op)(A, el, path=path, native="off")
                    assert a.equals(b), (op, el, path)


def test_hit_or_miss_native_matches_numpy():
    rng = np.random.default_rng(5)
    hit = S.from_footprint(np.array([[0, 1, 0], [1, 1, 1], [0, 0, 0]], bool))
    miss = S.from_footprint(np.array([[0, 0, 0], [0, 0, 0], [1, 1, 1]], bool))
    corner = S.from_rows([[0], [1]], [0.0, 0.0], [1.0, 0.0])
    for shape in ((12, 30), (40, 9)):
        for m in _masks(shape, rng):
            A = RunSet.from_dense(m)
            for h, mi in ((hit, miss), (corner, S.box((0, 1))), (S.box((1, 1)), corner)):
                a = R.hit_or_miss(A, h, mi, native="on")
                b = R.hit_or_miss(A, h, mi, native="off")
                assert a.equals(b)


@pytest.mark.parametrize("seed", SEEDS[:2])
@pytest.mark.parametrize("op", ["erode", "opening", "closing"])
def test_families_native_matches_numpy(seed, op):
    """Element-wise operations: slots at the extent's edge get their outside filled in C."""
    rng = np.random.default_rng(seed)
    for shape in ((15, 33), (4, 7, 21)):
        nd = len(shape)
        m = rng.random(shape) < 0.6
        F = R.connection(RunSet.from_dense(m), 4 if nd == 2 else 6)
        F = R.concat(F, R.family_of(RunSet.full(tuple((0, n) for n in shape))),
                     R.family_of(RunSet.from_dense(_masks(shape, rng).__next__())))
        elements = _elements(nd, rng)
        assert elements
        for el in elements:
            a = getattr(R, op)(F, el, family="each", native="on")
            b = getattr(R, op)(F, el, family="each", native="off")
            assert R.count(a) == R.count(b)
            for i in range(R.count(a)):
                assert a[i].equals(b[i]), (op, el, i)
