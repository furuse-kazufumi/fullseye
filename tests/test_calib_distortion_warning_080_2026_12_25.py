"""Review 080 CALIB-DIST: camera_calibration warns when the points show lens distortion, which it ignores."""
import warnings

import numpy as np
import pytest

import calib
from test_calib_noise_gate_2026_11_09 import OBJ2, _rc, _views


def _run(vs):
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        out = calib.camera_calibration(OBJ2, vs)
    return out, [x for x in w if issubclass(x.category, RuntimeWarning) and "distortion" in str(x.message)]


@pytest.mark.parametrize("seed", [0, 1, 2])
@pytest.mark.parametrize("dist,noise", [([-0.18, 0.03, 0.0005, -0.0003, 0.0], 0.05),
                                        ([-0.18, 0.03, 0.0, 0.0, 0.0], 0.3),
                                        ([-0.05, 0.0, 0.0, 0.0, 0.0], 0.05)])
def test_distorted_points_warn(dist, noise, seed):
    out, w = _run(_rc(_views(10, 30.0, dist, noise, seed)))
    assert w and out["systematic_residual_px"] > 0.05


@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4])
@pytest.mark.parametrize("noise", [0.05, 0.5, 1.0])
def test_points_without_distortion_do_not_warn(noise, seed):
    out, w = _run(_rc(_views(10, 30.0, None, noise, seed)))
    assert not w
    assert out["systematic_residual_px"] < 0.5 * noise


def test_k_is_unchanged():
    vs = _rc(_views(10, 30.0, [-0.18, 0.03, 0.0, 0.0, 0.0], 0.05, 0))
    out, _ = _run(vs)
    base = calib._zhang_closed_form(*calib._zhang_views(OBJ2, vs))
    assert all(out[k] == base[k] for k in ("fx", "fy", "cx", "cy", "skew"))
