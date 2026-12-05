"""Ground-truth tests for point-cloud geometry: analytic surfaces (plane, sphere,
cylinder) have known normals, and a regular grid has a known downsample count."""
import numpy as np
import pytest

import pointcloud as pc


def test_plane_normals_point_along_z():
    rng = np.random.default_rng(0)
    P = np.column_stack([rng.random(600) * 2, rng.random(600) * 2, np.zeros(600)])
    n = pc.estimate_normals(P, k=16)
    # every normal is +/- the z axis
    assert np.abs(n[:, 2]).min() > 0.99
    assert np.abs(n[:, :2]).max() < 0.05


def test_sphere_normals_are_radial():
    rng = np.random.default_rng(1)
    v = rng.standard_normal((1000, 3))
    P = v / np.linalg.norm(v, axis=1, keepdims=True)          # unit sphere surface
    n = pc.estimate_normals(P, k=20, viewpoint=(0, 0, 0))
    radial = np.abs(np.einsum("ni,ni->n", n, P))              # |normal · unit radius|
    assert np.median(radial) > 0.95
    # oriented toward the origin viewpoint -> normals point inward (dot with P < 0)
    assert np.mean(np.einsum("ni,ni->n", n, P) < 0) > 0.9


def test_cylinder_normals_have_no_axial_component():
    rng = np.random.default_rng(2)
    theta = rng.random(1500) * 2 * np.pi
    z = rng.random(1500) * 4                                   # long axis = z
    P = np.column_stack([np.cos(theta), np.sin(theta), z])
    n = pc.estimate_normals(P, k=20)
    assert np.median(np.abs(n[:, 2])) < 0.1                    # normal ~ perpendicular to z
    radial = np.abs(n[:, 0] * np.cos(theta) + n[:, 1] * np.sin(theta))
    assert np.median(radial) > 0.95                            # and radial in the xy plane


def test_voxel_downsample_reduces_and_preserves_extent():
    xs, ys = np.meshgrid(np.linspace(0, 1, 20), np.linspace(0, 1, 20))
    P = np.column_stack([xs.ravel(), ys.ravel(), np.zeros(400)])
    ds = pc.voxel_downsample(P, voxel=0.25)                    # ~4x4 voxels
    assert ds.shape[0] < P.shape[0]
    assert ds.shape[0] <= 25                                   # at most a 5x5 grid of cells
    # downsample stays inside the original bounding box
    assert ds[:, 0].min() >= P[:, 0].min() - 1e-9
    assert ds[:, 0].max() <= P[:, 0].max() + 1e-9


def test_pointcloud_reachable_through_facade():
    import fullseye as fs
    rng = np.random.default_rng(3)
    P = np.column_stack([rng.random(300), rng.random(300), np.zeros(300)])
    n = fs.estimate_normals(P, k=12)
    assert n.shape == P.shape and np.allclose(np.linalg.norm(n, axis=1), 1.0)
    assert fs.voxel_downsample(P, voxel=0.3).shape[0] < P.shape[0]


def test_estimate_normals_handles_empty_cloud():
    # an empty (0,3) cloud (nothing in view) must return empty normals, not crash
    empty = pc.voxel_downsample(np.zeros((0, 3)), voxel=0.02)
    n = pc.estimate_normals(empty, k=16)
    assert n.shape == (0, 3)


