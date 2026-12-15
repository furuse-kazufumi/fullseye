# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Randomised law tests for real-endpoint regions, binary morphology, grey morphology in
a Domain, and region families.

Each law has an id (S = sets, B = binary morphology, G = grey, F = families) and one of
three kinds:

* exact -- holds for every input the API accepts (law premises aside);
* conditional -- holds under the stated condition (tested there), and a fixed
  counter-example shows that it can fail outside it;
* by design -- the plain form does not hold; a fixed counter-example shows the failure and
  the replacement form that does hold is tested on random inputs.

Inputs are random but seeded; a failure message names the seed and the case so it can be
rebuilt.  Every test runs with the native layer when it is built and without it
(``REALRUN_NATIVE_LIB`` pointing nowhere); a few compare the two directly.
"""
import numpy as np
import pytest

import realrun as R
from realrun import _dense, _native, se as S
from realrun.grey import DomainImage, grey_closing, grey_dilate, grey_erode, grey_opening
from realrun.runset import RunSet
from realrun.se import _minkowski

NATIVE = _native.available()
SEEDS = list(range(6))
Q = 2.0 ** -8                       # default quantum
EXT2 = ((0, 9), (0, 14))
EXT3 = ((0, 4), (0, 5), (0, 9))


# --------------------------------------------------------------------- helpers ---
def pix(shape, p, rng):
    return RunSet.from_dense(rng.random(shape) < p)


def real(rng, ext, n=None, maxlen=24):
    """Random set with lattice endpoints (no rounding at entry) inside ``ext``."""
    lead = [hi - lo for lo, hi in ext[:-1]]
    x0, x1 = ext[-1]
    n = n or int(rng.integers(1, 3 * int(np.prod(lead)) + 2))
    rows = np.stack([rng.integers(lo, hi, n) for lo, hi in ext[:-1]], axis=1)
    su = rng.integers(int(x0 / Q), int(x1 / Q), n)
    ln = rng.geometric(1.0 / maxlen, n) * int(rng.choice([1, 8, 64]))
    eu = np.minimum(su + ln, int(x1 / Q))
    return RunSet.from_rows(rows if len(ext) > 2 else rows[:, 0], su * Q, eu * Q, extent=ext)


def same(a, b):
    return a.equals(b) and a.extent == b.extent


def subset(a, b):
    return len(R.difference(a, b)) == 0


def units(a):
    return int(np.sum(a.uends - a.ustarts))


def full(ext):
    return RunSet.full(ext)


def inside(a, ext):
    return a.with_extent(ext)


def free(a):
    return a.with_extent(None)


def elems2():
    rng = np.random.default_rng(99)
    fp = rng.random((3, 5)) < 0.5
    fp[1, 2] = True
    return [S.box((1, 1)), S.box((0, 2)), S.cross((1, 1)), S.disc(2), S.disc(2, exact=True),
            S.line((1, 1), 0, 2), S.from_footprint(fp), S.box((1, 1.5)),
            S.from_rows([[0], [1]], [-0.25, 0.0], [0.5, 0.25])]


def elems3():
    return [S.box((1, 1, 1)), S.box((0, 1, 2)), S.sphere(3, 2, exact=False), S.sphere(3, 2, exact=True),
            S.cross((1, 1, 1))]


def off_origin(nd):
    """Elements without the origin (an x shift, a line starting one step out, a row
    offset with a real segment)."""
    lead = [0] * (nd - 1)
    return [S.from_rows([lead], [1.0], [2.0], ndim=nd),
            S.line((1,) * (nd - 1) + (1,), 1, 2),
            S.from_rows([[1] + lead[1:]], [-0.5], [0.25], ndim=nd)]


def outside_of(ext, el):
    """The outside of ``ext`` within the element's reach, as a set without an extent."""
    lead_r, xr = el.reach()
    pad = [int(r) for r in lead_r] + [int(np.ceil(xr)) + 1]
    big = tuple((lo - p, hi + p) for (lo, hi), p in zip(ext, pad))
    return free(R.difference(full(big), inside(full(ext), big)))


def erode_by_definition(X, el):
    """ε_B(X ∪ Eᶜ) ∩ E with the unbounded erosion (no extent involved)."""
    ext = X.extent
    return inside(R.erode(R.union(free(X), outside_of(ext, el)), el), ext)


def has_origin(el):
    o, lo, hi = el.rows()
    z = np.all(o == 0, axis=1)
    return bool(np.any(z & (lo <= 0) & (hi >= 0)))


def mink(a, b):
    """Element ``a ⊕ b`` from the exact row forms."""
    o, lo, hi = _minkowski(*a.rows(), *b.rows())
    return S.from_rows(o, lo, hi, ndim=a.ndim)


def cases(seed, kind="pix"):
    """(set, extent, elements) for 2-D and 3-D, pixel or real endpoints."""
    rng = np.random.default_rng(seed)
    out = []
    for ext, els in ((EXT2, elems2()), (EXT3, elems3())):
        shape = tuple(hi - lo for lo, hi in ext)
        for p in (0.2, 0.6):
            X = pix(shape, p, rng) if kind == "pix" else real(rng, ext)
            out.append((X, ext, els, rng))
    return out


# ============================================================ S: set operations ===
@pytest.mark.parametrize("seed", SEEDS)
def test_S1_lattice_axioms_same_or_no_extent_and_mixed_refused(seed):
    """S1 (exact after the extent fix): lattice axioms; a mixed extent raises."""
    rng = np.random.default_rng(seed)
    for ext in (EXT2, EXT3):
        X, Y, Z = (real(rng, ext) for _ in range(3))
        for A, B, C in ((X, Y, Z), (free(X), free(Y), free(Z))):
            u, n = R.union, R.intersection
            assert same(u(A, B), u(B, A)) and same(n(A, B), n(B, A))
            assert same(u(u(A, B), C), u(A, u(B, C))) and same(n(n(A, B), C), n(A, n(B, C)))
            assert same(n(A, u(A, B)), A) and same(u(A, n(A, B)), A)
            assert same(n(A, u(B, C)), u(n(A, B), n(A, C)))
            assert same(u(A, n(B, C)), n(u(A, B), u(A, C)))
            assert same(u(A, A), A) and same(n(A, A), A)
        for op in (R.union, R.intersection, R.difference, R.symmetric_difference):
            with pytest.raises(ValueError):
                op(free(X), Y)
            with pytest.raises(ValueError):
                op(X, free(Y))


