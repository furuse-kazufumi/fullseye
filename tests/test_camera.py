"""Ground-truth tests for pinhole camera geometry (camera.py).

Every scene is synthetic with a *known* camera pose and 3-D structure, so the
recovered geometry is checked against the exact answer rather than for mere
plausibility."""
import numpy as np
import pytest

import camera


# --- synthetic calibrated two-view scene ------------------------------------ #
def _scene(seed=0, n=60):
    rng = np.random.default_rng(seed)
    Xw = rng.uniform(-1.0, 1.0, (n, 3))
    Xw[:, 2] += 6.0                                   # push in front of both cameras
    K = camera.intrinsic_matrix(600.0, 600.0, 320.0, 240.0)
    R = camera.rodrigues(np.array([0.04, -0.09, 0.02]))
    t = np.array([-1.2, 0.15, 0.25])
    uv1, z1 = camera.project_points(Xw, K)            # camera 1 = identity pose
    uv2, z2 = camera.project_points(Xw, K, R, t)      # camera 2 = (R, t)
    return {"Xw": Xw, "K": K, "R": R, "t": t,
            "uv1": uv1, "uv2": uv2, "z1": z1, "z2": z2}


def test_intrinsic_roundtrip():
    K = camera.intrinsic_matrix(500.0, 450.0, 320.0, 240.0, skew=0.3)
    d = camera.decompose_intrinsics(K)
    assert d == {"fx": 500.0, "fy": 450.0, "cx": 320.0, "cy": 240.0, "skew": 0.3}


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_rodrigues_log_roundtrip(seed):
    rng = np.random.default_rng(seed)
    rvec = rng.uniform(-np.pi, np.pi, 3)
    R = camera.rodrigues(rvec)
    assert np.allclose(R @ R.T, np.eye(3), atol=1e-9)      # orthonormal
    assert np.isclose(np.linalg.det(R), 1.0)               # proper rotation
    R2 = camera.rodrigues(camera.rotation_log(R))
    assert np.allclose(R, R2, atol=1e-9)                   # log is the inverse


def test_rodrigues_log_near_180():
    R = camera.rodrigues(np.array([np.pi, 0.0, 0.0]))
    back = camera.rotation_log(R)
    assert np.allclose(camera.rodrigues(back), R, atol=1e-6)


def test_project_backproject_roundtrip():
    s = _scene()
    uv, z = camera.project_points(s["Xw"], s["K"], s["R"], s["t"])
    Xc = s["Xw"] @ s["R"].T + s["t"]
    rec = camera.backproject(uv, z, s["K"])
    assert np.allclose(rec, Xc, atol=1e-8)


@pytest.mark.parametrize("z", [0.0, np.nan, np.inf])
def test_project_points_rejects_nonprojectable_depth(z):
    with pytest.raises(ValueError, match="depth|infinity|finite"):
        camera.project_points(np.array([[1.0, 2.0, z]]), np.eye(3))


def test_depth_to_points_recovers_plane():
    K = camera.intrinsic_matrix(400.0, 400.0, 160.0, 120.0)
    H, W = 60, 80
    Z = np.full((H, W), 5.0)
    Z[0, 0] = -1.0                                         # invalid -> dropped
    Z[1, 1] = np.inf
    pts = camera.depth_to_points(Z, K)
    assert pts.shape == (H * W - 2, 3)
    assert np.allclose(pts[:, 2], 5.0)
    org = camera.depth_to_points(Z, K, organized=True)
    assert org.shape == (H, W, 3)
    assert np.isnan(org[0, 0]).all() and np.isnan(org[1, 1]).all()


