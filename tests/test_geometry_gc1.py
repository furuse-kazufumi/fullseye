"""GC1 geometry regressions: degeneracy is explicit and PnP is unit-invariant."""

import numpy as np
import pytest

import camera
import pnp3d
import twoview


def test_parallel_triangulation_is_nan_and_reports_degeneracy():
    """平行/ほぼ平行な視線は有限点を捏造せず、退化 mask を立てる。"""
    P1 = np.hstack([np.eye(3), np.zeros((3, 1))])
    P2 = np.hstack([np.eye(3), np.array([[-1.0], [0.0], [0.0]])])
    uv1 = np.array([[0.0, 0.0], [0.0, 0.0]])
    uv2 = np.array([[0.0, 0.0], [0.0, 0.0]])

    for fn in (camera.triangulate, twoview.triangulate):
        points, degenerate = fn(uv1, uv2, P1, P2, return_mask=True)
        assert np.isnan(points).all()
        assert degenerate.tolist() == [True, True]

    # A finite but extremely weak baseline is rejected by the effective DLT
    # condition number, not by an absolute world-coordinate threshold.
    tiny_baseline = 1.0e-13
    P2_tiny = np.hstack([
        np.eye(3), np.array([[-tiny_baseline], [0.0], [0.0]])
    ])
    uv2_tiny = np.array([[-tiny_baseline / 3.0, 0.0]])
    points, degenerate = camera.triangulate(
        np.array([[0.0, 0.0]]), uv2_tiny, P1, P2_tiny, return_mask=True
    )
    assert np.isnan(points).all()
    assert degenerate.tolist() == [True]


def test_cheirality_excludes_nan_triangulation_rows():
    """NaN triangulation rows do not receive a positive-depth vote."""
    P1 = np.hstack([np.eye(3), np.zeros((3, 1))])
    P2 = np.hstack([np.eye(3), np.array([[-1.0], [0.0], [0.0]])])
    points = np.zeros((8, 2))
    count, reconstructed = twoview._cheirality_count(
        np.eye(3), np.array([1.0, 0.0, 0.0]), points, points, np.eye(3), np.eye(3)
    )
    assert count == 0
    assert np.isnan(reconstructed).all()


def _unit_invariant_pnp_scene():
    rng = np.random.default_rng(42)
    model = rng.uniform(-1.0, 1.0, (20, 3))
    model[:, 2] = rng.uniform(-0.2, 0.2, 20)
    K = np.array([[800.0, 0.0, 320.0], [0.0, 800.0, 240.0], [0.0, 0.0, 1.0]])
    return model, K, np.eye(3), np.array([0.0, 0.0, 3.0])


@pytest.mark.parametrize("scale", [1.0e-15, 1.0e-6, 1.0, 1.0e6])
def test_all_public_pnp_entries_are_invariant_to_world_units(scale):
    """座標単位を変えても R は同じ、t は倍率、再投影 RMS は同じ。"""
    model, K, R_true, t_true = _unit_invariant_pnp_scene()
    X = model * scale
    t_expected = t_true * scale
    uv = pnp3d._project(X, K, R_true, t_expected)

    poses = [
        pnp3d.pnp_pose(X, uv, K, refine=True, iters=100)[:2],
        pnp3d.dlt_pose(X, uv, K),
        pnp3d.pnp_ransac(X, uv, K, thresh=2.0, iters=80, seed=3)[:2],
    ]
    for R, t in poses:
        assert np.allclose(R, R_true, atol=1e-10)
        assert np.allclose(t, t_expected, rtol=1e-10, atol=max(1e-30, 1e-15 * scale))
        assert pnp3d.reprojection_error(X, uv, K, R, t) < 1e-8