@pytest.mark.parametrize("seed", SEEDS)
def test_S2_complement_de_morgan(seed):
    """S2 (exact): complement, De Morgan, double complement, X - Y = X ∩ Yᶜ."""
    rng = np.random.default_rng(seed)
    for ext in (EXT2, EXT3):
        X, Y = real(rng, ext), real(rng, ext)
        c = R.complement
        assert same(c(c(X)), X)
        assert same(c(R.union(X, Y)), R.intersection(c(X), c(Y)))
        assert same(c(R.intersection(X, Y)), R.union(c(X), c(Y)))
        assert same(R.difference(X, Y), R.intersection(X, c(Y)))
        assert same(R.union(X, c(X)), full(ext)) and len(R.intersection(X, c(X))) == 0
    with pytest.raises(ValueError):
        R.complement(free(X))


@pytest.mark.parametrize("seed", SEEDS)
def test_S3_boolean_ring(seed):
    """S3 (exact): symmetric difference and intersection form a Boolean ring."""
    rng = np.random.default_rng(seed)
    for ext in (EXT2, EXT3):
        X, Y, Z = (real(rng, ext) for _ in range(3))
        x, n = R.symmetric_difference, R.intersection
        assert same(x(x(X, Y), Z), x(X, x(Y, Z))) and same(x(X, Y), x(Y, X))
        assert same(n(X, x(Y, Z)), x(n(X, Y), n(X, Z)))
        assert len(x(X, X)) == 0 and same(x(X, RunSet.empty(X.ndim, extent=ext)), X)
        assert same(x(X, Y), R.union(R.difference(X, Y), R.difference(Y, X)))
        assert same(X ^ Y, x(X, Y))
        assert same(x(X, full(ext)), R.complement(X))
        for nat in ("on", "off") if NATIVE else ("off",):
            assert same(x(X, Y, native=nat), x(X, Y, native="off"))


@pytest.mark.parametrize("seed", SEEDS)
def test_S4_inclusion_exclusion(seed):
    """S4 (exact, lattice units)."""
    rng = np.random.default_rng(seed)
    for ext in (EXT2, EXT3):
        X, Y = real(rng, ext), real(rng, ext)
        assert units(R.union(X, Y)) + units(R.intersection(X, Y)) == units(X) + units(Y)


def _float_union(iv):
    iv = sorted(iv)
    out = []
    for a, b in iv:
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [tuple(v) for v in out]


def _float_inter(xs, ys):
    out = []
    for a, b in xs:
        for c, d in ys:
            lo, hi = max(a, c), min(b, d)
            if hi > lo:
                out.append((lo, hi))
    return _float_union(out)


def _float_compl(xs, x0, x1):
    out, cur = [], x0
    for a, b in _float_union(xs):
        if a > cur:
            out.append((cur, a))
        cur = max(cur, b)
    if cur < x1:
        out.append((cur, x1))
    return out


def _q1(iv, ext):
    if not iv:
        return RunSet.empty(2, extent=ext)
    return RunSet.from_rows([0] * len(iv), [a for a, _ in iv], [b for _, b in iv], extent=ext)


@pytest.mark.parametrize("seed", SEEDS)
def test_S5_quantisation_is_a_boolean_homomorphism(seed):
    """S5 (exact): Q commutes with union, intersection and complement (lattice extent
    ends), ties included."""
    rng = np.random.default_rng(seed)
    ext = ((0, 1), (0, 4))
    for _ in range(40):
        def rnd():
            k = int(rng.integers(1, 5))
            pts = rng.choice(np.arange(0, 4 / Q), 2 * k, replace=False) * Q
            pts += rng.choice([0.0, 0.5 * Q, 0.3 * Q, -0.5 * Q], 2 * k)
            pts = np.clip(np.sort(pts), 0, 4)
            return _float_union([(float(a), float(b)) for a, b in zip(pts[::2], pts[1::2])
                                 if b > a])
        xs, ys = rnd(), rnd()
        QX, QY = _q1(xs, ext), _q1(ys, ext)
        assert same(_q1(_float_union(xs + ys), ext), R.union(QX, QY))
        assert same(_q1(_float_inter(xs, ys), ext), R.intersection(QX, QY))
        assert same(_q1(_float_compl(xs, 0.0, 4.0), ext), R.complement(QX))
    # ties round to even lattice units
    T = RunSet.from_rows([0], [0.5 * Q], [2.5 * Q], extent=ext)
    assert list(T.ustarts) == [0] and list(T.uends) == [2]
    T = RunSet.from_rows([0], [1.5 * Q], [3.5 * Q], extent=ext)
    assert list(T.ustarts) == [2] and list(T.uends) == [4]


def test_S6_rounding_of_real_arguments_by_design():
    """S6 (by design): real arguments are rounded on their own; off by at most one
    quantum per endpoint."""
    ext = ((0, 1), (0, 4))
    X = RunSet.from_rows([0], [1.0], [2.0], extent=ext)
    a = R.translate(R.translate(X, (0, 1.5 * Q)), (0, 1.5 * Q))
    b = R.translate(X, (0, 3 * Q))
    assert not same(a, b)
    assert np.all(np.abs(a.ustarts - b.ustarts) <= 1) and np.all(np.abs(a.uends - b.uends) <= 1)
    el = S.box((0, 1.5 * Q))
    a = R.dilate(R.dilate(X, el), el)
    b = R.dilate(X, S.box((0, 3 * Q)))
    assert not same(a, b)
    assert np.all(np.abs(a.ustarts - b.ustarts) <= 1) and np.all(np.abs(a.uends - b.uends) <= 1)
    # on the lattice the laws hold
    assert same(R.translate(R.translate(X, (0, 2 * Q)), (0, Q)), R.translate(X, (0, 3 * Q)))


@pytest.mark.parametrize("seed", SEEDS)
def test_S7_translation_group_action_conditional(seed):
    """S7 (conditional): a group action without an extent, for lattice shifts."""
    rng = np.random.default_rng(seed)
    for ext in (EXT2, EXT3):
        X = free(real(rng, ext))
        nl = len(ext) - 1
        u = tuple(int(v) for v in rng.integers(-3, 4, nl)) + (int(rng.integers(-50, 50)) * Q,)
        v = tuple(int(v) for v in rng.integers(-3, 4, nl)) + (int(rng.integers(-50, 50)) * Q,)
        uv = tuple(a + b for a, b in zip(u, v))
        assert same(R.translate(R.translate(X, u), v), R.translate(X, uv))
        assert same(R.translate(R.translate(X, v), tuple(-a for a in v)), X)
        assert same(R.translate(X, (0,) * (nl + 1)), X)
    # with an extent the clipping makes it irreversible
    E = ((0, 1), (0, 4))
    X = RunSet.from_rows([0], [0.0], [2.0], extent=E)
    back = R.translate(R.translate(X, (0, 3)), (0, -3))
    assert same(back, RunSet.from_rows([0], [0.0], [1.0], extent=E))