def test_depth_to_points_pixel_centres_are_integer_coordinates():
    # Pins the library-wide convention: the centre of pixel (row=r, col=c) IS the
    # continuous image coordinate (u, v) = (c, r) — no +0.5. Anything that renders
    # or ray-casts a depth map for this function must sample on that same grid;
    # render3d used to sample at (c+0.5, r+0.5) and biased every cloud half a
    # pixel without raising. A tilted plane makes the offset visible (a constant
    # depth map cannot distinguish the two conventions).
    K = camera.intrinsic_matrix(400.0, 380.0, 160.0, 120.0)
    H, W = 40, 50
    fx, fy, cx, cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]
    # plane in camera space: n . X = d, with n not parallel to the image plane
    n = np.array([0.25, -0.4, 1.0])
    d = 5.0
    v, u = np.mgrid[0:H, 0:W].astype(np.float64)      # pixel *centres*
    Z = d / (n[0] * (u - cx) / fx + n[1] * (v - cy) / fy + n[2])

    grid = camera.depth_to_points(Z, K, organized=True)
    assert grid.shape == (H, W, 3)
    # every back-projected point sits on the plane, to machine precision
    resid = (grid.reshape(-1, 3) @ n - d) / np.linalg.norm(n)
    assert np.abs(resid).max() < 1e-12, float(np.abs(resid).max())

    # ...and the same map read on the half-integer (OpenGL) grid would NOT, so the
    # assertion above genuinely discriminates between the two conventions.
    Zh = d / (n[0] * (u + 0.5 - cx) / fx + n[1] * (v + 0.5 - cy) / fy + n[2])
    resid_h = (camera.depth_to_points(Zh, K, organized=True).reshape(-1, 3) @ n - d)
    resid_h = resid_h / np.linalg.norm(n)
    assert np.abs(resid_h).max() > 1e-4, float(np.abs(resid_h).max())

    # Explicit statement of the mapping: pixel (r, c) back-projects along the ray
    # through the pixel coordinate (c, r) exactly.
    r, c = 7, 31
    direct = camera.backproject(np.array([[float(c), float(r)]]), Z[r, c], K)
    assert np.allclose(grid[r, c], direct[0], atol=1e-12)


def test_normals_from_depth_frontoparallel():
    K = camera.intrinsic_matrix(400.0, 400.0, 160.0, 120.0)
    Z = np.full((40, 50), 4.0)
    n = camera.normals_from_depth(Z, K)
    core = n[2:-2, 2:-2]
    assert np.allclose(core, np.array([0.0, 0.0, -1.0]), atol=1e-6)


def test_normals_from_depth_tilted_plane_exact():
    # a tilted plane n.X = d in the camera frame; central differences of on-plane
    # points are in-plane, so their cross product is the exact plane normal.
    K = camera.intrinsic_matrix(400.0, 400.0, 160.0, 120.0)
    H, W = 60, 80
    nrm = np.array([0.25, -0.15, -1.0]); nrm /= np.linalg.norm(nrm)
    d = 5.0 * nrm[2]                                       # depth 5 at principal point
    v, u = np.mgrid[0:H, 0:W].astype(float)
    x = (u - 160.0) / 400.0
    y = (v - 120.0) / 400.0
    denom = nrm[0] * x + nrm[1] * y + nrm[2]
    Z = d / denom
    got = camera.normals_from_depth(Z, K)
    core = got[3:-3, 3:-3].reshape(-1, 3)
    assert np.allclose(core, nrm, atol=1e-6)


def test_normals_from_depth_oblique_face_camera():
    # a steeply-slanted plane (front-facing, n_z > 0) must still yield normals that
    # point BACK toward the camera (n . X <= 0), not away — the Z-sign test alone
    # flips them wrong past ~55 deg tilt.
    K = camera.intrinsic_matrix(500.0, 500.0, 320.0, 240.0)
    H, W = 480, 640
    nrm = np.array([-0.9798, 0.0, 0.2]); nrm /= np.linalg.norm(nrm)   # n_z > 0
    d = -2.34                                          # plane n.X = d, front-facing (d<0)
    v, u = np.mgrid[0:H, 0:W].astype(float)
    x = (u - 320.0) / 500.0
    y = (v - 240.0) / 500.0
    denom = nrm[0] * x + nrm[1] * y + nrm[2]
    Z = np.where(np.abs(denom) > 1e-6, d / denom, np.nan)
    Z[Z <= 0] = np.nan                                 # keep only in-front pixels
    got = camera.normals_from_depth(Z, K)
    grid = camera.depth_to_points(Z, K, organized=True)
    dotp = np.einsum("...i,...i->...", got, grid)
    valid = np.isfinite(dotp)
    assert valid.sum() > 1000
    assert (dotp[valid] <= 1e-6).mean() > 0.999        # ~all normals face the camera


