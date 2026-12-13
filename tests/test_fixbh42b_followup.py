"""FIXBH42b: NaN 法線の後段互換と既知限界。 / Downstream NaN compatibility."""

from __future__ import annotations

import warnings

import numpy as np
import pytest

import curvature3d
import feat_fpfh
import fullseye as fs
import match3d
import metrics3d
import normals_orient
import ppf
import ransac_fit
import recon3d
import reprconv


def _depth_with_30_invalid_pixels():
    yy, xx = np.mgrid[0:24, 0:32].astype(float)
    z = 1.0 + 0.002 * (xx - 16.0) ** 2 / 2.5 + 0.001 * yy
    points = np.column_stack([xx.ravel() * 0.02, yy.ravel() * 0.02, z.ravel()])
    invalid = np.random.default_rng(1).choice(len(points), 30, replace=False)
    points[invalid] = 0.0
    truth = np.column_stack([
        -0.08 * (xx.ravel() - 16.0),
        np.full(points.shape[0], -0.05),
        np.ones(points.shape[0]),
    ])
    truth /= np.linalg.norm(truth, axis=1, keepdims=True)
    return points, np.sort(invalid), truth


def _partly_undefined_normals():
    points, invalid, truth = _depth_with_30_invalid_pixels()
    normals = match3d.estimate_point_normals(
        points, k=16, viewpoint=(0.3, 0.2, 5.0))
    assert np.array_equal(np.flatnonzero(~np.isfinite(normals).all(1)), invalid)
    return points, normals, invalid, truth


def test_tolerant_consumers_drop_the_30_undefined_rows_and_keep_ground_truth():
    """向き付け・EGI・PPF は未割当 30 行だけを落とす。 / Three tolerant consumers."""
    points, normals, invalid, truth = _partly_undefined_normals()
    valid = np.isfinite(normals).all(axis=1)

    oriented = normals_orient.orient_normals(
        points, normals, k=16, seed_dir=(0.0, 0.0, 1.0))
    assert np.array_equal(np.flatnonzero(~np.isfinite(oriented).all(1)), invalid)
    np.testing.assert_allclose(np.linalg.norm(oriented[valid], axis=1), 1.0,
                               rtol=0, atol=2e-15)
    cosine = np.einsum("ij,ij->i", oriented[valid], truth[valid])
    assert np.min(cosine) > 0.998

    egi = reprconv.normals_to_egi(normals)
    assert egi.sum() == len(points) - len(invalid)
    assert np.asarray(fs.ledger.normals_to_egi(normals)).sum() == egi.sum()

    model = ppf.ppf_model(points, normals, angle_bins=12)
    assert model["dropped_normal_rows"] == 30
    assert model["points"].shape == (len(points) - 30, 3)
    assert np.isfinite(model["normals"]).all()


@pytest.mark.parametrize("consume", [
    lambda p, n: feat_fpfh.compute_fpfh(p, n, k=20),
    lambda p, n: curvature3d.principal_curvatures(p, k=16, normals=n),
    lambda p, n: recon3d.poisson_lite(p, size=16, normals=n),
    lambda p, n: metrics3d.normal_consistency(p, n, p, n),
], ids=["compute_fpfh", "principal_curvatures", "poisson_lite", "normal_consistency"])
def test_strict_consumers_refuse_with_the_executable_row_filter(consume):
    """拒否する後段は次の一手を実行可能な形で返す。 / Strict consumers give the mask."""
    points, normals, _invalid, _truth = _partly_undefined_normals()
    with pytest.raises(ValueError) as caught:
        consume(points, normals)
    assert "np.isfinite(n).all(1)" in str(caught.value)


def test_ppf_default_model_and_one_shot_pose_keep_the_1_2_2_usage_working():
    """法線省略の PPF はモデル・場面の未定義行を除外する。 / Default PPF path."""
    scene, invalid, _truth = _depth_with_30_invalid_pixels()
    descriptor = ppf.ppf_model(scene, angle_bins=12, k_normals=16)
    assert descriptor["dropped_normal_rows"] == len(invalid) == 30
    assert len(descriptor["points"]) == len(scene) - 30

    result = ppf.find_surface_pose(
        scene, descriptor, k_normals=16,
        ref_fraction=0.05, topk=1, refine=False, seed=3)
    assert result["dropped_model_normal_rows"] == 30
    assert result["dropped_scene_normal_rows"] == 30
    assert set(("R", "t", "rmse", "votes", "inlier_fraction")) <= set(result)