@pytest.mark.parametrize("seed", SEEDS)
def test_S8_S9_translation_preserves_set_ops_and_area_without_clipping(seed):
    """S8 (exact) and S9 (conditional: no clipping)."""
    rng = np.random.default_rng(seed)
    for ext in (EXT2, EXT3):
        X, Y = real(rng, ext), real(rng, ext)
        nl = len(ext) - 1
        v = tuple(int(a) for a in rng.integers(-2, 3, nl)) + (float(rng.integers(-300, 300)) * Q,)
        t = lambda A: R.translate(A, v)
        for op in (R.union, R.intersection, R.difference):
            assert same(t(op(X, Y)), op(t(X), t(Y)))
        # S9: inside a large frame nothing is clipped
        big = tuple((lo - 10, hi + 10) for lo, hi in ext)
        Xb = inside(X, big)
        assert units(R.translate(Xb, v)) == units(Xb)
        assert same(R.translate(R.complement(Xb), v),
                    inside(R.complement(R.translate(free(Xb), v).with_extent(
                        tuple((lo + d, hi + d) for (lo, hi), d in zip(big, v)))), big))
    E = ((0, 1), (0, 4))
    X = RunSet.from_rows([0], [1.0], [3.0], extent=E)
    assert units(R.translate(X, (0, 2))) < units(X)


@pytest.mark.parametrize("seed", SEEDS)
def test_S10_dense_rules_and_set_ops_conditional(seed):
    """S10 (conditional): 'center' commutes with union, intersection, complement; 'any'
    with union only; 'all' with intersection only."""
    rng = np.random.default_rng(seed)
    for ext in (EXT2, EXT3):
        X, Y = real(rng, ext, maxlen=200), real(rng, ext, maxlen=200)
        d = lambda A, r: A.to_dense(rule=r)
        assert np.array_equal(d(R.union(X, Y), "center"), d(X, "center") | d(Y, "center"))
        assert np.array_equal(d(R.intersection(X, Y), "center"),
                              d(X, "center") & d(Y, "center"))
        assert np.array_equal(d(R.complement(X), "center"), ~d(X, "center"))
        assert np.array_equal(d(R.union(X, Y), "any"), d(X, "any") | d(Y, "any"))
        assert np.array_equal(d(R.intersection(X, Y), "all"), d(X, "all") & d(Y, "all"))
    E = ((0, 1), (0, 2))
    A = RunSet.from_rows([0], [0.125], [0.375], extent=E)
    B = RunSet.from_rows([0], [0.5], [0.75], extent=E)
    assert not np.array_equal(R.intersection(A, B).to_dense(rule="any"),
                              A.to_dense(rule="any") & B.to_dense(rule="any"))
    C = RunSet.from_rows([0], [0.0], [0.5], extent=E)
    D = RunSet.from_rows([0], [0.5], [1.0], extent=E)
    assert not np.array_equal(R.union(C, D).to_dense(rule="all"),
                              C.to_dense(rule="all") | D.to_dense(rule="all"))


def test_S11_snapping_and_morphology_by_design():
    """S11 (by design): rounding to pixels does not commute with morphology."""
    E = ((0, 1), (0, 4))
    X = RunSet.from_rows([0], [0.6], [0.9], extent=E)
    el = S.from_rows([[0]], [0.0], [1.0])
    a = R.dilate(X, el).snap("center")
    b = R.dilate(X.snap("center"), el)
    assert len(a) and not len(b)


# ========================================================= B: binary morphology ===
@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("kind", ["pix", "real"])
def test_B1_B2_B4_B11_exact(seed, kind):
    """B1, B2 (distributivity), B4 (monotonicity), B11 (union of elements)."""
    for X, ext, els, rng in cases(seed, kind):
        Y = real(rng, ext) if kind == "real" else RunSet.from_dense(
            rng.random(tuple(h - l for l, h in ext)) < 0.4)
        Z = R.union(X, Y)
        empty = RunSet.empty(X.ndim, extent=ext)
        for el in els:
            d = lambda A, e=el: R.dilate(A, e)
            er = lambda A, e=el: R.erode(A, e)
            assert same(d(Z), R.union(d(X), d(Y))) and same(d(empty), empty)
            assert same(er(R.intersection(X, Y)), R.intersection(er(X), er(Y)))
            assert subset(d(X), d(Z)) and subset(er(X), er(Z))
        for a, b in zip(els, els[1:]):
            ab = S.StructElem(a.ndim, a.terms + b.terms, "union")
            big = S.StructElem(a.ndim, a.terms + b.terms, "union")
            assert same(R.dilate(X, ab), R.union(R.dilate(X, a), R.dilate(X, b)))
            assert same(R.erode(X, ab), R.intersection(R.erode(X, a), R.erode(X, b)))
            # element monotonicity: a ⊆ a ∪ b
            assert subset(R.dilate(X, a), R.dilate(X, big))
            assert subset(R.erode(X, big), R.erode(X, a))


def test_B3_whole_extent_kept():
    """B3 (exact): ε(E) = E for every element (outside the extent is ignored), γ(E) = E and
    φ(E) = E for elements containing the origin.  With ``border="background"`` (the
    earlier rule) ε(E) is E shrunk by the reach."""
    for E, els in ((EXT2, elems2() + off_origin(2)), (EXT3, elems3() + off_origin(3)),
                   (((0, 3), (0.25, 7.5)), elems2())):
        F = full(E)
        for el in els:
            assert same(R.erode(F, el), F)
            assert same(R.erode(F, el, path="runs", native="off"), F)
            if has_origin(el):
                assert same(R.opening(F, el), F) and same(R.closing(F, el), F)
    F = full(EXT2)
    shape = tuple(h - l for l, h in EXT2)
    for el in elems2():
        if el.is_integer():
            e = R.erode(F, el, border="background")
            assert same(e, RunSet.from_dense(_dense.morph(np.ones(shape, bool), el, True)))
    assert not same(R.opening(F, S.disc(3), border="background"), F)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("kind", ["pix", "real"])
def test_B5_extensivity_with_origin(seed, kind):
    """B5 (exact for elements containing the origin)."""
    for X, ext, els, rng in cases(seed, kind):
        for el in els:
            if not has_origin(el):
                continue
            assert subset(R.erode(X, el), X) and subset(X, R.dilate(X, el))