def test_triangulate_recovers_structure():
    s = _scene()
    P1 = camera.projection_matrix(s["K"])
    P2 = camera.projection_matrix(s["K"], s["R"], s["t"])
    X = camera.triangulate(s["uv1"], s["uv2"], P1, P2)
    assert np.allclose(X, s["Xw"], atol=1e-6)


def test_solve_pnp_recovers_pose_clean():
    s = _scene()
    R, t, rms = camera.solve_pnp(s["Xw"], s["uv2"], s["K"])
    assert rms < 1e-3
    assert np.allclose(R, s["R"], atol=1e-4)
    assert np.allclose(t, s["t"], atol=1e-4)


def test_solve_pnp_planar_target():
    # a coplanar (checkerboard-style) target: general DLT resection is degenerate
    # here, so the planar homography init must carry it. 5x5 grid on z=0.
    K = camera.intrinsic_matrix(600.0, 600.0, 320.0, 240.0)
    gx, gy = np.meshgrid(np.linspace(-0.1, 0.1, 5), np.linspace(-0.1, 0.1, 5))
    X = np.column_stack([gx.ravel(), gy.ravel(), np.zeros(gx.size)])
    fails = 0
    for seed in range(20):
        rng = np.random.default_rng(seed)
        R_true = camera.rodrigues(rng.uniform(-0.6, 0.6, 3))
        t_true = np.array([rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), 1.5])
        uv, z = camera.project_points(X, K, R_true, t_true)
        if (z <= 0).any():
            continue
        R, t, rms = camera.solve_pnp(X, uv, K)
        ang = np.degrees(np.linalg.norm(camera.rotation_log(R @ R_true.T)))
        if ang > 1.0 or rms > 1e-2:
            fails += 1
    assert fails == 0, f"{fails}/20 planar-target PnP recoveries failed"


def test_solve_pnp_robust_to_noise():
    s = _scene(seed=5)
    rng = np.random.default_rng(9)
    noisy = s["uv2"] + rng.normal(0.0, 0.3, s["uv2"].shape)
    R, t, rms = camera.solve_pnp(s["Xw"], noisy, s["K"])
    # sub-pixel noise -> pose within a fraction of a degree / cm, small residual
    assert rms < 1.0
    ang = np.degrees(np.linalg.norm(camera.rotation_log(R @ s["R"].T)))
    assert ang < 1.5
    assert np.linalg.norm(t - s["t"]) < 0.1


def test_fundamental_satisfies_epipolar_constraint():
    s = _scene()
    F = camera.fundamental_matrix(s["uv1"], s["uv2"])
    x1 = np.hstack([s["uv1"], np.ones((s["uv1"].shape[0], 1))])
    x2 = np.hstack([s["uv2"], np.ones((s["uv2"].shape[0], 1))])
    err = np.abs(np.einsum("ni,ij,nj->n", x2, F, x1))
    assert err.max() < 1e-6


def test_epipolar_lines_pass_through_matches():
    s = _scene()
    F = camera.fundamental_matrix(s["uv1"], s["uv2"])
    l2 = camera.epipolar_lines(F, s["uv1"], which=2)
    x2 = np.hstack([s["uv2"], np.ones((s["uv2"].shape[0], 1))])
    assert np.abs((x2 * l2).sum(1)).max() < 1e-6         # points lie on their lines
    assert np.allclose(np.hypot(l2[:, 0], l2[:, 1]), 1.0)  # normalized


def test_recover_pose_from_essential():
    s = _scene()
    E = camera.essential_matrix(s["uv1"], s["uv2"], s["K"])
    R, t, mask = camera.recover_pose(E, s["uv1"], s["uv2"], s["K"])
    assert mask.mean() > 0.9                              # most points in front
    assert np.allclose(R, s["R"], atol=1e-3)
    # t is recovered up to positive scale -> compare unit directions
    assert np.allclose(t, s["t"] / np.linalg.norm(s["t"]), atol=1e-3)


def test_recover_pose_rejects_degenerate_pair():
    """Zero baseline (pure rotation) leaves cheirality with nothing to decide:
    all four candidates put 0 points in front, so the failure must be raised, not
    papered over with an arbitrary pose and an all-False mask."""
    s = _scene(seed=0)
    uv2, _ = camera.project_points(s["Xw"], s["K"], s["R"], np.zeros(3))
    E = camera.essential_matrix(s["uv1"], uv2, s["K"])
    with pytest.raises(ValueError, match="degenerate correspondences"):
        camera.recover_pose(E, s["uv1"], uv2, s["K"])


