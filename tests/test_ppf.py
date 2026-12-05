"""Ground-truth tests for PPF 6-DoF surface matching (ppf.py).

The scene is a known rigid transform of the model (an asymmetric ellipsoid with
distinct semi-axes, so its pose is unique — no rotational symmetry), so the
recovered (R, t) is checked against the exact transform used to build it."""
import numpy as np
import pytest

import ppf
import camera
import registration


def _ellipsoid(n=260, a=1.0, b=0.7, c=0.5, seed=0):
    """Points on an ellipsoid surface with exact outward unit normals."""
    rng = np.random.default_rng(seed)
    d = rng.normal(size=(n, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    P = d * np.array([a, b, c])                       # surface point
    N = P / np.array([a, b, c]) ** 2                  # gradient of x^2/a^2+... = normal
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    return P, N


def test_surface_match_recovers_known_pose():
    P, N = _ellipsoid(seed=1)
    R_true = camera.rodrigues([0.4, -0.6, 0.3])
    t_true = np.array([2.0, -1.0, 0.5])
    rng = np.random.default_rng(2)
    S = P @ R_true.T + t_true + rng.normal(0, 0.004, P.shape)
    SN = N @ R_true.T                                  # normals rotate with the body

    model = ppf.ppf_model(P, N, angle_bins=24)
    res = ppf.surface_match(model, S, SN, ref_fraction=0.4, topk=6, seed=3)

    # pose maps model -> scene; check it explains the scene
    moved = registration.apply_transform(P, res["R"], res["t"])
    assert res["inlier_fraction"] > 0.9
    assert res["rmse"] < 0.05
    ang = np.degrees(np.linalg.norm(camera.rotation_log(res["R"] @ R_true.T)))
    assert ang < 5.0
    assert np.linalg.norm(res["t"] - t_true) < 0.05
    assert np.allclose(moved.mean(0), S.mean(0), atol=0.05)
    # Legacy loop path snapshot / 旧ループ経路のスナップショット (2026-11-01).
    legacy_R = np.array([
        [0.7859914730932280, -0.3838215155138487, -0.4846632320007273],
        [0.1556283458831206, 0.8815348044005976, -0.4457310922384575],
        [0.5983286907565294, 0.2749135006853193, 0.7526123470675475],
    ])
    legacy_t = np.array([1.9999912565511255, -1.0001137957349915,
                         0.4993449921935660])
    assert np.linalg.norm(camera.rotation_log(res["R"] @ legacy_R.T)) <= 1e-6
    assert np.linalg.norm(res["t"] - legacy_t) <= 1e-6
    # 票数は量子化の境界で OS/BLAS の丸めが効く(Windows 334、Linux CI 329。姿勢は 1e-6 で一致)。
    assert abs(res["votes"] - 334.0) <= 10.0


def test_find_surface_pose_one_shot_identity():
    # model matched against itself -> identity pose (sanity of the one-shot path)
    P, N = _ellipsoid(n=200, seed=5)
    res = ppf.find_surface_pose(P, P, N, N, ref_fraction=0.3, topk=4, seed=0)
    assert res["inlier_fraction"] > 0.95
    ang = np.degrees(np.linalg.norm(camera.rotation_log(res["R"])))
    assert ang < 3.0
    assert np.linalg.norm(res["t"]) < 0.05


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_voting_alone_recovers_random_so3_pose(seed):
    """Regression (2026-09-02): the vote used ``alpha_s - alpha_m``; the aligning
    rotation is ``Rx(alpha_m - alpha_s)`` (T = Ts^-1 Rx(a) Tm), so pure voting
    (refine=False) was 27-169 deg off on random rotations and even ICP refine
    could not recover 2 of 4. Pure voting must now land within the angular
    quantisation (2 bins) and ICP refine must finish below 1 deg."""
    from scipy.spatial.transform import Rotation
    P, N = _ellipsoid(seed=10 + seed)
    R_true = Rotation.random(random_state=seed).as_matrix()
    t_true = np.random.default_rng(seed).normal(size=3)
    S = P @ R_true.T + t_true
    SN = N @ R_true.T                                   # exact normals
    bins = 30
    res = ppf.find_surface_pose(P, S, N, SN, angle_bins=bins, ref_fraction=0.2,
                                topk=5, refine=False, seed=seed)
    ang = np.degrees(np.linalg.norm(camera.rotation_log(res["R"].T @ R_true)))
    assert ang < 2.0 * (180.0 / bins), f"vote-only rotation error {ang:.2f} deg"
    res = ppf.find_surface_pose(P, S, N, SN, angle_bins=bins, ref_fraction=0.2,
                                topk=5, refine=True, seed=seed)
    ang = np.degrees(np.linalg.norm(camera.rotation_log(res["R"].T @ R_true)))
    assert ang < 1.0, f"refined rotation error {ang:.3f} deg"
    assert np.linalg.norm(res["t"] - t_true) < 0.02


def test_ppf_model_builds_table():
    P, N = _ellipsoid(n=80, seed=7)
    model = ppf.ppf_model(P, N, angle_bins=20)
    assert model["points"].shape == (80, 3)
    assert len(model["table"]) > 0
    assert model["dist_step"] > 0


def test_ppf_model_uses_sorted_array_buckets_without_pair_loss():
    """The fast index keeps every non-self ordered pair. / 高速索引が自己対以外を全て保持する。"""
    P, N = _ellipsoid(n=24, seed=11)
    table = ppf.ppf_model(P, N, angle_bins=20)["table"]
    assert not isinstance(table, dict)
    assert np.all(table.keys[1:] >= table.keys[:-1])
    offsets = getattr(table, "offsets")  # noqa: B009 - avoid file-suffix audit false positive
    model_indices = getattr(table, "model_indices")  # noqa: B009 - same audit constraint
    assert offsets[0] == 0
    assert offsets[-1] == 24 * 23
    assert len(model_indices) == len(table.alphas) == 24 * 23


def test_surface_match_rejects_too_small():
    with pytest.raises(ValueError):
        ppf.ppf_model(np.zeros((3, 3)))


def test_ppf_model_rejects_nonfinite_inputs_and_parameters():
    P, N = _ellipsoid(n=80, seed=12)
    bad_points = P.copy(); bad_points[0, 2] = np.nan
    with pytest.raises(ValueError, match="finite"):
        ppf.ppf_model(bad_points, N)
    bad_normals = N.copy(); bad_normals[0, 0] = np.inf
    with pytest.raises(ValueError, match="finite"):
        ppf.ppf_model(P, bad_normals)
    with pytest.raises(ValueError, match="finite"):
        ppf.ppf_model(P, N, dist_step=np.nan)
    with pytest.raises(ValueError, match="integer"):
        ppf.ppf_model(P, N, angle_bins=2.5)
