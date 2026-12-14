"""match3d(3D マッチング・マトリクス)テスト。data 構造 × 2D 手法 × 変換。

位相相関(FFT)/ 形状ベース(勾配方向=輪郭マッチング、コントラスト不変)/ splat 変換 /
点群 NCC。GPU 速度は docs/BENCH_VS_OPENCV 系で別途(phase 18-28× / shape 68-89× vs CPU)。
device 非依存。torch 不在なら skip。
"""
import numpy as np
import pytest

import match3d as X

from conftest import requires_backend

HAS = X._HAS_TORCH
skip = pytest.mark.skipif(not HAS, reason="torch 不在")


def test_moment_axes_validates_weight_contract_but_keeps_zero_sum_nan():
    points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [10.0, 0.0, 0.0]])
    with pytest.raises(ValueError, match="non-negative"):
        X.moment_axes(points, [2.0, -1.0, 0.0])
    with pytest.raises(ValueError, match="finite"):
        X.moment_axes(points, [1.0, np.inf, 1.0])
    with pytest.raises(ValueError, match="same length"):
        X.moment_axes(points, [1.0, 1.0])
    with np.errstate(all="ignore"):
        centroid, axes, eigvals = X.moment_axes(points, [0.0, 0.0, 0.0])
    assert np.isnan(centroid).all() and np.isnan(axes).all() and np.isnan(eigvals).all()


def test_moment_axes_accepts_zero_weight_and_unweighted_points():
    points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [10.0, 0.0, 0.0]])
    weighted = X.moment_axes(points, [1.0, 0.0, 1.0])[0]
    unweighted = X.moment_axes(points)[0]
    assert np.allclose(weighted, [5.0, 0.0, 0.0])
    assert np.allclose(unweighted, [11.0 / 3.0, 0.0, 0.0])


@pytest.mark.parametrize("points", [
    np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]]),
    np.zeros((3, 4)),
    np.array([[0.0, 0.0, np.nan]]),
])
def test_moment_axes_and_match_pca_reject_non_3d_clouds(points):
    valid = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    with pytest.raises(ValueError, match=r"finite \(N, 3\) cloud"):
        X.moment_axes(points)
    with pytest.raises(ValueError, match=r"finite \(N, 3\) cloud"):
        X.match_pca(points, valid)
    with pytest.raises(ValueError, match=r"finite \(N, 3\) cloud"):
        X.match_pca(valid, points)


@skip
def test_phase_corr_recovers_shift():
    a = np.random.default_rng(0).random((32, 32, 32))
    s = (5, -3, 7)
    b = np.roll(a, s, axis=(0, 1, 2))
    sh = X.match_phase_3d(a, b, "cpu")
    assert tuple(-x for x in sh) == s or sh == s          # 符号規約差は許容


@skip
def test_shape_based_contrast_invariant():
    """勾配方向マッチングは弱コントラスト(0.4×)でも定位する = 強度不変。"""
    z, y, x = np.ogrid[-4:5, -4:5, -4:5]
    T = np.exp(-(x * x + y * y + z * z) / 8.0)
    rng = np.random.default_rng(1)
    scene = rng.random((48, 48, 48)) * 0.3
    d, h, w = 30, 12, 22
    scene[d - 4:d + 5, h - 4:h + 5, w - 4:w + 5] += 0.4 * T
    r = X.match_shape_3d(np.clip(scene, 0, 1), T, "cpu", mc=0.02)
    assert abs(r[1] - d) + abs(r[2] - h) + abs(r[3] - w) < 1.5


@skip
def test_gaussians_to_voxel_peaks_at_means():
    means = np.array([[0.3, 0.5, 0.7]])
    vol = X.gaussians_to_voxel(means, [0.03], [1.0], 32,
                               (np.zeros(3), np.ones(3)), "cpu")
    pk = np.unravel_index(np.argmax(vol), vol.shape)
    exp = tuple(int(m * 31) for m in means[0])
    assert sum(abs(p - e) for p, e in zip(pk, exp)) <= 2


@skip
def test_points_to_voxel_and_mip():
    rng = np.random.default_rng(2)
    pts = rng.random((500, 3))
    vol = X.points_to_voxel(pts, 24, (np.zeros(3), np.ones(3)), "cpu")
    assert vol.shape == (24, 24, 24) and vol.sum() > 0
    mips = X.voxel_to_mips(vol)
    assert len(mips) == 3 and all(m.shape == (24, 24) for m in mips)


def test_voxel_to_mips_rejects_ambiguous_dimensions_and_keeps_rgb_channels():
    """MIP input shapes fail closed / 曖昧な次元を拒否し RGB はチャンネル別に投影する。"""
    invalid = (
        np.zeros((2, 3, 4, 5)),
        np.zeros((1, 2, 3, 4)),
        np.zeros((2, 3, 4, 3, 1)),
        np.zeros((2, 3)),
        np.zeros((0, 3, 4)),
    )
    for value in invalid:
        with pytest.raises(ValueError, match=r"voxel_to_mips.*shape"):
            X.voxel_to_mips(value)

    single = X.voxel_to_mips(np.zeros((1, 3, 4)))
    assert [item.shape for item in single] == [(3, 4), (1, 4), (1, 3)]

    singleton_channel = X.voxel_to_mips(np.zeros((2, 3, 4, 1)))
    assert [item.shape for item in singleton_channel] == [(3, 4, 1), (2, 4, 1), (2, 3, 1)]

    rgb = np.arange(2 * 3 * 4 * 3, dtype=np.float64).reshape(2, 3, 4, 3)
    got = X.voxel_to_mips(rgb)
    assert len(got) == 3
    expected = [rgb.max(axis=0), rgb.max(axis=1), rgb.max(axis=2)]
    assert all(np.array_equal(actual, wanted) for actual, wanted in zip(got, expected))


def test_match_mip_2d_rejects_non_3d_scene_or_model():
    """2-D MIP matching names bad volumes / 2-D MIP マッチングは不正な体積を名指しで拒否する。"""
    scene = np.zeros((4, 5, 6))
    for model in (np.zeros((2, 3, 4, 1)), np.zeros((2, 3, 4, 3)), np.zeros((1, 2, 3, 4))):
        with pytest.raises(ValueError, match=r"match_mip_2d: model_vol.*3-D"):
            X.match_mip_2d(scene, model)
    with pytest.raises(ValueError, match=r"match_mip_2d: scene_vol.*3-D"):
        X.match_mip_2d(np.zeros((2, 3, 4, 1)), scene)
    with pytest.raises(ValueError, match=r"match_mip_2d: scene_vol.*3-D"):
        X.match_mip_2d(np.zeros((2, 3, 4, 1)), np.zeros((2, 3, 4, 1)))


@skip
def test_pca_recovers_rotation():
    """異方性雲を既知の回転+並進 → PCA 主軸整列で復元(残差≈0)。回転を扱う列。"""
    rng = np.random.default_rng(0)
    model = rng.normal(0, 1, (800, 3)) * np.array([3.0, 1.0, 0.4])
    th, th2 = 0.6, 0.3
    Rz = np.array([[np.cos(th), -np.sin(th), 0], [np.sin(th), np.cos(th), 0], [0, 0, 1]])
    Ry = np.array([[np.cos(th2), 0, np.sin(th2)], [0, 1, 0], [-np.sin(th2), 0, np.cos(th2)]])
    Rt = Rz @ Ry
    scene = (Rt @ model.T).T + np.array([2.0, 1.0, -1.0])
    R, t = X.match_pca(scene, model)
    resid = np.mean(np.linalg.norm(scene - ((R @ model.T).T + t), axis=1))
    assert resid < 0.05


