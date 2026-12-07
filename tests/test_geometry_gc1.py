"""GC1 geometry regressions: degeneracy is explicit and PnP is unit-invariant."""

import numpy as np
import pytest

import camera
import pnp3d
import stereo
import transforms
import twoview
from tools import chain_fuzz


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

    degenerate_entries = _eight_point_entries(uv1, uv2, K)
    assert degenerate_entries
    for entry in degenerate_entries:
        with pytest.raises(ValueError, match=r"degenerate|rank < 8"):
            entry()

    X_general = rng.normal(size=(8, 3)) + np.array([0.0, 0.0, 6.0])
    uv1_general, _ = camera.project_points(X_general, K)
    uv2_general, _ = camera.project_points(X_general, K, R, t)
    general_entries = _eight_point_entries(uv1_general, uv2_general, K)
    assert general_entries
    for entry in general_entries:
        result = entry()
        assert result.shape == (3, 3)
        assert np.isfinite(result).all()


@pytest.mark.parametrize("fn", [stereo.disparity_map, stereo.disparity_subpixel,
                                 stereo.disparity_confidence])
def test_stereo_accepts_integer_valued_float_block(fn):
    left = np.random.default_rng(1206).random((16, 24))
    right = left.copy()
    for block in (7.0, np.float64(7.0), np.float32(9.0)):
        got = fn(left, right, max_disp=4, block=block)
        reference = fn(left, right, max_disp=4, block=int(block))
        assert np.array_equal(got, reference)


@pytest.mark.parametrize("bad", [7.5, 0, -1, True, np.bool_(True),
                                  np.nan, np.inf, "7"])
def test_stereo_rejects_ambiguous_block_values(bad):
    image = np.random.default_rng(1207).random((12, 16))
    with pytest.raises(ValueError, match="positive integer"):
        stereo.disparity_map(image, image, max_disp=4, block=bad)


@pytest.mark.parametrize("even", [4, 4.0, 8])
def test_stereo_keeps_accepting_even_blocks_like_1_2_5(even):
    """1.2.6 の独立レビュー: 偶数の block は 1.2.5 で動いていた(断ると退行)。"""
    image = np.random.default_rng(1207).random((12, 16))
    got = stereo.disparity_map(image, image, max_disp=4, block=even)
    assert got.shape == image.shape and np.isfinite(got).all()


def test_float_geometry_selectors_match_integer_selectors():
    F = np.array([[0.0, -1.0, 2.0], [1.0, 0.0, -3.0], [-2.0, 3.0, 1.0]])
    uv = np.array([[2.0, 3.0], [5.0, 7.0]])
    assert np.array_equal(camera.epipolar_lines(F, uv, which=1.0),
                          camera.epipolar_lines(F, uv, which=1))
    assert np.array_equal(camera.epipolar_lines(F, uv, which=2.0),
                          camera.epipolar_lines(F, uv, which=2))
    for fn, args, axes in (
        (transforms.hom_mat2d_reflect, (np.eye(3),), (0.0, 1.0)),
        (transforms.hom_mat2d_reflect_local, (np.eye(3),), (0.0, 1.0)),
        (transforms.hom_mat3d_rotate, (np.eye(4), 0.3), (0.0, 1.0, 2.0)),
        (transforms.hom_mat3d_rotate_local, (np.eye(4), 0.3), (0.0, 1.0, 2.0)),
    ):
        assert len(axes) >= 2
        for axis in axes:
            assert np.array_equal(
                fn(*args, axis=axis), fn(*args, axis=int(axis)))


def test_two_view_builder_is_real_and_deterministic():
    for name in ("essential_8point", "fundamental_8point", "recover_pose"):
        builder = chain_fuzz.OP_ARG_BUILDERS[name]
        args1, kw1 = builder({}, np.random.default_rng(1208))
        args2, kw2 = builder({}, np.random.default_rng(1208))
        assert np.array_equal(args1[0], args2[0])
        assert np.array_equal(args1[1], args2[1])
        assert kw1.keys() == kw2.keys()
        out = getattr(twoview, name)(*args1, **kw1)
        values = out if isinstance(out, tuple) else (out,)
        assert values
        assert all(np.isfinite(np.asarray(value)).all() for value in values)


def test_old_two_view_translation_probe_still_fails():
    p1 = np.random.default_rng(1209).random((12, 2))
    p2 = p1 + [1.5, 0.0]
    for name in ("essential_8point", "fundamental_8point", "recover_pose"):
        kwargs = {} if name == "fundamental_8point" else {"K1": chain_fuzz._K32}
        with pytest.raises(ValueError):
            getattr(twoview, name)(p1, p2, **kwargs)


def test_planar_tol_changes_recover_pose_acceptance():
    K = np.array([[500.0, 0.0, 320.0], [0.0, 500.0, 240.0], [0.0, 0.0, 1.0]])
    rng = np.random.default_rng(0)
    points = np.column_stack([rng.uniform(-1, 1, 40), rng.uniform(-1, 1, 40),
                              rng.uniform(4, 8, 40)])
    R = camera.rodrigues([0.02, -0.03, 0.01])
    t = np.array([-0.1, 0.0, 0.0])
    uv1, _ = camera.project_points(points, K)
    uv2, _ = camera.project_points(points, K, R, t)
    uv1 += rng.normal(0.0, 0.5, uv1.shape)
    uv2 += rng.normal(0.0, 0.5, uv2.shape)
    with pytest.raises(ValueError):
        twoview.recover_pose(uv1, uv2, K)
    pose = twoview.recover_pose(uv1, uv2, K, planar_tol=2.0)
    assert len(pose) == 3
    assert all(np.isfinite(np.asarray(value)).all() for value in pose)
