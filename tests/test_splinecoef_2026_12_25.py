"""R135 SPLINE-COEF: cubic spline coefficients for the rotate and zoom ops.

SciPy's own prefilter for mode "reflect" gave version-dependent results on short
sides (up to 5.7e-4 on a 1 x 2 image between SciPy 1.17 and 1.18). The ops now
compute the coefficients themselves and call SciPy with prefilter=False.
"""
import numpy as np
import pytest

import splinecoef


@pytest.mark.parametrize("n", [2, 3, 5, 16, 97])
def test_coefficients_solve_the_cubic_spline_system(n):
    f = np.random.default_rng(n).random(n)
    c = splinecoef._cubic_coefficients_reflect(f)
    ext = np.concatenate(([c[0]], c, [c[-1]]))          # half-sample symmetric border
    np.testing.assert_allclose(ext[:-2] + 4 * ext[1:-1] + ext[2:], 6 * f, rtol=0, atol=1e-14)


def test_every_axis_is_filtered_and_a_length_one_axis_is_kept():
    x = np.random.default_rng(3).random((1, 7, 4))
    c = splinecoef._cubic_coefficients_reflect(x)
    assert c.shape == x.shape
    # The length-1 axis is constant; filtering the other two in either order gives the same.
    rows = np.stack([splinecoef._cubic_coefficients_reflect(x[0, :, j]) for j in range(4)], axis=1)
    both = np.stack([splinecoef._cubic_coefficients_reflect(rows[i, :]) for i in range(7)], axis=0)
    np.testing.assert_allclose(c[0], both, rtol=0, atol=1e-13)


def test_a_constant_image_keeps_its_value():
    c = splinecoef._cubic_coefficients_reflect(np.full((5, 6), 0.3))
    np.testing.assert_allclose(c, 0.3, rtol=0, atol=1e-15)


OPS = ["rotate_img", "rescale_img", "affine_warp", "rotate_image", "zoom_image_factor",
       "affine_trans_image", "affine_trans_image_size"]


@pytest.fixture
def scipy_ndimage():
    nd = pytest.importorskip("scipy.ndimage")
    if not hasattr(nd, "spline_filter"):
        pytest.skip("needs SciPy's interpolation")
    return nd


def test_coefficients_match_scipys_prefilter_on_long_sides(scipy_ndimage):
    x = np.random.default_rng(5).random((64, 48))
    want = scipy_ndimage.spline_filter(x, order=3, mode="reflect")
    np.testing.assert_allclose(splinecoef._cubic_coefficients_reflect(x), want, rtol=0, atol=1e-12)


@pytest.mark.parametrize("op", OPS)
def test_ops_do_not_use_scipys_prefilter(op, scipy_ndimage, monkeypatch):
    import fullseye
    from scipy.ndimage import _interpolation

    def refuse(*args, **kwargs):
        raise AssertionError("SciPy's spline prefilter was called")

    monkeypatch.setattr(_interpolation, "spline_filter", refuse)
    x = np.random.default_rng(11).random((16, 13))
    y = np.asarray(fullseye.apply(x, op, a=0.3, b=0.6, on_error="raise"))
    assert y.shape == x.shape


@pytest.mark.parametrize("op", OPS)
def test_ops_agree_with_scipys_prefilter_on_ordinary_images(op, scipy_ndimage, monkeypatch):
    import fullseye
    x = np.random.default_rng(13).random((64, 48))
    new = np.asarray(fullseye.apply(x, op, a=0.3, b=0.6, on_error="raise"))
    # The same call with SciPy computing the coefficients (the 1.3.2 path).
    monkeypatch.setattr(splinecoef, "_cubic_coefficients_reflect", lambda v, axes=None: np.asarray(v, np.float64))
    from scipy import ndimage
    real_rotate, real_affine = ndimage.rotate, ndimage.affine_transform

    def with_prefilter(fn):
        def call(*args, **kwargs):
            kwargs.pop("prefilter", None)
            return fn(*args, **kwargs)
        return call

    monkeypatch.setattr(ndimage, "rotate", with_prefilter(real_rotate))
    monkeypatch.setattr(ndimage, "affine_transform", with_prefilter(real_affine))
    old = np.asarray(fullseye.apply(x, op, a=0.3, b=0.6, on_error="raise"))
    np.testing.assert_allclose(new, old, rtol=0, atol=1e-12)


@pytest.mark.parametrize("name", ["rotate_img", "rotate_image"])
def test_a_colour_image_is_its_three_channels(name):
    """The coefficients of a rotation belong to the image plane: taken along the colour axis too, they mixed the
    colours (up to 0.096 on a photograph)."""
    import fullseye
    op = getattr(fullseye.op, name)
    rgb = np.random.default_rng(2).random((40, 36, 3))
    got = np.asarray(op(rgb.copy(), 0.7, 0.5), float)
    one = np.stack([np.asarray(op(rgb[..., k].copy(), 0.7, 0.5), float) for k in range(3)], axis=-1)
    assert got.shape == rgb.shape
    assert np.abs(got - one).max() <= 1e-14
