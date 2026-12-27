"""Review 080 ICP-TRIM: icp_point2plane warns when, without trim, part of the source has no counterpart."""
import math
import warnings

import numpy as np
import pytest

import match3d as M


def _surf(x0, x1, n=45):
    x, y = np.meshgrid(np.linspace(x0, x1, n), np.linspace(0, 10, n))
    z = 0.8 * np.sin(0.9 * x) * np.cos(0.7 * y) + 0.3 * np.sin(1.7 * y + 0.4)
    gx = 0.72 * np.cos(0.9 * x) * np.cos(0.7 * y)
    gy = -0.56 * np.sin(0.9 * x) * np.sin(0.7 * y) + 0.51 * np.cos(1.7 * y + 0.4)
    N = np.column_stack([-gx.ravel(), -gy.ravel(), np.ones(x.size)])
    return np.column_stack([x.ravel(), y.ravel(), z.ravel()]), N / np.linalg.norm(N, axis=1)[:, None]


def _rot(deg):
    ax = np.array([0.3, 0.5, 1.0]) / np.linalg.norm([0.3, 0.5, 1.0])
    K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
    a = math.radians(deg)
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def _run(shift, deg, trim):
    dst, dn = _surf(0, 10)
    src0, _ = _surf(shift, shift + 10)
    src = src0 @ _rot(deg).T + [0.2, -0.1, 0.05]
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        out = M.icp_point2plane(src, dst, dn, iters=60, trim=trim)
    return out, [x for x in w if "trim=" in str(x.message)]


@pytest.mark.parametrize("shift,deg", [(4.0, 5.0), (4.0, 10.0), (2.0, 3.0)])
def test_partial_overlap_without_trim_warns(shift, deg):
    _, w = _run(shift, deg, None)
    assert w


@pytest.mark.parametrize("deg", [3.0, 5.0, 10.0])
def test_full_overlap_does_not_warn(deg):
    (R, t, aligned, rmse, n), w = _run(0.0, deg, None)
    assert not w and rmse < 1e-6


def test_a_trimmed_fit_does_not_warn():
    _, w = _run(4.0, 5.0, 0.45)
    assert not w
