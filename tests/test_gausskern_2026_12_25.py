"""Gaussian weights that are the same bits on every CPU (R131: canny and local_threshold changed by a pixel on a
CPU whose numpy.exp differs in the last bit), and orientation_region at 0 / 1 and for shapes without an axis."""
import decimal
import math

import numpy as np
import pytest

import gausskern as GK


def _exp_ref(v):
    return float(decimal.Context(prec=60).exp(decimal.Decimal(v)))


def test_exp_fixed_is_correctly_rounded():
    rng = np.random.default_rng(3)
    x = np.concatenate([-rng.uniform(0, 745, 2000), -rng.uniform(0, 1, 500), [0.0, -0.5, -1.0, -708.0, -745.0]])
    got = GK._exp_fixed(x)
    assert len(got) == len(x) == 2505
    assert all(g == _exp_ref(float(v)) for g, v in zip(got, x))
    assert GK._exp_fixed([-1.0])[0] == 0.36787944117144233
    special = GK._exp_fixed([float("nan"), -math.inf, -746.0, 710.0])
    assert math.isnan(special[0]) and special[1] == 0.0 and special[2] == 0.0 and special[3] == math.inf


@pytest.mark.parametrize("sigma", [0.5, 1.0, 1.37, 2.0, 3.5, 7.25])
def test_the_kernel_is_scipys_formula_with_a_correctly_rounded_exp(sigma):
    r = int(4.0 * sigma + 0.5)
    x = np.arange(-r, r + 1)
    t = -0.5 / (sigma * sigma) * x ** 2
    phi = np.array([_exp_ref(float(v)) for v in t])
    assert np.array_equal(GK._gaussian_kernel1d(sigma, 0, r), phi / phi.sum())
    with np.errstate(all="ignore"):
        ref = np.exp(t) / np.exp(t).sum()
    assert np.allclose(GK._gaussian_kernel1d(sigma, 0, r), ref, rtol=4e-16, atol=0)


@pytest.mark.parametrize("order", [1, 2, 3])
def test_derivative_kernels(order):
    s, r = 1.7, 7
    x = np.arange(-r, r + 1).astype(float)
    phi = GK._gaussian_kernel1d(s, 0, r)
    s2 = s * s
    want = {1: -x / s2, 2: x * x / s2 ** 2 - 1 / s2, 3: -x ** 3 / s2 ** 3 + 3 * x / s2 ** 2}[order] * phi
    assert np.allclose(GK._gaussian_kernel1d(s, order, r), want, rtol=1e-13, atol=1e-16)


def _ndimage():
    nd = pytest.importorskip("scipy.ndimage")
    if not hasattr(nd, "correlate1d") or not hasattr(nd, "gaussian_filter1d"):
        pytest.skip("scipy.ndimage without correlate1d")
    return nd


@pytest.mark.parametrize("mode", ["reflect", "nearest", "mirror", "constant", "wrap"])
@pytest.mark.parametrize("sigma, order", [(1.3, 0), ((0.8, 2.4), 0), (2.0, (0, 1)), ((1.5, 1.1), (2, 0)), ((0.0, 1.2), 0)])
def test_gaussian_filter_matches_scipy_to_rounding(mode, sigma, order):
    nd = _ndimage()
    v = np.random.default_rng(0).random((37, 53))
    ref = nd.gaussian_filter(v, sigma, order=order, mode=mode, cval=0.25)
    got = GK._gaussian_filter(v, sigma, order=order, mode=mode, cval=0.25)
    assert got.dtype == ref.dtype and got.shape == ref.shape
    assert np.max(np.abs(got - ref)) <= 1e-12


def _no_numpy_exp(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("numpy.exp was called")
    monkeypatch.setattr(np, "exp", boom)


@pytest.mark.parametrize("name", ["canny", "adaptive_gauss_thresh", "local_threshold"])
def test_the_ops_do_not_take_their_weights_from_numpy_exp(monkeypatch, name):
    """R131: the weights came from numpy.exp inside SciPy, whose last bit depends on the CPU."""
    _ndimage()
    import ops
    v = np.random.default_rng(1).random((48, 64))
    want = ops.RT[name](v, 0.4, 0.6)
    _no_numpy_exp(monkeypatch)
    assert np.array_equal(ops.RT[name](v, 0.4, 0.6), want)


def _region(mask):
    return mask.astype(np.float64)


def test_orientation_region_folds_the_vertical_value_and_gives_axisless_shapes_one_value():
    """R131: a horizontal bar could come back as 0 or 1 (the same direction), and a disc's value hung on the sign of
    rounding dust."""
    pytest.importorskip("skimage")
    import ops
    yy, xx = np.mgrid[0:64, 0:64]
    bar = (np.abs(yy - 32) <= 4) & (np.abs(xx - 32) <= 25)          # long along the columns
    disc = np.hypot(yy - 31.5, xx - 31.5) <= 20
    square = (np.abs(yy - 31.5) <= 15) & (np.abs(xx - 31.5) <= 15)
    for m in (bar, bar[:, ::-1], bar[::-1]):
        v = float(ops.RT["orientation_region"](_region(m), 0.5, 0.5))
        assert 0.0 <= v < 1.0 and min(v, 1.0 - v) < 1e-9
    for m in (disc, square):
        assert float(ops.RT["orientation_region"](_region(m), 0.5, 0.5)) == 0.5
    tall = bar.T
    assert float(ops.RT["orientation_region"](_region(tall), 0.5, 0.5)) == pytest.approx(0.5, abs=1e-9)
