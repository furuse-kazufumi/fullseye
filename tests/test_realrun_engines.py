# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Every binary engine (native runs / bits / dist, numpy runs / dense), the native set
operations, dense conversions and grey morphology against brute-force dense references;
the cost-model path record.  Native cases are skipped when the library is not built."""
import itertools

import numpy as np
import pytest

import realrun as R
from realrun import _native, morph as M, se as S
from realrun.runset import RunSet

from test_realrun_grey import brute as grey_brute
from test_realrun_morph import ref_dilate, ref_erode

NATIVE = _native.available()
ENGINES = ["numpy-runs", "numpy-dense", "native-runs", "native-bits", "native-dist"]


def ref_erode_bg(m, fp, c):
    return ref_erode(m, fp, c, False)


def _erode_ignore(A, el, engine):
    """Erosion with the outside of the extent ignored, through one given engine: the
    native engines handle the rule themselves; the numpy engines read the outside as
    background, with the fill and the cut around them."""
    if engine in M._NATIVE_ENGINE:
        got = M._native_ignore(A, el, engine)
        assert got is not None
        return got
    Y, pd = M._erosion_input(A, el, "ignore")
    got, _ = M._apply(Y, el, True, engine, "auto")
    return M._crop(got, pd) if pd is not None else got


def _need(engine):
    if engine.startswith("native") and not NATIVE:
        pytest.skip("native layer not built: %s" % _native.status()["reason"])


def _masks(shape, seed):
    rng = np.random.default_rng(seed)
    yield "empty", np.zeros(shape, bool)
    yield "full", np.ones(shape, bool)
    yield "speckle10", rng.random(shape) < 0.1
    yield "speckle50", rng.random(shape) < 0.5
    m = np.zeros(shape, bool)
    m[tuple(slice(n // 5, max(n // 5 + 1, 4 * n // 5)) for n in shape)] = True
    m &= rng.random(shape) < 0.97
    yield "blob", m
    edge = np.zeros(shape, bool)
    edge[(0,) * (len(shape) - 1)] = True             # first row
    edge[(-1,) * (len(shape) - 1)][-1] = True        # last pixel
    yield "edges", edge


def _elems(nd):
    out = [S.box((0,) * nd), S.box((1,) * nd), S.box((3,) * nd), S.box((1,) * (nd - 1) + (6,)),
           S.cross((1,) * nd), S.sphere(nd, 2, exact=False), S.sphere(nd, 3, exact=False), S.sphere(nd, 2, exact=True),
           S.sphere(nd, 3, exact=True), S.sphere(nd, 4.5, exact=True)]
    if nd == 2:
        out += [S.box((7, 7)), S.disc(7), S.disc(7, exact=True), S.disc(15, exact=True),
                S.line((1, -2), -1, 2),
                S.from_footprint(np.array([[1, 0, 1], [0, 1, 0], [1, 1, 0]], bool))]
    return out


def _applicable(engine, A, el):
    if engine == "native-dist":
        return _native.sphere_r2(el) is not None and A.nlead <= 2
    return True


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("shape", [(1, 1), (1, 70), (9, 1), (23, 37), (40, 130)])
@pytest.mark.parametrize("seed", [0, 1])
def test_engines_2d_match_brute_force(engine, shape, seed):
    _need(engine)
    for name, m in _masks(shape, seed):
        A = RunSet.from_dense(m)
        for el in _elems(2):
            if not _applicable(engine, A, el):
                continue
            fp, c = el.footprint()
            for erode, ref in ((False, ref_dilate), (True, ref_erode_bg)):
                got, _ = M._apply(A, el, erode, engine, "auto")
                assert np.array_equal(got.to_dense(), ref(m, fp, c)), (name, el, erode)
            got = _erode_ignore(A, el, engine)
            assert np.array_equal(got.to_dense(), ref_erode(m, fp, c)), (name, el, "ignore")


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("shape", [(1, 1, 1), (3, 1, 9), (7, 9, 11), (12, 10, 70)])
@pytest.mark.parametrize("seed", [0, 1])
def test_engines_3d_match_brute_force(engine, shape, seed):
    _need(engine)
    for name, m in _masks(shape, seed):
        A = RunSet.from_dense(m)
        for el in _elems(3):
            if not _applicable(engine, A, el):
                continue
            fp, c = el.footprint()
            for erode, ref in ((False, ref_dilate), (True, ref_erode_bg)):
                got, _ = M._apply(A, el, erode, engine, "auto")
                assert np.array_equal(got.to_dense(), ref(m, fp, c)), (name, el, erode)
            got = _erode_ignore(A, el, engine)
            assert np.array_equal(got.to_dense(), ref_erode(m, fp, c)), (name, el, "ignore")


@pytest.mark.parametrize("engine", ENGINES)
def test_engines_with_offset_extent(engine):
    _need(engine)
    rng = np.random.default_rng(7)
    m = rng.random((21, 45)) < 0.3
    D = RunSet.from_dense(m)
    rows = D.rows()[:, 0] + 5
    A = RunSet.from_rows(rows, D.starts - 9, D.ends - 9, extent=((5, 26), (-9, 36)))
    for el in (S.box((2, 3)), S.disc(3), S.disc(4, exact=True)):
        if not _applicable(engine, A, el):
            continue
        fp, c = el.footprint()
        for erode, ref in ((False, ref_dilate), (True, ref_erode_bg)):
            got, _ = M._apply(A, el, erode, engine, "auto")
            assert got.extent == A.extent
            assert np.array_equal(got.to_dense(), ref(m, fp, c))
        got = _erode_ignore(A, el, engine)
        assert got.extent == A.extent
        assert np.array_equal(got.to_dense(), ref_erode(m, fp, c))


@pytest.mark.parametrize("native", ["off", "auto"])
def test_auto_path_matches_reference_and_records_the_choice(native):
    rng = np.random.default_rng(3)
    for m in (rng.random((64, 300)) < 0.5, np.pad(np.ones((20, 20), bool), 20)):
        A = RunSet.from_dense(m)
        for el in (S.box((1, 1)), S.disc(5, exact=True)):
            fp, c = el.footprint()
            info = {}
            got = R.dilate(A, el, native=native, info=info)
            assert np.array_equal(got.to_dense(), ref_dilate(m, fp, c))
            assert info["reason"].startswith("cost model")
            assert info["engine"] in ENGINES
            assert min(info["estimates_ms"], key=info["estimates_ms"].get) in (
                info["engine"], "native-runs" if info["path"] == "runs" else info["engine"])
            if native == "off":
                assert info["engine"].startswith("numpy")
            op = {}
            got = R.opening(A, el, native=native, info=op)
            assert np.array_equal(got.to_dense(), ref_dilate(ref_erode(m, fp, c), fp, c))
            assert op["second"]["engine"] in ENGINES


def test_cost_model_prefers_bits_on_speckle_and_runs_on_compact_shapes():
    if not NATIVE:
        pytest.skip("native layer not built")
    sp = RunSet.from_dense(np.random.default_rng(0).random((512, 512)) < 0.1)
    est = M._estimate(sp, S.disc(7, exact=True), True, True)
    assert est["native-bits"] < est["native-runs"]
    blob = np.zeros((512, 512), bool)
    blob[100:400, 50:450] = True
    est = M._estimate(RunSet.from_dense(blob), S.box((3, 3)), True, True)
    assert est["native-runs"] < est["native-bits"]
    z, y, x = np.ogrid[:96, :96, :96]
    ball = RunSet.from_dense(np.broadcast_to((z - 48) ** 2 + (y - 48) ** 2 + (x - 48) ** 2
                                             < 900, (96, 96, 96)).copy())
    est = M._estimate(ball, S.ball(12, exact=True), True, True)
    assert est["native-dist"] < est["native-runs"]


def test_not_lossless_or_no_extent_stays_on_runs():
    A = RunSet.from_rows([0, 0], [0.25, 3.0], [1.5, 7.0], extent=((0, 1), (0, 10)))
    info = {}
    R.dilate(A, S.box((0, 1)), info=info)
    assert info["path"] == "runs" and "not lossless" in info["reason"]


# ------------------------------------------------------------------- set ops ---
@pytest.mark.parametrize("seed", [0, 1, 2])
@pytest.mark.parametrize("shape", [(1, 1), (5, 300), (64, 64), (6, 7, 90)])
def test_set_ops_native_and_numpy_match_dense(seed, shape):
    rng = np.random.default_rng(seed)
    for pa, pb in ((0.0, 0.5), (0.5, 0.5), (1.0, 0.2), (0.1, 0.9)):
        a = rng.random(shape) < pa
        b = rng.random(shape) < pb
        A, B = RunSet.from_dense(a), RunSet.from_dense(b)
        for native in ("off", "auto"):
            for fn, ref in ((R.union, a | b), (R.intersection, a & b), (R.difference, a & ~b)):
                got = fn(A, B, native=native)
                assert np.array_equal(got.to_dense(), ref), (fn.__name__, native)
                k = got.keys
                assert np.all((k[1:] > k[:-1]) | (got.ustarts[1:] > got.uends[:-1]))


def test_set_ops_real_endpoints_native_matches_numpy():
    rng = np.random.default_rng(4)
    keys = np.sort(rng.integers(0, 50, 400))
    s = rng.random(400) * 100
    e = s + rng.random(400) * 5
    A = RunSet.from_rows(keys, s, e)
    keys2 = np.sort(rng.integers(0, 50, 300))
    s2 = rng.random(300) * 100
    B = RunSet.from_rows(keys2, s2, s2 + rng.random(300) * 7)
    for fn in (R.union, R.intersection, R.difference):
        assert fn(A, B, native="off").equals(fn(A, B, native="auto"))


# ------------------------------------------------------------- conversions ---
@pytest.mark.parametrize("shape", [(1, 1), (1, 63), (2, 64), (3, 65), (17, 129), (4, 5, 200)])
@pytest.mark.parametrize("p", [0.0, 0.05, 0.5, 0.95, 1.0])
def test_dense_conversion_round_trip_native_and_numpy(shape, p):
    m = np.random.default_rng(int(p * 100) + len(shape)).random(shape) < p
    A0 = RunSet.from_dense(m, native="off")
    for native in ("off", "auto"):
        A = RunSet.from_dense(m, native=native)
        assert A.equals(A0)
        assert np.array_equal(A.to_dense(native=native), m)
        assert np.array_equal(A0.to_dense(native=native), m)


def test_to_dense_off_pixel_boundaries_still_needs_a_rule():
    A = RunSet.from_rows([0], [0.5], [2.0], extent=((0, 1), (0, 4)))
    with pytest.raises(ValueError):
        A.to_dense()
    assert A.to_dense(rule="any").tolist() == [[True, True, False, False]]


# --------------------------------------------------------------------- grey ---
GREY = [((1, 1), (0, 0)), ((1, 70), (0, 3)), ((15, 1), (3, 0)), ((19, 27), (1, 1)),
        ((33, 70), (3, 7)), ((5, 6, 7), (1, 1, 1)), ((6, 9, 70), (2, 0, 3)),
        ((8, 8, 8), (3, 3, 3))]


@pytest.mark.parametrize("shape,radii", GREY)
@pytest.mark.parametrize("seed", [0, 1])
@pytest.mark.parametrize("erode", [False, True])
def test_grey_native_matches_brute_force(shape, radii, seed, erode):
    if not NATIVE:
        pytest.skip("native layer not built")
    rng = np.random.default_rng(seed)
    vals = (rng.normal(size=shape) * 10).astype(np.float64)
    op = R.grey_erode if erode else R.grey_dilate
    for p in (0.0, 0.05, 0.5, 1.0):
        dmask = rng.random(shape) < p
        img = R.DomainImage(vals, RunSet.from_dense(dmask))
        got = op(img, radii, native="on")
        assert np.array_equal(got.values, grey_brute(vals, dmask, dmask, radii, erode))
        omask = rng.random(shape) < 0.4
        got2 = op(img, radii, out_domain=RunSet.from_dense(omask), native="on")
        assert np.array_equal(got2.values, grey_brute(vals, dmask, omask, radii, erode))


def test_grey_float32_native_matches_numpy():
    if not NATIVE:
        pytest.skip("native layer not built")
    rng = np.random.default_rng(5)
    vals = rng.random((40, 90)).astype(np.float32)
    dmask = rng.random((40, 90)) < 0.3
    img = R.DomainImage(vals, RunSet.from_dense(dmask))
    for op in (R.grey_dilate, R.grey_erode):
        a = op(img, (3, 3), native="on").values
        b = op(img, (3, 3), native="off").values
        assert a.dtype == b.dtype and np.array_equal(a, b)


def test_threads_setting_does_not_change_results():
    if not NATIVE:
        pytest.skip("native layer not built")
    rng = np.random.default_rng(6)
    m = rng.random((300, 700)) < 0.3
    A = RunSet.from_dense(m)
    old = _native.get_threads()
    try:
        res = []
        for nt in (1, 2, 4):
            _native.set_threads(nt)
            res.append([M._apply(A, S.disc(5, exact=True), e, eng, "auto")[0]
                        for e, eng in itertools.product((False, True),
                                                        ("native-runs", "native-bits",
                                                         "native-dist"))])
        for r in res[1:]:
            assert all(a.equals(b) for a, b in zip(res[0], r))
    finally:
        _native.set_threads(old)


def test_large_parallel_set_ops_share_the_block_cache():
    """Several threads take and return cached blocks (>= 256 KiB) at once."""
    if not NATIVE:
        pytest.skip("native layer not built")
    rng = np.random.default_rng(8)
    a = rng.random((1024, 2048)) < 0.5
    b = rng.random((1024, 2048)) < 0.5
    A, B = RunSet.from_dense(a), RunSet.from_dense(b)
    old = _native.get_threads()
    try:
        _native.set_threads(4)
        for _ in range(3):
            for fn, ref in ((R.union, a | b), (R.intersection, a & b),
                            (R.difference, a & ~b)):
                assert np.array_equal(fn(A, B).to_dense(), ref)
    finally:
        _native.set_threads(old)
