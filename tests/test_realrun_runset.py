# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Real-endpoint run sets: dense round trip, set operations against numpy, half-open and
quantisation rules computed by hand, legacy run-format conversions."""
import numpy as np
import pytest

import realrun as R
from realrun import _native
from realrun.runset import RunSet

SHAPES = [(1, 1), (1, 17), (9, 1), (13, 29), (32, 40), (1, 1, 1), (4, 7, 11), (6, 9, 23)]
SEEDS = [0, 1, 2]


def _masks(shape, seed):
    rng = np.random.default_rng(seed)
    yield np.zeros(shape, bool)
    yield np.ones(shape, bool)
    for p in (0.15, 0.5, 0.85):
        yield rng.random(shape) < p


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("seed", SEEDS)
def test_dense_round_trip_and_set_ops_match_numpy(shape, seed):
    rng = np.random.default_rng(100 + seed)
    for m in _masks(shape, seed):
        A = RunSet.from_dense(m)
        assert np.array_equal(A.to_dense(), m)
        assert A.area() == m.sum()
        other = rng.random(shape) < 0.4
        B = RunSet.from_dense(other)
        assert np.array_equal((A | B).to_dense(), m | other)
        assert np.array_equal((A & B).to_dense(), m & other)
        assert np.array_equal((A - B).to_dense(), m & ~other)
        assert np.array_equal((B - A).to_dense(), other & ~m)
        assert np.array_equal(A.complement().to_dense(), ~m)
        assert (A | B).equals(B | A)


@pytest.mark.parametrize("W", [1, 31, 32, 33, 63, 64, 65, 100, 257])
def test_dense_painting_of_short_and_long_runs(W):
    """Rows of few runs (painted run by run): runs of every length near 32 bytes, gaps of
    0 to 3 pixels, and runs that end in the last 64 bytes of the row, including at its end."""
    rng = np.random.default_rng(W)
    rows = []
    for length in range(0, 70):
        for end in range(max(W - 66, 0), W + 1):
            m = np.zeros(W, bool)
            m[max(end - length, 0):end] = True
            rows.append(m)
    for _ in range(400):
        m = np.zeros(W, bool)
        x = int(rng.integers(0, 40))
        while x < W:
            n = int(rng.integers(1, 40))
            m[x:x + n] = True
            x += n + int(rng.integers(1, 4)) + (int(rng.integers(0, 3)) * 30)
        rows.append(m)
    m = np.array(rows)
    m3 = m.reshape(1, len(rows), W)
    for native in ("off", "on"):
        if native == "on" and not _native.available():
            pytest.skip("native layer not built: %s" % _native.status()["reason"])
        assert np.array_equal(RunSet.from_dense(m).to_dense(native=native), m)
        assert np.array_equal(RunSet.from_dense(m3).to_dense(native=native), m3)


@pytest.mark.parametrize("shape", [(13, 29), (4, 7, 11)])
@pytest.mark.parametrize("seed", SEEDS)
def test_integer_translation_matches_shifted_dense(shape, seed):
    rng = np.random.default_rng(seed)
    m = rng.random(shape) < 0.5
    A = RunSet.from_dense(m)
    for _ in range(6):
        off = tuple(int(v) for v in rng.integers(-5, 6, size=len(shape)))
        ref = np.zeros_like(m)
        if all(abs(d) < n for d, n in zip(off, shape)):
            src = tuple(slice(max(0, -d), n - max(0, d)) for d, n in zip(off, shape))
            dst = tuple(slice(max(0, d), n - max(0, -d)) for d, n in zip(off, shape))
            ref[dst] = m[src]
        assert np.array_equal(A.translate(off).to_dense(), ref)
    # without an extent nothing is clipped: moving out and back is the identity
    U = A.with_extent(None)
    back = U.translate((7,) * len(shape)).translate((-7,) * len(shape))
    assert back.equals(U)


def test_runs_are_sorted_merged_and_half_open():
    # touching runs merge, overlapping runs merge, rows stay apart
    A = RunSet.from_rows([0, 0, 0, 1], [0.0, 1.0, 5.0, 1.0], [1.0, 2.0, 7.0, 2.0])
    assert A.rows()[:, 0].tolist() == [0, 0, 1]
    assert A.starts.tolist() == [0.0, 5.0, 1.0]
    assert A.ends.tolist() == [2.0, 7.0, 2.0]
    # one quantum apart: not merged (no tolerance joining)
    q = R.DEFAULT_QUANTUM
    B = RunSet.from_rows([0, 0], [0.0, 1.0 + q], [1.0, 2.0])
    assert len(B) == 2
    # unsorted input is sorted by (row, start)
    C = RunSet.from_rows([2, 0, 2], [3.0, 1.0, 0.0], [4.0, 2.0, 1.0])
    assert C.rows()[:, 0].tolist() == [0, 2, 2]
    assert C.starts.tolist() == [1.0, 0.0, 3.0]


def test_quantisation_rounds_once_drops_empties_and_merges_exactly():
    q = R.DEFAULT_QUANTUM
    assert q == 2.0 ** -8
    A = RunSet.from_rows([0], [0.1], [0.3])
    assert A.starts[0] == 26 / 256 and A.ends[0] == 77 / 256     # 25.6 -> 26, 76.8 -> 77
    # zero length after rounding is dropped
    assert len(RunSet.from_rows([0], [0.001], [0.0015])) == 0
    # ties to even
    T = RunSet.from_rows([0], [1.5 * q], [10.5 * q])
    assert T.starts[0] == 2 * q and T.ends[0] == 10 * q
    # two runs that touch only after rounding become one
    M = RunSet.from_rows([0, 0], [0.0, 1.001], [0.999, 2.0])
    assert len(M) == 1 and M.starts[0] == 0.0 and M.ends[0] == 2.0
    # a coarser quantum is per object
    Cq = RunSet.from_rows([0], [0.3], [0.9], quantum=0.25)
    assert Cq.starts[0] == 0.25 and Cq.ends[0] == 1.0
    with pytest.raises(ValueError):
        RunSet.from_rows([0], [0.0], [1.0], quantum=0.1)       # not a power of two


def test_real_translation_is_rigid_and_area_is_exact():
    A = RunSet.from_rows([0, 1], [0.25, 1.0], [1.0, 3.5])
    t = A.translate((0, 0.3))                                  # 0.3 -> 77/256 once
    d = 77 / 256
    assert t.starts.tolist() == [0.25 + d, 1.0 + d]
    assert t.ends.tolist() == [1.0 + d, 3.5 + d]
    assert (t.ends - t.starts).tolist() == (A.ends - A.starts).tolist()
    F = RunSet.from_rows([0, 1], [0.25, 1.0], [0.75, 3.5],
                         frame=R.Frame.make(2, pitch=(2.0, 0.5)))
    assert F.area() == (0.5 + 2.5) * 2.0 * 0.5
    with pytest.raises(ValueError):
        A.translate((0.5, 0.0))                                # rows are a lattice


def test_extent_clipping_complement_and_errors():
    ext = ((0, 2), (0.5, 4.0))
    A = RunSet.from_rows([0, 1, 5], [0.0, 1.0, 1.0], [2.0, 9.0, 2.0], extent=ext)
    assert A.rows()[:, 0].tolist() == [0, 1]
    assert A.starts.tolist() == [0.5, 1.0] and A.ends.tolist() == [2.0, 4.0]
    C = A.complement()
    assert C.starts.tolist() == [2.0, 0.5] and C.ends.tolist() == [4.0, 1.0]
    assert (A | C).equals(RunSet.full(ext))
    with pytest.raises(ValueError):
        RunSet.from_rows([0], [0.0], [1.0]).complement()       # no extent
    with pytest.raises(ValueError):
        A | RunSet.from_rows([0], [0.0], [1.0], quantum=2 ** -4)
    with pytest.raises(ValueError):
        A | RunSet.from_rows([0], [0.0], [1.0], frame=R.Frame.make(2, pitch=(1.0, 2.0)))
    with pytest.raises(ValueError):
        A | RunSet.from_rows([0], [0.0], [1.0], extent=((0, 3), (0, 4)))


def test_dense_needs_explicit_rule_off_pixel_boundaries():
    A = RunSet.from_rows([0, 1], [0.2, 0.6], [2.6, 1.4], extent=((0, 2), (0, 4)))
    assert not A.on_pixel_boundaries()
    with pytest.raises(ValueError):
        A.to_dense()
    assert A.to_dense(rule="center").astype(int).tolist() == [[1, 1, 1, 0], [0, 0, 0, 0]]
    assert A.to_dense(rule="any").astype(int).tolist() == [[1, 1, 1, 0], [1, 1, 0, 0]]
    assert A.to_dense(rule="all").astype(int).tolist() == [[0, 1, 0, 0], [0, 0, 0, 0]]
    assert np.array_equal(A.snap("center").to_dense(), A.to_dense(rule="center"))
    with pytest.raises(ValueError):
        A.to_dense(rule="nearest")


def test_region_tuples_round_trip():
    rng = np.random.default_rng(7)
    m = rng.random((11, 19)) < 0.5
    tuples = []
    for r in range(m.shape[0]):
        d = np.diff(np.concatenate([[0], m[r].astype(int), [0]]))
        for s, e in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)):
            tuples.append((r, int(s), int(e) - 1))              # inclusive end
    A = RunSet.from_region_tuples(tuples, m.shape)
    assert np.array_equal(A.to_dense(), m)
    assert A.to_region_tuples() == tuples
    import regions_gen
    assert np.array_equal(regions_gen.gen_region_runs(A.to_region_tuples(), *m.shape) > 0, m)


def test_volrle_round_trip():
    vr = pytest.importorskip("volregion")
    rng = np.random.default_rng(3)
    m = rng.random((5, 6, 13)) < 0.45
    rle = vr.vol_rle_encode(m.astype(np.float64))
    A = RunSet.from_volrle(rle)
    assert np.array_equal(A.to_dense(), m)
    back = A.to_volrle()
    assert np.array_equal(vr.vol_rle_decode(back) > 0, m)
    assert np.array_equal(back.rows, rle.rows) and np.array_equal(back.starts, rle.starts)
    assert np.array_equal(back.ends, rle.ends)
    assert A.area() == vr.vol_rle_volume(rle)


def test_offset_extent_dense_box():
    # an extent that does not start at 0 paints into its own box
    A = RunSet.from_rows([[3, 5]], [10.0], [12.0], extent=((2, 4), (4, 7), (8, 14)))
    d = A.to_dense()
    assert d.shape == (2, 3, 6)
    assert np.argwhere(d).tolist() == [[1, 1, 2], [1, 1, 3]]


@pytest.mark.parametrize("shape", SHAPES)
def test_row_index_and_keys_agree(shape):
    """``row_ptr`` (CSR row index) and the derived ``keys`` describe the same runs, whatever
    path built the set (native or numpy, morphology, set operations)."""
    rng = np.random.default_rng(7)
    a = rng.random(shape) < 0.4
    b = rng.random(shape) < 0.6
    for native in ("off", "auto"):
        A = RunSet.from_dense(a, native=native)
        B = RunSet.from_dense(b, native=native)
        for S in (A, B, R.union(A, B, native=native), R.intersection(A, B, native=native),
                  R.difference(A, B, native=native)):
            p = S.row_ptr
            assert p.dtype == np.int64 and len(p) == S.space.size + 1
            assert p[0] == 0 and p[-1] == len(S) and np.all(np.diff(p) >= 0)
            rows = np.repeat(np.arange(S.space.size), np.diff(p))
            assert np.array_equal(rows, S.keys)
            idx = np.arange(len(S))
            assert np.array_equal(S.rows_of(idx), S.keys)


def test_default_frame_puts_pixel_centres_on_integers():
    """The default frame: pixel ``c`` is ``c * pitch`` plus or minus half a pitch seen
    from outside, while run coordinates keep ``[c, c + 1)``."""
    from realrun.runset import Frame
    assert Frame.default(2) == Frame((1.0, 1.0), (-0.5, -0.5))
    f = Frame.make(3, (0.5, 2.0, 0.25))
    assert f.origin == (-0.25, -1.0, -0.125)
    assert Frame.make(2, origin=(0.0, 0.0)).origin == (0.0, 0.0)
    m = np.zeros((5, 7), bool)
    m[3, 4] = True
    X = RunSet.from_dense(m)
    assert X.frame == Frame.default(2)
    assert X.starts.tolist() == [4.0] and X.ends.tolist() == [5.0]
    c = R.centroid(X)
    assert np.allclose(X.frame.to_physical(c), (3.0, 4.0))
    Y = RunSet.from_dense(m, frame=Frame.make(2, (0.5, 0.25)))
    assert np.allclose(Y.frame.to_physical(R.centroid(Y)), (1.5, 1.0))
    p = np.array([[1.25, -3.5], [0.0, 2.0]])
    assert np.allclose(Frame.make(2, (0.5, 0.25)).to_run(
        Frame.make(2, (0.5, 0.25)).to_physical(p)), p)
    with pytest.raises(ValueError):
        Frame.default(2).to_physical([1.0, 2.0, 3.0])
