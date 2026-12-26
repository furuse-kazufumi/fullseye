"""R136 COND-RANK: mat_cond returns inf for a numerically singular matrix.

Before, a rank-deficient matrix such as a constant one got s_min of rounding
size, and the finite condition number it gave changed with the LAPACK build.
"""
import numpy as np
import pytest

import fullseye
import mathops


@pytest.mark.parametrize("a", [
    np.full((64, 48), 0.3),
    np.full((5, 5), 1.0 / 3.0),
    np.array([[1.0, 2.0], [2.0, 4.0]]),
    np.outer(np.arange(1.0, 8.0), np.linspace(0.1, 0.9, 6)),
    np.array([[0.1, 0.2, 0.3], [0.4, 0.5, 0.6], [0.7, 0.8, 0.9]]),
])
def test_rank_deficient_is_inf(a):
    assert mathops.mat_cond(a) == np.inf


def test_the_op_too():
    out = fullseye.apply(np.full((64, 48), 0.3), "tb_mat_cond", a=0.5, b=0.5, on_error="raise")
    assert float(np.asarray(out)) == np.inf


def test_well_and_badly_conditioned_stay_finite():
    assert mathops.mat_cond(np.diag([10.0, 0.1])) == pytest.approx(100.0)
    assert mathops.mat_cond(np.diag([1.0, 1e-12])) == pytest.approx(1e12)
    assert mathops.mat_cond(np.diag([1.0, 1e-14])) == pytest.approx(1e14)
    h = 1.0 / (np.arange(11)[:, None] + np.arange(11)[None, :] + 1.0)  # Hilbert 11x11, cond about 5.2e14
    assert np.isfinite(mathops.mat_cond(h))


@pytest.mark.parametrize("cond", [1e13, 1e14])
def test_a_large_regular_matrix_keeps_its_condition_number(cond):
    """Review 085: the max(m, n) * eps rule made a 512 x 512 matrix of condition 1e13 inf."""
    rng = np.random.default_rng(85)
    q1, _ = np.linalg.qr(rng.standard_normal((512, 512)))
    q2, _ = np.linalg.qr(rng.standard_normal((512, 512)))
    a = (q1 * np.geomspace(1.0, 1.0 / cond, 512)) @ q2.T
    got = mathops.mat_cond(a)
    assert np.isfinite(got) and got == pytest.approx(cond, rel=1e-2)


def test_a_regular_matrix_above_the_limit_is_inf_as_documented():
    """diag(1, 1e-16) is regular; the docstring says that it gives inf all the same."""
    assert mathops.mat_cond(np.diag([1.0, 1e-15])) == pytest.approx(1e15)
    assert mathops.mat_cond(np.diag([1.0, 1e-16])) == np.inf
    assert "diag(1, 1e-16)" in mathops.mat_cond.__doc__