@pytest.mark.parametrize("seed", SEEDS)
def test_B6_adjunction(seed):
    """B6 (exact): δX ⊆ Y ⇔ X ⊆ εY, without an extent and inside one (the erosion that
    ignores the outside is the upper adjoint of the clipped dilation), for every element.
    With ``border="background"`` ⇒ can fail at the edge."""
    for X, ext, els, rng in cases(seed, "real"):
        Xf = free(X)
        for el in els + off_origin(len(ext)):
            Y = R.union(R.dilate(Xf, el), free(real(rng, ext, n=3)))
            for A in (Xf, R.union(Xf, free(real(rng, ext, n=2)))):
                assert subset(R.dilate(A, el), Y) == subset(A, R.erode(Y, el))
            # with an extent, both ways
            Ye = inside(Y, ext)
            for A in (X, R.intersection(R.erode(Ye, el), X), real(rng, ext, n=2)):
                assert subset(R.dilate(A, el), Ye) == subset(A, R.erode(Ye, el))
            # δεY ⊆ Y and X ⊆ εδX
            assert subset(R.dilate(R.erode(Ye, el), el), Ye)
            assert subset(X, R.erode(R.dilate(X, el), el))
    E = ((0, 1), (0, 10))
    X = RunSet.from_rows([0], [0.0], [1.0], extent=E)
    b = S.box((0, 1))
    Y = R.dilate(X, b)
    assert subset(R.dilate(X, b), Y) and subset(X, R.erode(Y, b))
    assert not subset(X, R.erode(Y, b, border="background"))


@pytest.mark.parametrize("seed", SEEDS)
def test_B7_B16_duality(seed):
    """B7, B16 (exact): ε_B X = ∁δ_{B̌}∁X and X•B = ∁(∁X∘B̌) with the complement inside the
    extent, for every element.  With ``border="background"`` they hold only on ε_B(E)
    (resp. ε_{B⊕B̌}(E)) of that rule."""
    c = R.complement
    for X, ext, els, rng in cases(seed, "real"):
        for el in els + off_origin(len(ext)):
            rf = el.reflected()
            assert same(R.erode(X, el), c(R.dilate(c(X), rf)))
            assert same(R.closing(X, el), c(R.opening(c(X), rf)))
            assert same(R.opening(X, el), c(R.closing(c(X), rf)))
        bg = dict(border="background")
        for el in els:
            rf = el.reflected()
            I = R.erode(full(ext), el, **bg)
            lhs = R.intersection(R.erode(X, el, **bg), I)
            rhs = R.intersection(c(R.dilate(c(X), rf)), I)
            assert same(lhs, rhs)
            I2 = R.erode(full(ext), mink(el, rf), **bg)
            assert same(R.intersection(R.closing(X, el, **bg), I2),
                        R.intersection(c(R.opening(c(X), rf, **bg)), I2))
    F = full(EXT2)
    el = S.box((1, 1))
    assert same(R.erode(F, el), c(R.dilate(c(F), el.reflected())))
    assert not same(R.erode(F, el, border="background"), c(R.dilate(c(F), el.reflected())))


@pytest.mark.parametrize("seed", SEEDS)
def test_B8_B10_composition_conditional(seed):
    """B8, B10 (conditional): δ_A δ_B = δ_{A⊕B} and ε_A ε_B = ε_{A⊕B} without an extent;
    with one, δ_A δ_B ⊆ δ_{A⊕B} and ε_{A⊕B} ⊆ ε_A ε_B (the adjoint inclusion), equal for
    boxes in a box."""
    for X, ext, els, rng in cases(seed, "real"):
        Xf = free(X)
        for a, b in zip(els, els[1:] + els[:1]):
            ab = mink(a, b)
            assert same(R.dilate(R.dilate(Xf, b), a), R.dilate(Xf, ab))
            assert same(R.erode(R.erode(Xf, b), a), R.erode(Xf, ab))
            assert subset(R.dilate(R.dilate(X, b), a), R.dilate(X, ab))
            assert subset(R.erode(X, ab), R.erode(R.erode(X, b), a))
        nl = len(ext) - 1
        b1, b2 = S.box((1,) * nl + (2,)), S.box((0,) * nl + (1,))
        assert same(R.dilate(R.dilate(X, b1), b2), R.dilate(X, mink(b1, b2)))
        assert same(R.erode(R.erode(X, b1), b2), R.erode(X, mink(b1, b2)))
        assert same(R.erode(R.erode(X, b2), b1), R.erode(X, mink(b1, b2)))
    # through the outside of the extent: the two-step dilation loses the detour
    E = ((0, 1), (0, 6))
    X = RunSet.from_rows([0], [0.0], [1.0], extent=E)
    a, b = S.from_rows([[0]], [-5.0], [-5.0]), S.from_rows([[0]], [7.0], [7.0])
    assert not same(R.dilate(R.dilate(X, b), a), R.dilate(X, mink(a, b)))
    # two diagonal segments (both with the origin) in a corner: from (0, 2) the two-step
    # erosion steps out of the extent first and never reads (2, 2), which the one-step
    # erosion reads inside the extent
    m = np.ones((3, 3), bool)
    m[2, 2] = False
    X = RunSet.from_dense(m)
    a, b = S.line((1, 1), 0, 1), S.line((1, -1), 0, 1)
    assert not same(R.erode(R.erode(X, b), a), R.erode(X, mink(a, b)))
    assert subset(R.erode(X, mink(a, b)), R.erode(R.erode(X, b), a))


def test_B9_disc_radii_do_not_add_by_design():
    """B9 (by design): discs (polygonal or exact) are not closed under Minkowski sums;
    boxes are."""
    E = ((0, 21), (0, 21))
    m = np.zeros((21, 21), bool)
    m[10, 10] = True
    P = RunSet.from_dense(m)
    for exact in (False, True):
        two = R.dilate(R.dilate(P, S.disc(2, exact=exact)), S.disc(2, exact=exact))
        assert not same(two, R.dilate(P, S.disc(4, exact=exact)))
    assert same(R.dilate(R.dilate(P, S.box((2, 2))), S.box((2, 2))), R.dilate(P, S.box((4, 4))))
    assert E