def test_rank_deficient_fundamental_and_essential_inputs_fail_closed():
    """共線対応と rank<2 の F は任意の有限解を返さない。"""
    pts1 = np.c_[np.arange(8.0), np.zeros(8)]
    pts2 = np.c_[2.0 * np.arange(8.0) + 1.0, np.zeros(8)]
    K = np.eye(3)

    for fn in (
        lambda: camera.fundamental_matrix(pts1, pts2),
        lambda: twoview.fundamental_8point(pts1, pts2),
        lambda: camera.essential_matrix(pts1, pts2, K),
        lambda: twoview.essential_8point(pts1, pts2, K),
    ):
        with pytest.raises(ValueError, match="degenerate"):
            fn()

    for fn in (
        lambda: camera.essential_from_fundamental(np.zeros((3, 3)), K),
        lambda: twoview.essential_from_fundamental(np.zeros((3, 3)), K),
    ):
        with pytest.raises(ValueError, match="degenerate"):
            fn()


def test_coplanar_correspondences_fail_closed_at_all_eight_point_entries():
    """平面ホモグラフィ対応では八点法の F/E は一意に定まらない。

    Planar homography matches do not define a unique eight-point F or E.
    """
    rng = np.random.default_rng(6)
    K = camera.intrinsic_matrix(700.0, 710.0, 320.0, 240.0)
    X = rng.normal(size=(40, 3))
    X[:, 2] = 6.0
    R = camera.rodrigues([0.1, -0.2, 0.05])
    t = np.array([0.6, -0.1, 0.2])
    uv1, _ = camera.project_points(X, K)
    uv2, _ = camera.project_points(X, K, R, t)

    entries = (
        lambda: camera.fundamental_matrix(uv1, uv2),
        lambda: camera.essential_matrix(uv1, uv2, K),
        lambda: twoview.fundamental_8point(uv1, uv2),
        lambda: twoview.essential_8point(uv1, uv2, K),
    )
    for entry in entries:
        with pytest.raises(ValueError, match=r"degenerate|rank < 8"):
            entry()


def _eight_point_entries(uv1, uv2, K):
    return (
        lambda: camera.fundamental_matrix(uv1, uv2),
        lambda: camera.essential_matrix(uv1, uv2, K),
        lambda: twoview.fundamental_8point(uv1, uv2),
        lambda: twoview.essential_8point(uv1, uv2, K),
    )


@pytest.mark.parametrize("bad_scene", ["duplicate", "seven_planar_one_off_plane"])
def test_exactly_eight_points_check_the_eighth_design_singular_value(bad_scene):
    """8点入力でも rank 7 の F/E は任意の解を返さず拒否する。

    Exact-minimum inputs must check the eighth design singular value, not the
    seventh value returned by ``np.linalg.svd`` for an 8x9 matrix.
    """
    rng = np.random.default_rng(5)
    K = camera.intrinsic_matrix(700.0, 710.0, 320.0, 240.0)
    R = camera.rodrigues([0.1, -0.2, 0.05])
    t = np.array([0.6, -0.1, 0.2])

    if bad_scene == "duplicate":
        base = rng.normal(size=(7, 3))
        X = np.vstack([base, base[:1]])
    else:
        X = rng.normal(size=(8, 3))
        X[:7, 2] = 6.0
        X[7, 2] = 9.0
    X += np.array([0.0, 0.0, 6.0]) if bad_scene == "duplicate" else 0.0
    uv1, _ = camera.project_points(X, K)
    uv2, _ = camera.project_points(X, K, R, t)

    for entry in _eight_point_entries(uv1, uv2, K):
        with pytest.raises(ValueError, match=r"degenerate|rank < 8"):
            entry()

    X_general = rng.normal(size=(8, 3)) + np.array([0.0, 0.0, 6.0])
    uv1_general, _ = camera.project_points(X_general, K)
    uv2_general, _ = camera.project_points(X_general, K, R, t)
    for entry in _eight_point_entries(uv1_general, uv2_general, K):
        result = entry()
        assert result.shape == (3, 3)
        assert np.isfinite(result).all()
