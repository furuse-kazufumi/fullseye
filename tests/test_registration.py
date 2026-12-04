"""Ground-truth tests: the applied rigid transform is known, so registration must
recover it exactly (Kabsch) or converge to it (ICP)."""
import numpy as np
import pytest

import registration as reg


def _rot(ax, ay, az):
    cx, sx = np.cos(ax), np.sin(ax)
    cy, sy = np.cos(ay), np.sin(ay)
    cz, sz = np.cos(az), np.sin(az)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def _cloud(n=300, seed=0):
    return np.random.default_rng(seed).random((n, 3)) * 2 - 1


def test_kabsch_recovers_known_transform_exactly():
    P = _cloud()
    R0 = _rot(0.3, -0.2, 0.5)
    t0 = np.array([1.5, -0.7, 0.2])
    Q = reg.apply_transform(P, R0, t0)
    R, t = reg.kabsch(P, Q)
    assert np.allclose(R, R0, atol=1e-9)
    assert np.allclose(t, t0, atol=1e-9)
    assert np.isclose(np.linalg.det(R), 1.0)          # proper rotation, no reflection


def test_kabsch_is_reflection_free():
    # a planar (degenerate) set must still yield a proper rotation, not a flip
    P = _cloud()
    P[:, 2] = 0.0
    R0 = _rot(0.0, 0.0, 0.4)
    Q = reg.apply_transform(P, R0, np.zeros(3))
    R, _ = reg.kabsch(P, Q)
    assert np.isclose(np.linalg.det(R), 1.0, atol=1e-6)


def test_icp_converges_to_known_transform():
    P = _cloud(seed=1)
    R0 = _rot(0.15, 0.1, -0.2)
    t0 = np.array([0.3, -0.2, 0.1])
    Q = reg.apply_transform(P, R0, t0)
    R, t, aligned, rmse = reg.icp(P, Q, max_iter=100)
    assert rmse < 1e-6                                  # same points -> perfect alignment
    assert np.allclose(aligned, Q, atol=1e-4)
    assert np.allclose(R, R0, atol=1e-4) and np.allclose(t, t0, atol=1e-4)


def test_icp_partial_overlap_reduces_error():
    P = _cloud(seed=2)
    R0 = _rot(0.1, 0.0, 0.1)
    Q = reg.apply_transform(P, R0, np.array([0.2, 0.0, 0.0]))
    # start far off; ICP should still reduce the alignment error substantially
    _, _, _, rmse = reg.icp(P, Q, max_iter=60)
    start = float(np.sqrt(np.mean(np.sum((P - Q) ** 2, axis=1))))
    assert rmse < start


def _anisotropic(n=400, seed=0):
    """A cloud with distinct principal extents so PCA axes are well-defined."""
    rng = np.random.default_rng(seed)
    return (rng.random((n, 3)) * 2 - 1) * np.array([3.0, 1.0, 0.4])


def test_pca_align_then_register_recovers_large_rotation():
    P = _anisotropic()
    R0 = _rot(0.2, 2.4, 0.3)                    # ~140 deg about y — a big rotation
    t0 = np.array([2.0, -1.0, 0.5])
    Q = reg.apply_transform(P, R0, t0)
    # plain ICP from identity gets stuck; register (PCA start + trimmed ICP) does not
    _, _, _, rmse_plain = reg.icp(P, Q, max_iter=60)
    R, t, aligned, rmse = reg.register(P, Q, trim=None)
    assert rmse < 1e-3, f"register rmse {rmse} not tight"
    assert rmse_plain > 10 * rmse                # PCA start genuinely helped
    assert np.allclose(R, R0, atol=1e-3) and np.allclose(t, t0, atol=1e-3)


def _ellipsoid(n=900, seed=0):
    """Points on an ellipsoid surface — non-symmetric, so registration is well posed."""
    v = np.random.default_rng(seed).standard_normal((n, 3))
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    return v * np.array([1.0, 0.6, 0.4])


def test_point_to_plane_icp_recovers_transform_on_a_surface():
    P = _ellipsoid()
    R0 = _rot(0.10, 0.08, -0.06)
    t0 = np.array([0.05, -0.03, 0.02])
    Q = reg.apply_transform(P, R0, t0)
    R, t, aligned, rmse = reg.point_to_plane_icp(P, Q, max_iter=60)
    assert rmse < 1e-4, f"point-to-plane rmse {rmse} not tight"
    assert np.allclose(R, R0, atol=1e-2) and np.allclose(t, t0, atol=1e-2)
    assert np.allclose(aligned, Q, atol=1e-2)


def test_trimmed_icp_rejects_outliers():
    base = _anisotropic(n=300, seed=3)
    R0 = _rot(0.12, 0.08, -0.1)
    t0 = np.array([0.3, -0.2, 0.15])
    Q = reg.apply_transform(base, R0, t0)                 # dst = inliers only
    rng = np.random.default_rng(9)
    outliers = rng.random((45, 3)) * 8 - 4                # ~13% src points with no match
    P = np.vstack([base, outliers])
    # trimming more than the outlier fraction recovers the inlier transform;
    # vanilla ICP is dragged off by the unmatched outliers.
    R, t, _, _ = reg.icp(P, Q, max_iter=80, trim=0.25)
    Rv, tv, _, _ = reg.icp(P, Q, max_iter=80)
    assert np.allclose(R, R0, atol=1e-2) and np.allclose(t, t0, atol=1e-2)
    assert not (np.allclose(Rv, R0, atol=1e-2) and np.allclose(tv, t0, atol=1e-2))