@pytest.mark.parametrize("seed", SEEDS)
def test_B12_translation_invariance_conditional(seed):
    """B12 (conditional): without an extent, or away from the border."""
    for X, ext, els, rng in cases(seed, "real"):
        nl = len(ext) - 1
        v = tuple(int(a) for a in rng.integers(-2, 3, nl)) + (float(rng.integers(-99, 99)) * Q,)
        Xf = free(X)
        for el in els:
            for fn in (R.dilate, R.erode):
                assert same(fn(R.translate(Xf, v), el), R.translate(fn(Xf, el), v))
    E = ((0, 1), (0, 4))
    X = RunSet.from_rows([0], [3.0], [4.0], extent=E)
    el = S.box((0, 1))
    assert not same(R.dilate(R.translate(X, (0, -1)), el), R.translate(R.dilate(X, el), (0, -1)))


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("kind", ["pix", "real"])
def test_B13_B14_opening_closing(seed, kind):
    """B13 (exact): opening idempotent, anti-extensive, increasing.  B14 (exact): closing
    idempotent, extensive, increasing; φ^E(X) = ε_B(δ_B X ∪ Eᶜ) ∩ E ⊇ φ_∞(X) ∩ E."""
    for X, ext, els, rng in cases(seed, kind):
        Y = R.union(X, real(rng, ext, n=4))
        for el in els + off_origin(len(ext)):
            o, c = R.opening(X, el), R.closing(X, el)
            assert same(R.opening(o, el), o) and subset(o, X)
            assert subset(o, R.opening(Y, el))
            assert same(R.closing(c, el), c) and subset(c, R.closing(Y, el))
            assert subset(X, c)
            assert same(c, erode_by_definition(R.dilate(X, el), el))
            assert subset(inside(R.closing(free(X), el), ext), c)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("kind", ["pix", "real"])
def test_B15_opening_in_input_in_closing(seed, kind):
    """B15 (exact): X∘B ⊆ X ⊆ X•B, also at the extent's edge.  With ``border="background"``
    the right inclusion holds only on ε_B(E) of that rule (the earlier behaviour)."""
    bg = dict(border="background")
    for X, ext, els, rng in cases(seed, kind):
        for el in els:
            assert subset(R.opening(X, el), X) and subset(X, R.closing(X, el))
            assert subset(R.intersection(X, R.erode(full(ext), el, **bg)),
                          R.closing(X, el, **bg))
    E = ((0, 5), (0, 5))
    F = full(E)
    assert same(R.closing(F, S.box((1, 1))), F)
    c = R.closing(F, S.box((1, 1)), **bg)
    assert not subset(F, c) and units(c) == 9 * 256


@pytest.mark.parametrize("seed", SEEDS)
def test_B_edge_erosion_is_the_definition(seed):
    """The rule itself: ε(X) = ε_B(X ∪ Eᶜ) ∩ E (the unbounded erosion of the set with the
    outside added), on every path, for 2-D and 3-D, pixel and real endpoints, boxes,
    polygonal and exact discs and balls, general and off-origin elements, and sets that
    touch the edge; the closing contains its input there."""
    for kind in ("pix", "real"):
        for X, ext, els, rng in cases(seed, kind):
            nd = len(ext)
            rim = R.difference(full(ext), R.erode(full(ext), S.box((1,) * nd),
                                                  border="background"))
            for A in (X, R.union(X, rim)):
                for el in els + off_origin(nd):
                    ref = erode_by_definition(A, el)
                    assert same(R.erode(A, el), ref)
                    assert same(R.erode(A, el, path="runs", native="off"), ref)
                    if el.is_integer() and A.on_pixel_boundaries():
                        assert same(R.erode(A, el, path="dense"), ref)
                        assert same(R.erode(A, el, path="dense", native="off"), ref)
                    assert subset(A, R.closing(A, el))


def test_B17_sieve_for_boxes():
    """B17 (conditional): γ_{rB} γ_{sB} = γ_{max(r,s)B} for boxes; not for discs."""
    for seed in SEEDS:
        for X, ext, els, rng in cases(seed, "pix"):
            nl = len(ext) - 1
            for r, s in ((1, 2), (2, 1), (1, 1), (3, 1)):
                a, b = S.box((r,) * (nl + 1)), S.box((s,) * (nl + 1))
                m = S.box((max(r, s),) * (nl + 1))
                assert same(R.opening(R.opening(X, b), a), R.opening(X, m))
    # discs (polygonal and exact): disc(3) is not open by disc(1) (its axis tips are one
    # pixel wide), so the sieve law fails on the disc itself
    for exact in (False, True):
        fp, _ = S.disc(3, exact=exact).footprint()
        D = RunSet.from_dense(np.pad(fp, 4))
        big, small = S.disc(3, exact=exact), S.disc(1, exact=exact)
        assert not same(R.opening(R.opening(D, small), big), R.opening(D, big))


@pytest.mark.parametrize("seed", SEEDS)
def test_B18_path_and_implementation_independence(seed):
    """B18 (exact): engines, paths, native / numpy and thread counts agree."""
    for X, ext, els, rng in cases(seed, "pix"):
        for el in els:
            for fn in (R.dilate, R.erode, R.opening, R.closing):
                ref = fn(X, el, path="runs", native="off")
                assert same(fn(X, el, path="auto"), ref)
                if el.is_integer():
                    assert same(fn(X, el, path="dense"), ref)
                if NATIVE:
                    for th in (1, 4):
                        _native.set_threads(th)
                        try:
                            assert same(fn(X, el, native="on"), ref)
                        finally:
                            _native.set_threads(0)
    for X, ext, els, rng in cases(seed, "real"):
        for el in els:
            ref = R.dilate(X, el, native="off")
            assert same(R.dilate(X, el), ref)


@pytest.mark.parametrize("seed", SEEDS)
def test_B19_pixel_sets_equal_discrete_morphology(seed):
    """B19 (exact): pixel inputs and integer elements give the discrete result (the
    erosion of the array padded with foreground, cut back; the dilation of the array)."""
    for X, ext, els, rng in cases(seed, "pix"):
        m = X.to_dense()
        for el in els + off_origin(len(ext))[:2]:
            if not el.is_integer():
                continue
            fp, c = el.footprint()
            pad = [(int(v), int(v)) for v in c]
            big = np.pad(m, pad, constant_values=True)
            ref = _dense.morph(big, el, True)[tuple(slice(p, p + n) for (p, _), n
                                                    in zip(pad, m.shape))]
            assert np.array_equal(R.erode(X, el).to_dense(), ref)
            assert np.array_equal(R.dilate(X, el).to_dense(), _dense.morph(m, el, False))
            assert np.array_equal(R.erode(X, el, border="background").to_dense(),
                                  _dense.morph(m, el, True))