@skip
def test_mip_2d_locates():
    """MIP 投影 → 2D NCC で 3D 位置を冗長推定(変換=直交 MIP、次元削減)。"""
    z, y, x = np.ogrid[-4:5, -4:5, -4:5]
    T = np.exp(-(x * x + y * y + z * z) / 8.0)
    N = 48
    rng = np.random.default_rng(1)
    scene = rng.random((N, N, N)) * 0.2
    d, h, w = 30, 14, 20
    scene[d - 4:d + 5, h - 4:h + 5, w - 4:w + 5] += T
    mvol = np.zeros((N, N, N))
    mvol[N // 2 - 4:N // 2 + 5, N // 2 - 4:N // 2 + 5, N // 2 - 4:N // 2 + 5] = T
    pos = X.match_mip_2d(np.clip(scene, 0, 1), mvol, "cpu")
    assert abs(pos[0] - d) + abs(pos[1] - h) + abs(pos[2] - w) < 2


@skip
def test_chamfer_robust_to_occlusion():
    """chamfer/距離場: 球殻テンプレで定位。テンプレ半分遮蔽でも定位(部分・遮蔽頑健)。"""
    z, y, x = np.ogrid[-6:7, -6:7, -6:7]
    rr = np.sqrt(x * x + y * y + z * z)
    T = (np.abs(rr - 4) < 1.2).astype(float)
    N = 56
    rng = np.random.default_rng(0)
    scene = rng.random((N, N, N)) * 0.15
    d, h, w = 34, 18, 26
    scene[d - 6:d + 7, h - 6:h + 7, w - 6:w + 7] += T
    scene = np.clip(scene, 0, 1)
    r = X.match_chamfer_3d(scene, T, "cpu", thr=0.3)
    assert abs(r[1] - d) + abs(r[2] - h) + abs(r[3] - w) <= 1
    Tp = T.copy(); Tp[:, :, 7:] = 0                       # 半分遮蔽
    r2 = X.match_chamfer_3d(scene, Tp, "cpu", thr=0.3)
    assert abs(r2[1] - d) + abs(r2[2] - h) + abs(r2[3] - w) <= 2


def _box(center, sz):
    c = np.array(center, float); s = np.array(sz, float) / 2
    v = np.array([[cx, cy, cz]
                  for cx in (c[0] - s[0], c[0] + s[0])
                  for cy in (c[1] - s[1], c[1] + s[1])
                  for cz in (c[2] - s[2], c[2] + s[2])])
    f = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                  [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    return v, f


@skip
def test_mesh_to_voxel_matches_translation():
    """mesh 行を接続: box を voxelize → 平行移動を phase-corr で復元。"""
    b = (np.zeros(3), np.ones(3))
    v1, f = _box([0.4, 0.5, 0.5], [0.3, 0.15, 0.15])
    v2, _ = _box([0.5, 0.55, 0.45], [0.3, 0.15, 0.15])
    vol1 = X.mesh_to_voxel(v1, f, 40, b)
    vol2 = X.mesh_to_voxel(v2, f, 40, b)
    sh = tuple(-x for x in X.match_phase_3d(vol1, vol2, "cpu"))
    true = tuple(int(round((c2 - c1) * 39))
                 for c1, c2 in zip([0.4, 0.5, 0.5], [0.5, 0.55, 0.45]))
    assert sum(abs(a - t) for a, t in zip(sh, true)) <= 2


@pytest.mark.parametrize("faces", [
    np.array([[-1, 0, 1]]), np.array([[3.5, 0.0, 1.0]]),
    np.array([[0, 1]]), np.array([[0, 1, 4]]),
])
def test_mesh_sampling_rejects_invalid_face_indices_before_indexing(faces):
    vertices = np.array([[0.0, 0.0, 0.0], [3.0, 0.0, 0.0],
                         [0.0, 2.0, 0.0], [0.0, 0.0, 4.0]])
    with pytest.raises(ValueError, match="faces|face index"):
        X.mesh_to_points(vertices, faces, samples=8, seed=17)
    with pytest.raises(ValueError, match="faces|face index"):
        X.mesh_to_voxel(vertices, faces, size=6,
                        bounds=(np.zeros(3), np.full(3, 4.0)), samples=8, smooth=0.0)


def test_mesh_to_points_keeps_fixed_seed_samples_for_valid_faces():
    vertices = np.array([[0.0, 0.0, 0.0], [3.0, 0.0, 0.0],
                         [0.0, 2.0, 0.0], [0.0, 0.0, 4.0]])
    actual = X.mesh_to_points(vertices, np.array([[3, 0, 1]]), samples=8, seed=17)
    expected = np.array([
        [1.2973805605546662, 0.0, 1.2157027346469245],
        [1.8280204111353104, 0.0, 1.5014808254327399],
        [0.02077973854280468, 0.0, 2.95613002677237],
        [0.5372516217397036, 0.0, 0.8670810860913414],
        [0.49476664057918707, 0.0, 3.0053643671458445],
        [1.6141262713984075, 0.0, 1.8388863618273628],
        [1.2989891513181222, 0.0, 1.5973989629119858],
        [1.3557276715114552, 0.0, 2.045253673982094],
    ])
    np.testing.assert_allclose(actual, expected, rtol=0.0, atol=1e-15)


@skip
def test_depth_to_points_backprojection():
    """depth 行を接続: 傾き平面の逆投影が妥当な point cloud を出す。"""
    H = W = 64
    yy, xx = np.mgrid[0:H, 0:W]
    depth = 0.5 + 0.3 * (xx / W)
    pts = X.depth_to_points(depth, fx=50, fy=50, cx=W / 2, cy=H / 2)
    assert len(pts) == H * W
    assert 0.49 < pts[:, 2].min() < 0.51 and 0.79 < pts[:, 2].max() < 0.81


@skip
def test_points_ncc_locates_cluster():
    """構造ある点群: 疎な背景 + 既知位置の密クラスタ。model=クラスタ点で定位。"""
    rng = np.random.default_rng(3)
    bg = rng.random((1500, 3))
    c = np.array([0.65, 0.35, 0.55])
    cluster = c + rng.normal(0, 0.03, (400, 3))
    scene = np.vstack([bg, cluster])
    res = X.match_points_ncc(scene, cluster, 32, (np.zeros(3), np.ones(3)), "cpu")
    # 復元位置(voxel)を [0,1] へ戻して真のクラスタ中心と比較
    pos01 = np.array(res[1:]) / 31.0
    assert np.linalg.norm(pos01 - c) < 0.12


def _has_scipy():
    try:
        import scipy  # noqa: F401
        return True
    except Exception:
        return False


need_scipy = pytest.mark.skipif(not _has_scipy(), reason="scipy 不在")


def _blob3(N, seed):
    rng = np.random.default_rng(seed)
    v = np.zeros((N, N, N), np.float32)
    zz, yy, xx = np.mgrid[0:N, 0:N, 0:N]
    for _ in range(5):
        c = rng.uniform(0.3, 0.7, 3) * N
        r = rng.uniform(3, 7, 3)
        v += np.exp(-(((zz - c[0]) / r[0]) ** 2 + ((yy - c[1]) / r[1]) ** 2
                      + ((xx - c[2]) / r[2]) ** 2))
    return v


@skip
@need_scipy
def test_logpolar_recovers_z_rotation():
    """Fourier-Mellin(log-polar × 位相相関)が z 軸回転を coarse 復元。回転+スケール列。"""
    from scipy import ndimage
    N = 48
    errs = []
    for ang in (10, 20, -15, -25):
        base = _blob3(N, 7)
        rot = ndimage.rotate(base, ang, axes=(1, 2), reshape=False, order=1)
        rec, _ = X.match_logpolar_z(base, rot, "cpu")
        errs.append(abs(rec - ang))
    assert max(errs) < 7.0                                # coarse 推定器(±45/90°別名は避ける)


@skip
@need_scipy
def test_logpolar_recovers_scale():
    """等方スケールを log-polar の rho シフトから復元(~10% 過小の中央ローブ偏りは許容)。"""
    from scipy import ndimage
    N = 48
    base = _blob3(N, 3)
    z = ndimage.zoom(base, 1.3, order=1)
    out = np.zeros((N, N, N), np.float32)
    o = (z.shape[0] - N) // 2
    out = z[o:o + N, o:o + N, o:o + N]
    _, s = X.match_logpolar_z(base, out, "cpu")
    assert abs(s - 1.3) / 1.3 < 0.15                      # coarse スケール


@skip
@need_scipy
def test_edt_jfa_exact_vs_scipy():
    """jump-flooding EDT が scipy EDT と厳密一致(chamfer 全 GPU 化の土台)。"""
    from scipy import ndimage
    for N, seed in ((32, 0), (40, 1), (72, 2)):        # 72>64: JFA+2 が大 N でも厳密
        rng = np.random.default_rng(seed)
        se = rng.random((N, N, N)) < 0.01
        se[0, 0, 0] = True
        dj = X.edt_jfa(se, "cpu").cpu().numpy()
        ds = ndimage.distance_transform_edt(~se)
        assert np.abs(dj - ds).max() < 1e-4


@skip
@need_scipy
def test_chamfer_jfa_matches_scipy_localization():
    """chamfer の edt='jfa'(全 GPU)が edt='scipy' と同一定位。"""
    z, y, x = np.ogrid[-6:7, -6:7, -6:7]
    rr = np.sqrt(x * x + y * y + z * z)
    T = (np.abs(rr - 4) < 1.2).astype(float)
    N = 56
    rng = np.random.default_rng(0)
    scene = rng.random((N, N, N)) * 0.15
    d, h, w = 34, 18, 26
    scene[d - 6:d + 7, h - 6:h + 7, w - 6:w + 7] += T
    scene = np.clip(scene, 0, 1)
    r1 = X.match_chamfer_3d(scene, T, "cpu", edt="scipy")
    r2 = X.match_chamfer_3d(scene, T, "cpu", edt="jfa")
    assert abs(r1[1] - r2[1]) + abs(r1[2] - r2[2]) + abs(r1[3] - r2[3]) == 0
    assert abs(r2[1] - d) + abs(r2[2] - h) + abs(r2[3] - w) <= 1


def _shell_template(rad=3.5, half=1.0, r=5):
    z, y, x = np.ogrid[-r:r + 1, -r:r + 1, -r:r + 1]
    rr = np.sqrt(x * x + y * y + z * z)
    return (np.abs(rr - rad) < half).astype(float)


@skip
def test_hough_multi_instance():
    """generalized Hough 3D: 投票 accumulator の NMS で **複数インスタンス**を検出。"""
    T = _shell_template()
    N = 64
    rng = np.random.default_rng(0)
    scene = rng.random((N, N, N)) * 0.1
    locs = [(20, 18, 22), (44, 40, 38)]
    for (d, h, w) in locs:
        scene[d - 5:d + 6, h - 5:h + 6, w - 5:w + 6] += T
    scene = np.clip(scene, 0, 1)
    ps = X.match_hough_3d(scene, T, "cpu", topk=2, nms=6)
    found = sum(any(abs(p[1] - d) + abs(p[2] - h) + abs(p[3] - w) <= 2 for p in ps)
                for (d, h, w) in locs)
    assert found == 2                                    # 両インスタンス検出


@skip
def test_hough_robust_to_occlusion():
    """Hough 投票は欠けたエッジがピークを下げるだけ = 半分遮蔽でも定位(頑健)。"""
    T = _shell_template()
    N = 64
    rng = np.random.default_rng(1)
    scene = rng.random((N, N, N)) * 0.1
    d, h, w = 30, 28, 34
    scene[d - 5:d + 6, h - 5:h + 6, w - 5:w + 6] += T
    scene = np.clip(scene, 0, 1)
    Tocc = T.copy(); Tocc[:, :, 6:] = 0                  # 半分遮蔽
    p = X.match_hough_3d(scene, Tocc, "cpu", topk=1)
    assert abs(p[0][1] - d) + abs(p[0][2] - h) + abs(p[0][3] - w) <= 2


@skip
def test_curvature_shape_index_sphere_vs_cylinder():
    """線→面リフト: shape index が球=cap(≈+1)・円柱=ridge(≈+0.5)を正しく分類。"""
    N = 48; c = N // 2
    zz, yy, xx = np.mgrid[0:N, 0:N, 0:N]
    r = np.sqrt((zz - c) ** 2 + (yy - c) ** 2 + (xx - c) ** 2)
    sphere = 1 / (1 + np.exp((r - 12) / 1.5))
    S, _, _, _ = X.curvature_maps(sphere, "cpu", mc=3.125e-4)
    Ss = S.cpu().numpy()[np.abs(r - 12) < 1.5]
    assert abs(Ss.mean() - 1.0) < 0.1                    # 球殻 = cap
    rc = np.sqrt((yy - c) ** 2 + (xx - c) ** 2)
    cyl = 1 / (1 + np.exp((rc - 10) / 1.5))
    S2, _, _, _ = X.curvature_maps(cyl, "cpu", mc=3.125e-4)
    Sc = S2.cpu().numpy()[(np.abs(rc - 10) < 1.5) & (np.abs(zz - c) < 12)]
    assert abs(Sc.mean() - 0.5) < 0.1                    # 円柱 = ridge


@skip
def test_curvature_matches_by_shape_not_intensity():
    """曲率マッチングは強度でなく形状で一致 = 同強度の球/円柱から球を選ぶ。"""
    ct = 8
    zt, yt, xt = np.mgrid[0:2 * ct + 1, 0:2 * ct + 1, 0:2 * ct + 1]
    rt = np.sqrt((zt - ct) ** 2 + (yt - ct) ** 2 + (xt - ct) ** 2)
    Tsph = 1 / (1 + np.exp((rt - 5) / 1.2))
    Ns = 56
    sc = np.zeros((Ns, Ns, Ns))
    Z, Y, Xx = np.mgrid[0:Ns, 0:Ns, 0:Ns]
    ra = np.sqrt((Z - 16) ** 2 + (Y - 16) ** 2 + (Xx - 16) ** 2)
    sc += 1 / (1 + np.exp((ra - 5) / 1.2))               # 球 A
    rcB = np.sqrt((Y - 40) ** 2 + (Xx - 40) ** 2)
    sc += 1 / (1 + np.exp((rcB - 5) / 1.2)) * (np.abs(Z - 40) < 6)   # 円柱 B(同強度)
    r = X.match_curvature_3d(np.clip(sc, 0, 1), Tsph, "cpu", mc=3.125e-4)
    assert abs(r[1] - 16) + abs(r[2] - 16) + abs(r[3] - 16) <= 3     # 球を選ぶ


@skip
def test_hough_plane_detects_normal_and_offset():
    """パラメトリック Hough: テンプレなしで平面 (法線 n, 距離 d) を検出。"""
    N = 48
    Z, Y, Xx = np.mgrid[0:N, 0:N, 0:N]
    ntrue = np.array([0.3, 0.5, 0.8]); ntrue /= np.linalg.norm(ntrue)
    dtrue = 25.0
    vol = 1 / (1 + np.exp((ntrue[0] * Z + ntrue[1] * Y + ntrue[2] * Xx - dtrue) / 1.0))
    nrm, dval, inl, tot = X.hough_plane_3d(vol, "cpu")
    assert abs(abs(np.dot(nrm, ntrue)) - 1.0) < 0.02     # 法線方向を復元
    assert abs(dval - dtrue) < 1.5                        # 距離(isosurface 位置)
    assert inl > 0.7 * tot                                # 大半が inlier


@skip
def test_hough_sphere_detects_center_and_radius():
    """パラメトリック Hough: テンプレなしで球 (中心 c, 半径 r) を検出。"""
    N = 48
    Z, Y, Xx = np.mgrid[0:N, 0:N, 0:N]
    ctrue = (24, 22, 26); rtrue = 9
    r = np.sqrt((Z - ctrue[0]) ** 2 + (Y - ctrue[1]) ** 2 + (Xx - ctrue[2]) ** 2)
    ball = (r < rtrue).astype(float)
    res = X.hough_sphere_3d(ball, "cpu", radii=range(5, 14))
    votes, rad, center = res
    assert abs(center[0] - ctrue[0]) + abs(center[1] - ctrue[1]) + abs(center[2] - ctrue[2]) <= 1
    assert abs(rad - rtrue) < 1.5                         # 半径(isosurface 位置)


@skip
@need_scipy
def test_sh_descriptor_rotation_invariant():
    """線→面リフト: 球面調和記述子が 3D 回転で不変・別形状は識別(rod vs sphere)。"""
    from scipy import ndimage
    N = 48; c = N // 2
    Z, Y, Xx = np.mgrid[0:N, 0:N, 0:N]
    rod = np.exp(-(((Z - c) / 12.0) ** 2 + ((Y - c) / 3.0) ** 2 + ((Xx - c) / 3.0) ** 2))
    sph = np.exp(-(((Z - c) / 7.0) ** 2 + ((Y - c) / 7.0) ** 2 + ((Xx - c) / 7.0) ** 2))
    rod_r = ndimage.rotate(rod, 40, axes=(1, 2), reshape=False, order=1)
    rod_r = ndimage.rotate(rod_r, 25, axes=(0, 2), reshape=False, order=1)
    inv = X.match_sh_descriptor(rod, rod_r)
    diff = X.match_sh_descriptor(rod, sph)
    assert inv > 0.98                                     # 回転不変
    assert inv - diff > 0.1                               # 別形状を識別


# ── 反復精緻化(粗推定 → Newton/GN/LM/ICP で高精度収束)──────────────────
def _blob4(N, seed):
    rng = np.random.default_rng(seed)
    v = np.zeros((N, N, N), np.float32)
    zz, yy, xx = np.mgrid[0:N, 0:N, 0:N]
    for _ in range(4):
        c = rng.uniform(0.35, 0.65, 3) * N; r = rng.uniform(4, 8, 3)
        v += np.exp(-(((zz - c[0]) / r[0]) ** 2 + ((yy - c[1]) / r[1]) ** 2
                      + ((xx - c[2]) / r[2]) ** 2))
    return v


@skip
def test_refine_peak_newton_subvoxel():
    """3D Newton サブボクセルピーク: 相互曲率のある異方性山を <0.05 voxel で回復。"""
    N = 40; mu = np.array([15.3, 20.7, 9.4])
    zz, yy, xx = np.mgrid[0:N, 0:N, 0:N]
    dz, dy, dx = zz - mu[0], yy - mu[1], xx - mu[2]
    q = (1.0 * dz * dz + 1.2 * dy * dy + 0.8 * dx * dx
         + 2 * 0.3 * dz * dy + 2 * 0.15 * dz * dx + 2 * 0.2 * dy * dx)
    score = np.exp(-q / 12.0)
    idx = np.unravel_index(np.argmax(score), score.shape)
    r = X.refine_peak_newton(score, idx)
    assert np.linalg.norm(r[1:] - mu) < 0.05


@skip
@need_scipy
def test_refine_translation_lk_subvoxel():
    """逆合成 Lucas-Kanade 並進: 既知サブボクセルずれを <0.1 voxel で回復。"""
    from scipy import ndimage
    base = _blob4(48, 7); off = np.array([0.37, -0.62, 0.28])
    shifted = ndimage.shift(base, off, order=3, mode="nearest")
    T = base[16:32, 16:32, 16:32]
    r = X.refine_translation_lk(shifted, T, [16, 16, 16])
    assert np.linalg.norm(r - (np.array([16, 16, 16]) + off)) < 0.1


@skip
@need_scipy
def test_refine_lm_translation_and_scale():
    """Levenberg-Marquardt: 並進を <0.05 voxel、かつ等方スケールを回復(規約=中心(Td-1)/2)。"""
    from scipy import ndimage
    base = _blob4(48, 7); off = np.array([0.37, -0.62, 0.28])
    shifted = ndimage.shift(base, off, order=3, mode="nearest")
    T = base[16:32, 16:32, 16:32]
    cen = np.array([16, 16, 16]) + (16 - 1) / 2.0 + off
    r = X.refine_lm(shifted, T, [23, 23, 23], scale=True)
    assert np.linalg.norm(np.array(r["pos"]) - cen) < 0.05
    big = ndimage.zoom(base, 1.05, order=3)
    o = (big.shape[0] - 48) // 2; big = big[o:o + 48, o:o + 48, o:o + 48]
    r2 = X.refine_lm(big, base[16:32, 16:32, 16:32], [23, 23, 23], scale=True)
    assert abs(r2["scale"] - 1.05) < 0.03                # スケール回復(COM は原理的に不可)


@skip
@need_scipy
def test_refine_rotation_z_gauss_newton():
    """Gauss-Newton z 軸回転: Fourier-Mellin の粗い初期(15°)を真値 17.3° へ <0.3° 収束。"""
    from scipy import ndimage
    base = _blob4(48, 3); ang = 17.3
    rot = ndimage.rotate(base, ang, axes=(1, 2), reshape=False, order=3)
    ra, _ = X.refine_rotation_z(rot, base, init_angle_deg=15.0)
    assert abs(ra - ang) < 0.3


@skip
@need_scipy
def test_icp_point2point_recovers_pose():
    """ICP 点-点(Kabsch/SVD): 既知 R,t で変換した点群を RMSE<1e-2 に精緻化。"""
    rng = np.random.default_rng(1)
    src = rng.random((800, 3)) * 20
    th = 0.15
    Rz = np.array([[np.cos(th), -np.sin(th), 0], [np.sin(th), np.cos(th), 0], [0, 0, 1]])
    dst = (Rz @ src.T).T + np.array([1.5, -2.0, 0.8])
    _, _, info = X.icp_point2point_3d(src, dst, iters=50)
    assert info["rmse"] < 1e-2


@skip
def test_icp_point2plane_recovers_pose():
    """ICP 点-面(Gauss-Newton): 表面点群を法線利用で RMSE<1e-2 に高速収束。"""
    rng = np.random.default_rng(2)
    u = rng.random(1500) * 2 * np.pi; v = rng.random(1500) * np.pi
    ctr = np.array([10.0, 10.0, 10.0])
    sph = np.stack([np.sin(v) * np.cos(u), np.sin(v) * np.sin(u), np.cos(v)], 1) * 8 + ctr
    nrm = sph - ctr; nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    th = 0.1
    Rz = np.array([[np.cos(th), -np.sin(th), 0], [np.sin(th), np.cos(th), 0], [0, 0, 1]])
    src = (Rz.T @ (sph - ctr).T).T + ctr - np.array([0.3, 0.2, 0.0])
    _, _, _, rmse, _ = X.icp_point2plane(src, sph, nrm, iters=30)
    assert rmse < 1e-2


@skip
@need_scipy
def test_scene_flow_recovers_motion():
    """scene flow(3D optical flow): 一様並進を密運動場で回復、拡大場で発散を検出。"""
    from scipy import ndimage
    N = 48
    rng = np.random.default_rng(0)
    base = np.zeros((N, N, N), np.float32)
    zz, yy, xx = np.mgrid[0:N, 0:N, 0:N]
    for _ in range(5):
        c = rng.uniform(0.3, 0.7, 3) * N; r = rng.uniform(4, 7, 3)
        base += np.exp(-(((zz - c[0]) / r[0]) ** 2 + ((yy - c[1]) / r[1]) ** 2
                         + ((xx - c[2]) / r[2]) ** 2))
    true = np.array([1.5, -2.0, 1.0])
    moved = ndimage.shift(base, true, order=3, mode="nearest")
    flow = X.scene_flow_lk(base, moved, "cpu")
    ctr = flow[:, 12:36, 12:36, 12:36].reshape(3, -1).mean(1)
    assert np.linalg.norm(ctr - true) < 0.2                # 密運動場で並進回復
    big = ndimage.zoom(base, 1.08, order=3)
    o = (big.shape[0] - N) // 2; big = big[o:o + N, o:o + N, o:o + N]
    flow2 = X.scene_flow_lk(base, big, "cpu")
    c = N / 2
    radial = flow2[0] * (zz - c) + flow2[1] * (yy - c) + flow2[2] * (xx - c)
    m = np.abs(zz - c) + np.abs(yy - c) + np.abs(xx - c) > 6
    assert radial[m].mean() > 0                            # 拡大=外向き発散


# ── データ形式の変換 + 3D モルフォロジー ────────────────────────────────
@skip
def test_signed_distance_field():
    """occupancy → SDF: 中心が最も負・表面で 0 交差・外側が正。"""
    N = 48; c = N // 2
    zz, yy, xx = np.mgrid[0:N, 0:N, 0:N]
    ball = (np.sqrt((zz - c) ** 2 + (yy - c) ** 2 + (xx - c) ** 2) < 12).astype(float)
    sdf = X.signed_distance_field(ball, "cpu")
    assert sdf[c, c, c] < -8                              # 中心=深い内側
    assert abs(sdf[c, c, c + 12]) < 2                     # 表面 ~0
    assert sdf[0, 0, 0] > 5                               # 端=外側
    assert np.array_equal(X.sdf_to_occupancy(sdf, 0.0), ball)   # 往復


@skip
@need_scipy
def test_estimate_point_normals_sphere():
    """点群法線の向き規約を SIGNED で検証(旧テストは np.abs が ~50% の符号反転を
    隠していた = match_pca と同型の「abs でコイン投げを隠す」パターン)。
    (a) viewpoint=センサ位置: 可視半球の法線は放射方向 = 視点向きに揃う(Hoppe/PCL)。
    (b) viewpoint=None: 全周球の法線は重心から外向き。"""
    rng = np.random.default_rng(1)
    u = rng.random(2000) * 2 * np.pi; v = rng.random(2000) * np.pi
    sph = np.stack([np.sin(v) * np.cos(u), np.sin(v) * np.sin(u), np.cos(v)], 1) * 8
    # (a) 単一視点スキャン: センサ (0,0,100) から見える上半球のみ
    upper = sph[sph[:, 2] > 0.5]
    nrm = X.estimate_point_normals(upper, k=20, viewpoint=np.array([0, 0, 100.0]))
    radial = upper / np.linalg.norm(upper, axis=1, keepdims=True)
    assert np.einsum("ni,ni->n", nrm, radial).mean() > 0.95       # signed: toward sensor
    # (b) 既定=重心基準: 全周球で外向き(signed)
    nrm2 = X.estimate_point_normals(sph, k=20)
    radial2 = sph / np.linalg.norm(sph, axis=1, keepdims=True)
    assert np.einsum("ni,ni->n", nrm2, radial2).mean() > 0.95     # signed: outward


@skip
def test_morph_gradient_extracts_boundary():
    """3D モルフォロジー勾配 = dilation-erosion が境界のみ抽出(内部は零)。"""
    N = 40; c = N // 2
    zz, yy, xx = np.mgrid[0:N, 0:N, 0:N]
    r = np.sqrt((zz - c) ** 2 + (yy - c) ** 2 + (xx - c) ** 2)
    ball = (r < 12).astype(float)
    grad = X.morph_gradient3d(ball, 1, "cpu")
    assert (grad > 0.5).sum() > 100                       # 境界に応答
    assert np.allclose(grad[r < 10], 0)                   # 内部は零


@skip
def test_morph_tophat_isolates_small_feature():
    """3D white top-hat が SE より小さい明構造を抽出、大構造内部は零。"""
    N = 40; c = N // 2
    zz, yy, xx = np.mgrid[0:N, 0:N, 0:N]
    big = (np.sqrt((zz - c) ** 2 + (yy - c) ** 2 + (xx - c) ** 2) < 12).astype(np.float32)
    big[8:11, 8:11, 8:11] += 1.0
    th = X.morph_tophat3d(big, 3, "cpu")
    assert th[9, 9, 9] > 0.5                              # 小突起を抽出
    assert abs(th[c, c, c]) < 0.1                         # 大球内部は零


# ── 幾何プリミティブ / メトロロジー(2点→線・3点→面/角度)──────────────
def test_geometry_angles_and_distances():
    """角度(3点/面/線-面)と距離(点-面/ねじれ線間)が閉形式で厳密。"""
    assert abs(X.angle_3points([1, 0, 0], [0, 0, 0], [0, 1, 0]) - 90) < 1e-6
    assert abs(X.angle_between_planes([0, 0, 1], [0, 1, 0]) - 90) < 1e-6
    assert abs(X.angle_line_plane([0, 0, 1], [0, 0, 1]) - 90) < 1e-6
    assert abs(X.distance_point_plane([1, 2, 3], [0, 0, 0], [0, 0, 1]) - 3) < 1e-6
    assert abs(X.distance_line_line([0, 0, 0], [1, 0, 0], [0, 0, 5], [0, 1, 0]) - 5) < 1e-6


def test_geometry_intersections():
    """交差: 直線∩平面 → 点、平面∩平面 → 直線。"""
    p = X.intersect_line_plane([0, 0, -5], [0, 0, 1], [0, 0, 0], [0, 0, 1])
    assert np.allclose(p, [0, 0, 0])
    pt, d = X.intersect_planes([0, 0, 0], [0, 0, 1], [0, 0, 0], [0, 1, 0])
    assert abs(abs(d[0]) - 1) < 1e-6 and abs(d[1]) < 1e-6 and abs(d[2]) < 1e-6   # ±x 方向


def test_geometry_fitting():
    """フィッティング: 球(中心/半径)・平面(法線/残差)・円を最小二乗で厳密回復。"""
    rng = np.random.default_rng(0)
    u = rng.random(500) * 2 * np.pi; v = rng.random(500) * np.pi
    sp = np.stack([np.sin(v) * np.cos(u), np.sin(v) * np.sin(u), np.cos(v)], 1) * 7 + np.array([3, 4, 5])
    c, r = X.fit_sphere_3d(sp)
    assert np.linalg.norm(c - [3, 4, 5]) < 1e-6 and abs(r - 7) < 1e-6
    P = rng.random((300, 2))
    pts = np.stack([P[:, 0], P[:, 1], 0.3 * P[:, 0] + 0.2 * P[:, 1] + 1], 1)
    _, n, resid = X.fit_plane_3d(pts)
    assert resid < 1e-6 and abs(abs(n @ _unit([0.3, 0.2, -1])) - 1) < 1e-6


def _unit(v):
    v = np.asarray(v, float); return v / np.linalg.norm(v)


# ── 曲面近似 / 曲座標系 / 光学 ──────────────────────────────────────────
def test_surface_fit_and_form_error():
    """曲面近似 z=f(x,y): 2次曲面の係数回復、平面度で局所バンプを form error に。"""
    H = W = 40
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    ztrue = 1.5 + 0.3 * xx - 0.2 * yy + 0.01 * xx * yy - 0.008 * xx ** 2 + 0.005 * yy ** 2
    m = X.fit_poly_surface(xx, yy, ztrue + np.random.default_rng(0).normal(0, 0.01, (H, W)), 2)
    assert m["rms"] < 0.02
    assert np.abs(X.eval_poly_surface(m, xx, yy) - ztrue).max() < 0.02
    flat = 0.2 * xx - 0.1 * yy + 3.0
    flat[18:22, 18:22] += 0.5
    r, rms, pv = X.surface_form_error(flat, degree=1)
    assert pv > 0.4 and abs(r[5, 5]) < 0.02                # バンプ検出・平坦部零


def test_polar_unwrap_and_zernike():
    """曲座標系: 極アンラップで角度周期を復元、Zernike で tilt を (1,±1) に。"""
    pytest.importorskip("torch", reason="polar_unwrap/fit_zernike are torch-backed")
    N = 64
    yy, xx = np.mgrid[0:N, 0:N]; c = N / 2
    ang = np.arctan2(yy - c, xx - c); rad = np.sqrt((yy - c) ** 2 + (xx - c) ** 2)
    ring = (np.abs(rad - 20) < 6) * (0.5 + 0.5 * np.sin(6 * ang))
    un = X.polar_unwrap(ring, ntheta=180, nr=40)
    prof = un[:, 20]
    assert np.argmax(np.abs(np.fft.rfft(prof - prof.mean()))) == 6   # 6 セクタ
    disk = xx - c
    coefs = X.fit_zernike(disk, n_max=4)
    top = max(coefs.items(), key=lambda kv: abs(kv[1]))[0]
    assert top in [(1, 1), (1, -1)]                        # tilt 項が支配


def test_optics_reflection_refraction():
    """光学: 反射・Snell 屈折・Fresnel・deflectometry 法線復元が厳密。"""
    assert np.allclose(X.reflect([1, 0, -1], [0, 0, 1]), np.array([1, 0, 1]) / np.sqrt(2))
    assert abs(X.snell_angle(45, 1.0, 1.5) - 28.13) < 0.05
    assert abs(X.fresnel_reflectance(1.0, 1.0, 1.5) - 0.04) < 1e-3
    assert X.fresnel_reflectance(0.3, 1.5, 1.0) == 1.0     # 全反射
    inc = np.array([0, 0, -1.0]); n_true = np.array([1, 0, 1.0]) / np.sqrt(2)
    assert np.allclose(X.normal_from_reflection(inc, X.reflect(inc, n_true)), n_true, atol=1e-6)


# ── 射影 / レンダリング(3D → 2D 合成)────────────────────────────────────
def test_projection_and_rendering():
    """射影/レンダリング: ピンホール投影・点群深度・ボリューム投影・陰影が妥当。"""
    pytest.importorskip("torch", reason="the volume-projection path is torch-backed")
    K = np.array([[100, 0, 32], [0, 100, 32], [0, 0, 1]], float)
    uv, z = X.project_points(np.array([[1, 2, 10.0]]), K)
    assert np.allclose(uv[0], [42, 52]) and abs(z[0] - 10) < 1e-6
    xx, yy = np.meshgrid(np.linspace(-2, 2, 80), np.linspace(-2, 2, 80))
    pts = np.stack([xx.ravel(), yy.ravel(), np.full(6400, 5.0)], 1)
    dm = X.render_point_depth(pts, K, (64, 64))
    assert abs(dm[dm > 0].mean() - 5.0) < 0.1              # 深度回復
    N = 48; c = N // 2
    zz, yy2, xx2 = np.mgrid[0:N, 0:N, 0:N]
    ball = (np.sqrt((zz - c) ** 2 + (yy2 - c) ** 2 + (xx2 - c) ** 2) < 15).astype(np.float32)
    xr = X.render_volume_projection(ball, 0, 0, "xray")
    assert xr[c, c] > 10 * (xr[2, 2] + 1e-6)               # 中心が厚い(球)
    assert X.render_volume_projection(ball, 45, 30, "xray").shape == (N, N)   # 任意視点


@skip
def test_match_pca_recovers_rotation_with_left_handed_eigh_frames():
    """Regression (2026-08-30): eigh eigenvector frames have arbitrary handedness and
    S=diag(sx,sy,sx*sy) always has det=+1, so det(R)=det(As)*det(Am) was constant across
    all 4 sign candidates; a left-handed frame pair rejected every candidate and silently
    fell back to the identity rotation (~46% of random trials, measured). The fix
    canonicalises both frames to right-handed first. Sweeping many random anisotropic
    clouds and rotations exercises both handedness combinations."""
    rng = np.random.default_rng(1)
    for _ in range(40):
        P = rng.normal(size=(120, 3)) * np.array([5.0, 2.0, 0.7])
        th, ph = rng.uniform(0, 3), rng.uniform(0, 3)
        Rz = np.array([[np.cos(th), -np.sin(th), 0],
                       [np.sin(th), np.cos(th), 0], [0, 0, 1]])
        Rx = np.array([[1, 0, 0], [0, np.cos(ph), -np.sin(ph)],
                       [0, np.sin(ph), np.cos(ph)]])
        Rt = Rz @ Rx
        Q = (Rt @ P.T).T + np.array([1.0, 2.0, 3.0])
        R, t = X.match_pca(Q, P)
        assert np.abs(R - Rt).max() < 1e-6              # never the identity fallback
        # full transform round-trip: R @ model + t reproduces the scene cloud
        assert np.abs((R @ P.T).T + t - Q).max() < 1e-6


@skip
def test_curvature_maps_curvedness_absolute_calibration():
    """Regression (2026-08-30): curvature_maps mixed a raw sobel3d gradient (separable
    conv gain 32) with a correctly normalised hessian3d, so curvedness came out 1/32 of
    the true value (shape index, a pure ratio, was unaffected). After dividing the gain
    back out, a spherical level set of radius R must report curvedness = 1/R in true
    1/voxel units - checked absolutely here, not just proportionally."""
    N = 48; c = (N - 1) / 2.0
    zz, yy, xx = np.mgrid[0:N, 0:N, 0:N]
    r = np.sqrt((zz - c) ** 2 + (yy - c) ** 2 + (xx - c) ** 2)
    sphere = np.exp(-r ** 2 / (2 * 6.0 ** 2))
    _S, C, M, _g = X.curvature_maps(sphere)
    C = C.cpu().numpy(); M = M.cpu().numpy()
    sh = (r > 5.5) & (r < 6.5) & (M > 0.5)
    assert sh.any()
    curv = float(np.median(C[sh])); rad = float(np.median(r[sh]))
    assert abs(curv * rad - 1.0) < 0.05                 # curvedness == 1/R within 5%


def test_fuse_to_voxel_rejects_raw_data_with_clear_error():
    """Regression (chain fuzz): a bare structure instead of (data, kind, params)
    triples used to die deep inside with a raw TypeError."""
    requires_backend('torch')
    import pytest
    import fuse3d
    with pytest.raises(ValueError, match="triples"):
        fuse3d.fuse_to_voxel(0.5)                      # a stray scalar
    with pytest.raises(ValueError, match="triples"):
        fuse3d.fuse_to_voxel(np.random.rand(10, 3))    # raw points, no kind
    with pytest.raises(ValueError, match="triples"):
        fuse3d.fuse_to_voxel([])                       # empty
    # the documented form still works
    pts = np.random.default_rng(0).random((50, 3))
    vox, bounds = fuse3d.fuse_to_voxel([(pts, "points", {})], size=8)
    assert vox.shape == (8, 8, 8)


# ═══════════════════════════════════════════════════════════════════════════
# Regression (chain fuzz wave-4): 契約の穴 = 生 TypeError/IndexError を
# 明確な ValueError(fail-closed)で拒否する入力検証ガード。
# ═══════════════════════════════════════════════════════════════════════════
def test_metrology_rejects_dict_vector():
    """Regression (chain fuzz wave-4): プール産物の dict が座標/方向引数へ流れ込み
    np.asarray が生 TypeError で落ちていた(distance_point_plane x11, angle_line_plane x7)。"""
    bad = {"rmse": 1.0, "iters": 3}
    with pytest.raises(ValueError, match="distance_point_plane"):
        X.distance_point_plane([0, 0, 0], [0, 0, 1], bad)
    with pytest.raises(ValueError, match="distance_point_plane"):
        X.distance_point_plane(bad, [0, 0, 1], [0, 0, 1])
    with pytest.raises(ValueError, match="angle_line_plane"):
        X.angle_line_plane(bad, [0, 0, 1])
    # 同節の兄弟 op も同じ穴を一掃(dict → ValueError)
    with pytest.raises(ValueError):
        X.line_from_2points(bad, [1, 0, 0])
    with pytest.raises(ValueError):
        X.plane_from_3points([0, 0, 0], bad, [0, 1, 0])
    with pytest.raises(ValueError):
        X.angle_3points([1, 0, 0], bad, [0, 1, 0])
    with pytest.raises(ValueError):
        X.angle_between_lines(bad, [1, 0, 0])
    with pytest.raises(ValueError):
        X.angle_between_planes([0, 0, 1], bad)
    with pytest.raises(ValueError):
        X.distance_point_line(bad, [0, 0, 0], [1, 0, 0])
    with pytest.raises(ValueError):
        X.distance_line_line([0, 0, 0], bad, [0, 0, 5], [0, 1, 0])
    with pytest.raises(ValueError):
        X.intersect_line_plane([0, 0, -5], [0, 0, 1], bad, [0, 0, 1])
    with pytest.raises(ValueError):
        X.intersect_planes([0, 0, 0], [0, 0, 1], [0, 0, 0], bad)


def test_metrology_rejects_bad_vector_shape():
    """スカラー・行列・2D/3D 混在も明確な ValueError で拒否する。"""
    with pytest.raises(ValueError, match="2- or 3-vector"):
        X.distance_point_plane(5.0, [0, 0, 0], [0, 0, 1])          # スカラー
    with pytest.raises(ValueError, match="2- or 3-vector"):
        X.angle_line_plane(np.eye(3), [0, 0, 1])                   # 行列
    with pytest.raises(ValueError, match="dimensionality"):
        X.angle_between_lines([1, 0], [1, 0, 0])                   # 2D/3D 混在
    # 正常系は従来どおり(2D も 3D も可)
    assert abs(X.angle_between_lines([1, 0], [0, 1]) - 90) < 1e-6
    assert abs(X.distance_point_plane([1, 2, 3], [0, 0, 0], [0, 0, 1]) - 3) < 1e-6


def test_metrology_rejects_nonfinite_geometry():
    nan_point = np.array([np.nan, 0.0, 0.0])
    with pytest.raises(ValueError, match="finite"):
        X.line_from_2points(nan_point, [1, 0, 0])
    with pytest.raises(ValueError, match="finite"):
        X.distance_point_plane(nan_point, [0, 0, 0], [0, 0, 1])
    with pytest.raises(ValueError, match="finite"):
        X.fit_poly_surface([0, 1, 0], [0, 0, 1], [0, np.nan, 1], degree=2)


def test_fit_ops_reject_bad_points():
    """Regression (chain fuzz wave-4 兄弟一掃): fit 系 op の dict / 空 / 点数不足。"""
    bad = {"a": 1}
    for fn, need in [(X.fit_line_3d, 2), (X.fit_plane_3d, 3),
                     (X.fit_sphere_3d, 4), (X.fit_circle_3d, 3)]:
        with pytest.raises(ValueError):
            fn(bad)
        with pytest.raises(ValueError, match="at least"):
            fn(np.zeros((need - 1, 3)))
    # 正常系は従来どおり
    pts = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0]], float)
    c, d = X.fit_line_3d(pts)
    assert abs(abs(d[0]) - 1.0) < 1e-9                             # 第 0 成分方向の直線