def test_essential_from_fundamental_matches_direct():
    s = _scene()
    F = camera.fundamental_matrix(s["uv1"], s["uv2"])
    E1 = camera.essential_from_fundamental(F, s["K"])
    E2 = camera.essential_matrix(s["uv1"], s["uv2"], s["K"])
    # equal up to scale and sign -> normalize by Frobenius norm and align sign
    E1 = E1 / np.linalg.norm(E1)
    E2 = E2 / np.linalg.norm(E2)
    diff = min(np.linalg.norm(E1 - E2), np.linalg.norm(E1 + E2))
    assert diff < 1e-3


@pytest.mark.parametrize("dist", [
    [0.1, -0.05, 0.0, 0.0],
    [-0.2, 0.1, 0.001, -0.002],
    [0.15, -0.03, 0.0005, 0.0008, 0.01],
])
def test_distort_undistort_roundtrip(dist):
    K = camera.intrinsic_matrix(500.0, 500.0, 320.0, 240.0)
    rng = np.random.default_rng(3)
    uv = rng.uniform([40, 40], [600, 440], (200, 2))
    dd = camera.distort_points(uv, K, dist)
    back = camera.undistort_points(dd, K, dist, iters=20)
    assert np.allclose(back, uv, atol=1e-3)


@pytest.mark.parametrize("dist", [
    [0.20, 0.05, 0.0, 0.0, 0.0],       # barrel
    [-0.15, 0.02, 0.0, 0.0, 0.0],      # pincushion
    [0.10, 0.0, 0.010, 0.008, 0.0],    # tangential
])
def test_undistort_image_inverts_distort_image_on_a_smooth_scene(dist):
    """画像ドメインの往復: 滑らかな像を歪ませて戻すと、内部は元に一致する
    (縁は remap の外挿で崩れるので内側で見る。二重双線形のボケだけが残差)。"""
    h, w = 160, 160
    yy, xx = np.mgrid[0:h, 0:w]
    img = 0.5 + 0.5 * np.sin(xx / 25.0) * np.cos(yy / 30.0)
    K = camera.intrinsic_matrix(150.0, 150.0, (w - 1) / 2, (h - 1) / 2)
    d = camera.distort_image(img, K, dist)
    back = camera.undistort_image(d, K, dist)
    assert d.shape == img.shape and back.shape == img.shape
    c = (slice(25, h - 25), slice(25, w - 25))
    assert np.abs(back[c] - img[c]).mean() < 1e-3            # 内部は厳密に近い(残差は二重双線形のボケ)
    assert np.abs(d[c] - img[c]).mean() > 2e-3               # 歪みは実際に効いている


def test_undistort_image_field_matches_the_point_model_exactly():
    """画像の remap 場は距離ごとに distort_points と厳密一致(絵にする前の数式が正しい)。"""
    h, w = 80, 100
    K = camera.intrinsic_matrix(90.0, 90.0, (w - 1) / 2, (h - 1) / 2)
    dist = [0.2, 0.05, 0.001, 0.0, 0.0]
    fx, fy = camera._distortion_field((h, w), K, dist, forward=False)
    for (x, y) in [(70, 60), (10, 5), (50, 40)]:             # 格子の整数座標(index と一致)
        src = camera.distort_points(np.array([[float(x), float(y)]]), K, dist)[0]
        assert abs((x - fx[y, x]) - src[0]) < 1e-9
        assert abs((y - fy[y, x]) - src[1]) < 1e-9


def test_undistort_image_handles_colour_and_leaves_a_zero_distortion_image_unchanged():
    h, w = 48, 64
    rng = np.random.default_rng(0)
    img = rng.random((h, w, 3))
    K = camera.intrinsic_matrix(70.0, 70.0, (w - 1) / 2, (h - 1) / 2)
    out = camera.undistort_image(img, K, [0.1, 0.02, 0.0, 0.0, 0.0])
    assert out.shape == img.shape
    # 歪み係数がゼロなら恒等(縁も含めほぼ元のまま)
    same = camera.undistort_image(img, K, [0.0, 0.0, 0.0, 0.0, 0.0])
    assert np.abs(same - img).max() < 1e-6