@pytest.mark.parametrize("seed", SEEDS)
def test_B20_row_form_is_the_applied_set(seed):
    """B20 (exact after the fix): an element rebuilt from ``rows()`` acts like the element
    on real-endpoint inputs; lattice-adjacent pieces stay apart."""
    rng = np.random.default_rng(seed)
    els = elems2() + [S.from_rows([[0], [0]], [0.0, 1.0], [0.0, 1.0]),
                      S.from_rows([[0], [0], [1]], [-1.0, 0.0, 0.0], [-1.0, 0.0, 1.0])]
    for _ in range(3):
        X = real(rng, EXT2)
        for el in els:
            rb = S.from_rows(*el.rows(), ndim=2)
            for fn in (R.dilate, R.erode):
                assert same(fn(X, el), fn(X, rb))
    X = RunSet.from_rows([0], [0.0], [0.5], extent=((0, 1), (0, 4)))
    got = R.dilate(X, S.from_rows([[0], [0]], [0.0, 1.0], [0.0, 1.0]))
    assert same(got, RunSet.from_rows([0, 0], [0.0, 1.0], [0.5, 1.5], extent=((0, 1), (0, 4))))


@pytest.mark.parametrize("seed", SEEDS)
def test_B21_hit_or_miss_and_the_extent_conditional(seed):
    """B21 (conditional): hit-or-miss in E equals the one in a larger E2 cut to E where the
    foreground element fits in E, and contains it everywhere (the background part ignores
    the outside of E, and E2 adds only background there)."""
    rng = np.random.default_rng(seed)
    E, E2 = EXT2, ((-3, 12), (-3, 17))
    miss = S.from_rows([[-1], [1], [0], [0]], [0.0, 0.0, -1.0, 1.0], [0.0, 0.0, -1.0, 1.0])
    for hit in (S.box((0, 0)), S.box((0, 1)), S.box((1, 0))):
        I = R.erode(full(E), hit, border="background")
        for _ in range(3):
            X = RunSet.from_dense(rng.random((9, 14)) < 0.5)
            a = R.hit_or_miss(X, hit, miss)
            b = inside(R.hit_or_miss(inside(X, E2), hit, miss), E)
            assert subset(b, a)
            assert same(R.intersection(a, I), R.intersection(b, I))
    m = np.zeros((9, 14), bool)
    m[0, 0] = True                                   # isolated pixel in the corner
    X = RunSet.from_dense(m)
    assert same(R.hit_or_miss(X, S.box((0, 0)), miss), X)
    m[4, 12:] = True                                 # a segment ending at the right edge
    X = RunSet.from_dense(m)
    vert = S.from_rows([[-1], [1]], [0.0, 0.0], [0.0, 0.0])
    a = R.hit_or_miss(X, S.box((0, 1)), vert)
    b = inside(R.hit_or_miss(inside(X, E2), S.box((0, 1)), vert), E)
    assert not same(a, b) and subset(b, a)


# ============================================================== G: grey, Domain ===
def grey_cases(seed):
    rng = np.random.default_rng(seed)
    for shape in ((11, 13), (4, 6, 9)):
        for p in (0.3, 0.7, 1.0):
            D = RunSet.from_dense(rng.random(shape) < p)
            f = rng.integers(-20, 20, shape).astype(np.float64)
            g = rng.random(shape) * 40 - 20
            yield DomainImage(f, D), DomainImage(g, D), rng


def on_d(img):
    return img.values[img.domain.to_dense()]


def le(a, b):
    return bool(np.all(on_d(a) <= on_d(b)))


def eq(a, b):
    return np.array_equal(on_d(a), on_d(b))


def radii_for(img):
    return [(1,) * img.values.ndim, (0,) * (img.values.ndim - 1) + (2,),
            (2,) + (1,) * (img.values.ndim - 1)]


@pytest.mark.parametrize("seed", SEEDS[:3])
def test_G1_G2_lattice_and_max_plus_linearity(seed):
    """G1 (exact): max / min lattice.  G2 (exact): δ distributes over max, ε over min,
    both commute with adding a constant."""
    for F, G_, rng in grey_cases(seed):
        f, g = F.values, G_.values
        assert np.array_equal(np.maximum(f, np.minimum(f, g)), f)
        assert np.array_equal(np.minimum(f, np.maximum(f, g)), f)
        D = F.domain
        for r in radii_for(F):
            mx = DomainImage(np.maximum(f, g), D)
            mn = DomainImage(np.minimum(f, g), D)
            assert eq(grey_dilate(mx, r), DomainImage(np.maximum(grey_dilate(F, r).values,
                                                                 grey_dilate(G_, r).values), D))
            assert eq(grey_erode(mn, r), DomainImage(np.minimum(grey_erode(F, r).values,
                                                                grey_erode(G_, r).values), D))
            c = 0.1
            assert eq(grey_dilate(DomainImage(g + c, D), r),
                      DomainImage(grey_dilate(G_, r).values + c, D))
            assert eq(grey_erode(DomainImage(g + c, D), r),
                      DomainImage(grey_erode(G_, r).values + c, D))


@pytest.mark.parametrize("seed", SEEDS[:3])
def test_G3_G4_G5_adjunction_duality_filters(seed):
    """G3, G4, G5 (exact, output Domain = input Domain)."""
    for F, G_, rng in grey_cases(seed):
        D = F.domain
        for r in radii_for(F):
            d, e = grey_dilate(F, r), grey_erode(G_, r)
            assert le(F, grey_erode(d, r)) and le(grey_dilate(e, r), G_)
            assert le(d, G_) == le(F, e)
            assert eq(grey_erode(F, r), DomainImage(-grey_dilate(DomainImage(-F.values, D),
                                                                 r).values, D))
            o, c = grey_opening(F, r), grey_closing(F, r)
            assert eq(grey_opening(o, r), o) and le(o, F)
            assert eq(grey_closing(c, r), c) and le(F, c)
            H = DomainImage(np.maximum(F.values, G_.values), D)
            assert le(o, grey_opening(H, r)) and le(c, grey_closing(H, r))


@pytest.mark.parametrize("seed", SEEDS[:3])
def test_G6_composition_conditional(seed):
    """G6 (conditional): equal for a box Domain; ≤ in general (with a strict example)."""
    rng = np.random.default_rng(seed)
    f = rng.random((12, 15)) * 10
    box = DomainImage(f)
    a, b = (1, 2), (2, 1)
    ab = (3, 3)
    assert eq(grey_dilate(grey_dilate(box, b), a), grey_dilate(box, ab))
    m = np.ones((12, 15), bool)
    m[3:9, 6] = False
    holed = DomainImage(f, RunSet.from_dense(m))
    assert le(grey_dilate(grey_dilate(holed, b), a), grey_dilate(holed, ab))
    m = np.ones((1, 7), bool)
    m[0, 1:4] = False
    v = np.zeros((1, 7))
    v[0, 0] = 9.0
    h = DomainImage(v, RunSet.from_dense(m))
    two = grey_dilate(grey_dilate(h, (0, 2)), (0, 2))
    one = grey_dilate(h, (0, 4))
    assert le(two, one) and not eq(two, one)