def test_refine_rotation_z_rejects_tuple_init():
    """Regression (chain fuzz wave-4): 本 op 自身の返り値 (angle, n_iters) tuple が
    init_angle_deg に流れ込み float() が生 TypeError で落ちていた。"""
    vol = np.random.default_rng(0).random((8, 8, 8)).astype(np.float32)
    with pytest.raises(ValueError, match="init_angle_deg must be a scalar"):
        X.refine_rotation_z(vol, vol, init_angle_deg=(0.5, 4))
    with pytest.raises(ValueError, match="init_angle_deg must be a scalar"):
        X.refine_rotation_z(vol, vol, init_angle_deg={"angle": 0.5})


def test_refine_lk_lm_reject_bad_init_pos():
    """Regression (chain fuzz wave-4 兄弟一掃): init_pos に dict/長さ不正が来ると
    float(init_pos[0]) が生 KeyError/TypeError 化していた。"""
    vol = np.random.default_rng(0).random((8, 8, 8)).astype(np.float32)
    for fn in (X.refine_translation_lk, X.refine_lm):
        with pytest.raises(ValueError, match="init_pos"):
            fn(vol, vol, {"z": 0})
        with pytest.raises(ValueError, match="init_pos"):
            fn(vol, vol, [1.0, 2.0])                               # 2 成分