def test_orientation_mask_controls_edges_and_centroid():
    """valid mask を辺だけでなく重心にも使う。 / Mutation ignoring the mask turns normals over."""
    points = np.array([
        [-1.0, -1.0, 0.0], [1.0, -1.0, 0.0],
        [-1.0, 1.0, 0.0], [1.0, 1.0, 0.0], [0.0, 0.0, 0.0],
        [0.0, 0.0, 100.0],
    ])
    normals = np.array([
        [0.0, 0.0, 1.0], [0.0, 0.0, -1.0],
        [0.0, 0.0, 1.0], [0.0, 0.0, -1.0], [0.0, 0.0, 1.0],
        [np.nan, np.nan, np.nan],
    ])
    got = normals_orient.orient_normals(points, normals, k=3)
    assert np.isnan(got[-1]).all()
    assert np.min(got[:-1, 2]) > 0.999


def test_ransac_cylinder_drops_nan_normals_without_runtime_warning():
    """未定義法線を det に入れず、元の行に対応する False mask を返す。 / No det warning."""
    rng = np.random.default_rng(42)
    theta = rng.uniform(0.0, 2.0 * np.pi, 240)
    z = rng.uniform(-0.5, 0.5, 240)
    points = np.column_stack([0.5 * np.cos(theta), 0.5 * np.sin(theta), z])
    normals = np.column_stack([np.cos(theta), np.sin(theta), np.zeros_like(theta)])
    normals[:8] = np.nan

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        params, mask, info = ransac_fit.ransac_cylinder(
            points, normals, thresh=1e-6, iters=200, seed=7)
    assert not [w for w in caught if issubclass(w.category, RuntimeWarning)]
    assert params["radius"] == pytest.approx(0.5, abs=1e-12)
    assert mask.shape == (240,) and not mask[:8].any() and mask[8:].all()
    assert info["dropped_normal_rows"] == 8
    assert info["n_inliers"] == 232 and info["n_points"] == 240


def test_noisy_line_profiler_is_a_fixed_known_limitation_not_an_xfail():
    """準共線 + 雑音では有限の誤法線になる現状を数で固定する。 / Known limitation PoC."""
    xs = np.arange(0.0, 10.0, 0.05)
    base = np.concatenate([
        np.column_stack([xs, np.full_like(xs, y), np.full_like(xs, 0.1 * y)])
        for y in np.arange(0.0, 8.0, 1.0)
    ])
    truth = np.array([0.0, -0.1, 1.0])
    truth /= np.linalg.norm(truth)
    ops = {
        "oriented": lambda p, k: normals_orient.estimate_oriented_normals(
            p, k=k, seed_dir=(0.0, 0.0, 1.0)),
        "point": lambda p, k: match3d.estimate_point_normals(
            p, k=k, viewpoint=(0.0, 0.0, 10.0)),
        "curvature": lambda p, k: curvature3d.estimate_normals(p, k=k),
    }
    expected = {
        (1e-6, 5): {"oriented": (43, 1411), "point": (43, 1406),
                     "curvature": (44, 1403)},
        (1e-6, 20): {"oriented": (44, 1386), "point": (44, 1373),
                      "curvature": (46, 1427)},
        (1e-3, 5): {"oriented": (43, 1406), "point": (43, 1408),
                     "curvature": (44, 1402)},
        (1e-3, 20): {"oriented": (44, 1386), "point": (44, 1372),
                      "curvature": (46, 1427)},
    }

    for (sigma, k), expected_ops in expected.items():
        points = base + sigma * np.random.default_rng(3).normal(size=base.shape)
        for name, estimate in ops.items():
            normals = estimate(points, k)
            assert np.isfinite(normals).all() and len(normals) == 1600
            error = np.degrees(np.arccos(np.clip(np.abs(normals @ truth), 0.0, 1.0)))
            measured = (int(np.rint(np.median(error))), int(np.count_nonzero(error > 10.0)))
            assert measured == expected_ops[name]


def test_curvature_fast_normal_uses_one_centered_eigendecomposition(monkeypatch):
    """fast は中心化共分散 1 回で法線と退化判定を共用する。 / One batched eigh."""
    rng = np.random.default_rng(4242)
    direction = rng.normal(size=(200, 3))
    direction /= np.linalg.norm(direction, axis=1, keepdims=True)
    points = direction + 0.003 * rng.normal(size=direction.shape)
    real_eigh = np.linalg.eigh
    calls = []

    def counted_eigh(value):
        calls.append(np.shape(value))
        return real_eigh(value)

    monkeypatch.setattr(curvature3d.np.linalg, "eigh", counted_eigh)
    normals = curvature3d.estimate_normals(points, k=20, method="fast")
    assert calls == [(200, 3, 3)]
    assert np.isfinite(normals).all()
    np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1.0,
                               rtol=0, atol=2e-15)