@pytest.mark.parametrize("seed", SEEDS[:3])
def test_G7_threshold_commutes_with_dilation(seed):
    """G7 (exact): {δ_D f ≥ t} = δ({f ≥ t} ∩ D) ∩ D."""
    for F, _, rng in grey_cases(seed):
        Dm = F.domain.to_dense()
        for r in radii_for(F):
            el = S.box(r)
            d = grey_dilate(F, r)
            for t in (-5.0, 0.0, 7.0):
                lhs = (d.values >= t) & Dm
                rhs = _dense.morph((F.values >= t) & Dm, el, False) & Dm
                assert np.array_equal(lhs, rhs)


@pytest.mark.parametrize("seed", SEEDS[:3])
def test_G8_threshold_commutes_with_erosion_conditional(seed):
    """G8 (conditional): binary erosion ignores the outside of its extent and grey erosion
    the outside of its Domain, so {ε_D f ≥ t} = ε({f ≥ t}) when D is the whole extent E;
    for any D, {ε_D f ≥ t} = ε({f ≥ t} ∪ (E ∖ D)) ∩ D."""
    for F, _, rng in grey_cases(seed):
        Dm = F.domain.to_dense()
        D = F.domain
        for r in radii_for(F):
            el = S.box(r)
            e = grey_erode(F, r)
            for t in (-5.0, 0.0, 7.0):
                X = RunSet.from_dense((F.values >= t) & Dm)
                rhs = R.intersection(R.erode(R.union(X, R.complement(D)), el), D)
                assert np.array_equal((e.values >= t) & Dm, rhs.to_dense())
                if Dm.all():
                    assert np.array_equal(e.values >= t, R.erode(X, el).to_dense())
    f = np.full((5, 5), 9.0)
    img = DomainImage(f)
    lhs = grey_erode(img, (1, 1)).values >= 1.0
    X = RunSet.from_dense(f >= 1.0)
    assert np.array_equal(lhs, R.erode(X, S.box((1, 1))).to_dense())
    assert not np.array_equal(lhs, R.erode(X, S.box((1, 1)), border="background").to_dense())
    m = np.ones((5, 5), bool)
    m[2, 0] = False                                  # a Domain smaller than the extent
    D = RunSet.from_dense(m)
    lhs = (grey_erode(DomainImage(f, D), (1, 1)).values >= 1.0) & m
    plain = R.intersection(R.erode(D, S.box((1, 1))), D)
    assert not np.array_equal(lhs, plain.to_dense())


@pytest.mark.parametrize("seed", SEEDS[:3])
def test_G9_monotone_in_the_domain(seed):
    """G9 (exact): D1 ⊆ D2 gives δ_{D1} f ≤ δ_{D2} f and ε_{D1} f ≥ ε_{D2} f on D1."""
    for F, _, rng in grey_cases(seed):
        D2 = F.domain
        D1 = R.intersection(D2, RunSet.from_dense(rng.random(F.values.shape) < 0.6))
        small = DomainImage(F.values, D1)
        radii = radii_for(F)
        assert radii
        for r in radii:
            assert le(grey_dilate(small, r), DomainImage(grey_dilate(F, r).values, D1))
            assert le(DomainImage(grey_erode(F, r).values, D1), grey_erode(small, r))


@pytest.mark.parametrize("seed", SEEDS[:3])
def test_G10_translation_invariance_inside_the_array(seed):
    """G10 (conditional): values and Domain moved together, staying inside the array."""
    rng = np.random.default_rng(seed)
    f = rng.random((20, 24))
    m = np.zeros((20, 24), bool)
    m[4:12, 5:15] = rng.random((8, 10)) < 0.7
    img = DomainImage(f, RunSet.from_dense(m))
    v = (3, 4)
    sh = DomainImage(np.roll(f, v, (0, 1)), RunSet.from_dense(np.roll(m, v, (0, 1))))
    for r in ((1, 1), (2, 3)):
        a = grey_dilate(sh, r)
        b = grey_dilate(img, r)
        assert eq(a, DomainImage(np.roll(b.values, v, (0, 1)), sh.domain))
    # pushed past the array edge the window loses pixels
    m2 = np.zeros((6, 6), bool)
    m2[:, 4:] = True
    v2 = np.arange(36.0).reshape(6, 6)
    near = grey_dilate(DomainImage(v2, RunSet.from_dense(m2)), (0, 2))
    assert near.values[0, 5] == 5.0


def test_G11_output_domain():
    """G11 (conditional): with O ≠ D, points of O with no D pixel in the window get ∓∞ and
    the outside of O keeps the input values."""
    f = np.arange(30.0).reshape(5, 6)
    m = np.zeros((5, 6), bool)
    m[0, :2] = True
    o = np.zeros((5, 6), bool)
    o[0, 0] = o[4, 5] = True
    img = DomainImage(f, RunSet.from_dense(m))
    O = RunSet.from_dense(o)
    d = grey_dilate(img, (1, 1), out_domain=O)
    e = grey_erode(img, (1, 1), out_domain=O)
    assert d.values[0, 0] == 1.0 and d.values[4, 5] == -np.inf and e.values[4, 5] == np.inf
    keep = ~o
    assert np.array_equal(d.values[keep], f[keep]) and np.array_equal(e.values[keep], f[keep])


@pytest.mark.skipif(not NATIVE, reason="native layer not built")
@pytest.mark.parametrize("seed", SEEDS[:3])
def test_G12_implementation_independence(seed):
    """G12 (exact): native / numpy, float32 values, thread counts."""
    for F, _, rng in grey_cases(seed):
        for r in radii_for(F):
            for fn in (grey_dilate, grey_erode):
                ref = fn(F, r, native="off")
                for th in (1, 4):
                    _native.set_threads(th)
                    try:
                        assert eq(fn(F, r, native="on"), ref)
                    finally:
                        _native.set_threads(0)
                f32 = DomainImage(F.values.astype(np.float32), F.domain)
                a = fn(f32, r, native="on").values
                b = fn(f32, r, native="off").values
                assert np.array_equal(a.astype(np.float64)[F.domain.to_dense()],
                                      b.astype(np.float64)[F.domain.to_dense()])