@pytest.mark.parametrize("shape, expected", [
    ((0, 16, 16), "scene is empty"),
    ((16, 0, 16), "scene is empty"),
    ((0, 1, 8), "scene is empty"),
])
def test_refinement_empty_volume_names_argument_before_axis_validation(shape, expected):
    """Empty scene/score volumes report their named argument before axis checks."""
    empty = np.zeros(shape, dtype=np.float32)
    template = np.ones((2, 2, 2), dtype=np.float32)
    assert expected.endswith("is empty")
    for fn in (X.refine_translation_lk, X.refine_lm):
        with pytest.raises(ValueError, match=expected):
            fn(empty, template, [1, 1, 1], iters=1)
    with pytest.raises(ValueError, match="score is empty"):
        X.refine_peak_newton(empty, [1, 1, 1], max_iter=1)


@pytest.mark.parametrize("fn", [X.refine_translation_lk, X.refine_lm])
def test_refinement_volume_shape_errors_name_argument(fn):
    """Shape and singleton-axis failures identify scene/template, not only the op."""
    scene = np.ones((8, 8, 8), dtype=np.float32)
    template = np.ones((2, 2, 2), dtype=np.float32)
    with pytest.raises(ValueError, match=r": volume must be a 3-D array") as exc:
        fn(scene[:, :, 0], template, [1, 1, 1], iters=1)
    assert f"{fn.__name__}: scene" in str(exc.value)

    with pytest.raises(ValueError, match=r": volume must be a 3-D array") as exc:
        fn(scene, template[:, :, 0], [1, 1, 1], iters=1)
    assert f"{fn.__name__}: template" in str(exc.value)

    singleton_scene = np.random.default_rng(1207).normal(size=(1, 8, 8)).astype(np.float32)
    singleton_template = singleton_scene[:, 1:3, 1:3].copy()
    if fn is X.refine_lm:
        with pytest.raises(ValueError, match=r": volume axes must be at least 2 samples") as exc:
            fn(singleton_scene, singleton_template, [0, 1, 1], iters=1)
        assert f"{fn.__name__}: scene" in str(exc.value)
    else:
        pytest.importorskip("torch", reason="the singleton success path is torch-backed (CI installs torch only on py3.11)")
        got = fn(singleton_scene, singleton_template, [0, 1, 1], iters=1)
        assert got.shape == (3,) and np.isfinite(got).all()

    with pytest.raises(ValueError, match=r": template is empty") as exc:
        fn(scene, np.zeros((0, 2, 2), dtype=np.float32), [1, 1, 1], iters=1)
    assert f"{fn.__name__}: template" in str(exc.value)


