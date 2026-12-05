"""Regression tests for degenerate point-cloud and mesh geometry.

退化した3-D入力は有限な見かけの結果ではなく、明確な ``ValueError`` にする。
"""

import numpy as np
import pytest

import match3d
import mesh_smooth
import render3d
from mesh_decimate import decimate_qem_manifold
import ppf


@pytest.mark.parametrize("operator", [mesh_smooth.laplacian_smooth, mesh_smooth.taubin_smooth])
@pytest.mark.parametrize("scale", [1e-9, 1.0, 1e9])
def test_mesh_smoothing_rejects_zero_area_face(operator, scale):
    """Zero-area faces are not valid smoothing input. / 零面積面を拒否する。"""
    vertices = scale * np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0]])
    faces = np.array([[0, 1, 2]], dtype=np.int64)
    with pytest.raises(ValueError, match="zero-area"):
        operator((vertices, faces), iters=1)


@pytest.mark.parametrize("operator", [mesh_smooth.laplacian_smooth, mesh_smooth.taubin_smooth])
def test_mesh_smoothing_keeps_partial_zero_area_faces_and_legacy_adjacency(operator):
    """Some extracted zero-area faces are accepted and use the 1.2.2 edge graph."""
    vertices = np.array([
        [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0], [2.0, 0.0, 0.0],
    ])
    faces = np.array([[0, 1, 2], [0, 2, 3], [0, 1, 4]], dtype=np.int64)

    dense = np.zeros((len(vertices), len(vertices)), dtype=np.float64)
    for a, b, c in faces:
        for i, j in ((a, b), (b, c), (c, a)):
            dense[i, j] = dense[j, i] = 1.0
    degree = dense.sum(axis=1)
    dense[degree > 0] /= degree[degree > 0, None]
    expected = vertices.copy()
    if operator is mesh_smooth.laplacian_smooth:
        expected += 0.5 * (dense @ expected - expected)
    else:
        expected += 0.33 * (dense @ expected - expected)
        expected += -0.34 * (dense @ expected - expected)

    out_vertices, out_faces = operator((vertices, faces), iters=1)
    assert np.isfinite(out_vertices).all()
    np.testing.assert_array_equal(out_faces, faces)
    np.testing.assert_allclose(out_vertices, expected, rtol=0.0, atol=1e-14)


@pytest.mark.parametrize("operator", [mesh_smooth.laplacian_smooth, mesh_smooth.taubin_smooth])
def test_mesh_smoothing_rejects_repeated_vertex_indices(operator):
    """Repeated indices remain a topological error and name the repair."""
    vertices = np.array([
        [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0],
    ])
    faces = np.array([[0, 0, 1], [0, 1, 3]], dtype=np.int64)
    with pytest.raises(ValueError, match="repeated-vertex.*meshrepair.remove_degenerate_faces"):
        operator((vertices, faces), iters=1)


@pytest.mark.parametrize("source", [
    "render3d_distance",
    "render3d_round_distance",
    "voxel_to_mesh_three_tuple",
])
@pytest.mark.parametrize("operator", [mesh_smooth.laplacian_smooth, mesh_smooth.taubin_smooth])
def test_mesh_smoothing_accepts_fullseye_extracted_meshes(source, operator):
    """Fullseye mesh producers do not feed repeated-index faces to smoothing."""
    pytest.importorskip("skimage")
    grid = np.mgrid[-12:13, -12:13, -12:13]
    distance = np.sqrt(np.sum(grid * grid, axis=0))
    if source == "render3d_distance":
        mesh = render3d.marching_cubes(10.0 - distance, 0.0)
    elif source == "render3d_round_distance":
        mesh = render3d.marching_cubes(-np.round(distance), -8.0)
    else:
        mesh = match3d.voxel_to_mesh(-np.round(distance), iso=-8.0)
    vertices, faces = mesh[:2]
    assert len(faces) > 0
    assert not np.any((faces[:, 0] == faces[:, 1]) |
                      (faces[:, 1] == faces[:, 2]) |
                      (faces[:, 2] == faces[:, 0]))
    out_vertices, out_faces = operator(mesh, iters=1)
    assert np.isfinite(out_vertices).all()
    np.testing.assert_array_equal(out_faces, faces)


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


