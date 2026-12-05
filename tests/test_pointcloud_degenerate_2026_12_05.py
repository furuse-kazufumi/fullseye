"""Regression tests for degenerate point-cloud and mesh geometry.

退化した3-D入力は有限な見かけの結果ではなく、明確な ``ValueError`` にする。
"""

import numpy as np
import pytest

import match3d
import mesh_smooth
import ppf


@pytest.mark.parametrize("operator", [mesh_smooth.laplacian_smooth, mesh_smooth.taubin_smooth])
def test_mesh_smoothing_rejects_zero_area_face(operator):
    """Zero-area faces are not valid smoothing input. / 零面積面を拒否する。"""
    vertices = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0]])
    faces = np.array([[0, 1, 2]], dtype=np.int64)
    with pytest.raises(ValueError, match="zero-area"):
        operator((vertices, faces), iters=1)


def test_fit_circle_3d_rejects_collinear_points():
    """A finite circle cannot be fitted to three collinear points."""
    points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0]])
    with pytest.raises(ValueError, match="non-collinear"):
        match3d.fit_circle_3d(points)

    center, radius, normal = match3d.fit_circle_3d(
        np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]])
    )
    assert np.allclose(center, [0.0, 0.0, 0.0])
    assert radius == pytest.approx(1.0)
    assert np.linalg.norm(normal) == pytest.approx(1.0)


def test_ppf_model_rejects_zero_diameter_and_zero_normals():
    """PPF descriptors require a positive diameter and unitable normals."""
    identical = np.zeros((5, 3), dtype=np.float64)
    normals = np.tile([0.0, 0.0, 1.0], (5, 1))
    with pytest.raises(ValueError, match="diameter"):
        ppf.ppf_model(identical, normals)

    line = np.arange(5.0)[:, None] * np.array([1.0, 0.0, 0.0])
    with pytest.raises(ValueError, match="zero vector"):
        ppf.ppf_model(line, np.zeros((5, 3), dtype=np.float64))


@pytest.mark.parametrize("scale", [1e-9, 1.0, 1e9])
def test_segment_distance_tiny_overlaps_are_zero_at_all_scales(scale):
    """Relative tolerances preserve overlap at small, normal, and large scales."""
    p0 = np.array([0.0, 0.0, 0.0])
    p1 = np.array([scale, 0.0, 0.0])
    q0 = np.array([0.5 * scale, 0.0, 0.0])
    q1 = np.array([1.5 * scale, 0.0, 0.0])
    distance, closest_p, closest_q = match3d.distance_segment_segment(p0, p1, q0, q1)
    assert distance == pytest.approx(0.0, abs=np.finfo(float).eps * scale)
    assert np.allclose(closest_p, closest_q, atol=np.finfo(float).eps * scale)
