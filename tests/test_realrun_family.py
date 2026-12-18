# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Region families: every family operation against dense / label-image references
(random 2-D and 3-D data, several seeds, empty families, single elements, overlapping
elements), the native kernels against the numpy code, and the type rules."""
import itertools

import numpy as np
import pytest

import realrun as R
from realrun import _dense, _native, family as FM, se as S
from realrun.runset import RunSet

from test_realrun_morph import ref_dilate, ref_erode

NATIVE = _native.available()
SEEDS = [0, 1, 2]
SHAPES = [(23, 31), (1, 19), (17, 1), (5, 8, 13), (1, 1, 9)]


# ------------------------------------------------------------------- references ---
def _blobs(shape, n, seed, p=0.8):
    rng = np.random.default_rng(seed)
    m = np.zeros(shape, bool)
    for _ in range(n):
        c = [int(rng.integers(0, s)) for s in shape]
        r = int(rng.integers(1, 4))
        sl = tuple(slice(max(0, ci - r), ci + r) for ci in c)
        m[sl] |= rng.random(m[sl].shape) < p
    return m


def _neigh(ndim, conn):
    k = {4: 1, 8: 2, 6: 1, 18: 2, 26: 3}[conn]
    return [d for d in itertools.product((-1, 0, 1), repeat=ndim)
            if 0 < sum(map(abs, d)) <= k]


def _shift(a, d, fill):
    out = np.full_like(a, fill)
    src = tuple(slice(max(0, -o), n - max(0, o)) for o, n in zip(d, a.shape))
    dst = tuple(slice(max(0, o), n - max(0, -o)) for o, n in zip(d, a.shape))
    out[dst] = a[src]
    return out


def _ref_labels(mask, conn):
    """Pixel components numbered by their first pixel in raster order (1-based)."""
    big = mask.size + 1
    lab = np.where(mask, np.arange(mask.size).reshape(mask.shape), big)
    nb = _neigh(mask.ndim, conn)
    while True:
        new = lab
        for d in nb:
            new = np.minimum(new, _shift(lab, d, big))
        new = np.where(mask, new, big)
        if np.array_equal(new, lab):
            break
        lab = new
    out = np.zeros(mask.shape, np.int64)
    roots = np.unique(lab[mask])
    out[mask] = np.searchsorted(roots, lab[mask]) + 1
    return out


def _family(shape, seed, n=None, overlap=True):
    """Components of random blobs, plus (``overlap``) a shifted copy and an empty element:
    overlapping elements, empty elements, many sizes."""
    m = _blobs(shape, n or max(3, int(np.prod(shape)) // 40), seed)
    F = R.connection(RunSet.from_dense(m))
    if not overlap:
        return F
    sh = tuple(1 if s > 2 else 0 for s in shape)
    G = R.translate(F, sh, family="each")
    E = RunFamily_empty_like(F, 1)
    return R.concat(F, E, G)


def RunFamily_empty_like(F, count):
    return R.RunFamily.empty(count, F.ndim, extent=F.extent, frame=F.frame,
                             quantum=F.quantum)


def _dense_of(F):
    return np.stack([r.to_dense() for r in F]) if F.count() else None


def _arrays(F):
    return (F.elem_ptr, F.ustarts, F.uends, F.box_lo, F.box_shape, F.row_off, F.row_ptr)


def _same_store(a, b):
    return all(np.array_equal(x, y) for x, y in zip(_arrays(a), _arrays(b)))


def _elements(nd):
    if nd == 2:
        return [S.box((1, 1)), S.box((0, 2)), S.disc(2), S.disc(3, exact=True),
                S.cross((1, 1))]
    return [S.box((1, 1, 1)), S.box((0, 1, 2)), S.sphere(3, 2, exact=False), S.sphere(3, 2, exact=True)]


def _dense_seq(mask, el, seq, outside=True):
    """Brute-force reference (the array box is the extent; erosion ignores the outside,
    or reads it as background with ``outside=False``)."""
    fp, c = el.footprint()
    out = mask
    for op in seq:
        if op == "erode":
            out = ref_erode(out, fp, c, outside)
        else:
            out = ref_dilate(out, fp, c)
    return out


SEQS = {"dilate": ("dilate",), "erode": ("erode",), "opening": ("erode", "dilate"),
        "closing": ("dilate", "erode")}


# ------------------------------------------------------------ split: connection ---
@pytest.mark.parametrize("shape", SHAPES + [(9, 12, 16)])
@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("native", ["auto", "off"])
def test_connection_matches_pixel_components(shape, seed, native):
    m = _blobs(shape, max(3, int(np.prod(shape)) // 30), seed)
    X = RunSet.from_dense(m)
    for conn in ((4, 8) if len(shape) == 2 else (6, 18, 26)):
        F = R.connection(X, conn, native=native)
        ref = _ref_labels(m, conn)
        assert F.count() == ref.max()
        assert np.array_equal(R.to_labels(F), ref)
        assert R.is_disjoint(F)
        assert R.union_all(F).equals(X)
        assert R.is_connected(F, conn, family="each").all()


def test_connection_default_and_empty():
    m = np.zeros((4, 5), bool)
    m[0, 0] = m[1, 1] = True
    X = RunSet.from_dense(m)
    assert R.connection(X).count() == 1                # 8 in 2-D
    assert R.connection(X, 4).count() == 2
    v = np.zeros((2, 2, 2), bool)
    v[0, 0, 0] = v[1, 1, 1] = True
    assert R.connection(RunSet.from_dense(v)).count() == 1      # 26 in 3-D
    E = R.connection(RunSet.from_dense(np.zeros((3, 4), bool)))
    assert R.count(E) == 0 and R.union_all(E).equals(RunSet.from_dense(np.zeros((3, 4), bool)))
    with pytest.raises(ValueError):
        R.connection(X, 6)


def test_connection_real_endpoint_adjacency_rule():
    # touching endpoints count for the diagonal neighbour (8), positive overlap for 4
    ext = ((0, 2), (0, 4))
    X = RunSet.from_rows([0, 1], [0.0, 1.5], [1.5, 3.0], extent=ext)
    assert R.connection(X, 8).count() == 1
    assert R.connection(X, 4).count() == 2
    Y = RunSet.from_rows([0, 1], [0.0, 1.25], [1.5, 3.0], extent=ext)
    assert R.connection(Y, 4).count() == 1
    # the same row never joins: [0, 1) and [1, 2) are one run after normalisation,
    # [0, 1) and [1.5, 2) stay apart
    Z = RunSet.from_rows([0, 0], [0.0, 1.5], [1.0, 2.0], extent=ext)
    assert R.connection(Z, 8).count() == 2
    # 3-D: two differing axes touch for 26 and 18, overlap needed... for 18 only touching
    # is not enough when all three axes differ
    v = RunSet.from_rows([[0, 0], [1, 1]], [0.0, 1.0], [1.0, 2.0],
                         extent=((0, 2), (0, 2), (0, 2)))
    assert R.connection(v, 26).count() == 1
    assert R.connection(v, 18).count() == 2


def test_connection_order_is_first_run():
    m = np.zeros((5, 9), bool)
    m[0, 6:8] = True           # first in raster order
    m[1:4, 1] = True
    m[2, 4] = True
    F = R.connection(RunSet.from_dense(m), 4)
    assert [r.to_dense()[0, 6] for r in F] == [True, False, False]
    assert R.to_labels(F)[2, 4] == 3


# ------------------------------------------------------------ keep: morphology ---
@pytest.mark.parametrize("shape", [(23, 31), (1, 19), (17, 1), (5, 8, 13)])
@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("op", sorted(SEQS))
def test_per_element_morphology_matches_dense(shape, seed, op):
    F = _family(shape, seed)
    assert len(F) > 0
    for el in _elements(len(shape)):
        got = getattr(R, op)(F, el, family="each")
        assert R.count(got) == F.count()
        d = _dense_of(got)
        for i, r in enumerate(F):
            assert np.array_equal(d[i], _dense_seq(r.to_dense(), el, SEQS[op])), (op, el.name, i)
        if op != "dilate":
            got = getattr(R, op)(F, el, family="each", border="background")
            d = _dense_of(got)
            for i, r in enumerate(F):
                ref = _dense_seq(r.to_dense(), el, SEQS[op], False)
                assert np.array_equal(d[i], ref), (op, el.name, i, "background")


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("op", sorted(SEQS))
def test_per_element_morphology_at_the_extent_edge(seed, op):
    """Elements that touch the extent's edge (the fill of the slots outside the extent),
    elements without the origin (element by element) and empty elements."""
    rng = np.random.default_rng(seed)
    for shape in ((9, 13), (4, 6, 11)):
        m = rng.random(shape) < 0.55
        F = R.connection(RunSet.from_dense(m), 4 if len(shape) == 2 else 6)
        F = R.concat(F, RunFamily_empty_like(F, 1),
                     R.family_of(RunSet.full(tuple((0, n) for n in shape))))
        assert len(F) > 0
        nd = len(shape)
        els = _elements(nd) + [S.line((1,) * nd, 0, 2), S.line((1,) * nd, 1, 2),
                               S.from_rows([[0] * (nd - 1)], [1.0], [2.0], ndim=nd),
                               S.from_rows([[1] + [0] * (nd - 2), [0] * (nd - 1)],
                                           [0.0, -2.0], [0.0, -2.0], ndim=nd)]
        for el in els:
            for native in ("auto", "off"):
                got = getattr(R, op)(F, el, family="each", native=native)
                assert R.count(got) == F.count()
                for i, r in enumerate(F):
                    ref = _dense_seq(r.to_dense(), el, SEQS[op])
                    assert np.array_equal(got[i].to_dense(), ref), (op, el.name, i, native)
                    assert got[i].equals(getattr(R, op)(r, el, native=native))


@pytest.mark.skipif(not NATIVE, reason="native layer not built")
@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("op", sorted(SEQS))
def test_per_element_morphology_native_matches_numpy(seed, op):
    for shape in ((29, 37), (6, 9, 14)):
        F = _family(shape, seed)
        X = R.union_all(F).with_extent(None)
        H = R.translate(R.connection(X), (-3,) * (len(shape) - 1) + (0.625,), family="each")
        for G in (F, H):
            elements = _elements(len(shape))
            assert elements
            for el in elements:
                a = getattr(R, op)(G, el, family="each", native="on")
                b = getattr(R, op)(G, el, family="each", native="off")
                assert _same_store(a, b), (op, el.name)
                for i, r in enumerate(G):
                    assert a[i].equals(getattr(R, op)(r, el, native="off"))


def test_per_element_morphology_large_elements_and_batches():
    # one large element among many small ones: several atlases, same result
    m = _blobs((60, 80), 40, 7)
    m[5:55, 10:70] |= _blobs((50, 60), 5, 8)
    F = R.connection(RunSet.from_dense(m))
    assert len(F) > 0
    info = {}
    got = R.dilate(F, S.disc(3), family="each", info=info)
    assert info["count"] == F.count() and info["batches"] >= 1
    for i, r in enumerate(F):
        assert got[i].equals(R.dilate(r, S.disc(3)))
    old = FM.ATLAS_MAX_PIXELS, FM.ATLAS_SHELF_WIDTH
    try:
        for limit, width in ((512, 8), (1 << 24, 1024), (2048, 64)):
            FM.ATLAS_MAX_PIXELS, FM.ATLAS_SHELF_WIDTH = limit, width
            for native in ("auto", "off"):
                info2 = {}
                got2 = R.closing(F, S.box((2, 2)), family="each", info=info2, native=native)
                for i, r in enumerate(F):
                    assert got2[i].equals(R.closing(r, S.box((2, 2))))
                if limit == 512:
                    info3 = {}
                    R.dilate(F, S.disc(3), family="each", info=info3, native=native)
                    assert info3["batches"] > info["batches"]
    finally:
        FM.ATLAS_MAX_PIXELS, FM.ATLAS_SHELF_WIDTH = old


def test_morphology_on_empty_and_single_element_families():
    E = R.RunFamily.empty(0, 2, extent=((0, 5), (0, 6)))
    for op in SEQS:
        assert R.count(getattr(R, op)(E, S.box((1, 1)), family="each")) == 0
    E3 = R.RunFamily.empty(3, 2, extent=((0, 5), (0, 6)))
    D = R.dilate(E3, S.box((1, 1)), family="each")
    assert R.count(D) == 3 and R.is_empty(D, family="union")
    m = np.zeros((5, 6), bool)
    m[2, 3] = True
    one = R.family_of(RunSet.from_dense(m))
    d = R.dilate(one, S.box((1, 1)), family="each")
    assert R.count(d) == 1
    assert np.array_equal(R.only(d).to_dense(), _dense.morph(m, S.box((1, 1)), False))
    # family='union' merges first and returns one region
    u = R.dilate(R.concat(one, one), S.box((1, 1)), family="union")
    assert isinstance(u, RunSet) and u.equals(R.only(d))


def test_tophat_bottomhat_hit_or_miss_each():
    F = _family((21, 26), 3)
    assert len(F) > 0
    el = S.disc(2)
    for name in ("top_hat", "bottom_hat"):
        got = getattr(R, name)(F, el, family="each")
        for i, r in enumerate(F):
            assert got[i].equals(getattr(R, name)(r, el))


# --------------------------------------------------------- keep: set operations ---
OPS = {"union": np.logical_or, "intersection": np.logical_and,
       "difference": lambda a, b: a & ~b, "symmetric_difference": np.logical_xor}


@pytest.mark.parametrize("shape", [(23, 31), (1, 19), (5, 8, 13)])
@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("name", sorted(OPS))
def test_elementwise_and_broadcast_set_ops_match_dense(shape, seed, name):
    F = _family(shape, seed)
    G = R.dilate(R.translate(F, (0,) * (len(shape) - 1) + (2,), family="each"),
                 S.box((0,) * (len(shape) - 1) + (1,)), family="each")
    Y = RunSet.from_dense(_blobs(shape, 6, seed + 50))
    fn = getattr(R, name)
    dF, dG, dY = _dense_of(F), _dense_of(G), Y.to_dense()
    got = fn(F, G, family="each")
    assert np.array_equal(_dense_of(got), OPS[name](dF, dG))
    got = fn(F, Y, family="each")
    assert np.array_equal(_dense_of(got), OPS[name](dF, dY[None]))
    got = fn(Y, F, family="each")
    assert np.array_equal(_dense_of(got), OPS[name](dY[None], dF))
    # family='union' merges each family operand first
    u = fn(F, G, family="union")
    assert np.array_equal(u.to_dense(), OPS[name](dF.any(0), dG.any(0)))


@pytest.mark.skipif(not NATIVE, reason="native layer not built")
@pytest.mark.parametrize("seed", SEEDS)
def test_set_ops_native_match_numpy_with_real_endpoints(seed):
    for shape in ((19, 27), (5, 7, 12)):
        nd = len(shape)
        X = R.translate(RunSet.from_dense(_blobs(shape, 12, seed)).with_extent(None),
                        (-2,) * (nd - 1) + (0.375,))
        F = R.connection(X)
        G = R.translate(F, (1,) * (nd - 1) + (-0.5,), family="each")
        Y = R.translate(RunSet.from_dense(_blobs(shape, 9, seed + 9)).with_extent(None),
                        (-1,) * (nd - 1) + (0.125,))
        for name in OPS:
            fn = getattr(R, name)
            for a, b in ((F, G), (F, Y), (Y, F)):
                assert _same_store(fn(a, b, family="each", native="on"),
                                   fn(a, b, family="each", native="off"))


def test_complement_and_translate_each():
    F = _family((13, 17), 4)
    assert len(F) > 0
    C = R.complement(F, family="each")
    assert np.array_equal(_dense_of(C), ~_dense_of(F))
    T = R.translate(F, (2, -3), family="each")
    for i, r in enumerate(F):
        assert T[i].equals(R.translate(r, (2, -3)))


# ------------------------------------------------------------ keep: features ---
@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("native", ["auto", "off"])
def test_features_match_dense(shape, seed, native):
    F = _family(shape, seed)
    d = _dense_of(F)
    a = R.area(F, family="each", native=native)
    assert np.array_equal(a, d.reshape(F.count(), -1).sum(1).astype(float))
    lo, hi = R.bbox(F, family="each")
    c = R.centroid(F, family="each", native=native)
    for i in range(F.count()):
        idx = np.argwhere(d[i])
        if not len(idx):
            assert np.isnan(lo[i]).all() and np.isnan(c[i]).all()
            continue
        assert np.array_equal(lo[i], idx.min(0)) and np.array_equal(hi[i], idx.max(0) + 1)
        assert np.allclose(c[i], idx.mean(0) + 0.5, rtol=0, atol=1e-12)
    f = R.features(F, native=native)
    assert np.array_equal(f["area"], a)
    assert np.array_equal(f["size0"], hi[:, 0] - lo[:, 0], equal_nan=True)


def test_real_endpoint_features_are_exact():
    X = RunSet.from_rows([0, 0, 2], [0.25, 2.0, 1.5], [1.0, 3.5, 1.75],
                         extent=((0, 3), (0, 4)))
    F = R.connection(X, 8)
    assert F.count() == 3
    assert np.array_equal(R.area(F, family="each"), [0.75, 1.5, 0.25])
    c = R.centroid(F, family="each")
    assert np.allclose(c[0], [0.5, 0.625]) and np.allclose(c[2], [2.5, 1.625])
    assert R.centroid(X) == pytest.approx((
        (0.5 * 0.75 + 0.5 * 1.5 + 2.5 * 0.25) / 2.5,
        (0.625 * 0.75 + 2.75 * 1.5 + 1.625 * 0.25) / 2.5))


# ----------------------------------------------------- restructure and merge ---
def test_select_sort_concat_drop_and_merges():
    F = _family((25, 30), 5)
    d = _dense_of(F)
    a = R.area(F, family="each")
    S_ = R.select_shape(F, "area", 3, 10)
    keep = np.flatnonzero((a >= 3) & (a <= 10))
    assert np.array_equal(_dense_of(S_), d[keep])
    o = R.sort_by(F, "area", reverse=True)
    exp = np.argsort(-a, kind="stable")
    assert np.array_equal(R.area(o, family="each"), a[exp])
    assert R.count(R.drop_empty(F)) == int((a > 0).sum())
    assert np.array_equal(_dense_of(R.select(F, [-1, 0])), d[[-1, 0]])
    assert np.array_equal(_dense_of(R.select(F, a > 4)), d[a > 4])
    assert np.array_equal(R.union_all(F).to_dense(), d.any(0))
    assert np.array_equal(R.intersection_all(F).to_dense(), d.all(0))
    sub = R.select(F, [0, F.count() // 2 + 1])
    assert np.array_equal(R.intersection_all(sub).to_dense(), _dense_of(sub).all(0))
    with pytest.raises(ValueError):
        R.select_shape(F, "area", 5, 1)
    with pytest.raises(ValueError):
        R.sort_by(F, "nope")
    E = R.RunFamily.empty(0, 2, extent=((0, 3), (0, 4)))
    assert R.union_all(E).equals(RunSet.from_dense(np.zeros((3, 4), bool)))
    assert R.intersection_all(E).equals(RunSet.from_dense(np.ones((3, 4), bool)))
    with pytest.raises(ValueError):
        R.intersection_all(R.RunFamily.empty(0, 2))


@pytest.mark.skipif(not NATIVE, reason="native layer not built")
def test_union_all_native_matches_numpy():
    for seed in SEEDS:
        F = _family((31, 29), seed)
        assert R.union_all(F, native="on").equals(R.union_all(F, native="off"))


# ---------------------------------------------------------------- label images ---
@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("native", ["auto", "off"])
def test_label_image_round_trip_and_overlap_rules(shape, seed, native):
    F = _family(shape, seed, overlap=False)
    L = R.to_labels(F, native=native)
    assert np.array_equal(L, _ref_labels(_blobs(shape, max(3, int(np.prod(shape)) // 40),
                                                 seed), 8 if len(shape) == 2 else 26))
    B = R.from_labels(L, count=F.count() + 2, native=native)
    assert R.count(B) == F.count() + 2 and R.is_empty(B, family="each")[-2:].all()
    assert np.array_equal(R.to_labels(B, native=native), L)
    for dt in (np.int64, np.uint16, np.uint8):
        if L.max(initial=0) < np.iinfo(dt).max:
            assert _same_store(R.from_labels(L.astype(dt), native=native), R.from_labels(L))
    O = _family(shape, seed)
    d = _dense_of(O)
    if not R.is_disjoint(O):
        with pytest.raises(ValueError):
            R.to_labels(O, native=native)
    first = np.zeros(shape, np.int64)
    last = np.zeros(shape, np.int64)
    for i in range(O.count()):
        first[(first == 0) & d[i]] = i + 1
        last[d[i]] = i + 1
    assert np.array_equal(R.to_labels(O, overlap="first", native=native), first)
    assert np.array_equal(R.to_labels(O, overlap="last", native=native), last)


@pytest.mark.skipif(not NATIVE, reason="native layer not built")
def test_label_native_matches_numpy():
    for shape in ((23, 31), (5, 8, 13)):
        L = R.to_labels(_family(shape, 1, overlap=False))
        assert _same_store(R.from_labels(L, native="on"), R.from_labels(L, native="off"))
        O = _family(shape, 1)
        for ov in ("first", "last"):
            assert np.array_equal(R.to_labels(O, overlap=ov, native="on"),
                                  R.to_labels(O, overlap=ov, native="off"))


def test_label_errors():
    with pytest.raises(ValueError):
        R.from_labels(np.array([[0, -1]]))
    with pytest.raises(TypeError):
        R.from_labels(np.zeros((2, 2)))
    with pytest.raises(ValueError):
        R.from_labels(np.array([[0, 3]]), count=2)
    F = R.family_of(RunSet.from_rows([0], [0.5], [1.0], extent=((0, 1), (0, 2))))
    with pytest.raises(ValueError):
        R.to_labels(F)                      # not on pixel boundaries


# ------------------------------------------------------------------- type rules ---
def test_type_rules():
    F = _family((12, 15), 2)
    X = RunSet.from_dense(_blobs((12, 15), 3, 9))
    el = S.box((1, 1))
    for fn in (R.dilate, R.erode, R.opening, R.closing):
        with pytest.raises(TypeError):
            fn(F, el)
        assert fn(X, el, family="each").equals(fn(X, el))     # rule 2
    for fn in (R.union, R.intersection, R.difference, R.symmetric_difference):
        with pytest.raises(TypeError):
            fn(F, X)
        with pytest.raises(TypeError):
            fn(X, F)
        with pytest.raises(ValueError):                       # count mismatch
            fn(F, R.select(F, [0]), family="each")
        with pytest.raises(ValueError):
            fn(F, F, family="sometimes")
    for fn in (R.area, R.centroid, R.bbox, R.is_empty):
        with pytest.raises(TypeError):
            fn(F)
    for op in ("__or__", "__and__", "__sub__", "__xor__"):
        with pytest.raises(TypeError):
            getattr(F, op)(F)
    with pytest.raises(TypeError):
        _ = ~F
    with pytest.raises(TypeError):
        bool(F)
    with pytest.raises(TypeError):
        R.count(X)
    with pytest.raises(ValueError):
        R.connection(F, family="each")
    assert R.connection(F, family="union").count() >= 1
    assert R.is_family(F) and not R.is_family(X)
    assert len(F) == R.count(F)
    with pytest.raises(TypeError):
        R.union_all(X)
    with pytest.raises(ValueError):
        R.only(F)
    assert R.only(R.family_of(X)).equals(X)
    # mixed extents are refused like for single regions
    with pytest.raises(ValueError):
        R.union(F, X.with_extent(None), family="each")


def test_predicates():
    m = np.zeros((6, 8), bool)
    m[1, 1:3] = m[4, 5:7] = True
    X = RunSet.from_dense(m)
    F = R.connection(X)
    assert not R.is_connected(X) and R.is_connected(F, family="each").all()
    assert not R.is_connected(F, family="union")
    assert R.is_disjoint(F)
    assert not R.is_disjoint(R.concat(F, F))
    assert not R.is_connected(RunSet.from_dense(np.zeros((2, 2), bool)))
    assert list(R.is_empty(R.concat(F, R.RunFamily.empty(1, 2, extent=F.extent)),
                           family="each")) == [False, False, True]
    assert R.is_empty(RunSet.from_dense(np.zeros((2, 2), bool)))


# ------------------------------------------------------------ element adjacency ---
def _brute_adjacency(lab, conn):
    """Pairs of labels with pixels adjacent by ``conn``; contact counts face neighbours."""
    nd = lab.ndim
    P = np.pad(lab, 1)
    out = {}
    for d in _neigh(nd, conn):
        if [v for v in d if v][0] < 0:
            continue
        A = P[tuple(slice(1, -1) for _ in range(nd))]
        B = P[tuple(slice(1 + o, P.shape[i] - 1 + o) for i, o in enumerate(d))]
        msk = (A > 0) & (B > 0) & (A != B)
        face = sum(map(abs, d)) == 1
        for x, y in zip(A[msk].tolist(), B[msk].tolist()):
            p = (min(x, y) - 1, max(x, y) - 1)
            out[p] = out.get(p, 0.0) + (1.0 if face else 0.0)
    return out


@pytest.mark.parametrize("seed", range(12))
def test_element_adjacency_against_label_image(seed):
    rng = np.random.default_rng(seed)
    for nd, conns in ((2, (4, 8)), (3, (6, 18, 26))):
        shp = (12, 14) if nd == 2 else (6, 7, 8)
        n = int(rng.integers(2, 7))
        lab = rng.integers(0, n + 1, shp) * (rng.random(shp) < 0.6)
        F = FM.from_labels(lab, count=n)
        for conn in conns:
            got = FM.element_adjacency(F, conn)
            want = _brute_adjacency(lab, conn)
            pairs = [tuple(p) for p in got["pairs"].tolist()]
            assert pairs == sorted(want)
            assert np.array_equal(got["contact"], [want[p] for p in pairs])
            assert not got["overlap"].any()


def _row(row, s, e):
    return RunSet.from_rows([row], [s], [e], ndim=2)


def test_element_adjacency_real_endpoints_and_overlap():
    A = _row(0, 0.0, 2.5)
    touch = FM.element_adjacency(FM.family_of(A, _row(0, 2.5, 4.0)))
    assert touch["pairs"].tolist() == [[0, 1]] and touch["contact"].tolist() == [1.0]
    gap = FM.element_adjacency(FM.family_of(A, _row(0, 2.75, 4.0)))
    assert len(gap["pairs"]) == 0
    over = FM.element_adjacency(FM.family_of(A, _row(0, 2.0, 4.0)))
    assert over["overlap"].tolist() == [0.5] and over["contact"].tolist() == [0.0]
    below = FM.element_adjacency(FM.family_of(A, _row(1, 1.25, 4.0)))
    assert below["contact"].tolist() == [1.25]
    corner = FM.family_of(A, _row(1, 2.5, 4.0))
    assert FM.element_adjacency(corner, 8)["contact"].tolist() == [0.0]
    assert len(FM.element_adjacency(corner, 4)["pairs"]) == 0
    three = FM.element_adjacency(FM.family_of(A, _row(5, 0, 1), _row(1, 0, 1)), 4)
    assert three["pairs"].tolist() == [[0, 2]]


def test_element_adjacency_small_and_refusals():
    A = _row(0, 0.0, 2.5)
    for F in (FM.family_of(A), FM.family_of(A, RunSet.from_rows([], [], [], ndim=2))):
        r = FM.element_adjacency(F)
        assert r["pairs"].shape == (0, 2) and len(r["contact"]) == len(r["overlap"]) == 0
    with pytest.raises(TypeError):
        FM.element_adjacency(A)
    with pytest.raises(ValueError):
        FM.element_adjacency(FM.family_of(A, A), 6)