def test_3d_volume_singletons_and_pyramid_levels():
    """LK/scene-flow/peak accept singleton axes; LM keeps its 2-sample contract."""
    pytest.importorskip("torch", reason="LK/scene-flow/peak are torch-backed (CI installs torch only on py3.11)")
    rng = np.random.default_rng(1205)
    for shape, template_shape, init_pos in (
        ((1, 8, 8), (1, 4, 4), (0, 2, 2)),
        ((8, 1, 8), (4, 1, 4), (2, 0, 2)),
        ((8, 8, 1), (4, 4, 1), (2, 2, 0)),
    ):
        scene = rng.normal(size=shape).astype(np.float32)
        template = rng.normal(size=template_shape).astype(np.float32)
        got = X.refine_translation_lk(scene, template, init_pos, iters=1)
        assert got.shape == (3,) and np.isfinite(got).all()
        with pytest.raises(ValueError, match="at least 2 samples"):
            X.refine_lm(scene, template, init_pos, iters=1)
        peak = X.refine_peak_newton(scene, init_pos, max_iter=1)
        assert peak.shape == (4,) and np.isfinite(peak).all()
        flow = X.scene_flow_lk(scene, scene, levels=1, iters=1)
        assert flow.shape == (3,) + shape and np.isfinite(flow).all()

    volume = rng.normal(size=(2, 8, 8)).astype(np.float32)
    with pytest.raises(ValueError, match="at most 2 levels"):
        X.scene_flow_lk(volume, volume, levels=3, iters=1)
    flow = X.scene_flow_lk(volume, volume, levels=2, iters=1)
    assert flow.shape == (3, 2, 8, 8) and np.isfinite(flow).all()


