"""R136 SUBPIX-36: the 3x3 quadratic-fit pseudo-inverse is the exact matrix of 36ths.

np.linalg.pinv gave it only up to rounding that depended on the LAPACK build,
so sp_local_max_sub_pix and its siblings found different points by CPU.
"""
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction

import numpy as np
import pytest

import backends_subpix as B
import fullseye

OPS = ("sp_local_max_sub_pix", "sp_local_min_sub_pix", "sp_saddle_points_sub_pix", "sp_critical_points_sub_pix")


def _points(op, x):
    return np.asarray(fullseye.apply(x, op, a=0.0, b=0.0, on_error="raise")["cs"], np.float64)


def _few_levels(shape, seed):
    return np.random.default_rng(seed).integers(0, 6, shape) / 5.0


def _exact_pinv_times_36():
    x = [[Fraction(v) for v in row] for row in B._X.tolist()]
    a = [[sum(x[k][i] * x[k][j] for k in range(9)) for j in range(6)] for i in range(6)]
    m = [a[i] + [Fraction(int(i == j)) for j in range(6)] for i in range(6)]
    for c in range(6):
        p = next(r for r in range(c, 6) if m[r][c] != 0)
        m[c], m[p] = m[p], m[c]
        m[c] = [v / m[c][c] for v in m[c]]
        for r in range(6):
            if r != c and m[r][c] != 0:
                f = m[r][c]
                m[r] = [u - f * w for u, w in zip(m[r], m[c])]
    inv = [row[6:] for row in m]
    return [[sum(inv[i][k] * x[j][k] for k in range(6)) * 36 for j in range(9)] for i in range(6)]


def test_minv_is_the_exact_least_squares_inverse():
    exact = _exact_pinv_times_36()
    assert [len(row) for row in exact] == [9] * 6
    assert {v.denominator for row in exact for v in row} == {1}
    want = np.array([[int(v) for v in row] for row in exact], dtype=np.float64) / 36.0
    np.testing.assert_array_equal(B._MINV, want)


def test_quadratic_coefficients_are_recovered():
    rng = np.random.default_rng(36)
    for _ in range(50):
        c = rng.integers(-9, 10, 6).astype(float)
        z = B._X @ c
        np.testing.assert_allclose(B._MINV @ z, c, rtol=0, atol=1e-13)


def test_coefficients_do_not_go_through_blas():
    """Review 085: _MINV @ S went to BLAS, and two OpenBLAS kernels found different saddle points on 27 of
    78 pictures. Each coefficient is now a fixed-order sum, the same as one written out in plain floats."""
    rng = np.random.default_rng(85)
    v = np.round(rng.random((23, 31)) * 255) / 255
    S, coeffs = B._fit_grid(v)
    for col in range(0, S.shape[1], 37):
        for i, row in enumerate(B._MINV36):
            acc = 0.0
            for w, s in zip(row, S[:, col].tolist()):
                if w:
                    acc = acc + float(w) * s
            assert coeffs[i, col] == acc / 36.0


@pytest.mark.parametrize("extra", [-1, 0, 1])
def test_chunks_do_not_change_the_points(monkeypatch, extra):
    """One row of chunk size - 1, + 0 and + 1 interior pixels, and a picture of several chunks."""
    for x in (_few_levels((3, B._CHUNK + 2 + extra), 1), _few_levels((150, 160 + extra), 2)):
        chunked = [_points(op, x) for op in OPS]
        with monkeypatch.context() as m:
            m.setattr(B, "_CHUNK", x.size)
            whole = [_points(op, x) for op in OPS]
        for op, p, q in zip(OPS, chunked, whole):
            assert len(p) > 0, op
            np.testing.assert_array_equal(p, q, err_msg=op)


def test_two_threads_get_the_points_of_one():
    pictures = [_few_levels((180, 170), seed) for seed in (3, 4)]
    alone = [_points("sp_saddle_points_sub_pix", x) for x in pictures]
    assert min(len(p) for p in alone) > 0
    with ThreadPoolExecutor(2) as pool:
        together = list(pool.map(lambda i: _points("sp_saddle_points_sub_pix", pictures[i % 2]), range(20)))
    assert len(together) == 20
    for i, p in enumerate(together):
        np.testing.assert_array_equal(p, alone[i % 2])
