# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Binary morphology on runs against a brute-force dense reference (outside the array is
ignored by erosion; the earlier rule, background outside, with ``border="background"``),
real-endpoint rules by hand, the dense switch and the optional native layer."""
import numpy as np
import pytest

import realrun as R
from realrun import _native, se as S
from realrun.runset import RunSet


# ----------------------------------------------------------------- dense reference ---
def _shift(m, off, fill=False):
    out = np.full_like(m, fill)
    src, dst = [], []
    for d, n in zip(off, m.shape):
        if abs(d) >= n:
            return out
        src.append(slice(max(0, -d), n - max(0, d)))
        dst.append(slice(max(0, d), n - max(0, -d)))
    out[tuple(dst)] = m[tuple(src)]
    return out


def ref_dilate(m, fp, c):
    out = np.zeros_like(m)
    for idx in np.argwhere(fp):
        out |= _shift(m, tuple(int(i - cc) for i, cc in zip(idx, c)))
    return out


def ref_erode(m, fp, c, outside=True):
    """``out[p] = all(m[p + b])`` over the element positions ``p + b`` inside the array;
    a position outside the array counts as ``outside`` (True: ignored, the default rule;
    False: background)."""
    out = np.ones_like(m)
    for idx in np.argwhere(fp):
        out &= _shift(m, tuple(-int(i - cc) for i, cc in zip(idx, c)), fill=outside)
    return out


def _cases(shape, seed):
    rng = np.random.default_rng(seed)
    yield "empty", np.zeros(shape, bool)
    yield "full", np.ones(shape, bool)
    yield "sparse", rng.random(shape) < 0.1
    yield "half", rng.random(shape) < 0.5
    m = np.zeros(shape, bool)
    m[tuple(slice(n // 4, max(n // 4 + 1, 3 * n // 4)) for n in shape)] = True
    m |= rng.random(shape) < 0.05
    yield "blob", m


ELEMS_2D = [
    S.box((0, 0)), S.box((1, 1)), S.box((2, 3)), S.box((0, 4)), S.box((3, 0)),
    S.cross((1, 1)), S.cross((2, 3)),
    S.disc(1, exact=True), S.disc(3, exact=True), S.disc(5.5, exact=True),
    S.disc(2, exact=False), S.disc(4, exact=False), S.disc(7, exact=False),
    S.line((1, 1), -2, 2), S.line((1, -2), 0, 2), S.line((0, 1), -3, 1),
    S.from_footprint(np.array([[1, 0, 1], [0, 1, 0], [1, 1, 0]], bool)),
]
ELEMS_3D = [
    S.box((0, 0, 0)), S.box((1, 1, 1)), S.box((2, 1, 3)),
    S.cross((1, 1, 1)), S.cross((2, 0, 1)),
    S.ball(1, exact=True), S.ball(2, exact=True), S.ball(3, exact=True),
    S.ball(2, exact=False), S.ball(3, exact=False), S.ball(5, exact=False),
    S.line((1, 1, 1), -1, 1),
]


@pytest.mark.parametrize("shape", [(1, 1), (1, 9), (7, 1), (17, 23), (30, 41)])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_binary_2d_matches_dense_reference(shape, seed):
    for name, m in _cases(shape, seed):
        A = RunSet.from_dense(m)
        for el in ELEMS_2D:
            fp, c = el.footprint()
            for op, ref in ((R.dilate, ref_dilate), (R.erode, ref_erode)):
                got = op(A, el, path="runs", native="off").to_dense()
                assert np.array_equal(got, ref(m, fp, c)), (name, el, op.__name__)
            got = R.erode(A, el, path="runs", native="off", border="background").to_dense()
            assert np.array_equal(got, ref_erode(m, fp, c, False)), (name, el, "background")


@pytest.mark.parametrize("shape", [(1, 1, 1), (3, 1, 8), (5, 7, 9), (9, 11, 13)])
@pytest.mark.parametrize("seed", [0, 1])
def test_binary_3d_matches_dense_reference(shape, seed):
    for name, m in _cases(shape, seed):
        A = RunSet.from_dense(m)
        for el in ELEMS_3D:
            fp, c = el.footprint()
            for op, ref in ((R.dilate, ref_dilate), (R.erode, ref_erode)):
                got = op(A, el, path="runs", native="off").to_dense()
                assert np.array_equal(got, ref(m, fp, c)), (name, el, op.__name__)
            got = R.erode(A, el, path="runs", native="off", border="background").to_dense()
            assert np.array_equal(got, ref_erode(m, fp, c, False)), (name, el, "background")


@pytest.mark.parametrize("shape,elems", [((24, 31), [S.box((2, 2)), S.disc(3, exact=True),
                                                     S.disc(5, exact=False), S.cross((1, 2))]),
                                         ((7, 9, 12), [S.box((1, 2, 1)), S.ball(2, exact=True),
                                                       S.ball(3, exact=False)])])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_opening_closing_tophat_match_dense(shape, elems, seed):
    for name, m in _cases(shape, seed):
        A = RunSet.from_dense(m)
        for el in elems:
            fp, c = el.footprint()
            op_ref = ref_dilate(ref_erode(m, fp, c), fp, c)
            cl_ref = ref_erode(ref_dilate(m, fp, c), fp, c)
            assert np.array_equal(R.opening(A, el, path="runs").to_dense(), op_ref)
            assert np.array_equal(R.closing(A, el, path="runs").to_dense(), cl_ref)
            assert np.array_equal(R.top_hat(A, el, path="runs").to_dense(), m & ~op_ref)
            assert np.array_equal(R.bottom_hat(A, el, path="runs").to_dense(), cl_ref & ~m)
            assert not np.any(m & ~cl_ref)                       # closing contains A
            bg = dict(path="runs", border="background")
            op_bg = ref_dilate(ref_erode(m, fp, c, False), fp, c)
            cl_bg = ref_erode(ref_dilate(m, fp, c), fp, c, False)
            assert np.array_equal(R.opening(A, el, **bg).to_dense(), op_bg)
            assert np.array_equal(R.closing(A, el, **bg).to_dense(), cl_bg)


def test_hit_or_miss_matches_dense():
    rng = np.random.default_rng(5)
    m = rng.random((20, 26)) < 0.5
    A = RunSet.from_dense(m)
    hit = S.from_footprint(np.array([[0, 0, 0], [0, 1, 1], [0, 1, 0]], bool))
    miss = S.from_footprint(np.array([[1, 1, 1], [1, 0, 0], [1, 0, 0]], bool))
    fh, ch = hit.footprint()
    fm, cm = miss.footprint()
    ref = ref_erode(m, fh, ch) & ref_erode(~m, fm, cm)
    assert np.array_equal(R.hit_or_miss(A, hit, miss).to_dense(), ref)
    # the earlier rule: both erosions read the outside as background
    ref = ref_erode(m, fh, ch, False) & ref_erode(~m, fm, cm, False)
    assert np.array_equal(R.hit_or_miss(A, hit, miss, border="background").to_dense(), ref)
    # at the edge, the visible part of the pattern decides: an isolated pixel in a corner
    m = np.zeros((5, 6), bool)
    m[0, 0] = True
    iso = S.from_rows([[-1], [1], [0], [0]], [0.0, 0.0, -1.0, 1.0], [0.0, 0.0, -1.0, 1.0])
    got = R.hit_or_miss(RunSet.from_dense(m), S.box((0, 0)), iso)
    assert np.array_equal(got.to_dense(), m)


@pytest.mark.parametrize("ndim,r", [(2, 1), (2, 3), (2, 7), (2, 12), (3, 1), (3, 3), (3, 7)])
def test_polygonal_element_lies_inside_the_digital_ball_and_is_close(ndim, r):
    poly = S.sphere(ndim, r, exact=False)
    exact = S.sphere(ndim, r, exact=True)
    fp, c = poly.footprint()
    fe, ce = exact.footprint()
    # same centre convention, poly is a subset of the digital ball
    pad = [(e - p, e - p) for p, e in zip(c, ce)]
    fpp = np.pad(fp, pad)
    assert fpp.shape == fe.shape
    assert not np.any(fpp & ~fe)
    assert fp.sum() >= 0.85 * fe.sum()
    # the stored decomposition equals the Minkowski sum of its segments (dense check)
    pt = np.zeros_like(fe)
    pt[tuple(ce)] = True
    assert np.array_equal(R._dense.morph(pt, poly, False), fpp)


def test_polygon_lengths_rule():
    assert S.polygon_lengths(2, 0) == (0, 0, 0)
    for nd in (2, 3):
        for r in (1, 2, 3):
            # small radii: the exact digital base alone is the best fit
            assert S.polygon_lengths(nd, r) == (r,) + (0,) * (nd)
            assert np.array_equal(S.sphere(nd, r, exact=False).footprint()[0],
                                  S.sphere(nd, r, exact=True).footprint()[0])
    # larger radii use segments (cost ~ log r per direction) and stay close
    r0, a, b = S.polygon_lengths(2, 12)
    assert a > 0 and b > 0
    el = S.sphere(2, 12, lengths=(r0, a, b))
    assert el.footprint()[0].sum() >= 0.9 * S.disc(12, exact=True).footprint()[0].sum()


# ---------------------------------------------------------------- real endpoints ---
def test_real_endpoint_dilation_erosion_half_open_rules():
    A = RunSet.from_rows([0], [0.2], [0.6])
    d = R.dilate(A, S.box((0, 1)))
    q = R.DEFAULT_QUANTUM
    s0, e0 = A.starts[0], A.ends[0]
    assert d.starts.tolist() == [s0 - 1] and d.ends.tolist() == [e0 + 1]
    # a closed segment [lo, hi] maps [s, e) to [s + lo, e + hi)
    seg = S.from_rows([[0]], [-0.25], [0.5])
    g = R.dilate(RunSet.from_rows([0], [1.0], [2.0]), seg)
    assert (g.starts[0], g.ends[0]) == (0.75, 2.5)
    # erosion maps [s, e) to [s - lo, e - hi); shorter runs vanish
    e = R.erode(RunSet.from_rows([0, 0], [0.0, 5.0], [3.0, 5.5]), S.box((0, 0.5)))
    assert e.starts.tolist() == [0.5] and e.ends.tolist() == [2.5]
    # erosion by a zero-length segment keeps everything, dilation by it too
    z = RunSet.from_rows([0], [0.25], [0.75])
    assert R.erode(z, S.box((0, 0))).equals(z) and R.dilate(z, S.box((0, 0))).equals(z)
    # dilate then erode by the same segment returns the run exactly (lattice arithmetic)
    w = RunSet.from_rows([0], [0.25], [0.75])
    assert R.erode(R.dilate(w, S.box((0, 0.125))), S.box((0, 0.125))).equals(w)
    # two runs whose widened images touch merge into one; a quantum short they do not
    t = RunSet.from_rows([0, 0], [0.0, 2.0], [1.0, 3.0])
    assert len(R.dilate(t, S.box((0, 0.5)))) == 1
    assert len(R.dilate(t, S.box((0, 0.5 - q)))) == 2
    # leading axes stay a lattice: rows above and below get the widened run
    v = R.dilate(RunSet.from_rows([3], [0.2], [0.6]), S.box((1, 0.25)))
    assert v.rows()[:, 0].tolist() == [2, 3, 4]
    assert set(v.starts.tolist()) == {s0 - 0.25} and set(v.ends.tolist()) == {e0 + 0.25}


def test_real_endpoint_erosion_needs_whole_segment_inside_one_run():
    # [0, 1) and [1 + q, 2): the gap is one quantum, so a segment of length 1.5 fits nowhere
    q = R.DEFAULT_QUANTUM
    A = RunSet.from_rows([0, 0], [0.0, 1.0 + q], [1.0, 2.0])
    assert len(R.erode(A, S.from_rows([[0]], [0.0], [0.75]))) == 2
    assert len(R.erode(A, S.from_rows([[0]], [0.0], [1.5]))) == 0


def test_real_endpoint_dilation_is_clipped_to_the_extent():
    A = RunSet.from_rows([0], [0.25], [0.75], extent=((0, 2), (0.0, 1.5)))
    d = R.dilate(A, S.box((1, 1.0)))
    assert d.rows()[:, 0].tolist() == [0, 1]
    assert d.starts.tolist() == [0.0, 0.0] and d.ends.tolist() == [1.5, 1.5]


# ------------------------------------------------------------------- dense switch ---
def test_dense_switch_same_result_and_path_recorded():
    rng = np.random.default_rng(11)
    m = rng.random((64, 80)) < 0.5                      # speckle: many runs per row
    A = RunSet.from_dense(m)
    for el in (S.box((1, 1)), S.disc(2, exact=True), S.disc(3), S.cross((1, 2))):
        info = {}
        auto = R.dilate(A, el, info=info, dense_threshold=4)
        assert info["path"] == "dense" and R.last_path()["path"] == "dense"
        assert "runs_per_row" in info["reason"]
        runs = R.dilate(A, el, path="runs", native="off")
        assert R.last_path()["path"] == "runs"
        assert auto.equals(runs)
        e_auto = R.erode(A, el, dense_threshold=4)
        assert R.last_path()["path"] == "dense"
        assert e_auto.equals(R.erode(A, el, path="runs", native="off"))
        o_info = {}
        assert R.opening(A, el, dense_threshold=4, info=o_info).equals(
            R.opening(A, el, path="runs"))
        assert o_info["path"] == "dense" and o_info["op"] == "opening"
    # a compact shape stays on runs with the default threshold
    blob = np.zeros((64, 80), bool)
    blob[10:50, 5:70] = True
    R.dilate(RunSet.from_dense(blob), S.box((2, 2)))
    assert R.last_path()["path"] == "runs"


def test_dense_switch_never_taken_when_lossy_or_unbounded():
    rng = np.random.default_rng(2)
    rows = np.repeat(np.arange(4), 40)
    starts = np.tile(np.arange(40) * 2.0, 4) + 0.25          # off pixel boundaries
    A = RunSet.from_rows(rows, starts, starts + 1.0, extent=((0, 4), (0, 90)))
    info = {}
    R.dilate(A, S.box((1, 1)), dense_threshold=1, info=info)
    assert info["path"] == "runs" and "not lossless" in info["reason"]
    # integer data, real element -> also lossy
    B = RunSet.from_dense(rng.random((8, 50)) < 0.5)
    R.dilate(B, S.box((1, 0.5)), dense_threshold=1, info=info)
    assert info["path"] == "runs" and not info["lossless"]
    # no extent -> runs
    R.dilate(B.with_extent(None), S.box((1, 1)), dense_threshold=1, info=info)
    assert info["path"] == "runs" and "extent" in info["reason"]
    with pytest.raises(ValueError):
        R.dilate(A, S.box((1, 1)), path="dense")


# ------------------------------------------------------------------- native layer ---
def test_native_layer_matches_numpy_when_present():
    if not _native.available():
        pytest.skip("native library not built: %s" % _native.status()["reason"])
    for shape, els in (((37, 53), [S.box((2, 3)), S.disc(4, exact=True), S.box((0, 5))]),
                       ((9, 11, 17), [S.box((1, 2, 3)), S.ball(3, exact=True)])):
        for seed in range(3):
            for _, m in _cases(shape, seed):
                A = RunSet.from_dense(m)
                for el in els:
                    for op in (R.dilate, R.erode):
                        info = {}
                        nat = op(A, el, path="runs", native="on", info=info)
                        assert info["native"] is True
                        assert nat.equals(op(A, el, path="runs", native="off"))
    # real endpoints in lattice units go through the native layer too
    A = RunSet.from_rows([0, 1, 1], [0.25, 0.5, 3.0], [1.75, 2.0, 3.5], extent=((0, 3), (0, 6)))
    el = S.from_rows([[-1], [0], [1]], [-0.5, -0.25, 0.0], [0.5, 0.75, 0.0])
    for op in (R.dilate, R.erode):
        assert op(A, el, native="on").equals(op(A, el, native="off"))


def test_missing_native_library_falls_back_silently(tmp_path):
    saved = dict(_native._STATE)
    try:
        _native.reset(path=str(tmp_path / "nope.so"))
        assert not _native.available()
        assert _native.status()["reason"] == "library not found"
        m = np.eye(6, dtype=bool)
        A = RunSet.from_dense(m)
        info = {}
        out = R.dilate(A, S.box((1, 1)), info=info)
        assert info["native"] is False
        assert np.array_equal(out.to_dense(), ref_dilate(m, np.ones((3, 3), bool), (1, 1)))
    finally:
        _native._STATE.clear()
        _native._STATE.update(saved)


def test_unbounded_dilation_without_extent_matches_padded_dense():
    rng = np.random.default_rng(8)
    m = rng.random((9, 12)) < 0.3
    A = RunSet.from_dense(m, extent=False)
    for el in (S.box((2, 3)), S.disc(4, exact=False), S.line((1, 1), -3, 3)):
        fp, c = el.footprint()
        pad = 6
        big = np.pad(m, pad)
        ref = ref_dilate(big, fp, c)
        got = R.dilate(A, el).translate((pad, pad)).to_dense(box=((0, big.shape[0]),
                                                                  (0, big.shape[1])))
        assert np.array_equal(got, ref)
        # erosion without an extent: rows that are absent are background (no edge)
        assert np.array_equal(R.erode(A, el).with_extent(((0, 9), (0, 12))).to_dense(),
                              ref_erode(m, fp, c, False))


def test_dense_switch_3d():
    rng = np.random.default_rng(12)
    m = rng.random((6, 10, 60)) < 0.5
    A = RunSet.from_dense(m)
    for el in (S.box((1, 1, 1)), S.ball(2, exact=True), S.ball(4, exact=False)):
        info = {}
        auto = R.closing(A, el, dense_threshold=4, info=info)
        assert info["path"] == "dense"
        assert auto.equals(R.closing(A, el, path="runs", native="off"))


def test_default_disc_and_ball_are_exact():
    # 3-D: the exact digital ball is the default; the polyhedron is chosen explicitly.
    for r in (1, 4, 5, 7):
        dflt = S.ball(r)
        assert dflt.name == "digital_ball" and dflt.params.get("exact")
        assert np.array_equal(dflt.footprint()[0], S.ball(r, exact=True).footprint()[0])
        assert np.array_equal(S.sphere(3, r).footprint()[0], dflt.footprint()[0])
        assert S.ball(r, exact=False).name == "polyhedral_ball"
    # giving lengths selects the polyhedron
    el = S.ball(7, lengths=(1, 1, 1, 0))
    assert el.name == "polyhedral_ball"
    assert np.array_equal(el.footprint()[0], S.ball(7, exact=False).footprint()[0])
    with pytest.raises(ValueError):
        S.ball(7, exact=True, lengths=(1, 1, 1, 0))
    # 2-D: the exact digital disc is the default too; the polygon is chosen explicitly.
    for r in (1, 4, 7, 31):
        dflt = S.disc(r)
        assert dflt.name == "digital_disc" and dflt.params.get("exact")
        assert np.array_equal(dflt.footprint()[0], S.disc(r, exact=True).footprint()[0])
        assert np.array_equal(S.sphere(2, r).footprint()[0], dflt.footprint()[0])
        assert S.disc(r, exact=False).name == "polygon_disc"
    assert S.disc(7, lengths=(3, 1, 1)).name == "polygon_disc"
    with pytest.raises(ValueError):
        S.disc(7, exact=True, lengths=(3, 1, 1))
    # the polyhedron lies inside the exact ball and is smaller from r = 4 on
    for r in (4, 5):
        p, pc = S.ball(r, exact=False).footprint()
        x, xc = S.ball(r).footprint()
        pts = np.argwhere(p) - np.asarray(pc) + np.asarray(xc)
        assert (pts >= 0).all() and (pts < np.asarray(x.shape)).all()
        assert x[tuple(pts.T)].all() and len(pts) < x.sum()


def test_default_ball_dilation_matches_exact_dense_reference():
    rng = np.random.default_rng(11)
    m = rng.random((9, 11, 13)) < 0.08
    A = RunSet.from_dense(m)
    fp, c = S.ball(3).footprint()
    want = np.zeros_like(m)
    for d in np.argwhere(fp):
        off = d - np.asarray(c)
        src = tuple(slice(max(0, -o), m.shape[k] - max(0, o)) for k, o in enumerate(off))
        dst = tuple(slice(max(0, o), m.shape[k] - max(0, -o)) for k, o in enumerate(off))
        want[dst] |= m[src]
    got = R.dilate(A, S.ball(3)).to_dense()
    assert np.array_equal(got, want)
    assert np.array_equal(got, R.dilate(A, S.ball(3, exact=True)).to_dense())


def _circle_footprint(r):
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return (yy * yy + xx * xx) <= r * r, (r, r)


def _existing_circle(op, m, r):
    """What the existing ``*_circle`` region ops compute, in numpy: the footprint
    ``x**2 + y**2 <= r**2``; dilation/erosion/opening with the outside of the image as
    background; closing on the unbounded plane (pad, close, crop back)."""
    fp, c = _circle_footprint(r)
    d = lambda x: ref_dilate(x, fp, c)
    e = lambda x: ref_erode(x, fp, c, False)
    if op == "dilate":
        return d(m)
    if op == "erode":
        return e(m)
    if op == "opening":
        return d(e(m))
    p = r + 1
    return e(d(np.pad(m, p)))[p:-p, p:-p]


@pytest.mark.parametrize("r", [1, 2, 3, 4, 6])
@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_default_disc_matches_existing_circle_ops(r, seed):
    """The default (exact) disc gives the results of the existing ``*_circle`` ops:
    everywhere for dilation, for erosion/opening with ``border='background'`` and for
    closing computed without an extent; with the default ``border='ignore'`` erosion,
    opening and closing differ only within ``2 r`` of the image border."""
    rng = np.random.default_rng(100 + seed)
    shape = (23, 31)
    m = rng.random(shape) < (0.2 + 0.15 * seed)
    A = RunSet.from_dense(m)
    el = S.disc(r)
    assert np.array_equal(el.footprint()[0], _circle_footprint(r)[0])
    inner = (slice(2 * r, shape[0] - 2 * r), slice(2 * r, shape[1] - 2 * r))
    for op in ("dilate", "erode", "opening", "closing"):
        old = _existing_circle(op, m, r)
        got = getattr(R, op)(A, el).to_dense()
        assert np.array_equal(got[inner], old[inner]), (op, "ignore")
        if op == "dilate":
            assert np.array_equal(got, old)
        elif op == "closing":
            unb = R.closing(RunSet.from_dense(m, extent=False), el)
            assert np.array_equal(unb.with_extent(((0, shape[0]), (0, shape[1]))).to_dense(), old)
            assert (got >= old).all()            # the ignore rule only adds near the border
        else:
            bg = getattr(R, op)(A, el, border="background").to_dense()
            assert np.array_equal(bg, old), (op, "background")


def test_default_disc_matches_registered_circle_ops_when_scipy_is_present():
    pytest.importorskip("scipy")
    import backends_auto as B
    rng = np.random.default_rng(7)
    m = rng.random((29, 37)) < 0.45
    A = RunSet.from_dense(m)
    for r, a in ((1, 0.0), (2, 0.34), (3, 0.67), (4, 0.99)):
        assert np.array_equal(B._disk(r).astype(bool), _circle_footprint(r)[0])
        for name, fn, kw in (("dilation", R.dilate, {}), ("erosion", R.erode,
                             {"border": "background"}), ("opening", R.opening,
                             {"border": "background"})):
            old = B._sh_binmorph({"op": name, "shape": "disk"})(m.astype(float), a, 0.0) > 0.5
            assert np.array_equal(fn(A, S.disc(r), **kw).to_dense(), old), (name, r)
        old = B._sh_binmorph({"op": "closing", "shape": "disk"})(m.astype(float), a, 0.0) > 0.5
        unb = R.closing(RunSet.from_dense(m, extent=False), S.disc(r))
        assert np.array_equal(unb.with_extent(((0, 29), (0, 37))).to_dense(), old), ("closing", r)


def _poly_error(nd, r):
    """Hausdorff distance (pixels) from the exact digital disc/ball to the polygonal form,
    and the polygon's share of the exact form's cells (the polygon lies inside)."""
    P = S.sphere(nd, r, exact=False).footprint()[0]
    X = S.sphere(nd, r, exact=True).footprint()[0]
    pad = [((a - b) // 2, (a - b) - (a - b) // 2) for a, b in zip(X.shape, P.shape)]
    P = np.pad(P, pad)
    assert not (P & ~X).any()
    miss = np.argwhere(X & ~P)
    if not len(miss):
        return 0.0, 1.0
    inner = P.copy()
    for ax in range(nd):
        for s in (1, -1):
            inner &= np.roll(P, s, ax)
    edge = np.argwhere(P & ~inner)
    h = 0
    for i in range(0, len(miss), 1024):
        m = miss[i:i + 1024]
        h = max(h, int(((m[:, None, :] - edge[None, :, :]) ** 2).sum(-1).min(1).max()))
    return float(np.sqrt(h)), float(P.sum()) / float(X.sum())


@pytest.mark.parametrize("nd,rmax", [(2, 31), (3, 15)])
def test_polygon_error_budget(nd, rmax):
    """Gate for ``se.POLY_ERROR_BUDGET``: every radius stays inside its declared band."""
    bands = S.POLY_ERROR_BUDGET[nd]
    for r in range(1, rmax + 1):
        h, ratio = _poly_error(nd, r)
        if r <= S.POLY_MAX_BASE:
            assert h == 0.0 and ratio == 1.0, (nd, r)
        r_max, h_max, q_min = next(b for b in bands if r <= b[0])
        assert h <= h_max + 1e-9 and ratio >= q_min, (nd, r, h, ratio)


def test_run_record_keeps_the_element_form():
    m = np.zeros((12, 14), bool)
    m[3:9, 4:10] = True
    A = RunSet.from_dense(m)
    for el, name in ((S.disc(5), "digital_disc"), (S.disc(5, exact=False), "polygon_disc")):
        info = {}
        R.dilate(A, el, info=info)
        assert info["se"]["name"] == name and R.last_path()["se"]["name"] == name
        info = {}
        R.closing(A, el, info=info)
        assert info["se"]["name"] == name
    info = {}
    R.dilate(R.family_of(A), S.disc(4, exact=False), family="each", info=info)
    assert info["se"]["name"] == "polygon_disc" and "lengths" in info["se"]["params"]