def test_icp_point2plane_rejects_normals_mismatch():
    """Regression (chain fuzz wave-4): dst と別サイズの法線が最近傍 index 参照で
    生 IndexError 化していた(index N is out of bounds x3)。"""
    rng = np.random.default_rng(1)
    src = rng.random((20, 3)); dst = rng.random((40, 3))
    with pytest.raises(ValueError, match="one normal with each dst point"):
        X.icp_point2plane(src, dst, rng.random((16, 3)))           # 長さ不整合
    with pytest.raises(ValueError, match="dst_normals"):
        X.icp_point2plane(src, dst, rng.random(40))                # (M,3) でない
    with pytest.raises(ValueError, match="numeric"):
        X.icp_point2plane(src, dst, {"n": 1})                      # dict
    with pytest.raises(ValueError, match="numeric"):
        X.icp_point2point_3d({"p": 1}, dst)                        # 兄弟 op の dict 穴


def test_float32_overflow_rejected_not_silent_nan():
    requires_backend('torch')
    # 連鎖ファザー第 3〜5 波の実測: float64 では有限な 1e39 級の入力が float32
    # キャストで inf に化け、grid_sample/lstsq の下流が NaN を無言で返していた
    # (第 3 波から追っていたグレー NONFINITE fit_zernike の根本原因)。
    # 同クラス一掃: polar_unwrap / cylinder_unwrap / scene_flow_lk。
    import pytest
    big2d = np.full((32, 32), 1e39)
    big3d = np.full((12, 16, 16), 1e39)
    with pytest.raises(ValueError, match="float32"):
        X.fit_zernike(big2d)
    with pytest.raises(ValueError, match="float32"):
        X.polar_unwrap(big2d)
    with pytest.raises(ValueError, match="float32"):
        X.cylinder_unwrap(big3d)
    with pytest.raises(ValueError, match="float32"):
        X.scene_flow_lk(big3d, big3d)
    # 正常系は不変: 有限入力で係数は有限
    img = np.random.default_rng(0).normal(size=(32, 32))
    coef = X.fit_zernike(img)
    assert np.isfinite(np.array(list(coef.values()))).all()
    # 退化形状(1 列)は W-1 除算前に明示拒否
    with pytest.raises(ValueError, match="2x2"):
        X.fit_zernike(np.zeros((32, 1)))