@pytest.mark.parametrize("scale", [1e-9, 1.0, 1e9])
def test_geometry_unit_vectors_preserve_positive_tiny_scale(scale):
    """Positive tiny vectors remain unit vectors at every scale. / 正の極小ベクトルを全尺度で単位化する。"""
    delta = scale * 1e-4
    _, direction = match3d.line_from_2points(
        [0.0, 0.0, 0.0], [delta, 0.0, 0.0])
    assert np.linalg.norm(direction) == pytest.approx(1.0)

    point = np.array([scale, scale, 0.0])
    distance = match3d.distance_point_line(
        point, [0.0, 0.0, 0.0], [delta, 0.0, 0.0])
    assert distance == pytest.approx(scale)

    _, normal = match3d.plane_from_3points(
        [0.0, 0.0, 0.0], [delta, 0.0, 0.0], [0.0, delta, 0.0])
    assert np.linalg.norm(normal) == pytest.approx(1.0)


def test_phase_3d_requires_three_dimensions_and_returns_three_shift_values():
    """The public phase matcher is 3-D only. / 公開位相相関は3-Dだけを受け付ける。"""
    two_d = np.zeros((4, 5), dtype=np.float32)
    with pytest.raises(ValueError, match="3-D"):
        match3d.match_phase_3d(two_d, two_d.copy(), window=None, whitening=0.0)

    volume = np.zeros((4, 5, 6), dtype=np.float32)
    result = match3d.match_phase_3d(volume, volume.copy(), window=None, whitening=0.0)
    assert len(result) == 3
    assert result == (0, 0, 0)


@pytest.mark.skipif(not match3d._HAS_TORCH, reason="torch is required for log-polar matching")
def test_logpolar_rejects_too_small_projection_and_returns_finite_scale():
    """Small projections fail closed and usable ones return finite scale. / 小さすぎる投影は拒否し、有限値を返す。"""
    tiny = np.arange(8, dtype=np.float64).reshape(2, 2, 2)
    with pytest.raises(ValueError, match="too small"):
        match3d.match_logpolar_z(tiny, tiny.copy())

    usable = np.arange(512, dtype=np.float64).reshape(8, 8, 8)
    angle, scale = match3d.match_logpolar_z(usable, usable.copy())
    assert np.isfinite(angle)
    assert np.isfinite(scale)


def _cube_mesh(scale):
    """Return a triangulated cube at a requested coordinate scale. / 指定尺度の立方体を返す。"""
    vertices = scale * np.array([
        [0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
        [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1],
    ], dtype=np.float64)
    faces = np.array([
        [0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6],
        [0, 4, 5], [0, 5, 1], [1, 5, 6], [1, 6, 2],
        [2, 6, 7], [2, 7, 3], [3, 7, 4], [3, 4, 0],
    ], dtype=np.int64)
    return vertices, faces


@pytest.mark.parametrize("scale", [1e-9, 1.0, 1e9])
def test_manifold_decimation_keeps_valid_mesh_at_all_scales(scale):
    """Positive-area cubes are not scale-dependent degenerates. / 正の面積の立方体を尺度で退化扱いしない。"""
    vertices, faces = _cube_mesh(scale)
    out_vertices, out_faces = decimate_qem_manifold(vertices, faces, target_faces=4)
    assert out_vertices.shape == (4, 3)
    assert out_faces.shape == (4, 3)
    assert np.all(np.isfinite(out_vertices))


def test_manifold_decimation_still_rejects_true_degenerate_faces():
    """Collinear faces remain invalid. / 共線面は引き続き退化面として拒否する。"""
    vertices = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0]])
    faces = np.array([[0, 1, 2]], dtype=np.int64)
    with pytest.raises(ValueError, match="no valid faces"):
        decimate_qem_manifold(vertices, faces, target_faces=4)