def test_estimate_normals_rejects_underdetermined_or_collinear_clouds():
    with pytest.raises(ValueError, match="at least 3"):
        pc.estimate_normals(np.zeros((1, 3)), k=16)
    with pytest.raises(ValueError, match="at least 3"):
        pc.estimate_normals(np.zeros((2, 3)), k=16)
    with pytest.raises(ValueError, match="non-collinear"):
        pc.estimate_normals(np.array([[0., 0., 0.], [1., 0., 0.], [2., 0., 0.]]), k=16)
    bad = np.zeros((3, 3)); bad[0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        pc.estimate_normals(bad, k=16)


def test_estimate_normals_is_per_point_on_mixed_degenerate_cloud():
    """A locally collinear bridge must not invalidate normals on the rest of a cloud."""
    rng = np.random.default_rng(1204)
    sphere = rng.standard_normal((48, 3))
    sphere /= np.linalg.norm(sphere, axis=1, keepdims=True)
    sphere *= 3.0
    plane = np.column_stack([rng.uniform(0, 10, 48), rng.uniform(0, 10, 48), np.zeros(48)])
    bridge = np.column_stack([np.linspace(0, 5, 12), np.linspace(0, 5, 12), np.linspace(0, 3, 12)])
    P = np.vstack([sphere + 5.0, plane, bridge])
    N = pc.estimate_normals(P, k=5)
    valid = np.isfinite(N).all(axis=1)
    assert valid.any() and (~valid).any()
    assert np.allclose(np.linalg.norm(N[valid], axis=1), 1.0)


def test_statistical_outlier_removal_drops_strays():
    rng = np.random.default_rng(5)
    v = rng.standard_normal((500, 3))
    clean = v / np.linalg.norm(v, axis=1, keepdims=True)          # sphere surface
    strays = rng.uniform(-6, 6, (20, 3))                          # far outliers
    P = np.vstack([clean, strays])
    filt, keep = pc.remove_statistical_outliers(P, k=16, std_ratio=2.0)
    assert keep[500:].mean() < 0.2                                # most strays dropped (SOR is statistical, not exact)
    assert keep[:500].mean() > 0.95                               # nearly all inliers kept
    assert filt.shape[0] == int(keep.sum())


def test_radius_outlier_removal_drops_isolated():
    rng = np.random.default_rng(6)
    cluster = rng.normal(0, 0.05, (300, 3))                       # dense blob near origin
    isolated = np.array([[5.0, 5.0, 5.0], [-4.0, 2.0, 3.0]])
    P = np.vstack([cluster, isolated])
    filt, keep = pc.remove_radius_outliers(P, radius=0.2, min_neighbors=4)
    assert not keep[300:].any()                                  # isolated points dropped
    assert keep[:300].mean() > 0.95
    import pytest
    with pytest.raises(ValueError):
        pc.remove_radius_outliers(P, radius=0.0)


@pytest.mark.parametrize("fn, kwargs", [
    (pc.remove_statistical_outliers, {"k": 2, "std_ratio": np.nan}),
    (pc.remove_radius_outliers, {"radius": np.nan, "min_neighbors": 1}),
])
def test_pointcloud_outlier_parameters_reject_nonfinite(fn, kwargs):
    with pytest.raises(ValueError, match="finite"):
        fn(np.zeros((6, 3)), **kwargs)


def test_pointcloud_statistical_filter_rejects_nonfinite_small_cloud():
    points = np.zeros((2, 3))
    points[0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        pc.remove_statistical_outliers(points, k=2)


def test_fpfh_shape_and_discriminative():
    xs, ys = np.meshgrid(np.linspace(-1, 1, 16), np.linspace(-1, 1, 16))
    # a saddle: local geometry varies across the surface, so descriptors must differ
    P = np.column_stack([xs.ravel(), ys.ravel(), (0.6 * (xs ** 2 - ys ** 2)).ravel()])
    f = pc.fpfh(P, k=12, bins=11)
    assert f.shape == (P.shape[0], 33)             # 3 * bins
    assert np.isfinite(f).all()
    # each sub-histogram sums to ~100 before the neighbour-smoothing adds its share
    assert f.std() > 0.0                           # not a constant descriptor
    assert np.unique(np.round(f, 3), axis=0).shape[0] > P.shape[0] // 2   # discriminative


def test_voxel_downsample_rejects_nonpositive_voxel():
    import pytest
    with pytest.raises(ValueError):
        pc.voxel_downsample(np.random.default_rng(0).random((10, 3)), voxel=0.0)
    with pytest.raises(ValueError):
        pc.voxel_downsample(np.random.default_rng(0).random((10, 3)), voxel=-0.1)
