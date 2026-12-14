"""FIXBH42: 3 法線 op は局所退化を同じ方法で明示する。 / One degeneracy policy."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.spatial import cKDTree

import curvature3d
import match3d
import normals_orient


def _depth_with_invalid_pixels():
    yy, xx = np.mgrid[0:48, 0:64].astype(float)
    z = 1.0 + 0.002 * (xx - 32.0) ** 2 / 10.0 + 0.001 * yy
    points = np.column_stack([xx.ravel() * 0.01, yy.ravel() * 0.01, z.ravel()])
    invalid = np.random.default_rng(1).choice(len(points), 30, replace=False)
    damaged = points.copy()
    damaged[invalid] = 0.0
    truth = np.column_stack([
        -0.04 * (xx.ravel() - 32.0),
        np.full(len(points), -0.1),
        np.ones(len(points)),
    ])
    truth /= np.linalg.norm(truth, axis=1, keepdims=True)
    return damaged, truth, invalid


def _line_profiler():
    xs = np.arange(0.0, 10.0, 0.05)
    return np.concatenate([
        np.column_stack([xs, np.full_like(xs, y), np.full_like(xs, 0.1 * y)])
        for y in np.arange(0.0, 8.0, 1.0)
    ])


def _duplicated_grid():
    yy, xx = np.mgrid[0:20, 0:25].astype(float)
    grid = np.column_stack([xx.ravel(), yy.ravel(), np.zeros(xx.size)])
    return np.concatenate([grid, grid])


def _plane_with_wire():
    rng = np.random.default_rng(2)
    plane = np.column_stack([rng.random(400), rng.random(400), np.zeros(400)])
    wire = np.column_stack([
        np.full(12, 0.5), np.full(12, 0.5), 0.2 + 0.05 * np.arange(12)
    ])
    return np.concatenate([plane, wire]), len(plane)


def _centered_degenerate(points, neighbours):
    """共分散の λ1/λ2 比による真値 mask。 / Ground-truth covariance-ratio mask."""
    points = np.asarray(points, float)
    _, idx = cKDTree(points).query(points, k=min(neighbours, len(points)))
    centered = points[idx] - points[idx].mean(axis=1, keepdims=True)
    values = np.linalg.eigvalsh(np.einsum("nki,nkj->nij", centered, centered))
    ratio = np.divide(values[:, 1], values[:, 2], out=np.zeros(len(points)),
                      where=values[:, 2] > 0.0)
    return ratio <= 1e-12, idx


_OPS = (
    ("oriented", lambda p, k: normals_orient.estimate_oriented_normals(
        p, k=k, seed_dir=(0.0, 0.0, 1.0)), lambda k: k + 1),
    ("point", lambda p, k: match3d.estimate_point_normals(
        p, k=k, viewpoint=(0.0, 0.0, 10.0)), lambda k: k),
    ("curvature", lambda p, k: curvature3d.estimate_normals(p, k=k),
     lambda k: k + 1),
)


@pytest.mark.parametrize("k", [5, 20])
@pytest.mark.parametrize("name,estimate,neighbours", _OPS, ids=[x[0] for x in _OPS])
def test_invalid_depth_pixels_mark_only_undefined_normals(name, estimate, neighbours, k):
    """原点へ落ちた 30 画素だけを NaN にする。 / Only the 30 invalid pixels become NaN."""
    points, truth, invalid = _depth_with_invalid_pixels()
    got = estimate(points, k)
    marked = np.isnan(got).all(axis=1)

    expected, _ = _centered_degenerate(points, neighbours(k))
    assert np.array_equal(marked, expected)
    assert np.array_equal(np.flatnonzero(marked), np.sort(invalid))
    cosine = np.einsum("ij,ij->i", got[~marked], truth[~marked])
    assert np.min(np.abs(cosine)) >= 0.999
    if name in {"oriented", "point"}:
        assert np.min(cosine) >= 0.999


@pytest.mark.parametrize("k", [5, 20])
@pytest.mark.parametrize("name,estimate,neighbours", _OPS, ids=[x[0] for x in _OPS])
def test_line_profiler_is_explicitly_all_undefined(name, estimate, neighbours, k):
    """k が走査線を跨がなければ全点未定義と説明する。 / A within-line k defines no plane."""
    with pytest.raises(ValueError) as caught:
        estimate(_line_profiler(), k)
    message = str(caught.value)
    assert "1600/1600" in message
    assert "rank < 2" in message
    assert "Remove duplicate/invalid points or increase k" in message


@pytest.mark.parametrize("name,estimate,neighbours", _OPS, ids=[x[0] for x in _OPS])
def test_duplicated_grid_retains_the_defined_plane(name, estimate, neighbours):
    """重複で退化した行を印し、残る平面法線を保つ。 / Mark duplicates, retain the plane."""
    points = _duplicated_grid()
    got = estimate(points, 5)
    marked = np.isnan(got).all(axis=1)
    expected, _ = _centered_degenerate(points, neighbours(5))

    assert 0 < int(marked.sum()) < len(points) / 2
    assert np.array_equal(marked, expected)
    assert np.min(np.abs(got[~marked, 2])) >= 0.999


@pytest.mark.parametrize("name,estimate,neighbours", _OPS, ids=[x[0] for x in _OPS])
def test_thin_wire_does_not_poison_the_attached_plane(name, estimate, neighbours):
    """細線の未定義法線と平面の真値を混ぜない。 / Keep undefined wire normals off the plane."""
    points, plane_count = _plane_with_wire()
    got = estimate(points, 5)
    marked = np.isnan(got).all(axis=1)
    expected, idx = _centered_degenerate(points, neighbours(5))
    pure_plane = (np.arange(len(points)) < plane_count) & np.all(idx < plane_count, axis=1)

    assert 0 < int(marked.sum()) < len(points) / 2
    assert np.array_equal(marked, expected)
    assert int((pure_plane & ~marked).sum()) > 300
    assert np.min(np.abs(got[pure_plane & ~marked, 2])) >= 0.999


def test_shared_ratio_policy_is_scale_independent_and_fraction_is_an_argument():
    """相対判定と 50% の既定を共通部品で固定する。 / Pin scale invariance and the 50% default."""
    from backend_safe import (_NORMAL_MAX_DEGENERATE_FRACTION,
                              _mark_undefined_normals,
                              _normal_degeneracy)

    values = np.array([[0.0, 0.0, 4.0], [0.0, 1e-10, 4.0], [0.0, 2.0, 4.0]])
    mask, ratio = _normal_degeneracy(values)
    scaled_mask, scaled_ratio = _normal_degeneracy(values * 1e18)
    assert _NORMAL_MAX_DEGENERATE_FRACTION == 0.5
    assert np.array_equal(mask, [True, False, False])
    assert np.array_equal(mask, scaled_mask)
    np.testing.assert_allclose(ratio, scaled_ratio, rtol=0, atol=0)

    normals = np.tile([0.0, 0.0, 1.0], (3, 1))
    kept, kept_mask, reason = _mark_undefined_normals(
        normals, values, "probe", max_degenerate_fraction=0.5)
    assert np.isnan(kept[0]).all() and np.isfinite(kept[1:]).all()
    assert np.array_equal(kept_mask, mask)
    assert "rank < 2" in reason
    with pytest.raises(ValueError, match="1/3"):
        _mark_undefined_normals(normals, values, "probe", max_degenerate_fraction=0.2)
