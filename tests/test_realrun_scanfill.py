# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Scan fill (the core's paint entry, design memo 0007): polygons to runs at row centres.
The C and numpy engines give the same runs; both agree with a direct winding / parity
count on each row's centre line; the roundings nest (inner <= nearest <= outer)."""
import numpy as np
import pytest

import realrun as R
from realrun import _native
from realrun.runset import RunSet

NATIVE = ["off"] + (["on"] if _native.available() else [])


def _crossings(rings, yc):
    """(x, dir) of every edge crossing the line y = yc (half-open rule)."""
    out = []
    for r in rings:
        r = np.asarray(r, float)
        for a, b in zip(r, np.roll(r, -1, axis=0)):
            if a[0] == b[0]:
                continue
            lo, hi, d = (a, b, 1) if a[0] < b[0] else (b, a, -1)
            if lo[0] <= yc < hi[0]:
                out.append((lo[1] + (yc - lo[0]) * (hi[1] - lo[1]) / (hi[0] - lo[0]), d))
    return out


def _inside(rings, yc, x, rule):
    w = 0
    for cx, d in _crossings(rings, yc):
        if cx <= x:
            w += d if rule == "nonzero" else 1
    return w != 0 if rule == "nonzero" else w % 2 == 1


def _random_rings(rng, nring):
    rings = []
    for _ in range(nring):
        n = int(rng.integers(3, 12))
        c = rng.uniform(-20, 20, 2)
        ang = np.sort(rng.uniform(0, 2 * np.pi, n)) if rng.random() < 0.5 else \
            rng.uniform(0, 2 * np.pi, n)          # star-shaped or self-crossing
        rad = rng.uniform(2, 15, n)
        pts = np.c_[c[0] + rad * np.sin(ang), c[1] + rad * np.cos(ang)]
        if rng.random() < 0.3:
            pts = np.round(pts * 2) / 2              # vertices on half rows: ties at centres
        rings.append(pts)
    return rings


@pytest.mark.parametrize("seed", range(40))
@pytest.mark.parametrize("rule", ["nonzero", "evenodd"])
def test_engines_agree_and_match_the_centre_lines(seed, rule):
    rng = np.random.default_rng(seed)
    rings = _random_rings(rng, int(rng.integers(1, 4)))
    got = [R.scan_fill(rings, rule=rule, native=n) for n in NATIVE]
    for g in got[1:]:
        assert g.equals(got[0])
    X = got[0]
    q = X.quantum
    for k in range(-40, 41):
        yc = k + 0.5
        xs = sorted(c for c, _ in _crossings(rings, yc))
        # probe between consecutive crossings (where the lattice rounding cannot matter)
        for a, b in zip(xs, xs[1:]):
            if b - a > 4 * q:
                m = 0.5 * (a + b)
                assert bool(R.contains(X, (k, m))) == _inside(rings, yc, m, rule), (k, m)
        if xs:
            assert not bool(R.contains(X, (k, xs[0] - 1.0)))
            assert not bool(R.contains(X, (k, xs[-1] + 1.0)))
    # no runs where no edge crosses a centre line
    rows = X.rows()[:, 0] if len(X) else np.zeros(0, int)
    occupied_rows = set(rows.tolist())
    assert occupied_rows
    for k in occupied_rows:
        assert _crossings(rings, k + 0.5)


@pytest.mark.parametrize("seed", range(20))
def test_roundings_nest(seed):
    rng = np.random.default_rng(100 + seed)
    rings = _random_rings(rng, 2)
    for how in ("inner", "outer"):
        got = [R.scan_fill(rings, rounding=how, native=n, quantum=2.0 ** -2) for n in NATIVE]
        assert all(g.equals(got[0]) for g in got)
    for n in NATIVE:
        lo = R.scan_fill(rings, rounding="inner", native=n, quantum=2.0 ** -2)
        mid = R.scan_fill(rings, native=n, quantum=2.0 ** -2)
        hi = R.scan_fill(rings, rounding="outer", native=n, quantum=2.0 ** -2)
        assert R.difference(lo, mid).ends.size == 0 and R.difference(mid, hi).ends.size == 0


def test_square_and_hole():
    sq = [[0, 0], [0, 10], [10, 10], [10, 0]]
    hole = [[3, 3], [7, 3], [7, 7], [3, 7]]          # opposite orientation
    for n in NATIVE:
        X = R.scan_fill([sq], native=n)
        assert X.equals(RunSet.from_rows(np.arange(10), np.zeros(10), np.full(10, 10.0)))
        H = R.scan_fill([sq, hole], native=n)
        assert R.area(H) == pytest.approx(100 - 16)
        E = R.scan_fill([sq, hole[::-1]], rule="evenodd", native=n)
        assert E.equals(H)
        # the same orientation fills under nonzero
        assert R.scan_fill([sq, hole[::-1]], native=n).equals(X)


def test_real_endpoints_and_rounding():
    tri = [[0, 0], [4, 0], [0, 3.3]]
    info = {}
    X = R.scan_fill([tri], info=info, quantum=2.0 ** -8)
    assert info["crossings"] == 8 and info["rule"] == "nonzero"
    # row 1: centre y = 1.5, x from 0 to 3.3 * (1 - 1.5 / 4)
    want = round(3.3 * (1 - 1.5 / 4) * 256) / 256
    row1 = X.rows()[:, 0] == 1
    assert X.starts[row1][0] == 0.0 and X.ends[row1][0] == pytest.approx(want)


def test_empty_degenerate_and_errors():
    for n in NATIVE:
        assert R.scan_fill([], native=n).ends.size == 0
        assert R.scan_fill([[[0, 0], [0, 5], [0, 9]]], native=n).ends.size == 0   # flat
        assert R.scan_fill([[[0.6, 0], [1.4, 5], [0.6, 9]]], native=n).ends.size == 0
    with pytest.raises(ValueError):
        R.scan_fill([[[0, 0], [1, 1], [2, np.nan]]])
    with pytest.raises(ValueError):
        R.scan_fill([[[0, 0], [1, 1], [2, 0]]], rule="winding")
    with pytest.raises(ValueError):
        R.scan_fill([[[0, 0], [1, 1], [2, 0]]], rounding="down")


def test_extent_and_frame():
    sq = [[0, 0], [0, 10], [10, 10], [10, 0]]
    X = R.scan_fill([sq], extent=((0, 5), (0.0, 8.0)))
    assert X.extent == ((0, 5), (0.0, 8.0)) and R.area(X) == pytest.approx(40)