def test_polar_unwrap_rejects_degenerate_shape():
    """幅 or 高さ 1 の画像は正規化格子の (W-1)/(H-1) が 0 除算になり、
    grid_sample が全 NaN を無言で返す(連鎖ファザー wave-8 実測: spectrogram の
    (129,1) 産物)。fit_zernike と同クラスで、そちらだけ塞いでいた取りこぼし。"""
    requires_backend('torch')
    import pytest
    rng = np.random.default_rng(0)
    for shape in ((129, 1), (1, 32), (1, 1)):
        with pytest.raises(ValueError, match="2x2"):
            X.polar_unwrap(rng.random(shape))
    with pytest.raises(ValueError, match="2-D"):
        X.polar_unwrap(rng.random((4, 4, 4)))
    # 正常系は不変(既定 ntheta=360, nr=64)
    assert X.polar_unwrap(rng.random((32, 32))).shape == (360, 64)


def test_refract_points_at_the_per_ray_version_it_used_to_hide():
    """★片道の参照 —— 名前の見つけやすい側から入った人だけが遠回りする。

    `poc_multibeam_bathymetry` の検証中に出た(2026-09-08)。``refract`` は
    「(N,3) バッチも通るが 1 本でも TIR なら全体が None。**1 本ずつ回すこと**」
    とだけ書いていて、**光線ごとに TIR を判定して (方向, マスク) を返す
    ``glassmirror.refract_rays`` が既にある**ことに触れていなかった
    (逆向きの参照は在った)。参照は両方向に張る。
    """
    import glassmirror

    assert "refract_rays" in (X.refract.__doc__ or ""), "refract が per-ray 版を指していない"
    assert "refract" in (glassmirror.refract_rays.__doc__ or "")
    # 音響で使うときの読み替え(eta = 1/c)も、角度版の説明に在ること
    assert "1/c" in (X.snell_angle.__doc__ or "")


def test_fit_zernike_is_area_weighted_so_a_truncated_fit_is_the_projection():
    """2026-10-14: 重みなしの極座標格子では Z80 + 0.3 Z20 を n_max=4 で読むと Z40 = 0.39 だった(真の射影は 0)。"""
    pytest.importorskip("torch")                     # fit_zernike は grid_sample を使う(CI は py3.11 にしか torch を入れない)
    from math import factorial
    import match3d as M

    def R(n, m, r):
        return sum((-1) ** k * factorial(n - k) / (factorial(k) * factorial((n + m) // 2 - k)
                                                   * factorial((n - m) // 2 - k)) * r ** (n - 2 * k)
                   for k in range((n - m) // 2 + 1))
    size = 129
    g = np.linspace(-1, 1, size)
    X, Y = np.meshgrid(g, g)
    r = np.hypot(X, Y)
    c = M.fit_zernike(R(8, 0, r) + 0.3 * R(2, 0, r), n_max=4, radius=(size - 1) / 2)
    assert len(c) == 15
    assert abs(c[(2, 0)] - 0.3) < 0.01 and abs(c[(4, 0)]) < 0.01