def test_register_handles_fewer_than_three_points():
    # register/pca_align must not crash on tiny clouds (icp accepts them)
    R, t, aligned, rmse = reg.register(np.array([[0., 0, 0], [1., 0, 0]]),
                                       np.array([[0., 0, 1], [1., 0, 1]]))
    assert aligned.shape == (2, 3) and np.isfinite(rmse)


def test_icp_rmse_matches_returned_pose():
    # the reported rmse must describe the returned `aligned`, not the pose one
    # iteration earlier (regression: budget-limited runs read the wrong pose's error)
    P = _cloud(seed=5)
    Q = reg.apply_transform(P, _rot(0.2, 0.1, -0.15), np.array([0.5, -0.3, 0.2]))
    _, _, aligned, rmse = reg.icp(P, Q, max_iter=2)
    true = float(np.sqrt(np.mean(np.min(((aligned[:, None, :] - Q[None, :, :]) ** 2).sum(-1), axis=1))))
    assert np.isclose(rmse, true, rtol=1e-6)


def test_point_to_plane_icp_evaluates_zero_iterations():
    # max_iter=0 must report the residual of the supplied alignment, not inf (codex)
    _, _, _, rmse = reg.point_to_plane_icp(
        np.array([[0., 0, 0]]), np.array([[0., 0, 0]]),
        dst_normals=np.array([[1., 0, 0]]), max_iter=0)
    assert rmse == 0.0


def test_kabsch_rejects_empty():
    import pytest
    with pytest.raises(ValueError):
        reg.kabsch(np.empty((0, 3)), np.empty((0, 3)))


def test_registration_rejects_empty_clouds_before_nan_pose():
    empty = np.empty((0, 3))
    with pytest.raises(ValueError, match="must not be empty"):
        reg.pca_align(empty, empty)
    with pytest.raises(ValueError, match="must not be empty"):
        reg.icp(empty, empty, max_iter=0)


def _two_bumps(n=26):
    """An asymmetric, distinctive surface (two Gaussian bumps) — unique registration."""
    xs, ys = np.meshgrid(np.linspace(-2, 2, n), np.linspace(-2, 2, n))
    z = (1.2 * np.exp(-((xs - 0.7) ** 2 + (ys - 0.3) ** 2) / 0.8)
         + 0.6 * np.exp(-((xs + 0.8) ** 2 + (ys + 0.6) ** 2) / 0.4))
    return np.column_stack([xs.ravel(), ys.ravel(), z.ravel()])


def _bunny_like(n=1500, seed=2):
    """Asymmetric closed surface (2026-09-02 review shape) — unique registration."""
    r = np.random.default_rng(seed)
    th = r.uniform(0, 2 * np.pi, n)
    ph = r.uniform(0, np.pi, n)
    R = 1.0 + 0.3 * np.sin(3 * th) * np.sin(2 * ph) + 0.2 * np.cos(5 * ph)
    return np.c_[R * np.sin(ph) * np.cos(th) * 1.3, R * np.sin(ph) * np.sin(th) * 0.9,
                 R * np.cos(ph) * 0.7]


@pytest.mark.parametrize("cut,frac", [(-0.4, 0.74), (0.0, 0.5)])
def test_register_survives_partial_overlap(cut, frac):
    """Regression: with the PCA start alone, `register` failed below ~80 % overlap
    (116-171 deg) because the principal axes of a partial view are not those of
    the whole cloud; the feature (FPFH) start succeeds. `register` now tries both
    and keeps the lower trimmed rmse."""
    B = _bunny_like()
    R0 = _rot(np.deg2rad(30), np.deg2rad(-60), np.deg2rad(100))
    t0 = np.array([1.0, -2.0, 3.0])
    dst = reg.apply_transform(B, R0, t0) + np.random.default_rng(0).normal(0, 0.002, B.shape)
    part = B[B[:, 0] > cut]
    assert abs(len(part) / len(B) - frac) < 0.05
    R, t, aligned, rmse = reg.register(part, dst)
    ang = np.degrees(np.arccos(np.clip((np.trace(R.T @ R0) - 1) / 2, -1, 1)))
    assert ang < 1.0, f"rotation error {ang:.2f} deg at {frac:.0%} overlap"
    assert np.linalg.norm(t - t0) < 0.02
    assert rmse < 0.01
    # the PCA-only start is genuinely the wrong basin here (so 'auto' did the work)
    _, _, _, rmse_pca = reg.register(part, dst, init="pca")
    assert rmse_pca > 5 * rmse


def test_register_init_argument_is_validated():
    B = _bunny_like(n=300)
    with pytest.raises(ValueError):
        reg.register(B, B, init="bogus")
    with pytest.raises(ValueError):
        reg.register(B[:10], B[:10], init="feature")      # too small for FPFH


def test_feature_register_recovers_transform_via_fpfh():
    P = _two_bumps()
    R0 = _rot(0.15, 0.2, 0.25)
    t0 = np.array([0.3, -0.2, 0.15])
    Q = reg.apply_transform(P, R0, t0)
    R, t, aligned, rmse = reg.feature_register(P, Q, seed=0)
    assert rmse < 0.02
    assert np.allclose(R, R0, atol=0.05) and np.allclose(t, t0, atol=0.05)