def test_stereo_rectify_identity_for_rectified_pair():
    K = camera.intrinsic_matrix(600.0, 600.0, 320.0, 240.0)
    R = np.eye(3)
    t = np.array([-1.0, 0.0, 0.0])                       # pure horizontal baseline
    R1, R2, Knew = camera.stereo_rectify(K, K, R, t)
    assert np.allclose(R1, np.eye(3), atol=1e-9)
    assert np.allclose(R2, np.eye(3), atol=1e-9)
    assert np.allclose(Knew, K)


def test_stereo_rectify_row_aligns_general_pair():
    s = _scene(seed=2)
    K = s["K"]
    R1, R2, Knew = camera.stereo_rectify(K, K, s["R"], s["t"])
    H1 = Knew @ R1 @ np.linalg.inv(K)
    H2 = Knew @ R2 @ np.linalg.inv(K)

    def warp(uv, H):
        x = np.hstack([uv, np.ones((uv.shape[0], 1))]) @ H.T
        return x[:, :2] / x[:, 2:3]

    r1 = warp(s["uv1"], H1)
    r2 = warp(s["uv2"], H2)
    # corresponding points share the same rectified row (horizontal epipolar lines)
    assert np.abs(r1[:, 1] - r2[:, 1]).max() < 1e-6


def _straight_line_grid(K, dist, extent=(30, 482), n_lines=7, pts_per_line=40):
    """本来まっすぐな水平・垂直線を格子状に作り distort_points で歪ませて返す。
    extent は線を張る画素範囲(estimate と像の geometry を揃えるため可変)。"""
    lo, hi = extent
    span = np.linspace(lo, hi, pts_per_line)
    at = np.linspace(lo + (hi - lo) * 0.08, hi - (hi - lo) * 0.08, n_lines)
    lines = []
    for yy in at:
        lines.append(camera.distort_points(np.column_stack([span, np.full_like(span, yy)]), K, dist))
    for xx in at:
        lines.append(camera.distort_points(np.column_stack([np.full_like(span, xx), span]), K, dist))
    return lines


def _straightness_rms(lines, K, dist):
    s, n = 0.0, 0
    for p in lines:
        u = camera.undistort_points(p, K, dist)
        d = u - u.mean(0)
        _, sv, _ = np.linalg.svd(d, full_matrices=False)
        s += sv[1] ** 2
        n += len(p)
    return (s / n) ** 0.5


@pytest.mark.parametrize("dist", [
    [-0.28, 0.09, 0.0, 0.0, 0.0],                            # barrel
    [0.15, -0.04, 0.0, 0.0, 0.0],                            # pincushion
])
def test_estimate_distortion_recovers_radial_from_straight_lines(dist):
    w = h = 512
    K = camera.intrinsic_matrix(0.9 * w, 0.9 * w, (w - 1) / 2, (h - 1) / 2)
    lines = _straight_line_grid(K, dist)
    est = camera.estimate_distortion(lines, K, radial=2, tangential=False)
    # clean synthetic lines: the exact inverse straightens them, so recovery is
    # to machine precision (this is a self-consistency check, not a field-accuracy claim).
    assert np.allclose(est[:2], dist[:2], atol=1e-6)
    assert np.allclose(est[2:], 0.0, atol=1e-9)
    # and the estimate collapses the bend that dist=0 leaves behind
    assert _straightness_rms(lines, K, est) < 1e-6 < _straightness_rms(lines, K, np.zeros(5))


def test_estimate_distortion_recovers_tangential():
    w = h = 512
    K = camera.intrinsic_matrix(0.9 * w, 0.9 * w, (w - 1) / 2, (h - 1) / 2)
    dist = [-0.2, 0.05, 0.002, -0.0015, 0.0]
    lines = _straight_line_grid(K, dist)
    est = camera.estimate_distortion(lines, K, radial=2, tangential=True)
    assert np.allclose(est, dist, atol=1e-5)