# ================================================================ F: families ===
def fam_cases(seed):
    rng = np.random.default_rng(seed)
    for ext in (EXT2, EXT3):
        X = real(rng, ext)
        F = R.connection(X)
        G = R.translate(F, (1,) * (len(ext) - 1) + (0.5,), family="each")
        yield R.concat(F, G), F, X, ext, (elems2() if len(ext) == 2 else elems3()), rng


@pytest.mark.parametrize("seed", SEEDS)
def test_F1_dilate_each_then_union_is_union_then_dilate(seed):
    """F1 (exact): U(δ each) = δ(U), with an extent too."""
    for F, _, X, ext, els, rng in fam_cases(seed):
        for el in els:
            assert same(R.union_all(R.dilate(F, el, family="each")),
                        R.dilate(R.union_all(F), el))
            assert same(R.dilate(F, el, family="union"), R.dilate(R.union_all(F), el))


@pytest.mark.parametrize("seed", SEEDS)
def test_F2_erode_open_close_each_only_included(seed):
    """F2: U(ψ each) ⊆ ψ(U) for erosion, opening, closing (increasing operators), with
    the counter-examples of strictness."""
    for F, _, X, ext, els, rng in fam_cases(seed):
        U = R.union_all(F)
        for el in els:
            for fn in (R.erode, R.opening, R.closing):
                assert subset(R.union_all(fn(F, el, family="each")), fn(U, el))
    E = ((0, 1), (0, 8))
    b = S.box((0, 1))
    F = R.family_of(RunSet.from_rows([0], [1.0], [3.0], extent=E),
                    RunSet.from_rows([0], [3.0], [5.0], extent=E))
    assert R.is_empty(R.erode(F, b, family="union")) is False
    assert R.is_empty(R.erode(F, b, family="each"), family="union")
    assert R.is_empty(R.opening(F, b, family="each"), family="union")
    assert units(R.opening(F, b, family="union")) == 4 * 256
    G = R.family_of(RunSet.from_rows([0], [0.0], [1.0]), RunSet.from_rows([0], [2.0], [3.0]))
    assert same(R.union_all(R.closing(G, b, family="each")), R.union_all(G))
    assert units(R.closing(G, b, family="union")) == 3 * 256


@pytest.mark.parametrize("seed", SEEDS)
def test_F3_broadcast_and_merge_commute(seed):
    """F3 (exact): U(X_i ∩ R) = U(F) ∩ R, U(X_i − R) = U(F) − R, U(X_i ∪ Y_i) = U F ∪ U G;
    U(R − X_i) = R − I(F)."""
    for F, _, X, ext, els, rng in fam_cases(seed):
        Rg = real(rng, ext)
        U = R.union_all(F)
        assert same(R.union_all(R.intersection(F, Rg, family="each")), R.intersection(U, Rg))
        assert same(R.union_all(R.difference(F, Rg, family="each")), R.difference(U, Rg))
        assert same(R.union_all(R.difference(Rg, F, family="each")),
                    R.difference(Rg, R.intersection_all(F)))
        G = R.translate(F, (0,) * (len(ext) - 1) + (1.25,), family="each")
        assert same(R.union_all(R.union(F, G, family="each")),
                    R.union(U, R.union_all(G)))
        assert subset(R.union_all(R.intersection(F, G, family="each")),
                      R.intersection(U, R.union_all(G)))


@pytest.mark.parametrize("seed", SEEDS)
def test_F4_area_additive_when_disjoint(seed):
    """F4: area(U F) = Σ area when disjoint, ≤ otherwise; centroid of a disjoint family is
    the area-weighted mean."""
    for F, C, X, ext, els, rng in fam_cases(seed):
        a = R.area(C, family="each")
        assert R.is_disjoint(C) and np.isclose(a.sum(), X.area(), rtol=0, atol=1e-9)
        assert R.area(F, family="each").sum() >= R.union_all(F).area()
        c = R.centroid(C, family="each")
        assert np.allclose((c * a[:, None]).sum(0) / a.sum(), R.centroid(X), rtol=0, atol=1e-9)
        lo, hi = R.bbox(C, family="each")
        bb = R.bbox(X)
        assert np.allclose(np.nanmin(lo, 0), [v[0] for v in bb])
        assert np.allclose(np.nanmax(hi, 0), [v[1] for v in bb])


@pytest.mark.parametrize("seed", SEEDS)
def test_F5_connection_properties(seed):
    """F5 (memo 3.4, 1-9): non-empty connected elements, disjoint and non-adjacent,
    union = input, unique / idempotent, order by first run, commutes with translation,
    monotone in connectivity, empty -> empty family."""
    for _, _, X, ext, els, rng in fam_cases(seed):
        nd = X.ndim
        conns = (4, 8) if nd == 2 else (6, 18, 26)
        counts = []
        for c in conns:
            F = R.connection(X, c)
            assert len(F) > 0
            counts.append(F.count())
            assert not R.is_empty(F, family="each").any()
            assert all(R.connection(r, c).count() == 1 for r in F)
            assert R.is_disjoint(F) and same(R.union_all(F), X)
            # non-adjacent: any two elements merged stay two components
            for i in range(min(F.count() - 1, 6)):
                pair = R.union(F[i], F[i + 1])
                assert R.connection(pair, c).count() == 2
            firsts = [(tuple(r.rows()[0]), int(r.ustarts[0])) for r in F]
            assert firsts == sorted(firsts)
            v = (2,) * (nd - 1) + (0.75,)
            T = R.connection(R.translate(free(X), v), c)
            assert R.count(T) == F.count()
            for i in range(F.count()):
                assert same(T[i], R.translate(free(F[i]), v))
        assert counts == sorted(counts, reverse=True)
        fine = R.connection(X, conns[0])
        assert len(fine) > 0
        coarse = R.to_labels(R.connection(X, conns[-1]), overlap="first") \
            if X.on_pixel_boundaries() else None
        if coarse is not None:
            for r in fine:
                assert len(np.unique(coarse[r.to_dense()])) == 1
    assert R.count(R.connection(RunSet.empty(2, extent=EXT2))) == 0


@pytest.mark.parametrize("seed", SEEDS[:3])
def test_F6_lifted_laws_hold_per_element(seed):
    """F6: lifting keeps each law element by element (B13 / B14 / B5 as examples) and keeps
    composition."""
    for F, _, X, ext, els, rng in fam_cases(seed):
        for el in els[:3]:
            o = R.opening(F, el, family="each")
            assert R.opening(o, el, family="each").equals(o)
            c = R.closing(F, el, family="each")
            assert R.closing(c, el, family="each").equals(c)
            de = R.dilate(R.erode(F, el, family="each"), el, family="each")
            assert de.equals(o)
            for i in range(F.count()):
                assert subset(o[i], F[i])