def test_estimate_distortion_chains_into_undistort_image():
    # the whole point: the estimated dist is what undistort_image consumes.
    w = h = 160
    K = camera.intrinsic_matrix(150.0, 150.0, (w - 1) / 2, (h - 1) / 2)
    true_dist = [-0.18, 0.03, 0.0, 0.0, 0.0]
    lines = _straight_line_grid(K, true_dist, extent=(10, w - 10))
    est = camera.estimate_distortion(lines, K, radial=2, tangential=False)
    # a smooth scene (as the round-trip test uses): random noise does not survive
    # a double bilinear resample, so the interior residual would be meaningless there.
    yy, xx = np.mgrid[0:h, 0:w]
    img = 0.5 + 0.5 * np.sin(xx / 25.0) * np.cos(yy / 30.0)
    # distort then undistort with the *estimated* coefficients recovers the interior
    distorted = camera.distort_image(img, K, true_dist)
    back = camera.undistort_image(distorted, K, est)
    inner = (slice(40, h - 40), slice(40, w - 40))
    assert np.abs(back[inner] - img[inner]).mean() < 5e-3


def test_estimate_distortion_degrades_gracefully_with_noise():
    w = h = 512
    K = camera.intrinsic_matrix(0.9 * w, 0.9 * w, (w - 1) / 2, (h - 1) / 2)
    dist = [-0.28, 0.09, 0.0, 0.0, 0.0]
    rng = np.random.default_rng(1)
    lines = [ln + rng.normal(0, 0.3, ln.shape) for ln in _straight_line_grid(K, dist)]
    est = camera.estimate_distortion(lines, K, radial=2, tangential=False)
    # 0.3 px point noise: k1 stays within a few percent (k2, higher order, is looser)
    assert abs(est[0] - dist[0]) / abs(dist[0]) < 0.05


def test_estimate_distortion_fail_closed():
    K = camera.intrinsic_matrix(500.0, 500.0, 256.0, 256.0)
    with pytest.raises(ValueError, match=r">= 2 lines"):
        camera.estimate_distortion([np.zeros((40, 2))], K)
    with pytest.raises(ValueError, match=r">= 3"):
        camera.estimate_distortion([np.zeros((2, 2)), np.zeros((40, 2))], K)
    with pytest.raises(ValueError, match=r"radial must be"):
        camera.estimate_distortion([np.zeros((40, 2))] * 2, K, radial=4)


def _project_plane(obj_xy, K, rvec, t):
    R = camera.rodrigues(rvec)
    Rt = np.column_stack([R[:, 0], R[:, 1], t])
    hom = np.column_stack([obj_xy, np.ones(len(obj_xy))])
    x = (K @ Rt @ hom.T).T
    return (x[:, :2] / x[:, 2:3])[:, ::-1]                   # -> (row, col)


def test_camera_calibration_recovers_K_via_facade():
    import fullseye as fs
    K_true = fs.intrinsic_matrix(600.0, 600.0, 320.0, 240.0)
    gx, gy = np.meshgrid(np.arange(7), np.arange(6))
    obj = np.column_stack([gx.ravel().astype(float), gy.ravel().astype(float)])
    rng = np.random.default_rng(0)
    views = [_project_plane(obj, K_true, rng.uniform(-0.4, 0.4, 3),
                            [rng.uniform(-1, 1), rng.uniform(-1, 1), 8.0]) for _ in range(6)]
    res = fs.camera_calibration(obj, views)
    for key, tru in [("fx", 600.0), ("fy", 600.0), ("cx", 320.0), ("cy", 240.0)]:
        assert abs(res[key] - tru) < 1.0
    assert res["orientation_rank_ratio"] > 1e-8


def test_camera_calibration_fail_closed_via_facade():
    import fullseye as fs
    K_true = fs.intrinsic_matrix(600.0, 600.0, 320.0, 240.0)
    gx, gy = np.meshgrid(np.arange(7), np.arange(6))
    obj = np.column_stack([gx.ravel().astype(float), gy.ravel().astype(float)])
    rng = np.random.default_rng(1)
    flat = [_project_plane(obj, K_true, [0.0, 0.0, rng.uniform(-0.02, 0.02)],
                           [rng.uniform(-1, 1), rng.uniform(-1, 1), 8.0]) for _ in range(6)]
    with pytest.raises(ValueError, match=r"degenerate|tilt"):
        fs.camera_calibration(obj, flat)
    with pytest.raises(ValueError, match=r">= 3 views"):
        fs.camera_calibration(obj, flat[:2])
